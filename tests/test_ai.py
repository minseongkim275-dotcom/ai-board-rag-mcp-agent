"""RAG · MCP tool 단위 테스트. 실제 Gemini 대신 conftest 의 가짜 임베딩을 쓴다."""
import asyncio
import json

import pytest

import db
from ai import llm, mcp_tools, rag


@pytest.fixture
def conn(pg):
    c = db.connect(*pg)
    db.create_post(c, "스레드 문맥 교환", "스레드는 주소 공간을 공유해서 문맥 교환이 싸다.", "a", ["os", "thread"], "2026-10-01T09:00:00")
    db.create_post(c, "퀵 정렬", "피벗을 고르고 작은 값과 큰 값으로 나눈다. " * 30, "b", ["algorithm"], "2026-09-01T09:00:00")
    yield c
    c.close()


def test_chunk_respects_size_and_overlap():
    text = "\n\n".join(f"{i}번 문단입니다. " * 20 for i in range(10))
    parts = rag.chunk(text, size=300, overlap=50)
    assert len(parts) > 1 and all(len(p) <= 300 for p in parts)
    assert parts[0][-20:] in parts[1] or parts[1][:20] in parts[0]  # 이웃 조각이 겹친다
    assert rag.chunk("짧은 글") == ["짧은 글"] and rag.chunk("  ") == []


def test_documents_include_title_tags_and_comments(conn):
    db.add_comment(conn, 1, "c", "TLB 를 안 비워도 된다")
    doc = rag.build_documents(db.all_posts_with_comments(conn))[0]
    assert "스레드 문맥 교환" in doc["header"] and "os" in doc["header"] and "TLB" in doc["comments"]
    assert rag.doc_chunks(doc)[-1].startswith("댓글:")  # 댓글은 본문과 다른 조각


def test_index_only_rebuilds_changed_posts(conn, monkeypatch):
    calls = []
    real = llm.embed
    monkeypatch.setattr(llm, "embed", lambda texts, task="RETRIEVAL_DOCUMENT": calls.append(len(texts)) or real(texts, task))
    first = rag.sync_index(conn)
    assert first == conn.execute("SELECT COUNT(*) FROM rag_chunks").fetchone()[0] == 2  # 글 2개, 각각 한 조각
    assert rag.sync_index(conn) == 0                       # 바뀐 글이 없으면 다시 임베딩하지 않는다
    db.add_comment(conn, 1, "c", "새 댓글")                 # 댓글이 달린 글만 다시
    assert rag.sync_index(conn) == 2  # 본문 1 + 댓글 1 조각
    conn.execute("DELETE FROM posts WHERE id = 2")
    conn.commit()
    rag.sync_index(conn)
    assert {r[0] for r in conn.execute("SELECT post_id FROM rag_chunks")} == {1}  # 지운 글은 인덱스에서도 빠진다
    calls.clear()
    rag.embed(["같은 질문"], "RETRIEVAL_QUERY", conn)
    rag.embed(["같은 질문"], "RETRIEVAL_QUERY", conn)
    assert calls == [1]                                    # 두 번째는 캐시


def test_search_is_sorted_and_ask_handles_no_evidence(conn, monkeypatch):
    hits = rag.search(conn, "스레드 문맥 교환이 싼 이유")
    assert hits[0]["post_id"] == 1 and [h["score"] for h in hits] == sorted((h["score"] for h in hits), reverse=True)
    monkeypatch.setattr(rag, "MIN_SCORE", 1.01)
    assert rag.ask(conn, "아무거나") == {"answer": rag.NO_EVIDENCE, "sources": []}


def test_ask_cites_only_retrieved_posts(conn, monkeypatch):
    monkeypatch.setattr(rag, "MIN_SCORE", -1.0)
    monkeypatch.setattr(llm, "generate", lambda prompt, **k: "주소 공간을 공유합니다 [#1]. 없는 글 [#99]")
    res = rag.ask(conn, "스레드 문맥 교환")
    assert res["sources"] == [{"id": 1, "title": "스레드 문맥 교환"}]  # 검색되지 않은 #99 는 출처가 아니다
    monkeypatch.setattr(llm, "generate", lambda prompt, **k: "자료로는 근거가 부족합니다.")
    assert rag.ask(conn, "스레드 문맥 교환")["sources"] == []


