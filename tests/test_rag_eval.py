"""RAG 검색 정답률: 질문마다 기대하는 글이 참고 글 상위 3개 안에 드는지. rag.ask 를 구현하기 전에는 건너뛴다.
실행: pytest tests/test_rag_eval.py -s  (OPENAI_API_KEY 등 .env 필요)"""
import json
from pathlib import Path

import pytest

import db
from ai import rag

SEED = Path(__file__).resolve().parent.parent / "seed"
# (질문, 기대하는 글 제목의 일부)
CASES = [
    ("김민성은 어떤 프로젝트를 했나요?", "김민성 프로필"),
    ("priority donation은 어떻게 구현했나?", "Pintos"),
    ("가상 메모리에서 페이지 폴트는 어떻게 처리했나?", "Virtual Memory"),
    ("mini-react에서 diff는 어떻게 동작하나?", "mini-react"),
    ("리버스 프록시와 TLS의 관계는?", "Reverse Proxy"),
    ("MNIST 신경망은 어떻게 학습하나?", "MNIST"),
    ("malloc 가용 리스트는 어떻게 관리했나?", "malloc"),
    ("세마포어와 뮤텍스의 차이는?", "오답"),
    ("리액트 훅은 무엇인가?", "리액트"),
    ("gpt-lab 코드는 어떤 흐름인가?", "gpt-lab"),
]


@pytest.fixture(scope="module")
def conn(tmp_path_factory):
    c = db.connect(str(tmp_path_factory.mktemp("rag") / "eval.db"))
    for p in json.loads((SEED / "posts.json").read_text(encoding="utf-8")) + json.loads((SEED / "profile.json").read_text(encoding="utf-8")):
        db.create_post(c, p["title"], p["body"], p["author"], p.get("tags", []), p["created_at"])
    return c


def test_top3_hit_rate(conn):
    hits = 0
    for q, want in CASES:
        try:
            res = rag.ask(conn, q)
        except NotImplementedError:
            pytest.skip("rag.ask 구현 전")
        top = [s["title"] for s in res["sources"][:3]]
        ok = any(want.lower() in t.lower() for t in top)
        hits += ok
        print(f"{'O' if ok else 'X'} {q} -> {top}")
    print(f"top-3 적중 {hits}/{len(CASES)}")
    assert hits >= 8
