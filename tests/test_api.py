import json

import pytest

import seed
from ai import agent
from app import create_app


@pytest.fixture
def client(tmp_path):
    return create_app(str(tmp_path / "test.db")).test_client()


def make_post(client, **over):
    data = {"title": "제목", "body": "본문", "author": "me", "tags": ["OS", " OS ", ""]} | over
    return client.post("/api/posts", json=data)


def test_create_list_detail_comment(client):
    r = make_post(client)
    assert r.status_code == 201
    post = r.get_json()
    assert post["tags"] == ["OS"]  # 공백 제거 + 중복 제거

    listed = client.get("/api/posts").get_json()
    assert [p["id"] for p in listed] == [post["id"]]
    assert listed[0]["comment_count"] == 0

    r = client.post(f"/api/posts/{post['id']}/comments", json={"author": "v", "body": "좋아요"})
    assert r.status_code == 201
    detail = client.get(f"/api/posts/{post['id']}").get_json()
    assert detail["comments"][0]["body"] == "좋아요"


@pytest.mark.parametrize("over", [{"title": ""}, {"body": "   "}, {"author": 3}, {"tags": "OS"}, {"tags": ["x" * 31]}, {"title": "x" * 201}])
def test_create_validation(client, over):
    r = make_post(client, **over)
    assert r.status_code == 400 and "error" in r.get_json()


@pytest.mark.parametrize("path", ["/api/posts", "/api/posts/1/comments", "/api/rag/ask", "/api/agent/run"])
def test_non_object_json_body_is_400(client, path):
    for body in ([1], "x", 3):
        r = client.post(path, json=body)
        assert r.status_code == 400 and "error" in r.get_json()


def test_not_found(client):
    assert client.get("/api/posts/999").status_code == 404
    assert client.post("/api/posts/999/comments", json={"author": "v", "body": "x"}).status_code == 404


def test_unknown_api_paths_return_json_errors(client):
    # post.html?id= 처럼 잘못된 id 로 호출해도 화면이 {error} 를 보여줄 수 있어야 한다
    assert client.get("/api/posts/null").get_json()["error"]
    r = client.post("/api/posts/null/comments", json={"author": "v", "body": "x"})
    assert r.status_code == 405 and r.get_json()["error"]
    assert client.get("/nope.html").status_code == 404  # 화면 경로는 기본 404 그대로


def test_agent_draft_is_validated_and_normalized(client, monkeypatch):
    monkeypatch.setattr(agent, "run", lambda conn, message, draft: {"answer": "", "draft": draft})
    r = client.post("/api/agent/run", json={"message": "점검", "draft": {"title": " 제목 ", "body": "본문", "tags": ["OS", " OS"]}})
    assert r.get_json()["draft"] == {"title": "제목", "body": "본문", "tags": ["OS"]}
    assert client.post("/api/agent/run", json={"message": "질문"}).get_json()["draft"] is None
    for bad in ["x", {"title": 5, "body": "b"}, {"title": "t", "body": ""}, {"title": "t", "body": "b", "tags": "OS"}]:
        assert client.post("/api/agent/run", json={"message": "점검", "draft": bad}).status_code == 400


def test_seed_posts_json_is_valid():
    # seed/posts.json 에 글을 추가하다 형식을 틀리면 여기서 잡힌다
    seed.check(json.loads(seed.SEED.read_text(encoding="utf-8")))
    seed.check(json.loads(seed.PROFILE.read_text(encoding="utf-8")))
    seed.check(json.loads(seed.BLOG.read_text(encoding="utf-8")))
    all_posts = [p for f in (seed.SEED, seed.BLOG, seed.PROFILE) for p in json.loads(f.read_text(encoding="utf-8"))]
    seed.check(seed.with_comments(all_posts))  # 댓글이 붙을 글 제목이 모두 있는지도 확인


@pytest.mark.parametrize("bad", [{"tags": "OS, 스레드"}, {"created_at": "12월 1일"}, {"title": ""}, {"comments": [{"author": "v", "body": "x"}]}])
def test_seed_check_rejects_bad_posts(bad):
    good = {"title": "t", "body": "b", "author": "me", "tags": ["OS"], "created_at": "2026-12-01T21:00:00", "comments": []}
    seed.check([good])
    with pytest.raises(ValueError):
        seed.check([good | bad])


def test_ai_routes(client, monkeypatch):
    from ai import llm
    pid = make_post(client, body="스레드 문맥 교환은 주소 공간을 바꾸지 않아 싸다").get_json()["id"]
    monkeypatch.setattr(llm, "generate", lambda prompt, **k: f"주소 공간을 바꾸지 않기 때문입니다 [#{pid}]")
    r = client.post("/api/rag/ask", json={"question": "스레드 문맥 교환은 왜 싸나요?"})
    assert r.status_code == 200 and r.get_json()["sources"] == [{"id": pid, "title": "제목"}]
    assert client.post(f"/api/posts/{pid}/summary").get_json()["summary"].startswith("주소 공간")
    assert client.post("/api/agent/run", json={"message": "점검해줘"}).status_code == 501  # Agent 는 아직
    assert client.post("/api/rag/ask", json={}).status_code == 400


def test_llm_failure_is_502_not_500(client, monkeypatch):
    from ai import rag
    monkeypatch.setattr(rag, "MIN_SCORE", -1.0)  # 가짜 임베딩 점수와 상관없이 검색은 통과시킨다
    pid = make_post(client).get_json()["id"]
    assert client.post(f"/api/posts/{pid}/summary").status_code == 502  # 요약 tool 이 {ok:false} → 502
    r = client.post("/api/rag/ask", json={"question": "본문"})      # 검색은 되지만 생성 모델 실패
    assert r.status_code == 502 and "error" in r.get_json()


def test_admin_token_guards_writes_when_set(tmp_path, monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", "secret")
    c = create_app(str(tmp_path / "t.db")).test_client()
    assert make_post(c).status_code == 401
    ok = c.post("/api/posts", json={"title": "t", "body": "b", "author": "a"}, headers={"X-Admin-Token": "secret"})
    assert ok.status_code == 201
    assert c.post(f"/api/posts/{ok.get_json()['id']}/comments", json={"author": "a", "body": "b"}).status_code == 401
    assert c.get("/api/posts").status_code == 200
