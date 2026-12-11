"""티스토리 블로그 글을 seed/blog.json 으로 옮긴다 (옵시디언에 원본이 없는 글만).

python scripts/import_tistory.py

글 번호는 아래 POSTS. 블로그 이미지 주소는 기한이 지나면 막히므로 static/img/notes/ 로 내려받아 둔다.
그 뒤 python seed.py --reset 으로 DB에 다시 넣는다.
"""
import html
import io
import json
import re
import sys
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import seed

BLOG = "https://minseong-kim1120.tistory.com"
POSTS = [1, 2, 3, 4, 10, 14, 16]  # 나머지 글은 옵시디언 원본(seed/sources.txt)으로 이미 들어와 있다
IMG_DIR = ROOT / "static" / "img" / "notes"
AUTHOR = "김민성"


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


class ToMarkdown(HTMLParser):
    """티스토리 본문 HTML(h2~h4, p, br, b, i, code, pre, ul/ol, blockquote, a, img, table, hr)을 마크다운으로."""

    def __init__(self, save_image):
        super().__init__(convert_charrefs=True)
        self.out, self.save_image = [], save_image
        self.lists, self.pre, self.href, self.row, self.rows, self.cell = [], False, None, None, None, None

    def w(self, s):
        (self.cell if self.cell is not None else self.out).append(s)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("h1", "h2", "h3", "h4"):
            self.w("\n\n" + "#" * max(2, int(tag[1])) + " ")
        elif tag in ("p", "div", "figure"):
            self.w("\n\n")
        elif tag == "br":
            self.w("  \n" if not self.pre else "\n")
        elif tag in ("b", "strong"):
            self.w("**")
        elif tag in ("i", "em"):
            self.w("*")
        elif tag == "code" and not self.pre:
            self.w("`")
        elif tag == "pre":
            self.pre = True
            self.w("\n\n```\n")  # 티스토리의 언어 표시는 자동 추정이라 자주 틀려서 쓰지 않는다
        elif tag in ("ul", "ol"):
            self.lists.append([tag, 0])
        elif tag == "li":
            kind = self.lists[-1] if self.lists else ["ul", 0]
            kind[1] += 1
            self.w("\n" + "  " * (len(self.lists) - 1) + ("- " if kind[0] == "ul" else f"{kind[1]}. "))
        elif tag == "blockquote":
            self.w("\n\n> ")
        elif tag == "a" and a.get("href", "").startswith("http"):
            self.href = a["href"]
            self.w("[")
        elif tag == "img":
            src = a.get("src", "")
            if "kakaocdn" in src or "daumcdn.net/cfile" in src:
                self.w(f"\n\n![{a.get('alt', '') or '이미지'}]({self.save_image(src)})\n\n")
        elif tag == "table":
            self.rows = []
        elif tag == "tr":
            self.row = []
        elif tag in ("td", "th"):
            self.cell = []
        elif tag == "hr":
            self.w("\n\n---\n\n")

    def handle_endtag(self, tag):
        if tag in ("h1", "h2", "h3", "h4", "p", "blockquote", "figure"):
            self.w("\n\n")
        elif tag in ("b", "strong"):
            self.w("**")
        elif tag in ("i", "em"):
            self.w("*")
        elif tag == "code" and not self.pre:
            self.w("`")
        elif tag == "pre":
            self.pre = False
            self.w("\n```\n\n")
        elif tag in ("ul", "ol") and self.lists:
            self.lists.pop()
            self.w("\n\n")
        elif tag == "a" and self.href:
            self.w(f"]({self.href})")
            self.href = None
        elif tag in ("td", "th") and self.cell is not None:
            self.row.append(" ".join("".join(self.cell).split()).replace("|", "\\|"))
            self.cell = None
        elif tag == "tr" and self.row is not None:
            self.rows.append(self.row)
            self.row = None
        elif tag == "table" and self.rows:
            n = max(len(r) for r in self.rows)
            rows = [r + [""] * (n - len(r)) for r in self.rows]
            lines = ["| " + " | ".join(r) + " |" for r in rows]
            lines.insert(1, "|" + " --- |" * n)
            self.out.append("\n\n" + "\n".join(lines) + "\n\n")
            self.rows = None

    def handle_data(self, data):
        if not self.pre:
            data = re.sub(r"\s+", " ", data.replace("\xa0", " "))
        self.w(data)

    def markdown(self):
        text = "".join(self.out)
        text = re.sub(r"\*\*\s*\*\*|(?<!\*)\*\*(?=\s*\n)", "", text)  # 빈 굵게 표시
        text = re.sub(r"[ \t]+\n", lambda m: "  \n" if m.group(0).startswith("  ") else "\n", text)
        parts = re.split(r"(```.*?```)", text, flags=re.DOTALL)  # 코드 블록 안 들여쓰기는 그대로
        text = "".join(p if p.startswith("```") else re.sub(r"^[ \t]+(?=[^\s-])", "", p, flags=re.MULTILINE) for p in parts)
        return re.sub(r"\n{3,}", "\n\n", text).strip()


def to_post(no):
    page = get(f"{BLOG}/{no}").decode("utf-8")
    title = html.unescape(re.search(r'<meta property="og:title" content="([^"]*)"', page).group(1))
    date = re.search(r'<meta property="article:published_time" content="([^"]+)"', page).group(1)[:19]
    start = page.index('<div class="tt_article_useless_p_margin contents_style">')
    body_html = page[start:page.index("<!-- System - START -->", start)]
    count = 0

    def save_image(src):
        nonlocal count
        count += 1
        name = f"blog-{no}-{count}.jpg"
        im = Image.open(io.BytesIO(get(html.unescape(src)))).convert("RGB")
        im.thumbnail((1200, 1200))  # 휴대폰 사진(약 2800px)을 화면 폭에 맞춰 줄인다
        IMG_DIR.mkdir(parents=True, exist_ok=True)
        im.save(IMG_DIR / name, "JPEG", quality=82, optimize=True)
        return f"/img/notes/{name}"

    parser = ToMarkdown(save_image)
    parser.feed(body_html)
    week = re.search(r"week\s*(\d+)", title, re.IGNORECASE)
    tags = ["블로그", *([f"week{week.group(1)}"] if week else [])]
    return {"title": title, "body": parser.markdown() + f"\n\n> 원문: [티스토리]({BLOG}/{no})",
            "author": AUTHOR, "tags": tags, "created_at": date, "comments": [], "source": f"{BLOG}/{no}"}


def main():
    posts = sorted((to_post(n) for n in POSTS), key=lambda p: p["created_at"])
    seed.check(posts)
    seed.BLOG.write_text(json.dumps(posts, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{len(posts)}개 글 -> {seed.BLOG}")


if __name__ == "__main__":
    main()
