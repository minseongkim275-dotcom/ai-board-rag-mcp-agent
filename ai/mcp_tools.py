"""MCP tools: 게시판 기능을 AI 가 부를 수 있는 tool 로 정리한다.

tool 6개: search_posts, get_post, search_chunks(RAG 검색), summarize_thread, suggest_tags, detect_duplicate
- 같은 함수를 세 곳에서 쓴다: Flask(AI 요약 버튼), Agent, mcp_server.py(실제 MCP 클라이언트용)
- 모든 tool 은 같은 모양으로 반환한다. 성공 {"ok": True, "data": ...} / 실패 {"ok": False, "error": "이유"}
- 입력 검증 실패, 없는 글, LLM 오류는 예외로 밖에 던지지 않고 실패 모양으로 돌려준다
- 호출마다 tool_logs 테이블에 (tool, 입력, 성공 여부, 결과 또는 오류, 걸린 ms) 를 남긴다
"""
import functools
import inspect
import json
import logging
import sqlite3
import time
from datetime import date

import db
from ai import llm, rag

log = logging.getLogger(__name__)

# 기준값은 실제로 재서 골랐다 (text-embedding-3-large): 글을 그대로 베낌 0.96, 같은 질문이 이미 답해진 글 0.65~0.72,
# 주제만 비슷함 0.53~0.60, 무관함 0.47 미만
DUPLICATE_SCORE = 0.62  # 이 이상이면 중복 가능성이 높다 (새 글 대신 그 글에 댓글을 권할 만함)
CANDIDATE_SCORE = rag.MIN_SCORE  # 비슷한 글 후보로 보여 줄 최소 유사도 (RAG 의 근거 기준과 같게)


class ToolError(ValueError):
    """입력값이 잘못됐거나 대상이 없음. 메시지가 그대로 error 로 나간다."""


def tool(fn):
    """검증 · 오류 응답 · 호출 로그를 한곳에서 처리하는 데코레이터."""
    sig = inspect.signature(fn)

    @functools.wraps(fn)
    def wrapper(conn, *args, **kwargs):
        start = time.perf_counter()
        try:
            bound = sig.bind(conn, *args, **kwargs)
        except TypeError as e:
            res = {"ok": False, "error": f"잘못된 인자: {e}"}
            args_for_log = {"args": [repr(a) for a in args], **{k: repr(v) for k, v in kwargs.items()}}
        else:
            bound.apply_defaults()
            args_for_log = {k: v for k, v in bound.arguments.items() if k != "conn"}
            try:
                res = {"ok": True, "data": fn(*bound.args, **bound.kwargs)}
            except ToolError as e:
                res = {"ok": False, "error": str(e)}
            except llm.LLMError as e:
                res = {"ok": False, "error": f"AI 호출 실패: {e}"}
            except Exception as e:  # noqa: BLE001  tool 은 절대 예외를 밖으로 던지지 않는다 (Agent 가 실패 이유를 답에 쓸 수 있게)
                res = {"ok": False, "error": f"내부 오류: {type(e).__name__}: {e}"}
        ms = round((time.perf_counter() - start) * 1000)
        output = json.dumps(res.get("data") if res["ok"] else res["error"], ensure_ascii=False, default=str)[:2000]
        try:
            if not res["ok"]:
                conn.rollback()  # 실패한 tool 이 반쯤 쓴 내용을 로그 commit 이 같이 확정하지 않게
            conn.execute("INSERT INTO tool_logs (tool, input_json, ok, output, ms, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                         (fn.__name__, json.dumps(args_for_log, ensure_ascii=False, default=str)[:2000], int(res["ok"]),
                          output, ms, db.now()))
            conn.commit()
        except sqlite3.Error:  # DB 가 잠겨도 tool 결과는 돌려준다 (로그는 서버 로그로)
            log.warning("tool_logs 저장 실패: %s", fn.__name__, exc_info=True)
        return res

    return wrapper


# ---------- 입력 검증 ----------
def _text(value, name, max_len, required=True):
    if value is None and not required:
        return None
    if not isinstance(value, str) or (required and not value.strip()):
        raise ToolError(f"'{name}'는 비어 있지 않은 문자열이어야 합니다")
    if len(value) > max_len:
        raise ToolError(f"'{name}'는 {max_len}자 이하여야 합니다")
    return value.strip() or None


def _post_id(value):
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ToolError("'post_id'는 1 이상의 정수여야 합니다")
    return value


def _date(value, name):
    if value is None:
        return None
    try:
        return date.fromisoformat(_text(value, name, 10)).isoformat()
    except ValueError:
        raise ToolError(f"'{name}'는 2026-12-01 같은 날짜여야 합니다") from None


def _existing_post(conn, post_id):
    post = db.get_post(conn, _post_id(post_id))
    if post is None:
        raise ToolError(f"{post_id}번 글이 없습니다")
    return post


