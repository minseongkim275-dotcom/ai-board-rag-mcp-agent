"""RAG 평가 3단계. 정답 기준표(CASES)를 먼저 정하고 검색 결과를 숫자로 채점한다.

python scripts/eval_rag.py            # 지금 설정으로 1~3단계
python scripts/eval_rag.py --grid     # 청크 크기별 recall@k 비교 (설정을 고를 때)

1단계 저장 확인: 조각 수가 예상과 같은지, 조각의 원문 · 글 ID · 벡터 차원, 같은 문장 두 번 임베딩 → 코사인 ≈ 1.0
2단계 검색 채점: 질문마다 찾아야 하는 글을 미리 적어 두고 recall@k (정답 글이 상위 k개 글 안에 있나)
3단계 근거 지키기: 답의 출처가 실제로 검색된 글인지, 관련 글이 없는 질문에 "근거가 부족"하다고 답하는지

평가는 seed 로 만든 eval.db 에서 한다 (board.db 와 분리, 임베딩 캐시는 eval.db 안에 남아 다음 실행이 빠르다).
"""
import sys
import time
from pathlib import Path

import numpy as np
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import db
import seed
from ai import rag

EVAL_DB = "eval.db"

# (질문, 정답 글 제목에 들어 있는 말들). 빈 목록 = 게시판에 관련 글이 없음 → "근거 부족"이 정답
CASES = [
    ("스레드 문맥 교환이 프로세스보다 싼 이유가 뭐예요?", ["Pintos Threads 시작 자료"]),  # 댓글에만 있는 내용
    ("RAG에서 chunk size는 어떻게 정해요?", ["AI 특강"]),                               # 댓글에만 있는 내용
    ("priority donation 에서 lock_release 할 때 기부를 어떻게 거두나요?", ["Pintos Threads 구현하기 WIL"]),
    ("malloc으로 16GB를 잡았는데 RAM은 거의 안 쓰는 이유는?", ["16GB를 할당"]),
    ("best fit을 정렬 리스트와 전체 탐색으로 구현했을 때 점수 차이가 난 이유", ["같은 best fit"]),
    ("mini-react에서 리스트 재정렬은 어떻게 최소한으로 옮기나요?", ["mini-react"]),
    ("리버스 프록시에서 TLS를 끝내면 어떤 점이 좋나요?", ["Reverse Proxy"]),
    ("MNIST 신경망은 역전파로 어떻게 학습하나요?", ["MNIST"]),
    ("이미 커밋한 파일을 .gitignore에 넣었는데 계속 추적돼요", ["Git 명령어 정리"]),
    ("퀵정렬 로무토와 호어 분할 방식의 차이", ["퀵정렬 이해해보기", "퀵 정렬 (Quick Sort)"]),
    ("Pintos wait 시스템 콜에서 부모와 자식이 세마포어를 어떻게 주고받나요?", ["User Programs"]),
    ("list_remove 와 thread_unblock 은 어떤 순서로 불러야 하나요?", ["리스트 elem"]),
    ("hello.c 가 실행 파일이 되기까지 어떤 단계를 거치나요?", ["컴파일 시스템"]),
    ("김민성은 어떤 프로젝트를 했나요?", ["김민성 프로필"]),
    ("쿠버네티스로 서비스를 배포하는 방법", []),
    ("오늘 점심 메뉴 추천해줘", []),
    ("주식 투자는 어떻게 시작하나요?", []),
    ("장고 ORM 마이그레이션 충돌은 어떻게 해결하나요?", []),
]


def open_eval_db():
    """seed 그대로의 eval.db. 글이 바뀌었으면 다시 넣는다 (임베딩 캐시는 그대로 둔다)."""
    conn = db.connect(EVAL_DB)
    posts = seed.load_all()
    have = [r[0] for r in conn.execute("SELECT title FROM posts ORDER BY id")]
    if have != [p["title"] for p in posts] or conn.execute("SELECT COUNT(*) FROM comments").fetchone()[0] != sum(
            len(p["comments"]) for p in posts):
        conn.execute("DELETE FROM comments")
        conn.execute("DELETE FROM posts")
        conn.commit()
        seed.insert(conn, posts)
    return conn


def expected_ids(conn, wants):
    ids = set()
    for w in wants:
        found = [r[0] for r in conn.execute("SELECT id FROM posts WHERE title LIKE ?", (f"%{w}%",))]
        assert found, f"정답 글을 찾을 수 없습니다: {w}"
        ids |= set(found)
    return ids


def ranked_posts(conn, question, k_chunks=30):
    """조각 검색 결과를 글 단위 순위로 (글마다 가장 높은 조각 점수)."""
    best = {}
    for h in rag.search(conn, question, k=k_chunks):
        best.setdefault(h["post_id"], h["score"])
    return list(best.items())  # [(post_id, score)] 점수 내림차순


