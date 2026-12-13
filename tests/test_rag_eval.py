"""RAG 평가 (실제 LLM 호출). API 키가 없으면 건너뛴다. CI 에서는 키가 없어 건너뛴다.
실행: pytest tests/test_rag_eval.py -s   (자세한 표는 python scripts/eval_rag.py)"""
import os
import sys
from pathlib import Path

import pytest
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
load_dotenv(ROOT / ".env")
pytestmark = [pytest.mark.live, pytest.mark.skipif(not (os.environ.get("OPENAI_API_KEY") or os.environ.get("GEMINI_API_KEY")), reason="LLM API 키 없음")]


@pytest.fixture(scope="module")
def conn():
    import eval_rag
    return eval_rag.open_eval_db()


def test_stage1_storage(conn):
    import eval_rag
    r = eval_rag.stage1(conn)
    assert r["expect"] == r["stored"] and r["same_cos"] > 0.99


def test_stage2_retrieval(conn):
    import eval_rag

    from ai import rag
    r = eval_rag.stage2(conn)
    eval_rag.print_stage2(r)
    assert r["recall"][3] >= 0.85
    assert max(r["neg_top"]) < rag.MIN_SCORE <= min(r["pos_top"])  # 기준값이 관련 / 무관 질문을 가른다


def test_stage3_grounding(conn):
    import eval_rag
    assert eval_rag.stage3(conn) >= len(eval_rag.CASES) - 1
