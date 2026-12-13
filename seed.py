"""seed/posts.json 을 DB에 넣는다.
python seed.py          # 글이 하나도 없을 때만 넣음
python seed.py --reset  # 기존 글/댓글을 모두 지우고 다시 넣음 (주의: 직접 쓴 글도 삭제됨)
seed/profile.json(손으로 쓴 프로필 글)과 seed/blog.json(티스토리에서 가져온 글)도 같이 넣는다. posts.json 은 옵시디언 가져오기가 덮어쓰므로 따로 둔다.
"""
import json
import os
import sys
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

import db

SEED = Path(__file__).with_name("seed") / "posts.json"
PROFILE = SEED.with_name("profile.json")
BLOG = SEED.with_name("blog.json")
COMMENTS = SEED.with_name("comments.json")  # {글 제목: [댓글]}. posts.json 은 옵시디언 가져오기가 덮어써서 댓글은 따로 둔다


def with_comments(posts):
    """seed/comments.json 의 댓글을 제목이 같은 글에 붙인다. 제목이 바뀌어 못 찾으면 멈춘다."""
    extra = json.loads(COMMENTS.read_text(encoding="utf-8")) if COMMENTS.exists() else {}
    titles = {p["title"] for p in posts}
    missing = [t for t in extra if t not in titles]
    if missing:
        raise ValueError(f"seed/comments.json 의 글 제목을 찾을 수 없습니다: {missing}")
    return [{**p, "comments": p.get("comments", []) + extra.get(p["title"], [])} for p in posts]


def check(posts):
    """손으로 쓴 seed 글의 형식을 검사한다. 예: tags를 문자열로 쓰면 글 목록 화면과 RAG가 깨진다."""
    def text(d, *keys):
        return all(isinstance(d.get(k), str) and d[k].strip() for k in keys)

    def iso(s):
        try:
            return bool(datetime.fromisoformat(s))
        except ValueError:
            return False

    for i, p in enumerate(posts, 1):
        tags, comments = p.get("tags", []), p.get("comments", [])
        if not (text(p, "title", "body", "author", "created_at") and iso(p["created_at"])
                and isinstance(tags, list) and all(isinstance(t, str) for t in tags)
                and isinstance(comments, list)
                and all(isinstance(c, dict) and text(c, "author", "body", "created_at") and iso(c["created_at"]) for c in comments)):
            raise ValueError(f"seed/posts.json {i}번째 글 {p.get('title')!r}: title/body/author는 문자열, tags는 문자열 배열, "
                             "comments는 [{author, body, created_at}], created_at은 2026-12-01T21:00:00 형식이어야 합니다")


def load_all():
    """seed 파일 전부(옵시디언 · 블로그 · 프로필 + 댓글)를 날짜순으로."""
    posts = sorted((p for f in (SEED, BLOG, PROFILE) if f.exists() for p in json.loads(f.read_text(encoding="utf-8"))),
                   key=lambda p: p["created_at"])
    return with_comments(posts)


def insert(conn, posts):
    for p in posts:
        post = db.create_post(conn, p["title"], p["body"], p["author"], p.get("tags", []), p["created_at"])
        for c in p.get("comments", []):
            db.add_comment(conn, post["id"], c["author"], c["body"], c["created_at"])


if __name__ == "__main__":
    load_dotenv()  # app.py 와 같은 DB_PATH 를 쓰도록
    posts = load_all()
    check(posts)  # 잘못된 글이 있으면 DB를 건드리기 전에 멈춘다

    conn = db.connect(os.environ.get("DB_PATH", "board.db"))
    if "--reset" in sys.argv:
        conn.execute("DELETE FROM comments")
        conn.execute("DELETE FROM posts")
        conn.commit()

    if conn.execute("SELECT COUNT(*) FROM posts").fetchone()[0]:
        sys.exit("이미 글이 있습니다. 다시 넣으려면 --reset")

    insert(conn, posts)
    print(f"{len(posts)}개 글을 넣었습니다" + ("" if len(posts) >= 30 else f" (과제 요건 30개까지 {30 - len(posts)}개 남음)"))
