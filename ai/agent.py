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
    draft:   글쓰기 화면의 "AI로 점검"에서 올 때만 {"title", "body", "tags"}, 그 외에는 None

    return: {
      "answer": str,
      "tools_used": [str],
      "sources": [{"id": int, "title": str}],
      "suggestion": {"title": str, "tags": [str], "duplicate": bool}  # 선택. 글쓰기 점검일 때
    }
    """
    raise NotImplementedError("agent.run")
