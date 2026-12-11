"""SQLite 접근. Flask 없이도 쓸 수 있게 모든 함수는 conn을 인자로 받는다 (MCP 서버에서 재사용)."""
import json
import sqlite3
from datetime import datetime
from pathlib import Path

SCHEMA = Path(__file__).with_name("schema.sql")


def connect(path):
    # 상대 경로는 실행 위치가 아니라 프로젝트 폴더 기준 (MCP 클라이언트가 다른 폴더에서 서버를 띄워도 같은 DB)
    conn = sqlite3.connect(SCHEMA.parent / path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA.read_text(encoding="utf-8"))
    return conn


def now():
    return datetime.now().isoformat(timespec="seconds")


def _post(row):
    p = dict(row)
    p["tags"] = json.loads(p["tags"])
    return p


def list_posts(conn):
    rows = conn.execute(
        """SELECT p.id, p.title, p.author, p.tags, p.created_at,
                  substr(p.body, 1, 300) AS excerpt,
                  (SELECT COUNT(*) FROM comments c WHERE c.post_id = p.id) AS comment_count
           FROM posts p ORDER BY p.created_at DESC, p.id DESC"""
    ).fetchall()
    return [_post(r) for r in rows]


def get_post(conn, post_id):
    row = conn.execute("SELECT * FROM posts WHERE id = ?", (post_id,)).fetchone()
    if row is None:
        return None
    post = _post(row)
    post["comments"] = [
        dict(c)
        for c in conn.execute(
            "SELECT id, author, body, created_at FROM comments WHERE post_id = ? ORDER BY created_at, id",
            (post_id,),
        )
    ]
    return post


def all_posts_with_comments(conn):
    """RAG 인덱싱용: 모든 글을 본문+댓글까지 포함해서 반환."""
    ids = [r["id"] for r in conn.execute("SELECT id FROM posts ORDER BY id")]
    return [get_post(conn, i) for i in ids]


def create_post(conn, title, body, author, tags, created_at=None):
    cur = conn.execute(
        "INSERT INTO posts (title, body, author, tags, created_at) VALUES (?, ?, ?, ?, ?)",
        (title, body, author, json.dumps(tags, ensure_ascii=False), created_at or now()),
    )
    conn.commit()
    return get_post(conn, cur.lastrowid)


def add_comment(conn, post_id, author, body, created_at=None):
    created_at = created_at or now()
    cur = conn.execute(
        "INSERT INTO comments (post_id, author, body, created_at) VALUES (?, ?, ?, ?)",
        (post_id, author, body, created_at),
    )
    conn.commit()
    return {"id": cur.lastrowid, "author": author, "body": body, "created_at": created_at}
