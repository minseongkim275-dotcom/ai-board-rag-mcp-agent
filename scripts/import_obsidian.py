"""옵시디언 노트를 seed/posts.json 으로 옮긴다 (기존 posts.json 은 덮어쓴다).

python scripts/import_obsidian.py "C:/Users/<나>/OneDrive/문서/Obsidian Vault"

옮길 노트 목록은 seed/sources.txt. 노트를 추가하려면 그 파일에 경로 한 줄을 넣고 다시 실행한 뒤
python seed.py --reset 으로 DB에 다시 넣는다.
"""
import functools
import html
import json
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import quote, unquote

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import seed

AUTHOR = "김민성"
IMG_DIR = ROOT / "static" / "img" / "notes"
IMAGE = r"[^\]|)]+\.(?:png|jpe?g|gif|webp|svg)"
HTML_TAG = re.compile(  # 코드 속 <stdio.h> 같은 건 남기고, 블로그용 HTML 태그만 지운다
    r"</?(?:h[1-6]|p|div|span|b|strong|em|i|u|font|center|hr|img|a|sup|sub|ul|ol|li|table|thead|tbody|tr|td|th|"
    r"figure|figcaption|blockquote|details|summary|mark)\b[^>]*>", re.IGNORECASE)


def split_frontmatter(text):
    m = re.match(r"---\n(.*?)\n---\n?", text, re.DOTALL)
    return (m.group(1), text[m.end():]) if m else ("", text)


def fm_value(fm, key):
    m = re.search(rf"^{re.escape(key)}:[ \t]*(.*)$", fm, re.MULTILINE)
    return m.group(1).strip().strip("\"'") if m else ""


def fm_tags(fm):
    m = re.search(r"^tags:[ \t]*\[(.*?)\]", fm, re.MULTILINE)
    if m:
        raw = m.group(1).split(",")
    else:
        m = re.search(r"^tags:[ \t]*\n((?:[ \t]+-.*\n?)+)", fm, re.MULTILINE)
        raw = re.findall(r"-[ \t]*(.+)", m.group(1)) if m else []
    tags = []
    for t in raw:
        t = t.strip().strip("\"'").split("/")[-1]  # 출처/크래프톤정글13기/week7 -> week7
        if t and len(t) <= 30 and t not in tags:
            tags.append(t)
    return tags[:10]


def clean(body):
    body = re.sub(r"<br\s*/?>", "\n", body, flags=re.IGNORECASE)
    body = re.sub(r"<h([1-6])[^>]*>(.*?)</h\1>", lambda m: "#" * int(m.group(1)) + " " + m.group(2), body, flags=re.DOTALL | re.IGNORECASE)
    body = HTML_TAG.sub("", body)
    body = html.unescape(body).replace("\xa0", " ")
    body = re.sub(r"!\[\[[^\]]*\]\]", "", body)  # 이미지/PDF 임베드
    body = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", body)  # [[노트|별칭]] -> 별칭
    body = re.sub(r"^(>\s*)\[!\w+\][+-]?\s*", r"\1", body, flags=re.MULTILINE)  # 콜아웃 표시
    body = re.sub(r"[ \t]+\n", "\n", body)
    return re.sub(r"\n{3,}", "\n\n", body).strip()


@functools.cache
def vault_images(vault):
    """파일 이름 -> 경로. 옵시디언은 ![[그림.png]] 처럼 이름만 써도 vault 어디서든 찾는다."""
    return {p.name: p for p in vault.rglob("*") if re.fullmatch(IMAGE, p.name, re.IGNORECASE)}


def copy_images(vault, note_dir, body):
    """노트가 쓰는 그림을 static/img/notes/ 로 복사하고 주소를 /img/notes/... 로 바꾼다 (없으면 그대로 둔다)."""
    def copy(ref, alt):
        ref = unquote(ref.strip().strip("<>"))
        src = note_dir / ref
        src = src if src.is_file() else vault_images(vault).get(Path(ref).name)
        if not src:
            return None
        name = re.sub(r"\s+", "-", src.name)
        IMG_DIR.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, IMG_DIR / name)
        return f"![{alt}](/img/notes/{quote(name)})"

    body = re.sub(rf"!\[\[({IMAGE})(?:\|[^\]]*)?\]\]", lambda m: copy(m[1], "") or m[0], body, flags=re.IGNORECASE)
    return re.sub(rf"!\[([^\]]*)\]\((?!https?:|/)({IMAGE})\)", lambda m: copy(m[2], m[1]) or m[0], body, flags=re.IGNORECASE)


def to_post(vault, rel):
    path = vault / rel
    fm, body = split_frontmatter(path.read_text(encoding="utf-8").replace("\r\n", "\n"))

    title = fm_value(fm, "title")
    h1 = re.search(r"^# (.+)$", body, re.MULTILINE)
    if not title and h1:
        title = h1.group(1).strip()
        body = body[:h1.start()] + body[h1.end():]
    if not title:
        title = re.sub(r"^(\d{4}-\d{2}-\d{2}-|\d+_)", "", path.stem).replace("-", " ").replace("_", " ")

    date = fm_value(fm, "날짜") or fm_value(fm, "date")
    m = re.match(r"\d{4}-\d{2}-\d{2}", date) or re.match(r"\d{4}-\d{2}-\d{2}", path.name)
    created_at = (f"{m.group(0)}T00:00:00" if m
                  else datetime.fromtimestamp(path.stat().st_mtime).isoformat(timespec="seconds"))

    tags = fm_tags(fm)
    week = re.search(r"week_(\d+)", rel)
    if week and f"week{week.group(1)}" not in tags:
        tags = [f"week{week.group(1)}", *tags][:10]

    return {"title": title, "body": clean(copy_images(vault, path.parent, body)), "author": AUTHOR, "tags": tags,
            "created_at": created_at, "comments": [], "source": rel}


def main(vault):
    vault = Path(vault)
    lines = (ROOT / "seed" / "sources.txt").read_text(encoding="utf-8").splitlines()
    posts = sorted((to_post(vault, l.strip()) for l in lines if l.strip() and not l.startswith("#")),
                   key=lambda p: p["created_at"])
    seed.check(posts)
    seed.SEED.write_text(json.dumps(posts, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{len(posts)}개 글 -> {seed.SEED}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