@pytest.mark.parametrize("call, error", [
    (lambda c: mcp_tools.get_post(c, "1"), "정수"),
    (lambda c: mcp_tools.get_post(c, 0), "정수"),
    (lambda c: mcp_tools.get_post(c, True), "정수"),
    (lambda c: mcp_tools.get_post(c, 999), "없습니다"),
    (lambda c: mcp_tools.search_posts(c, since="어제"), "날짜"),
    (lambda c: mcp_tools.search_posts(c, since="2026-12-01", until="2026-01-01"), "늦습니다"),
    (lambda c: mcp_tools.search_posts(c, limit=0), "limit"),
    (lambda c: mcp_tools.detect_duplicate(c, "", "본문"), "title"),
    (lambda c: mcp_tools.list_tags(c, limit=0), "limit"),
    (lambda c: mcp_tools.detect_duplicate(c, "제목", "x" * 20001), "20000"),
    (lambda c: mcp_tools.get_post(c), "잘못된 인자"),
])
def test_tools_validate_input_and_never_raise(conn, call, error):
    res = call(conn)
    assert res["ok"] is False and error in res["error"]


def test_tools_return_data_and_write_logs(conn, monkeypatch):
    assert [p["id"] for p in mcp_tools.search_posts(conn, tag="OS")["data"]] == [1]          # 태그는 대소문자 무시
    assert [p["id"] for p in mcp_tools.search_posts(conn, keyword="피벗")["data"]] == [2]
    db.create_post(conn, "Python GIL", "Git 과 Docker", "c", [])
    assert [p["title"] for p in mcp_tools.search_posts(conn, keyword="python")["data"]] == ["Python GIL"]  # 영어는 대소문자 무시 (ILIKE)
    assert [p["id"] for p in mcp_tools.search_posts(conn, since="2026-10-01", until="2026-10-01")["data"]] == [1]
    assert mcp_tools.search_posts(conn, keyword="없는말")["data"] == []                        # 없으면 실패가 아니라 빈 배열
    assert mcp_tools.get_post(conn, 1)["data"]["title"] == "스레드 문맥 교환"
    assert mcp_tools.list_tags(conn)["data"] == [{"tag": t, "count": 1} for t in ("algorithm", "os", "thread")]
    assert mcp_tools.get_post(conn, 999)["ok"] is False
    logs = conn.execute("SELECT tool, input_json, ok, output FROM tool_logs ORDER BY id").fetchall()
    assert len(logs) == 8 and [r["ok"] for r in logs].count(0) == 1
    assert json.loads(logs[0]["input_json"])["tag"] == "OS"
    assert "없습니다" in logs[-1]["output"]


def test_tools_never_call_generation_model(conn, monkeypatch):
    """MCP tool 은 데이터만 돌려준다: 생성 모델을 부르면 실패하게 해 두고 tool 이 전부 성공하는지 본다."""
    monkeypatch.setattr(rag, "MIN_SCORE", -1.0)
    for res in [mcp_tools.search_posts(conn), mcp_tools.get_post(conn, 1), mcp_tools.search_chunks(conn, "스레드"),
                mcp_tools.detect_duplicate(conn, "제목", "본문"), mcp_tools.list_tags(conn)]:
        assert res["ok"], res


def test_detect_duplicate_uses_rag_scores(conn, monkeypatch):
    monkeypatch.setattr(mcp_tools, "CANDIDATE_SCORE", -1.0)
    res = mcp_tools.detect_duplicate(conn, "스레드 문맥 교환", "스레드는 주소 공간을 공유해서 문맥 교환이 싸다.")["data"]
    assert res["candidates"][0]["id"] == 1 and res["duplicate"] is True
    monkeypatch.setattr(mcp_tools, "DUPLICATE_SCORE", 1.01)
    assert mcp_tools.detect_duplicate(conn, "스레드 문맥 교환", "스레드")["data"]["duplicate"] is False


