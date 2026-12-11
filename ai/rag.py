"""RAG: 직접 구현할 부분.

함수 이름과 반환 모양은 app.py와 static/ 화면이 기대하는 계약이다. 바꾸면 그쪽도 같이 고칠 것.
글 목록은 db.all_posts_with_comments(conn) 로 가져온다.

흐름: 질문 -> search() 로 관련 chunk top-k -> context 구성 -> LLM -> 출처 포함 답변
"""

TOP_K = 4
MIN_SCORE = 0.3  # 이 유사도를 넘는 chunk가 없으면 "근거가 부족하다"고 답한다. 임베딩 모델마다 점수 분포가 달라 직접 조정할 것


def build_documents(posts):
    """글(제목, 본문, 태그, 댓글)을 RAG 문서로 변환한다.

    posts: db.all_posts_with_comments(conn) 결과
    return: [{"post_id": int, "title": str, "text": str}]
    """
    raise NotImplementedError("rag.build_documents")


def chunk(text, size=500, overlap=100):
    """긴 본문을 size 글자 단위로 자르고, overlap 만큼 겹치게 한다.

    return: [str]
    """
    raise NotImplementedError("rag.chunk")


def embed(texts):
    """텍스트 목록을 임베딩 벡터 목록으로 바꾼다 (OpenAI embeddings 등).

    return: [[float]]
    """
    raise NotImplementedError("rag.embed")


def search(conn, question, k=TOP_K):
    """질문 임베딩과 chunk 임베딩을 비교해서 top-k를 찾는다.

    언제 인덱스를 (재)빌드할지 정할 것: 매 요청마다 / 서버 시작 시 / 글이 저장될 때.
    return: [{"post_id": int, "title": str, "chunk": str, "score": float}]  # score 내림차순
    """
    raise NotImplementedError("rag.search")


def ask(conn, question):
    """게시판 데이터를 근거로 질문에 답한다. POST /api/rag/ask 가 호출한다.

    return: {"answer": str, "sources": [{"id": int, "title": str}]}
    sources 는 글 단위로 중복 없이 (같은 글의 chunk 가 여러 개 걸려도 한 번).
    근거가 부족하면 (MIN_SCORE 를 넘는 chunk 가 없거나 글이 하나도 없으면) answer에 그렇다고 쓰고 sources는 빈 배열로 둔다.
    """
    raise NotImplementedError("rag.ask")