# ---------- 1단계 ----------
def stage1(conn):
    print("\n[1단계] 저장 확인")
    rag.sync_index(conn)
    docs = rag.build_documents(db.all_posts_with_comments(conn))
    expect = sum(len(rag.doc_chunks(d)) for d in docs)
    stored = conn.execute("SELECT COUNT(*) FROM rag_chunks").fetchone()[0]
    print(f"  글 {len(docs)}개 → 조각 예상 {expect}개, 저장 {stored}개 {'OK' if expect == stored else 'X'}")
    for r in conn.execute("SELECT r.post_id, p.title, r.idx, r.text, length(r.vec) AS n FROM rag_chunks r "
                          "JOIN posts p ON p.id = r.post_id ORDER BY random() LIMIT 3"):
        print(f"  #{r['post_id']} [{r['title'][:24]}] 조각 {r['idx']}: 차원 {r['n'] // 4}, 원문 {r['text'][:40]!r}")
    v = rag.embed(["프로세스와 스레드의 차이", "프로세스와 스레드의 차이"])  # 캐시 없이 두 번
    cos = float(v[0] @ v[1])
    print(f"  같은 문장 두 번 임베딩 코사인 {cos:.4f} {'OK' if cos > 0.99 else 'X'}")
    return {"expect": expect, "stored": stored, "same_cos": cos}


# ---------- 2단계 ----------
def stage2(conn, ks=(1, 3, 5)):
    rows = []
    for q, wants in CASES:
        ranked = ranked_posts(conn, q)
        rows.append({"q": q, "expect": expected_ids(conn, wants), "ranked": ranked})
    pos = [r for r in rows if r["expect"]]
    recall = {k: sum(bool({p for p, _ in r["ranked"][:k]} & r["expect"]) for r in pos) / len(pos) for k in ks}
    pos_top = [r["ranked"][0][1] for r in pos]           # 관련 글이 있는 질문의 1등 점수
    neg_top = [r["ranked"][0][1] for r in rows if not r["expect"]]  # 관련 글이 없는 질문의 1등 점수
    return {"rows": rows, "recall": recall, "pos_top": pos_top, "neg_top": neg_top}


def print_stage2(res):
    print("\n[2단계] 검색 채점")
    for r in res["rows"]:
        top = [p for p, _ in r["ranked"][:3]]
        mark = "-" if not r["expect"] else ("O" if set(top) & r["expect"] else "X")
        print(f"  {mark} {r['q'][:34]:<36} 정답 {sorted(r['expect']) or '없음'} / 상위3 {top} "
              f"(1등 {r['ranked'][0][1]:.3f})")
    print("  " + ", ".join(f"recall@{k} {v:.2f}" for k, v in res["recall"].items()))
    print(f"  1등 점수: 관련 글 있음 최소 {min(res['pos_top']):.3f} / 관련 글 없음 최대 {max(res['neg_top']):.3f} "
          f"→ MIN_SCORE {rag.MIN_SCORE} {'OK' if max(res['neg_top']) < rag.MIN_SCORE <= min(res['pos_top']) else '확인 필요'}")


# ---------- 3단계 ----------
def stage3(conn):
    print("\n[3단계] 답변이 근거를 지키나")
    ok = 0
    for q, wants in CASES:
        retrieved = {h["post_id"] for h in rag.search(conn, q) if h["score"] >= rag.MIN_SCORE}
        res = rag.ask(conn, q)
        src = {s["id"] for s in res["sources"]}
        if wants:
            good = bool(src) and src <= retrieved and bool(src & expected_ids(conn, wants))
            why = "출처가 검색 결과 안 + 정답 글 포함" if good else f"출처 {sorted(src)} / 검색 {sorted(retrieved)}"
        else:
            good = not src and "근거가 부족" in res["answer"]
            why = "근거 부족이라고 답함" if good else f"근거 없이 답함: {res['answer'][:60]!r}"
        ok += good
        print(f"  {'O' if good else 'X'} {q[:34]:<36} {why}")
        time.sleep(1)  # 생성 모델 분당 요청 한도
    print(f"  통과 {ok}/{len(CASES)}")
    return ok


def grid(conn, configs=((800, 150), (1200, 200), (1600, 200))):
    print("\n[설정 비교] 청크 크기 · 오버랩별 recall@k")
    out = []
    for size, overlap in configs:
        rag.CHUNK_SIZE, rag.OVERLAP = size, overlap
        n = rag.sync_index(conn)
        res = stage2(conn)
        gap = min(res["pos_top"]) - max(res["neg_top"])
        print(f"  chunk {size}/{overlap}: 새로 임베딩 {n}개, " + ", ".join(f"recall@{k} {v:.2f}" for k, v in res["recall"].items())
              + f", 관련/무관 1등 점수 간격 {gap:+.3f}")
        out.append((size, overlap, res))
    return out


if __name__ == "__main__":
    load_dotenv(ROOT / ".env")
    conn = open_eval_db()
    if "--grid" in sys.argv:
        size, overlap = rag.CHUNK_SIZE, rag.OVERLAP
        grid(conn)
        rag.CHUNK_SIZE, rag.OVERLAP = size, overlap
    stage1(conn)
    s2 = stage2(conn)
    print_stage2(s2)
    if "--no-llm" not in sys.argv:
        stage3(conn)
    print(f"\n설정: CHUNK_SIZE={rag.CHUNK_SIZE}, OVERLAP={rag.OVERLAP}, TOP_K={rag.TOP_K}, MIN_SCORE={rag.MIN_SCORE}, "
          f"임베딩 차원 {np.frombuffer(conn.execute('SELECT vec FROM rag_chunks LIMIT 1').fetchone()[0], np.float32).size}")