def test_mcp_server_exposes_tools(pg, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", pg[0])
    monkeypatch.setenv("DB_SCHEMA", pg[1])
    import mcp_server
    names = {t.name for t in asyncio.run(mcp_server.server.list_tools())}
    assert names == {"search_posts", "get_post", "search_chunks", "detect_duplicate", "list_tags", "create_post"}
    from mcp.server.mcpserver.exceptions import ToolError
    with pytest.raises(ToolError, match="없습니다"):  # 빈 DB → MCP 클라이언트에는 isError + 이유로 간다
        asyncio.run(mcp_server.server.call_tool("get_post", {"post_id": 1}))


def test_like_wildcards_and_citation_formats(conn, monkeypatch):
    assert mcp_tools.search_posts(conn, keyword="%")["data"] == []        # '%' 는 글자 그대로
    monkeypatch.setattr(rag, "MIN_SCORE", -1.0)
    monkeypatch.setattr(llm, "generate", lambda prompt, **k: "둘 다 봤습니다 [#1, #2]")
    assert {s["id"] for s in rag.ask(conn, "스레드 정렬")["sources"]} == {1, 2}


def test_tool_survives_log_write_failure(conn, monkeypatch):
    conn.execute("DROP TABLE tool_logs")  # 로그를 못 써도 tool 결과는 돌려준다
    assert mcp_tools.get_post(conn, 1)["ok"] is True


def test_search_chunks_returns_evidence_without_generation(conn, monkeypatch):
    monkeypatch.setattr(rag, "MIN_SCORE", -1.0)
    res = mcp_tools.search_chunks(conn, "스레드 문맥 교환", k=2)    # conftest: generate 는 부르면 실패 → 안 부른다
    assert res["ok"] and res["data"][0]["id"] == 1 and "주소 공간" in res["data"][0]["chunk"] and len(res["data"]) <= 2
    monkeypatch.setattr(rag, "MIN_SCORE", 1.01)
    assert mcp_tools.search_chunks(conn, "스레드")["data"] == []    # 근거 기준 미만은 빼서 빈 배열 = 근거 없음
    assert mcp_tools.search_chunks(conn, "q", k=0)["ok"] is False


def test_create_post_validates_and_saves(conn):
    assert mcp_tools.create_post(conn, "", "본문")["ok"] is False
    assert mcp_tools.create_post(conn, "제목", "본문", tags="os")["ok"] is False          # 배열이 아니면 거절
    assert mcp_tools.create_post(conn, "제목", "x" * 20001)["ok"] is False               # 웹 글쓰기와 같은 길이 제한
    res = mcp_tools.create_post(conn, " 새 글 ", "본문", tags=["git", "git", " "])
    assert res["ok"] and res["data"]["title"] == "새 글" and res["data"]["tags"] == ["git"]
    assert db.get_post(conn, res["data"]["id"])["author"] == mcp_tools.AI_AUTHOR         # AI 가 쓴 글은 작성자로 구분


def test_sync_index_from_two_processes_does_not_collide(pg, monkeypatch):
    """Agent 마다 MCP 서버 프로세스가 따로라 프로세스 안 락(_lock)으로는 못 막는다. 둘이 같은 새 글을 동시에 넣어도 DB 락으로 줄을 선다."""
    import contextlib
    import threading
    monkeypatch.setattr(rag, "_lock", contextlib.nullcontext())  # 다른 프로세스처럼: 프로세스 안 락 없음
    conns = [db.connect(*pg) for _ in range(2)]
    db.create_post(conns[0], "새 글", "본문 " * 50, "a", [])
    both_read = threading.Barrier(2)  # 두 쪽 모두 "인덱스가 낡았다"고 본 뒤에 넣기 시작하게
    real_embed = rag.embed
    monkeypatch.setattr(rag, "embed", lambda texts, *a, **k: (both_read.wait(5), real_embed(texts, *a, **k))[1])
    errors = []
    def sync(c):
        try:
            rag.sync_index(c)
        except Exception as e:  # noqa: BLE001
            errors.append(e)
    threads = [threading.Thread(target=sync, args=(c,)) for c in conns]
    [t.start() for t in threads]
    [t.join(20) for t in threads]
    assert errors == []
    assert conns[0].execute("SELECT COUNT(*) FROM rag_chunks").fetchone()[0] == len(rag.doc_chunks(rag.build_documents(db.all_posts_with_comments(conns[0]))[0]))
    [c.close() for c in conns]