# ---------- tools ----------
@tool
def search_posts(conn, keyword=None, tag=None, since=None, until=None, limit=20):
    """키워드(제목 · 본문), 태그, 기간으로 글을 찾는다. 조건이 없으면 최근 글. 결과가 없으면 빈 배열."""
    keyword, tag = _text(keyword, "keyword", 100, False), _text(tag, "tag", 30, False)
    since, until = _date(since, "since"), _date(until, "until")
    if since and until and since > until:
        raise ToolError("'since'가 'until'보다 늦습니다")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 50:
        raise ToolError("'limit'는 1~50 사이 정수여야 합니다")
    sql, params = "SELECT id, title, author, tags, created_at FROM posts WHERE 1=1", []
    if keyword:
        sql += " AND (title LIKE ? ESCAPE '\\' OR body LIKE ? ESCAPE '\\')"
        esc = keyword.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")  # '%' 를 검색어로 넣어도 전체가 걸리지 않게
        params += [f"%{esc}%"] * 2
    if since:
        sql += " AND created_at >= ?"
        params.append(since)
    if until:
        sql += " AND created_at < date(?, '+1 day')"
        params.append(until)
    rows = [dict(r, tags=json.loads(r["tags"])) for r in conn.execute(sql + " ORDER BY created_at DESC", params)]
    if tag:  # 태그는 JSON 배열이라 파이썬에서 대소문자 무시로 거른다
        rows = [r for r in rows if tag.lower() in (t.lower() for t in r["tags"])]
    return rows[:limit]


@tool
def get_post(conn, post_id):
    """글 ID 로 본문과 댓글을 가져온다."""
    return _existing_post(conn, post_id)


@tool
def summarize_thread(conn, post_id):
    """글 내용과 댓글 흐름을 요약한다 (상세 화면 "AI 요약" 버튼)."""
    post = _existing_post(conn, post_id)
    comments = "\n".join(f"- {c['author']}: {c['body']}" for c in post["comments"]) or "(댓글 없음)"
    prompt = (f"제목: {post['title']}\n\n본문:\n{post['body'][:12000]}\n\n댓글:\n{comments}\n\n"
              "위 게시글을 한국어로 요약해라. 형식:\n"
              "핵심: 본문 핵심을 2~3문장\n댓글 흐름: 댓글에서 나온 질문·답·의견 차이를 1~3문장 (댓글이 없으면 '댓글 없음')\n"
              "화면에 글자 그대로 보이므로 마크다운 기호(**, #, 목록 기호) 없이 평문으로 쓴다.")
    return {"id": post["id"], "title": post["title"], "summary": llm.generate(prompt)}


@tool
def suggest_tags(conn, title, body):
    """제목과 본문을 보고 태그를 3~5개 추천한다. 게시판에서 이미 쓰는 태그를 우선한다."""
    title, body = _text(title, "title", 200), _text(body, "body", 20000)
    used = {}
    for p in db.list_posts(conn):
        for t in p["tags"]:
            used[t] = used.get(t, 0) + 1
    vocab = ", ".join(sorted(used, key=lambda t: -used[t])[:80])
    res = llm.generate(f"기존 태그: {vocab}\n\n제목: {title}\n본문: {body[:4000]}\n\n"
                       '이 글에 맞는 태그를 3~5개 골라 {"tags": [...]} JSON 으로 답해라. '
                       "기존 태그 중 맞는 것을 먼저 쓰고, 꼭 필요할 때만 새 태그를 만든다. 태그는 30자 이하.",
                       as_json=True)
    tags = res.get("tags") if isinstance(res, dict) else None
    if not isinstance(tags, list):
        raise ToolError("태그 추천 결과 형식이 잘못됐습니다")
    tags = [t.strip() for t in tags if isinstance(t, str) and 0 < len(t.strip()) <= 30]
    return {"tags": list(dict.fromkeys(tags))[:5]}


@tool
def detect_duplicate(conn, title, body):
    """새 글과 비슷한 기존 글을 찾는다 (RAG 검색 재사용). 글 단위로 가장 높은 조각 점수를 쓴다."""
    title, body = _text(title, "title", 200), _text(body, "body", 20000)
    best = {}
    for h in rag.search(conn, f"{title}\n{body[:2000]}", k=12):
        if h["post_id"] not in best:
            best[h["post_id"]] = {"id": h["post_id"], "title": h["title"], "score": h["score"]}
    candidates = [c for c in best.values() if c["score"] >= CANDIDATE_SCORE][:5]
    return {"duplicate": bool(candidates) and candidates[0]["score"] >= DUPLICATE_SCORE, "candidates": candidates}


@tool
def search_chunks(conn, query, k=6):
    """RAG 검색만 한다 (답을 쓰는 생성 AI 없음): 질문과 의미가 가까운 글 조각과 유사도.
    근거 기준(rag.MIN_SCORE) 미만은 빼므로, 빈 배열이면 게시판에 근거가 없다는 뜻이다. 답은 부른 쪽(Agent)이 쓴다."""
    query = _text(query, "query", 1000)
    if isinstance(k, bool) or not isinstance(k, int) or not 1 <= k <= 10:
        raise ToolError("'k'는 1~10 사이 정수여야 합니다")
    return [{"id": h["post_id"], "title": h["title"], "chunk": h["chunk"], "score": h["score"]}
            for h in rag.search(conn, query, k) if h["score"] >= rag.MIN_SCORE]


TOOLS = [search_posts, get_post, search_chunks, summarize_thread, suggest_tags, detect_duplicate]
