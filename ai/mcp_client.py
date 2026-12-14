"""Agent 가 tool 을 부르는 두 가지 길. 둘 다 같은 모양: tools (설명 목록), call(name, args) → {ok, data | error}

- MCPTools (기본, AGENT_TRANSPORT=mcp): mcp_server.py 를 자식 프로세스로 띄우고 stdio 로 MCP 세션을 연다.
  list_tools 로 받은 이름 · 설명 · 입력 스키마가 LLM 프롬프트의 tool 설명이 되고, 실행은 call_tool.
- DirectTools (AGENT_TRANSPORT=direct): 같은 프로세스에서 ai/mcp_tools.py 함수를 바로 부른다.
  단위 테스트용 (자식 프로세스에는 테스트의 가짜 임베딩이 들어가지 않으므로).

MCP 클라이언트 라이브러리는 async 이고 Agent 는 동기라서, 백그라운드 스레드의 이벤트 루프에서 세션 하나를 열어 두고
호출만 그 루프에 넘긴다 (stdio_client 는 연 task 안에서 닫아야 해서 세션을 여는 task 가 닫을 때까지 기다린다).
"""
import asyncio
import json
import os
import re
import sys
import threading
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from ai import mcp_tools

ROOT = Path(__file__).resolve().parent.parent
START_TIMEOUT = 30  # 서버 프로세스가 뜨고 initialize 까지
CALL_TIMEOUT = 120  # tool 하나 (임베딩 API 대기 포함)
CLOSE_TIMEOUT = 10  # 닫을 때 서버가 스스로 끝나기를 기다리는 시간. 넘으면 task 를 취소해 자식 프로세스를 끝낸다


def _describe(name, params, required, doc):
    args = ", ".join(p if p in required else p + "?" for p in params)
    return f"- {name}({args}): {doc}"


def _tool_info(t):
    schema = t.input_schema or {}
    return {"name": t.name, "description": (t.description or "").strip(),
            "params": list(schema.get("properties", {})), "required": set(schema.get("required", []))}


class MCPTools:
    """with MCPTools(url, schema) as t: t.call("get_post", {"post_id": 1}). 요청 하나 동안 서버 프로세스 하나."""

    def __init__(self, database_url=None, db_schema=None):
        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        if database_url:
            env["DATABASE_URL"] = database_url
        env.pop("DB_SCHEMA", None)
        if db_schema:
            env["DB_SCHEMA"] = db_schema
        self._params = StdioServerParameters(command=sys.executable, args=[str(ROOT / "mcp_server.py")], env=env, cwd=str(ROOT))
        self.tools = []  # [{name, description, params, required}]
        self._session = self._error = None
        self._broken = False  # 시간 초과 · 연결 끊김 뒤에는 남은 호출을 바로 실패시킨다 (하나씩 2분을 기다리지 않게)

    def __enter__(self):
        self._ready = threading.Event()
        self._stop = asyncio.Event()
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._loop.run_forever, daemon=True)
        self._thread.start()
        self._task = asyncio.run_coroutine_threadsafe(self._spawn(), self._loop).result()
        if not self._ready.wait(START_TIMEOUT) or self._session is None:
            err = self._error
            self.__exit__()
            raise RuntimeError("MCP 서버를 시작하지 못했습니다") from err
        return self

    async def _spawn(self):
        return asyncio.get_running_loop().create_task(self._serve())

    async def _serve(self):
        try:
            async with stdio_client(self._params) as (read, write), ClientSession(read, write) as session:
                await session.initialize()
                self.tools = [_tool_info(t) for t in (await session.list_tools()).tools]
                self._session = session
                self._ready.set()
                await self._stop.wait()  # 닫을 때까지 세션을 열어 둔다. 여기서 나가면 stdio_client 가 자식 프로세스를 끝낸다
        except BaseException as e:
            self._error = e
            raise
        finally:
            self._session = None
            self._ready.set()

    def call(self, name, args):
        session = self._session
        if session is None or self._broken:
            return {"ok": False, "error": "MCP 서버와 연결이 끊겨 부르지 않았습니다"}
        fut = asyncio.run_coroutine_threadsafe(asyncio.wait_for(session.call_tool(name, args), CALL_TIMEOUT), self._loop)
        try:
            res = fut.result()
        except Exception as e:  # noqa: BLE001  통신 오류 · 시간 초과도 tool 실패 모양으로 (Agent 가 답에 이유를 쓴다)
            self._broken = True
            return {"ok": False, "error": f"MCP 호출 실패: {type(e).__name__}"}
        texts = [c.text for c in res.content if getattr(c, "type", "") == "text"]
        if res.is_error:  # 서버 ToolError 의 이유. 앞의 "Error executing tool x: " 는 떼어 낸다
            return {"ok": False, "error": re.sub(r"^Error executing tool \w+: ", "", " ".join(texts))}
        data = res.structured_content
        if data is None:  # 반환 타입이 없는 서버면 텍스트 JSON 으로
            data = json.loads(texts[0]) if len(texts) == 1 else [json.loads(t) for t in texts]
        elif set(data) == {"result"} and isinstance(data["result"], list):  # 리스트 반환은 {"result": [...]} 로 감싸져 온다
            data = data["result"]
        return {"ok": True, "data": data}

    def help(self, exclude=()):
        return "\n".join(_describe(t["name"], t["params"], t["required"], t["description"].splitlines()[0])
                         for t in self.tools if t["name"] not in exclude)

    async def _close(self):
        self._stop.set()
        try:
            await asyncio.wait_for(self._task, CLOSE_TIMEOUT)  # 시간을 넘기면 task 를 취소하고 정리가 끝날 때까지 기다린다
        except BaseException:  # noqa: BLE001, S110  닫는 중 오류는 이미 받은 결과에 영향 없음
            pass

    def __exit__(self, *exc):
        try:
            asyncio.run_coroutine_threadsafe(self._close(), self._loop).result(CLOSE_TIMEOUT + 5)
        finally:
            self._loop.call_soon_threadsafe(self._loop.stop)
            self._thread.join(timeout=5)
            if not self._loop.is_running():
                self._loop.close()


class DirectTools:
    """같은 프로세스에서 함수를 바로 부른다 (MCP 없음). 모양은 MCPTools 와 같다."""

    def __init__(self, conn):
        import mcp_server  # tool 설명 · 입력 목록은 MCP 서버가 list_tools 로 내놓는 것과 똑같이 (프롬프트가 같도록)
        self.conn = conn
        self.tools = [_tool_info(t) for t in asyncio.run(mcp_server.server.list_tools())]
        self._fns = {f.__name__: f for f in mcp_tools.TOOLS + mcp_tools.WRITE_TOOLS}

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        pass

    def call(self, name, args):
        return self._fns[name](self.conn, **args)

    help = MCPTools.help
