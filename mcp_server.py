"""게시판 MCP 서버: ai/mcp_tools.py 의 tool 을 MCP 프로토콜로 노출한다 (stdio).

python mcp_server.py                                  # MCP 클라이언트가 띄우는 방식
npx @modelcontextprotocol/inspector python mcp_server.py   # MCP Inspector 로 직접 호출해 보기

여기는 타입이 붙은 얇은 껍데기다. 반환 타입을 달아 결과가 structuredContent(JSON 하나)로 간다 (리스트는 {"result": [...]}). 검증 · 오류 응답 · 호출 로그는 mcp_tools 의 @tool 이 맡는다.
"""
import logging
import os
from contextlib import closing
from typing import Any

from dotenv import load_dotenv
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

import db
from ai import mcp_tools

load_dotenv()
log = logging.getLogger(__name__)
server = MCPServer("ai-board", instructions="개발 학습 게시판의 글을 찾고 읽고 중복을 확인하는 tool 과, 네가 쓴 글을 올리는 create_post. 글을 올리기 전에 detect_duplicate 로 비슷한 글이 있는지 먼저 확인해라.")


def _call(fn, *args):
    try:
        conn = db.connect(os.environ.get("DATABASE_URL"), os.environ.get("DB_SCHEMA"))  # 호출마다 열고 닫는다
    except db.Error:  # 주소 · 사용자 이름이 담긴 드라이버 메시지는 서버 로그에만 (답에 붙어 사용자에게 보이므로)
        log.warning("DB 연결 실패", exc_info=True)
        raise ToolError("DB 에 연결하지 못했습니다") from None
    with closing(conn):
        res = fn(conn, *args)
    if not res["ok"]:  # MCP 응답에 isError 로 표시되게 (클라이언트가 성공으로 착각하지 않게)
        raise ToolError(res["error"])
    return res["data"]


@server.tool()
def search_posts(keyword: str | None = None, tag: str | None = None, since: str | None = None,
                 until: str | None = None, limit: int = 20) -> list[dict[str, Any]]:
    """키워드(제목·본문), 태그, 기간(YYYY-MM-DD)으로 게시글을 검색한다."""
    return _call(mcp_tools.search_posts, keyword, tag, since, until, limit)


@server.tool()
def get_post(post_id: int) -> dict[str, Any]:
    """게시글 ID 로 본문과 댓글을 조회한다 (요약이 필요하면 부른 쪽이 이 원문을 읽고 요약한다)."""
    return _call(mcp_tools.get_post, post_id)


@server.tool()
def search_chunks(query: str, k: int = 6) -> list[dict[str, Any]]:
    """질문과 의미가 가까운 게시글 조각을 유사도와 함께 찾는다 (RAG 검색, 답변 생성 없음). 빈 배열이면 근거 없음."""
    return _call(mcp_tools.search_chunks, query, k)


@server.tool()
def detect_duplicate(title: str, body: str) -> dict[str, Any]:
    """새 글과 비슷한 기존 게시글을 찾고 중복 가능성을 판단한다."""
    return _call(mcp_tools.detect_duplicate, title, body)


@server.tool()
def list_tags(limit: int = 80) -> list[dict[str, Any]]:
    """게시판에서 쓰는 태그와 글 수 (많이 쓴 순)."""
    return _call(mcp_tools.list_tags, limit)


@server.tool()
def create_post(title: str, body: str, tags: list[str] | None = None) -> dict[str, Any]:
    """새 게시글을 올린다 (작성자는 'AI 도우미'). 내용은 네가 쓴다. 올리기 전에 detect_duplicate 로 중복을 확인해라."""
    return _call(mcp_tools.create_post, title, body, tags)


if __name__ == "__main__":
    server.run("stdio")
