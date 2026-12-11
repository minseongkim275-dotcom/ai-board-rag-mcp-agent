"""Agent: 직접 구현할 부분.

흐름: 요청 이해 -> 요청 유형 분류 -> tool 선택 -> 실행 -> 결과 확인 -> (반복) -> 최종 답변

과제 필수:
  - 요청 유형 분류 (최소 4개: 질문 답변 / 중복 확인 / 글쓰기 보조 / 댓글 요약 / 운영자 보조 / 주간 리포트)
  - RAG 또는 MCP tool 을 최소 1회 호출 (ai.rag, ai.mcp_tools)
  - MAX_STEPS 로 반복 제한
  - 같은 tool + 같은 입력 반복 금지
  - tool 실패 이유를 최종 답변에 반영
  - 사용한 tool 목록 반환
  - 실행 과정 로그 저장
"""

MAX_STEPS = 5


def run(conn, message, draft=None):
    """POST /api/agent/run 이 호출한다.

    message: 사용자 자연어 요청
    draft:   글쓰기 화면의 "AI로 점검"에서 올 때만 {"title": str, "body": str, "tags": [str]}, 그 외에는 None
             (app.py 가 저장할 때와 같은 규칙으로 검증해서 넘긴다: title/body 는 비어 있지 않고, tags 는 정리됨)

    return: {
      "answer": str,               # 최종 답변. tool 이 실패했다면 그 이유도 여기에 쓴다
      "tools_used": [str],         # 호출한 tool 이름, 호출 순서대로
      "sources": [{"id": int, "title": str, "score": float}],  # 참고/관련 글. score 는 선택 (화면에 유사도로 표시)
      "suggestion": {              # draft 가 있을 때(글쓰기 점검)만
        "duplicate": bool,         # 중복 가능성 높음/낮음
        "comment_on": {"id": int, "title": str} | None,  # 새 글 대신 댓글을 달 기존 글. None 이면 새 글 추천
        "title": str,              # 개선한 제목
        "tags": [str],             # 추천 태그
      },
    }
    """
    raise NotImplementedError("agent.run")
