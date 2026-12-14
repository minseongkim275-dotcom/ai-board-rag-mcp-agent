import hashlib
import os
import uuid
from itertools import pairwise
from pathlib import Path

import numpy as np
import psycopg
import pytest
from dotenv import load_dotenv

from ai import llm

load_dotenv(Path(__file__).resolve().parent.parent / ".env")
TEST_URL = os.environ.get("TEST_DATABASE_URL")  # 게시판 DB 와 다른 데이터베이스 (README: 로컬 Postgres)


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
    monkeypatch.setenv("AGENT_TRANSPORT", "direct")  # MCP 서버 자식 프로세스에는 가짜 임베딩이 안 들어간다
    for key in ("OPENAI_API_KEY", "GEMINI_API_KEY"):  # 자식 프로세스(MCP 서버)가 진짜 API 를 부를 수 없게 (빈 값은 .env 로 덮이지 않는다)
        monkeypatch.setenv(key, "")
    monkeypatch.setattr(llm, "embed", fake_embed)
    monkeypatch.setattr(llm, "EMBED_DIM", 64)
    monkeypatch.setattr(llm, "embed_model", lambda: "fake-embed")  # 캐시 키용. API 키가 없어도 돌게

    def no_generate(*a, **k):
        raise llm.LLMError("테스트에서는 생성 모델을 부르지 않습니다")
    monkeypatch.setattr(llm, "generate", no_generate)


@pytest.fixture
def pg():
    """테스트마다 빈 스키마 하나 (끝나면 지운다). return: (TEST_DATABASE_URL, 스키마 이름)"""
    if not TEST_URL:
        pytest.skip("TEST_DATABASE_URL 이 없습니다 (Docker Postgres 를 띄우고 .env 에 설정)")
    schema = "t_" + uuid.uuid4().hex[:12]
    yield TEST_URL, schema
    with psycopg.connect(TEST_URL, autocommit=True) as c:
        c.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE")
