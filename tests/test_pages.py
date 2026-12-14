"""서버가 그리는 화면: 브라우저 없이 홈 → 글 목록 → 글 상세 → 질문 화면까지 따라가는 스모크 테스트."""
import pytest

from app import create_app


@pytest.fixture
def client(pg):
    return create_app(*pg).test_client()


def make_post(client, **over):
    data = {"title": "스레드 정리", "body": "## 문맥 교환\n본문", "author": "민성", "tags": ["OS", "pintos"]} | over
    return client.post("/api/posts", json=data).get_json()


def test_home_to_note_to_ask(client):
    p = make_post(client)
    home = client.get("/").get_data(as_text=True)
    assert "Mini-DBMS" in home and "0.002" in home and f"/notes/{p['id']}" in home

    # 과제 필수: 목록에 제목, 작성자, 태그, 작성일
    lst = client.get("/notes").get_data(as_text=True)
    assert all(x in lst for x in ["스레드 정리", "민성", "#OS", p["created_at"][:10].replace("-", ".")])

    note = client.get(f"/notes/{p['id']}").get_data(as_text=True)
    assert "<h2>문맥 교환</h2>" in note and "댓글" in note and "summarize" in note  # 본문, 댓글, AI 요약 버튼
    assert client.get("/ask?q=안녕").status_code == 200


def test_home_notebook_shows_featured_notes(client):
    p = make_post(client, title="mini-react 설명 노트", tags=["week11"])
    home = client.get("/").get_data(as_text=True)
    assert f'href="/notes/{p['id']}"' in home and "WEEK 11" in home and "리액트를 직접 만들며" in home


def test_notes_filter_by_tag_and_query(client):
    make_post(client, title="가상 메모리", tags=["vm"])
    make_post(client, title="리액트 훅", tags=["react"])
    assert "리액트 훅" not in client.get("/notes?tag=VM").get_data(as_text=True)
    assert "가상 메모리" not in client.get("/notes?q=훅").get_data(as_text=True)


def test_markdown_is_sanitized(client):
    p = make_post(client, body="<script>alert(1)</script><img src=x onerror=alert(1)>**굵게**")
    html = client.get(f"/notes/{p['id']}").get_data(as_text=True)
    assert "<script>alert" not in html and "onerror" not in html and "<strong>굵게</strong>" in html


def test_missing_page_and_old_urls(client):
    assert client.get("/notes/999").status_code == 404
    assert client.get("/nope").status_code == 404
    assert client.get("/post.html?id=3").headers["Location"].endswith("/notes/3")
    assert client.get("/posts.html?tag=pintos").headers["Location"].endswith("/notes?tag=pintos")


def test_ai_requests_are_rate_limited(client):
    client.application.config["AI_PER_MIN"] = 2
    codes = [client.post("/api/rag/ask", json={"question": "q"}).status_code for _ in range(3)]
    assert codes == [200, 200, 429]  # 글이 없으니 근거 부족 답(200) 두 번, 세 번째는 제한


def test_heading_levels_are_renumbered_under_page_title(client):
    p = make_post(client, body="# 큰 제목\n#### 갑자기 깊은 제목\n본문")
    html = client.get(f"/notes/{p['id']}").get_data(as_text=True)
    assert "<h2>큰 제목</h2>" in html and "<h3>갑자기 깊은 제목</h3>" in html


def test_notes_are_grouped_by_category():
    from app import category
    assert category({"title": "[크래프톤 정글 WEEK 7] Pintos Threads", "tags": ["블로그"]})[0] == "retro"
    assert category({"title": "Pintos 리스트 규칙", "tags": ["week7", "pintos"]})[0] == "os"
    assert category({"title": "아무 글", "tags": []})[0] == "etc"
