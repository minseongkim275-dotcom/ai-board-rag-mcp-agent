"""Agent 단위 테스트. LLM 응답은 프롬프트를 보고 대본대로 돌려준다 (네트워크 없음)."""
import json

import pytest

import db
from ai import agent, llm, rag


@pytest.fixture
def client(pg):
    from app import create_app
    return create_app(*pg).test_client()


@pytest.fixture
def conn(pg):
    c = db.connect(*pg)
    db.create_post(c, "스레드 문맥 교환", "스레드는 주소 공간을 공유해서 문맥 교환이 싸다.", "a", ["os"], "2026-10-01T09:00:00")
    db.create_post(c, "퀵 정렬", "피벗을 고르고 나눈다.", "b", ["algorithm"], "2026-09-01T09:00:00")
    yield c
    c.close()


def script(monkeypatch, kind, plans, final='{"answer": "정리한 답 [#1]", "title": "더 나은 제목", "tags": ["os", "os", "", 3]}'):
    """분류 → plans 를 차례로 → 최종 답. plans 가 떨어지면 finish."""
    plans = list(plans)

    def fake(prompt, **k):
        if prompt.startswith("사용자 요청:") and "유형 목록" in prompt:
            return {"kind": kind, "post_id": None, "keyword": None, "reason": "테스트"}
        if "쓸 수 있는 tool" in prompt:
            return plans.pop(0) if plans else {"tool": "finish"}
        if "tool 실행 결과" in prompt:
            return json.loads(final)
        raise AssertionError("tool 은 생성 모델을 부르지 않는다")
    monkeypatch.setattr(llm, "generate", fake)


def last_run(conn):
    return conn.execute("SELECT * FROM agent_runs ORDER BY id DESC LIMIT 1").fetchone()


def test_question_uses_rag_search_and_writes_answer_once(conn, monkeypatch):
    """질문 답변: search_chunks(생성 AI 없음)가 원문 조각을 주고, 최종 답 LLM 이 그 조각을 보고 한 번만 쓴다."""
    monkeypatch.setattr(rag, "MIN_SCORE", -1.0)
    prompts = []
    script(monkeypatch, "question", [{"tool": "search_chunks", "args": {"query": "문맥 교환이 왜 싸?"}}])
    real = llm.generate
    monkeypatch.setattr(llm, "generate", lambda prompt, **k: prompts.append(prompt) or real(prompt, **k))
    res = agent.run(conn, "문맥 교환이 왜 싸?")
    assert res["kind"] == "question" and res["tools_used"] == ["search_chunks"]
    assert res["sources"] == [{"id": 1, "title": "스레드 문맥 교환", "score": res["sources"][0]["score"]}]  # 답이 인용한 #1 만
    final = [p for p in prompts if "tool 실행 결과" in p]
    assert len(final) == 1 and "스레드는 주소 공간을 공유해서" in final[0]   # 원문 조각이 그대로 최종 LLM 에
    row = last_run(conn)
    assert row["kind"] == "question" and json.loads(row["tools_used"]) == ["search_chunks"]
    assert [s.get("action") for s in json.loads(row["steps_json"])["steps"]] == [None, "search_chunks"]  # 분류 → tool, 시간 순
    assert conn.execute("SELECT COUNT(*) FROM tool_logs WHERE tool = 'search_chunks'").fetchone()[0] == 1


def test_no_evidence_skips_answer_llm(conn, monkeypatch):
    monkeypatch.setattr(rag, "MIN_SCORE", 1.01)
    script(monkeypatch, "question", [{"tool": "search_chunks", "args": {"query": "쿠버네티스"}}], final="{}")
    res = agent.run(conn, "쿠버네티스 배포법")
    assert res["answer"] == rag.NO_EVIDENCE and res["sources"] == []


def test_same_tool_same_input_is_blocked(conn, monkeypatch):
    same = {"tool": "get_post", "args": {"post_id": 1}}
    script(monkeypatch, "search", [same, same, same])
    res = agent.run(conn, "1번 글 보여줘")
    assert res["tools_used"].count("get_post") == 1
    assert any("다시 부르려" in (s.get("error") or "") for s in res["steps"])


def test_max_steps(conn, monkeypatch):
    script(monkeypatch, "search", [{"tool": "search_posts", "args": {"keyword": f"k{i}"}} for i in range(10)])
    res = agent.run(conn, "다 찾아줘")
    assert len(res["tools_used"]) == agent.MAX_STEPS
    assert any("최대" in (s.get("error") or "") for s in res["steps"])


def test_tool_failure_reason_is_in_answer(conn, monkeypatch):
    script(monkeypatch, "summary", [{"tool": "get_post", "args": {"post_id": 999}}])
    res = agent.run(conn, "999번 글 요약해줘")
    assert "get_post" in res["answer"] and "없습니다" in res["answer"]


def test_unknown_tool_falls_back_to_default(conn, monkeypatch):
    script(monkeypatch, "summary", [{"tool": "rm_rf", "args": {}}])
    res = agent.run(conn, "#2 요약해줘")
    assert res["tools_used"] == ["get_post"]  # 기본 순서: 글 번호를 찾아 읽고, 요약은 최종 답 LLM 이


