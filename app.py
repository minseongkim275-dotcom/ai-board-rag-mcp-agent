import os

from dotenv import load_dotenv
from flask import Flask, g, jsonify, request

import db
from ai import agent, mcp_tools, rag

load_dotenv()


def create_app(db_path=None):
    app = Flask(__name__, static_folder="static", static_url_path="")
    app.config["DB_PATH"] = db_path or os.environ.get("DB_PATH", "board.db")
    app.json.ensure_ascii = False

    def conn():
        if "db" not in g:
            g.db = db.connect(app.config["DB_PATH"])
        return g.db

    @app.teardown_appcontext
    def close(_exc):
        c = g.pop("db", None)
        if c is not None:
            c.close()

    def err(msg, code):
        return jsonify(error=msg), code

    def text_field(data, key, max_len):
        v = data.get(key)
        if not isinstance(v, str) or not v.strip():
            raise ValueError(f"'{key}'는 비어 있지 않은 문자열이어야 합니다")
        if len(v) > max_len:
            raise ValueError(f"'{key}'는 {max_len}자 이하여야 합니다")
        return v.strip()

    @app.errorhandler(ValueError)
    def bad_request(e):
        return err(str(e), 400)

    @app.errorhandler(NotImplementedError)
    def not_implemented(e):
        return err(f"아직 구현되지 않았습니다: {e}", 501)

    @app.get("/")
    def home():
        return app.send_static_file("index.html")

    # ---------- 게시판 ----------
    @app.get("/api/posts")
    def list_posts():
        return jsonify(db.list_posts(conn()))

    @app.get("/api/posts/<int:post_id>")
    def get_post(post_id):
        post = db.get_post(conn(), post_id)
        return jsonify(post) if post else err("게시글이 없습니다", 404)

    @app.post("/api/posts")
    def create_post():
        data = request.get_json(silent=True) or {}
        tags = data.get("tags", [])
        if not isinstance(tags, list) or not all(isinstance(t, str) for t in tags):
            raise ValueError("'tags'는 문자열 배열이어야 합니다")
        tags = list(dict.fromkeys(t.strip() for t in tags if t.strip()))[:10]
        post = db.create_post(
            conn(),
            text_field(data, "title", 200),
            text_field(data, "body", 20000),
            text_field(data, "author", 50),
            tags,
        )
        return jsonify(post), 201

    @app.post("/api/posts/<int:post_id>/comments")
    def add_comment(post_id):
        data = request.get_json(silent=True) or {}
        author, body = text_field(data, "author", 50), text_field(data, "body", 5000)
        if db.get_post(conn(), post_id) is None:
            return err("게시글이 없습니다", 404)
        return jsonify(db.add_comment(conn(), post_id, author, body)), 201

    # ---------- AI (안쪽 함수는 ai/ 에서 직접 구현) ----------
    @app.post("/api/posts/<int:post_id>/summary")
    def summarize(post_id):
        if db.get_post(conn(), post_id) is None:
            return err("게시글이 없습니다", 404)
        res = mcp_tools.summarize_thread(conn(), post_id)
        return jsonify(res["data"]) if res.get("ok") else err(res.get("error", "요약 실패"), 502)

    @app.post("/api/rag/ask")
    def rag_ask():
        data = request.get_json(silent=True) or {}
        return jsonify(rag.ask(conn(), text_field(data, "question", 1000)))

    @app.post("/api/agent/run")
    def agent_run():
        data = request.get_json(silent=True) or {}
        draft = data.get("draft")
        if draft is not None and not isinstance(draft, dict):
            raise ValueError("'draft'는 객체여야 합니다")
        return jsonify(agent.run(conn(), text_field(data, "message", 2000), draft))

    return app


if __name__ == "__main__":
    create_app().run(debug=True)
