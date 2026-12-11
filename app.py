import hmac
import os
import re
import time
from collections import defaultdict, deque

import markdown
import nh3
from dotenv import load_dotenv
from flask import Flask, abort, g, jsonify, redirect, render_template, request, url_for
from markupsafe import Markup
from werkzeug.exceptions import HTTPException

import db
from ai import agent, mcp_tools, rag

load_dotenv()

# 홈의 "대표 학습 글": 제목 일부로 고른다 (오답 노트 같은 날것의 글은 /notes 에서만 보인다)
FEATURED_NOTES = ["Pintos Virtual Memory 구현하기", "mini-react 설명 노트", "Reverse Proxy와 TLS"]
AI_PATHS = ("/api/rag/ask", "/api/agent/run")


def render_md(text):
    """마크다운 → 안전한 HTML. 글은 누구나 쓸 수 있으니 nh3 로 script/onclick 등을 걸러낸다."""
    html = nh3.clean(markdown.markdown(text, extensions=["tables", "fenced_code", "sane_lists"]))
    # 제목 단계 정리: 글이 쓴 단계(#, ###, ...)를 순서대로 h2, h3, ... 로 바꿔 페이지 제목(h1) 아래로 건너뜀 없이 잇는다
    used = sorted({int(n) for n in re.findall(r"<h([1-6])>", html)})
    level = {str(old): str(min(new, 6)) for new, old in enumerate(used, start=2)}
    return Markup(re.sub(r"<(/?)h([1-6])>", lambda m: f"<{m[1]}h{level[m[2]]}>", html))


def plain(md):
    """카드 미리보기용 한 줄 글."""
    md = re.sub(r"```[\s\S]*?(```|$)", " ", md or "")
    md = re.sub(r"<[^>]*>", " ", md)
    md = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", md)
    return re.sub(r"\s+", " ", re.sub(r"[#>*_`|~-]+", " ", md)).strip()


# 아이콘은 이모지 대신 SVG (Lucide 모양, ISC). 장식이라 aria-hidden
_SVG = '<svg class="icon" viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{}</svg>'
ICONS = {
    "ext": '<path d="M7 7h10v10"/><path d="M7 17 17 7"/>',
    "right": '<path d="M5 12h14"/><path d="m12 5 7 7-7 7"/>',
    "left": '<path d="m12 19-7-7 7-7"/><path d="M19 12H5"/>',
    "spark": '<path d="M9.937 15.5A2 2 0 0 0 8.5 14.063l-6.135-1.582a.5.5 0 0 1 0-.962L8.5 9.936A2 2 0 0 0 9.937 8.5l1.582-6.135a.5.5 0 0 1 .963 0L14.063 8.5A2 2 0 0 0 15.5 9.937l6.135 1.581a.5.5 0 0 1 0 .964L15.5 14.063a2 2 0 0 0-1.437 1.437l-1.582 6.135a.5.5 0 0 1-.963 0z"/>',
}


def icon(name):
    svg = _SVG.format(ICONS[name])
    # 새 창으로 열리는 링크는 화면 낭독기에도 알린다
    return Markup(svg + '<span class="sr">(새 창)</span>' if name == "ext" else svg)


def fmt_date(s):
    return s[:16].replace("T", " ").replace("-", ".").replace(" 00:00", "")


