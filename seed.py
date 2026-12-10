"""seed/posts.json 을 DB에 넣는다.
python seed.py          # 글이 하나도 없을 때만 넣음
python seed.py --reset  # 기존 글/댓글을 모두 지우고 다시 넣음 (주의: 직접 쓴 글도 삭제됨)
"""
import json
import os
import sys
from pathlib import Path

import db

conn = db.connect(os.environ.get("DB_PATH", "board.db"))
if "--reset" in sys.argv:
    conn.execute("DELETE FROM comments")
    conn.execute("DELETE FROM posts")
    conn.commit()

if conn.execute("SELECT COUNT(*) FROM posts").fetchone()[0]:
    sys.exit("이미 글이 있습니다. 다시 넣으려면 --reset")

posts = json.loads(Path(__file__).with_name("seed").joinpath("posts.json").read_text(encoding="utf-8"))
for p in posts:
    post = db.create_post(conn, p["title"], p["body"], p["author"], p.get("tags", []), p["created_at"])
    for c in p.get("comments", []):
        db.add_comment(conn, post["id"], c["author"], c["body"], c["created_at"])
print(f"{len(posts)}개 글을 넣었습니다" + ("" if len(posts) >= 30 else f" (과제 요건 30개까지 {30 - len(posts)}개 남음)"))