def test_writing_check_without_llm(conn, monkeypatch):
    """LLM 이 전부 실패해도 (conftest 기본) 규칙 분류 + 기본 순서로 끝까지 가고, 실패 이유를 알려 준다."""
    from ai import mcp_tools
    monkeypatch.setattr(mcp_tools, "CANDIDATE_SCORE", -1.0)
    monkeypatch.setattr(mcp_tools, "DUPLICATE_SCORE", -1.0)
    draft = {"title": "스레드 문맥 교환", "body": "스레드는 주소 공간을 공유해서 문맥 교환이 싸다.", "tags": ["OS"]}
    res = agent.run(conn, "이 초안 점검해줘", draft)
    assert res["kind"] == "writing" and res["tools_used"] == ["detect_duplicate", "get_post", "list_tags"]
    s = res["suggestion"]
    assert s["duplicate"] is True and s["comment_on"]["id"] == 1 and s["title"] == draft["title"] and s["tags"] == ["OS"]
    assert any("최종 답변 LLM 실패" in (x.get("error") or "") for x in res["steps"])  # 답을 못 쓴 이유는 로그에
    assert res["sources"][0]["id"] == 1 and "score" in res["sources"][0]


def test_writing_check_with_llm(conn, monkeypatch):
    from ai import mcp_tools
    monkeypatch.setattr(mcp_tools, "CANDIDATE_SCORE", -1.0)
    monkeypatch.setattr(mcp_tools, "DUPLICATE_SCORE", 1.01)
    script(monkeypatch, "writing", [{"tool": "detect_duplicate", "args": {"title": "LLM 이 바꾼 제목", "body": "x"}},
                                    {"tool": "list_tags", "args": {}}])
    res = agent.run(conn, "점검", {"title": "새 주제", "body": "본문", "tags": []})
    assert res["tools_used"] == ["detect_duplicate", "list_tags"]
    assert res["suggestion"] == {"duplicate": False, "comment_on": None, "title": "더 나은 제목", "tags": ["os"]}  # 태그는 최종 답에서, 정리됨
    assert res["steps"][-2]["input"] == {"title": "새 주제", "body": "본문"}  # 초안 tool 은 항상 초안으로


@pytest.mark.parametrize("message, kind", [("3번 글 요약해줘", "summary"), ("이거 이미 있는 글이야?", "duplicate"),
                                           ("OS 태그 글 목록 보여줘", "search"), ("문맥 교환이 뭐야", "question"),
                                           ("Git rebase 정리 글 써줘", "compose")])
def test_rule_classifier(message, kind):
    assert agent._classify_by_rule(message, None)["kind"] == kind


def test_agent_route(client, monkeypatch):
    r = client.post("/api/agent/run", json={"message": "문맥 교환이 뭐야"})
    assert r.status_code == 200 and r.get_json()["tools_used"] == ["search_chunks"]
    assert client.post("/api/agent/run", json={"message": "x", "draft": "문자열"}).status_code == 400


def test_writing_check_fills_required_steps_when_llm_stops_early(conn, monkeypatch):
    script(monkeypatch, "writing", [])  # LLM 이 바로 finish
    res = agent.run(conn, "점검", {"title": "새 주제", "body": "본문", "tags": []})
    assert res["tools_used"][0] == "detect_duplicate" and res["tools_used"][-1] == "list_tags"


@pytest.mark.parametrize("bad", [None, [], "문자열", {"tool": ["get_post"]}, {"tool": {"x": 1}}, {"kind": ["question"]},
                                 {"tool": "get_post", "args": [1]}, {"tool": "get_post", "args": {"post_id": {"x": 1}}}])
def test_malformed_llm_output_never_crashes(conn, monkeypatch, bad):
    monkeypatch.setattr(llm, "generate", lambda prompt, **k: bad)
    res = agent.run(conn, "아무 요청", {"title": "t", "body": "b", "tags": []} if bad == [] else None)
    assert isinstance(res["answer"], str) and len(res["tools_used"]) <= agent.MAX_STEPS


def test_writing_check_keeps_required_steps_even_if_llm_wanders(conn, monkeypatch):
    script(monkeypatch, "writing", [{"tool": "search_posts", "args": {"keyword": f"k{i}"}} for i in range(10)])
    res = agent.run(conn, "점검", {"title": "새 주제", "body": "본문", "tags": []})
    assert {"detect_duplicate", "list_tags"} <= set(res["tools_used"])
    assert len(res["tools_used"]) <= agent.MAX_STEPS


def test_unknown_duplicate_is_not_reported_as_no(conn, monkeypatch):
    from ai import mcp_tools
    monkeypatch.setattr(mcp_tools.rag, "search", lambda *a, **k: (_ for _ in ()).throw(llm.LLMError("임베딩 실패")))
    res = agent.run(conn, "점검", {"title": "새 주제", "body": "본문", "tags": []})
    assert res["suggestion"]["duplicate"] is None and "임베딩 실패" in res["answer"]


