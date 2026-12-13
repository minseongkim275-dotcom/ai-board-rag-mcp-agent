"""LLM 호출 (SDK 없이 표준 라이브러리 urllib). RAG 와 MCP tool 이 같이 쓰는 유일한 바깥 연결 지점.

.env 에 OPENAI_API_KEY 가 있으면 OpenAI, 없고 GEMINI_API_KEY 가 있으면 Gemini 를 쓴다.
모델은 LLM_CHAT_MODEL / LLM_EMBED_MODEL 로 바꿀 수 있다. 다른 회사로 바꾸려면 이 파일의 generate() · embed() 만 고치면 된다.
"""
import json
import os
import time
import urllib.error
import urllib.request

MODELS = {  # 회사: (답변 모델, 임베딩 모델)
    "openai": ("gpt-5.4-mini", "text-embedding-3-large"),  # small 은 무관한 질문과 관련 질문의 점수가 겹쳤다 (eval 2단계)
    "gemini": ("gemini-3.5-flash-lite", "gemini-embedding-001"),
}
EMBED_DIM = 768       # 두 임베딩 모델 모두 차원을 줄여 받을 수 있다 (앞부분만 써도 되게 학습됨). 저장·계산이 가볍다
BATCH = 100           # 임베딩 요청 하나에 넣는 최대 개수
TOKEN_BUDGET = 24000  # 임베딩 요청 하나의 토큰 상한 (Gemini 무료 등급은 분당 30,000 토큰이라 이를 넘는 요청은 영영 실패)
MAX_WAIT = 70         # 한도에 걸렸을 때 이보다 오래 기다리라고 하면 기다리지 않고 실패로 돌린다


class LLMError(Exception):
    """LLM 호출 실패 (키 없음, 네트워크, 할당량 초과 등). 화면에는 502 로 보인다."""


def provider():
    """호출할 때마다 읽는다 (.env 는 app.py 가 import 뒤에 읽으므로)."""
    if os.environ.get("OPENAI_API_KEY"):
        return "openai"
    if os.environ.get("GEMINI_API_KEY"):
        return "gemini"
    raise LLMError("OPENAI_API_KEY 나 GEMINI_API_KEY 가 설정되지 않았습니다 (.env 확인)")


def chat_model():
    return os.environ.get("LLM_CHAT_MODEL") or MODELS[provider()][0]


def embed_model():
    return os.environ.get("LLM_EMBED_MODEL") or MODELS[provider()][1]


def _retry_delay(e, body):
    """한도 초과(429) 응답이 알려 주는 대기 시간(초). 없으면 None."""
    if e.headers and e.headers.get("retry-after"):
        try:
            return float(e.headers["retry-after"])
        except ValueError:
            pass
    try:  # Gemini 는 본문 details 에 retryDelay: "43s" 로 준다
        for d in json.loads(body)["error"].get("details", []):
            if "retryDelay" in d:
                return float(d["retryDelay"].rstrip("s"))
    except (ValueError, KeyError, AttributeError, TypeError):
        pass
    return None


def _post(url, body, headers, retries=4):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json", **headers})
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            detail = e.read().decode(errors="replace")
            wait = _retry_delay(e, detail) if e.code == 429 else None
            # 분당 한도(429)는 알려 준 시간만큼, 일시 오류(500/503)는 잠깐 쉬고 다시. 하루 한도처럼 오래 기다려야 하면 포기
            if e.code in (429, 500, 502, 503) and attempt < retries and (wait or 2) <= MAX_WAIT:
                time.sleep((wait or 2 * (attempt + 1)) + 1)
                continue
            raise LLMError(f"{provider()} API 오류 {e.code}: {detail[:300]}") from e
        except (urllib.error.URLError, TimeoutError) as e:
            if attempt < retries:
                time.sleep(1)
                continue
            raise LLMError(f"{provider()} API 에 연결하지 못했습니다: {e}") from e


def _openai(path, body):
    return _post(f"https://api.openai.com/v1/{path}", body, {"Authorization": f"Bearer {os.environ['OPENAI_API_KEY']}"})


def _gemini(path, body):
    return _post(f"https://generativelanguage.googleapis.com/v1beta/models/{path}", body,
                 {"x-goog-api-key": os.environ["GEMINI_API_KEY"]})


def generate(prompt, system=None, as_json=False):
    """프롬프트 → 답변 문자열. as_json=True 면 JSON 으로 답하게 하고 파싱해서 돌려준다."""
    try:
        if provider() == "openai":
            messages = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
            body = {"model": chat_model(), "messages": messages}
            if as_json:
                body["response_format"] = {"type": "json_object"}
            text = _openai("chat/completions", body)["choices"][0]["message"]["content"] or ""
        else:
            body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}], "generationConfig": {"temperature": 0.2}}
            if system:
                body["systemInstruction"] = {"parts": [{"text": system}]}
            if as_json:
                body["generationConfig"]["responseMimeType"] = "application/json"
            data = _gemini(f"{chat_model()}:generateContent", body)
            text = "".join(p.get("text", "") for p in data["candidates"][0]["content"]["parts"])
    except (KeyError, IndexError, TypeError) as e:
        raise LLMError(f"{provider()} 응답에 답변이 없습니다") from e
    text = text.strip()
    if not as_json:
        return text
    try:
        return json.loads(text)
    except json.JSONDecodeError as e:
        raise LLMError(f"JSON 이 아닌 답을 받았습니다: {text[:200]}") from e


def _batches(texts):
    """요청 하나가 BATCH 개, TOKEN_BUDGET 토큰(한글 1글자 ≈ 0.6토큰, 넉넉히 0.7 로 어림)을 넘지 않게 나눈다."""
    cur, tokens = [], 0
    for t in texts:
        est = int(len(t) * 0.7) + 10
        if cur and (len(cur) == BATCH or tokens + est > TOKEN_BUDGET):
            yield cur
            cur, tokens = [], 0
        cur.append(t)
        tokens += est
    if cur:
        yield cur


def embed(texts, task="RETRIEVAL_DOCUMENT"):
    """텍스트 목록 → 벡터 목록. task(문서 / 질문)는 Gemini 만 쓴다 (RETRIEVAL_DOCUMENT · RETRIEVAL_QUERY)."""
    model, out = embed_model(), []
    for batch in _batches(texts):
        if provider() == "openai":
            data = _openai("embeddings", {"model": model, "input": batch, "dimensions": EMBED_DIM})
            out += [d["embedding"] for d in sorted(data["data"], key=lambda d: d["index"])]
        else:
            reqs = [{"model": f"models/{model}", "content": {"parts": [{"text": t}]},
                     "taskType": task, "outputDimensionality": EMBED_DIM} for t in batch]
            out += [e["values"] for e in _gemini(f"{model}:batchEmbedContents", {"requests": reqs})["embeddings"]]
    return out
