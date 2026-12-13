import hashlib
from itertools import pairwise

import numpy as np
import pytest

from ai import llm


def fake_embed(texts, task="RETRIEVAL_DOCUMENT"):
    """글자 2-gram 을 해시해 만든 가짜 임베딩: 겹치는 글자가 많을수록 코사인이 높다. 네트워크 없이 RAG 흐름을 시험한다."""
    out = []
    for t in texts:
        v = np.zeros(64, dtype=np.float32)
        for a, b in pairwise(t):
            v[int(hashlib.md5((a + b).encode()).hexdigest(), 16) % 64] += 1
        out.append(v.tolist())
    return out


@pytest.fixture(autouse=True)
def no_real_llm(request, monkeypatch):
    """테스트는 실제 LLM API 를 부르지 않는다 (@pytest.mark.live 만 예외). generate 는 테스트마다 필요하면 바꿔 끼운다."""
    if request.node.get_closest_marker("live"):
        return
    monkeypatch.setattr(llm, "embed", fake_embed)
    monkeypatch.setattr(llm, "EMBED_DIM", 64)
    monkeypatch.setattr(llm, "embed_model", lambda: "fake-embed")  # 캐시 키용. API 키가 없어도 돌게

    def no_generate(*a, **k):
        raise llm.LLMError("테스트에서는 생성 모델을 부르지 않습니다")
    monkeypatch.setattr(llm, "generate", no_generate)