def test_log_failure_still_returns_answer(conn, monkeypatch):
    conn.execute("DROP TABLE agent_runs")
    assert agent.run(conn, "문맥 교환이 뭐야")["tools_used"] == ["search_chunks"]


def test_long_message_fits_rag_limit_without_llm(conn, monkeypatch):
    res = agent.run(conn, "질문 " * 600)  # 1800자: API 는 받지만 search_chunks 는 1000자까지
    assert res["tools_used"] == ["search_chunks"] and "실패한 tool" not in res["answer"]


GIT_POST = json.dumps({"answer": "Git rebase 글을 썼어요", "title": "Git rebase 와 merge",
                       "body": "## rebase\n커밋을 새 베이스 위에 다시 쌓는다.\n## merge\n병합 커밋을 만든다.", "tags": ["git", "git"]})


def posts(conn):
    return conn.execute("SELECT COUNT(*) FROM posts").fetchone()[0]


def test_compose_writes_then_checks_duplicate_then_posts(conn, monkeypatch):
    script(monkeypatch, "compose", [], GIT_POST)  # LLM 이 바로 finish 해도 필수 단계(참고 자료 · 태그)는 채운다
    res = agent.run(conn, "Git rebase 정리 글 써줘", allow_write=True)
    assert res["tools_used"] == ["search_chunks", "list_tags", "detect_duplicate", "create_post"]
    w = res["publish"]
    assert w["posted"] and posts(conn) == 3 and f"[#{w['post']['id']}]" in res["answer"]
    saved = db.get_post(conn, w["post"]["id"])
    assert saved["author"] == "AI 도우미" and saved["tags"] == ["git"] and saved["body"].startswith("## rebase")
    assert [s.get("why") for s in res["steps"][-2:]] == ["게시 전 중복 확인", "게시"]
    assert "create_post" in last_run(conn)["tools_used"]


def test_compose_without_permission_returns_draft_only(conn, monkeypatch):
    script(monkeypatch, "compose", [], GIT_POST)
    res = agent.run(conn, "Git 글 써줘")  # 기본값 allow_write=False
    assert not res["publish"]["posted"] and "권한" in res["publish"]["reason"] and res["publish"]["body"]
    assert posts(conn) == 2 and "create_post" not in res["tools_used"]


def test_compose_duplicate_is_not_posted(conn, monkeypatch):
    copy = json.dumps({"answer": "썼어요", "title": "스레드 문맥 교환", "body": "스레드는 주소 공간을 공유해서 문맥 교환이 싸다.", "tags": []})
    script(monkeypatch, "compose", [], copy)
    res = agent.run(conn, "스레드 글 써줘", allow_write=True)
    assert not res["publish"]["posted"] and res["publish"]["comment_on"]["id"] == 1 and posts(conn) == 2


def test_llm_cannot_choose_write_tool(conn, monkeypatch):
    script(monkeypatch, "question", [{"tool": "create_post", "args": {"title": "x", "body": "y"}}])
    res = agent.run(conn, "아무 질문", allow_write=True)
    assert posts(conn) == 2 and any("없는 tool: create_post" in (s.get("error") or "") for s in res["steps"])


def test_compose_without_llm_posts_nothing(conn):
    res = agent.run(conn, "Git 글 써줘", allow_write=True)  # 분류는 규칙으로 compose, 글은 못 씀
    assert res["kind"] == "compose" and not res["publish"]["posted"] and posts(conn) == 2


def test_compose_route_follows_admin_token(client, monkeypatch):
    script(monkeypatch, "compose", [], GIT_POST)
    monkeypatch.setenv("ADMIN_TOKEN", "s3cret")
    r = client.post("/api/agent/run", json={"message": "Git 글 써줘"}).get_json()
    assert r["publish"]["posted"] is False
    r = client.post("/api/agent/run", json={"message": "Git 글 써줘"}, headers={"X-Admin-Token": "s3cret"}).get_json()
    assert r["publish"]["posted"] is True


def test_agent_calls_tools_through_real_mcp_server(conn, pg):
    """웹과 같은 길: mcp_server.py 를 자식 프로세스로 띄워 stdio 로 list_tools · call_tool (임베딩이 필요 없는 get_post 만)."""
    from ai.mcp_client import MCPTools
    with MCPTools(*pg) as t:
        assert {x["name"] for x in t.tools} == {"search_posts", "get_post", "search_chunks", "detect_duplicate", "list_tags", "create_post"}
        assert "create_post" not in t.help(exclude=agent.WRITE_TOOLS)
        assert {x["tag"] for x in t.call("list_tags", {})["data"]} == {"os", "algorithm"}
        assert t.call("get_post", {"post_id": 99}) == {"ok": False, "error": "99번 글이 없습니다"}
    res = agent.run(conn, "1번 글 요약해줘", tools=MCPTools(*pg))  # LLM 없음 → 규칙: summary → get_post
    assert res["kind"] == "summary" and res["tools_used"] == ["get_post"] and res["sources"][0]["id"] == 1
    logged = conn.execute("SELECT tool, ok FROM tool_logs ORDER BY id").fetchall()  # 서버 프로세스가 같은 DB 에 남긴 로그
    assert [tuple(r) for r in logged][-1] == ("get_post", True)