def create_app(db_path=None):
    app = Flask(__name__, static_folder="static", static_url_path="")
    app.config["DB_PATH"] = db_path or os.environ.get("DB_PATH", "board.db")
    app.config["MAX_CONTENT_LENGTH"] = 1024 * 1024  # 요청 본문 1MB 제한 (넘으면 413)
    app.config["AI_PER_MIN"] = int(os.environ.get("AI_PER_MIN", "10"))  # IP당 분당 AI 요청 수
    app.json.ensure_ascii = False
    app.jinja_env.filters.update(md=render_md, plain=plain, date=fmt_date)
    app.jinja_env.globals["icon"] = icon
    # 정적 파일은 1년 캐시하고, 주소에 수정 시각을 붙여 파일이 바뀌면 새로 받게 한다
    app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 31536000

    def asset(name):
        return f"/{name}?v={int(os.path.getmtime(os.path.join(app.static_folder, name)))}"

    app.jinja_env.globals["asset"] = asset
    app.jinja_env.globals["SITE"] = {
        "name": "김민성",
        "github": "https://github.com/minseongkim275-dotcom",
        # 공개 연락처는 코드 대신 .env 로 (비워 두면 버튼이 안 보인다)
        "email": os.environ.get("SITE_EMAIL", ""),
        "resume": os.environ.get("SITE_RESUME", ""),
    }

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

    def json_body():
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            raise ValueError("요청 본문은 JSON 객체여야 합니다")  # noqa: TRY004 (ValueError 가 400 응답으로 이어진다)
        return data

    def tag_list(data):
        tags = data.get("tags", [])
        if not isinstance(tags, list) or not all(isinstance(t, str) and len(t) <= 30 for t in tags):
            raise ValueError("'tags'는 30자 이하 문자열의 배열이어야 합니다")
        return list(dict.fromkeys(t.strip() for t in tags if t.strip()))[:10]

    @app.errorhandler(ValueError)
    def bad_request(e):
        return err(str(e), 400)

    @app.errorhandler(HTTPException)
    def http_error(e):
        # /api 는 없는 주소(404), 잘못된 메서드(405), 너무 큰 요청(413)도 {error} JSON 으로 돌려준다
        if request.path.startswith("/api/"):
            return err(e.name, e.code)
        if e.code == 404:
            return render_template("404.html"), 404
        return e

    @app.errorhandler(NotImplementedError)
    def not_implemented(e):
        app.logger.info("구현 전 AI 함수 호출: %s", e)  # 함수 이름은 서버 로그에만
        return err("AI 기능은 아직 준비 중이에요. 곧 열릴 예정입니다.", 501)

    hits = defaultdict(deque)

    @app.before_request
    def guards():
        # 1) ADMIN_TOKEN 이 설정된 서버(배포)에서는 글·댓글 쓰기에 토큰이 필요하다. 로컬에선 비워 두면 그대로 열림
        token = os.environ.get("ADMIN_TOKEN")
        if (token and request.method == "POST" and request.path.startswith("/api/posts")
                and not request.path.endswith("/summary")
                and not hmac.compare_digest(request.headers.get("X-Admin-Token", ""), token)):
            return err("쓰기 권한이 없습니다", 401)
        # 2) LLM 을 부르는 요청은 IP당 분당 횟수를 제한한다 (비용·남용 방지)
        if request.method == "POST" and (request.path in AI_PATHS or request.path.endswith("/summary")):
            # shortcut: 프로세스 메모리에 기록해 재시작하면 초기화되고 워커끼리 공유 안 됨. 워커를 늘리면 Redis 등으로
            q, now = hits[request.remote_addr], time.monotonic()
            while q and now - q[0] > 60:
                q.popleft()
            if len(q) >= app.config["AI_PER_MIN"]:
                return err("질문이 너무 많아요. 1분 뒤에 다시 시도해 주세요.", 429)
            q.append(now)

    # ---------- 화면 (서버에서 그린다: 검색·미리보기에 잡히고 JS 없이도 읽힌다) ----------
    @app.get("/")
    def home():
        posts = db.list_posts(conn())
        featured = [p for t in FEATURED_NOTES for p in posts if t in p["title"]][:3] or posts[:3]
        return render_template("index.html", post_count=len(posts), featured=featured)

    @app.get("/notes")
    def notes():
        posts = db.list_posts(conn())
        counts = defaultdict(int)
        for p in posts:
            for t in p["tags"]:
                counts[t.lower()] += 1
        top_tags = sorted(counts, key=lambda t: -counts[t])[:18]
        tag, q = request.args.get("tag", "").strip().lower(), request.args.get("q", "").strip()
        shown = [p for p in posts
                 if (not tag or tag in (t.lower() for t in p["tags"]))
                 and (not q or q.lower() in (p["title"] + " " + " ".join(p["tags"])).lower())]
        return render_template("notes.html", posts=shown, total=len(posts), tags=top_tags, tag=tag, q=q)

    @app.get("/notes/<int:post_id>")
    def note(post_id):
        post = db.get_post(conn(), post_id) or abort(404)
        return render_template("note.html", post=post)

    @app.get("/notes/new")
    def write():
        return render_template("write.html")

    @app.get("/ask")
    def ask():
        return render_template("ask.html", q=request.args.get("q", "")[:1000])

    # 예전 주소(.html)로 들어온 링크를 새 주소로
    @app.get("/<name>.html")
    def old_pages(name):
        if name == "post" and request.args.get("id", "").isdigit():
            return redirect(url_for("note", post_id=int(request.args["id"])), 301)
        target = {"index": "home", "posts": "notes", "write": "write", "ask": "ask"}.get(name) or abort(404)
        return redirect(url_for(target, **({"tag": request.args["tag"]} if "tag" in request.args else {})), 301)

    # ---------- 게시판 API (글쓰기·댓글·AI 는 브라우저에서 fetch 로 부른다) ----------
    @app.get("/api/posts")
    def list_posts():
        return jsonify(db.list_posts(conn()))

    @app.get("/api/posts/<int:post_id>")
    def get_post(post_id):
        post = db.get_post(conn(), post_id)
        return jsonify(post) if post else err("게시글이 없습니다", 404)

    @app.post("/api/posts")
    def create_post():
        data = json_body()
        post = db.create_post(
            conn(),
            text_field(data, "title", 200),
            text_field(data, "body", 20000),
            text_field(data, "author", 50),
            tag_list(data),
        )
        return jsonify(post), 201

    @app.post("/api/posts/<int:post_id>/comments")
    def add_comment(post_id):
        data = json_body()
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
        return jsonify(rag.ask(conn(), text_field(json_body(), "question", 1000)))

    @app.post("/api/agent/run")
    def agent_run():
        data = json_body()
        draft = data.get("draft")
        if draft is not None:
            if not isinstance(draft, dict):
                raise ValueError("'draft'는 객체여야 합니다")
            # 저장할 때와 같은 규칙으로 검증/정리해서 agent 에는 항상 {title, body, tags} 모양으로 넘긴다
            draft = {"title": text_field(draft, "title", 200), "body": text_field(draft, "body", 20000), "tags": tag_list(draft)}
        return jsonify(agent.run(conn(), text_field(data, "message", 2000), draft))

    return app


if __name__ == "__main__":
    create_app().run(debug=os.environ.get("FLASK_DEBUG") == "1")  # 디버거는 원격 코드 실행 구멍이라 로컬에서만 켠다
