"""예전 SQLite 파일(board.db, eval.db)을 Postgres 로 옮긴다. 임베딩 벡터도 그대로 옮겨서 API 를 다시 부르지 않는다.

python scripts/sqlite_to_pg.py board.db              # → DATABASE_URL 의 기본(public) 스키마
python scripts/sqlite_to_pg.py eval.db --schema eval # → RAG 평가용 eval 스키마
옮길 곳에 이미 글이 있으면 멈춘다 (--reset 이면 비우고 옮긴다). id 는 그대로 유지한다.
"""
import argparse
import sqlite3
import sys
from pathlib import Path

import numpy as np
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import db
from ai.rag import to_pgvector

TABLES = {  # 테이블: 옮길 컬럼
    "posts": ["id", "title", "body", "author", "tags", "created_at"],
    "comments": ["id", "post_id", "author", "body", "created_at"],
    "rag_chunks": ["post_id", "idx", "doc_hash", "text", "vec"],
    "embed_cache": ["key", "vec"],
    "tool_logs": ["id", "tool", "input_json", "ok", "output", "ms", "created_at"],
    "agent_runs": ["id", "message", "draft_json", "kind", "steps_json", "tools_used", "answer", "ms", "created_at"],
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("sqlite_file")
    ap.add_argument("--schema")
    ap.add_argument("--reset", action="store_true")
    a = ap.parse_args()
    load_dotenv(ROOT / ".env")
    path = ROOT / a.sqlite_file
    if not path.is_file():  # sqlite3.connect 는 없는 파일을 빈 DB 로 만들어 버린다 (그러면 대상만 비워진다)
        sys.exit(f"파일이 없습니다: {path}")
    src = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    dst = db.connect(schema=a.schema)
    filled = [t for t in TABLES if dst.execute(f"SELECT EXISTS (SELECT 1 FROM {t})").fetchone()[0]]
    if filled and not a.reset:
        sys.exit(f"옮길 곳에 이미 데이터가 있습니다 ({', '.join(filled)}). 비우고 옮기려면 --reset")
    with dst.transaction(), dst.cursor() as cur:  # 중간에 실패하면 아무것도 안 옮긴 상태로
        cur.execute(f"TRUNCATE {', '.join(TABLES)} RESTART IDENTITY")
        have = {r[0] for r in src.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        for table, cols in TABLES.items():
            if table not in have:  # 예전 파일에는 나중에 생긴 로그 테이블이 없다
                print(f"{table}: 원본에 없음, 건너뜀")
                continue
            rows = src.execute(f"SELECT {', '.join(cols)} FROM {table}").fetchall()
            if table == "rag_chunks":  # float32 바이트 → pgvector
                rows = [(*r[:4], to_pgvector(np.frombuffer(r[4], dtype=np.float32))) for r in rows]
            marks = ", ".join("%s::vector" if (table, c) == ("rag_chunks", "vec") else "%s" for c in cols)
            cur.executemany(f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({marks})", rows)
            if "id" in cols:  # 다음 새 글 번호가 옮긴 id 뒤에서 이어지게
                cur.execute(f"SELECT setval(pg_get_serial_sequence('{table}', 'id'), COALESCE(MAX(id), 0) + 1, false) FROM {table}")
            print(f"{table}: {len(rows)}행")


if __name__ == "__main__":
    main()
