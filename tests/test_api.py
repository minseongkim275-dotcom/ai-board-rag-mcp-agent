import pytest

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


@pytest.mark.parametrize("over", [{"title": ""}, {"body": "   "}, {"author": 3}, {"tags": "OS"}, {"title": "x" * 201}])
def test_create_validation(client, over):
    r = make_post(client, **over)
    assert r.status_code == 400 and "error" in r.get_json()


def test_not_found(client):
    assert client.get("/api/posts/999").status_code == 404
    assert client.post("/api/posts/999/comments", json={"author": "v", "body": "x"}).status_code == 404


def test_ai_routes_return_501_until_implemented(client):
    pid = make_post(client).get_json()["id"]
    assert client.post("/api/rag/ask", json={"question": "OS 공부?"}).status_code == 501
    assert client.post("/api/agent/run", json={"message": "점검해줘"}).status_code == 501
    assert client.post(f"/api/posts/{pid}/summary").status_code == 501
    assert client.post("/api/rag/ask", json={}).status_code == 400
