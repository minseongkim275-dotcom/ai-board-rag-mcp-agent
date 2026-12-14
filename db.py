"""PostgreSQL(pgvector) 접근. Flask 없이도 쓸 수 있게 모든 함수는 conn을 인자로 받는다 (MCP 서버에서 재사용)."""
import json
import os
import re
import threading
from datetime import datetime
from pathlib import Path

import psycopg

SCHEMA = Path(__file__).with_name("schema.sql")
Error = psycopg.Error  # 호출하는 쪽은 드라이버를 몰라도 되게
_ready, _ready_lock = set(), threading.Lock()


class Row(tuple):
    """sqlite3.Row 처럼 번호(r[0])와 이름(r["title"]) 둘 다로 꺼낸다. dict(row) 도 된다."""

    def __new__(cls, names, values):
        row = super().__new__(cls, values)
        row._names = names
        return row

    def __getitem__(self, key):
        return super().__getitem__(self._names.index(key) if isinstance(key, str) else key)

    def keys(self):
        return self._names


def _rows(cursor):
    names = [c.name for c in cursor.description or []]
    return lambda values: Row(names, values)


def connect(url=None, schema=None):
    """url 이 없으면 환경변수 DATABASE_URL. schema 를 주면 그 스키마에 테이블을 만들고 쓴다 (테스트 · 평가용 분리).
    autocommit: 문장마다 바로 확정 (실패한 문장이 연결을 막지 않게). 여러 문장을 묶을 땐 conn.transaction()."""
    url = url or os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL 이 없습니다 (.env.example 참고)")
    if schema and not re.fullmatch(r"[a-z_][a-z0-9_]{0,62}", schema):
        raise ValueError(f"스키마 이름이 잘못됐습니다: {schema}")
    conn = psycopg.connect(url, autocommit=True, row_factory=_rows,
                           options=f"-c search_path={schema},public" if schema else None)
    try:
        with _ready_lock:  # 스키마 DDL 은 (DB, 스키마) 마다 프로세스에서 한 번만
            if (url, schema) not in _ready:
                with conn.transaction():  # 여러 프로세스(MCP 서버들)가 빈 DB 에 동시에 만들면 IF NOT EXISTS 도 충돌한다
                    conn.execute("SELECT pg_advisory_xact_lock(hashtext('ai-board-ddl'))")
                    conn.execute("CREATE EXTENSION IF NOT EXISTS vector SCHEMA public")
                    if schema:
                        conn.execute(f"CREATE SCHEMA IF NOT EXISTS {schema}")
                    conn.execute(SCHEMA.read_text(encoding="utf-8"))
                _ready.add((url, schema))
    except BaseException:
        conn.close()
        raise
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
    row = conn.execute("SELECT * FROM posts WHERE id = %s", (post_id,)).fetchone()
    if row is None:
        return None
    post = _post(row)
    post["comments"] = [
        dict(c)
        for c in conn.execute(
            "SELECT id, author, body, created_at FROM comments WHERE post_id = %s ORDER BY created_at, id",
            (post_id,),
        )
    ]
    return post


def all_posts_with_comments(conn):
    """RAG 인덱싱용: 모든 글을 본문+댓글까지 포함해서 반환."""
    ids = [r["id"] for r in conn.execute("SELECT id FROM posts ORDER BY id")]
    return [get_post(conn, i) for i in ids]


def create_post(conn, title, body, author, tags, created_at=None, font="sans"):
    new_id = conn.execute(
        "INSERT INTO posts (title, body, author, tags, created_at, font) VALUES (%s, %s, %s, %s, %s, %s) RETURNING id",
        (title, body, author, json.dumps(tags, ensure_ascii=False), created_at or now(), font),
    ).fetchone()[0]
    return get_post(conn, new_id)


def add_file(conn, name, mime, data):
    return conn.execute("INSERT INTO files (name, mime, data, created_at) VALUES (%s, %s, %s, %s) RETURNING id",
                        (name, mime, data, now())).fetchone()[0]


def get_file(conn, file_id):
    return conn.execute("SELECT name, mime, data FROM files WHERE id = %s", (file_id,)).fetchone()


def add_comment(conn, post_id, author, body, created_at=None):
    created_at = created_at or now()
    new_id = conn.execute(
        "INSERT INTO comments (post_id, author, body, created_at) VALUES (%s, %s, %s, %s) RETURNING id",
        (post_id, author, body, created_at),
    ).fetchone()[0]
    return {"id": new_id, "author": author, "body": body, "created_at": created_at}
