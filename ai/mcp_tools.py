"""MCP tools: 직접 구현할 부분 (과제 요건은 최소 3개).

summarize_thread 는 상세 화면의 "AI 요약" 버튼(과제 화면 요건)이 쓰므로 꼭 구현한다.
통합 시나리오(글쓰기 "AI로 점검")에는 search_posts 또는 detect_duplicate, 그리고 get_post 가 필요하다.

모든 tool은 같은 모양으로 반환한다.
  성공: {"ok": True, "data": ...}
  실패: {"ok": False, "error": "이유"}   # 예외를 밖으로 던지지 말고 이렇게 돌려준다

과제 필수:
  - 입력값 검증 (타입, 빈 값, 범위, 존재하지 않는 id)
  - 오류 응답 (위 실패 모양)
  - 호출 로그 (tool 이름, 입력, 성공 여부, 소요 시간). DB 테이블이나 logs/*.jsonl

(선택) mcp_server.py 를 만들어 `mcp` 패키지의 FastMCP로 아래 함수들을 tool로 노출하면
MCP Inspector 같은 실제 클라이언트에서 호출해 볼 수 있다. db.connect() 로 DB를 연다.
"""


def search_posts(conn, keyword=None, tag=None, since=None, until=None):
    """키워드, 태그, 기간(ISO 날짜 문자열)으로 글을 검색한다.

    data: [{"id", "title", "author", "tags", "created_at"}]  # 결과가 없으면 실패가 아니라 빈 배열
    """
    raise NotImplementedError("mcp_tools.search_posts")


def get_post(conn, post_id):
    """글 ID로 본문과 댓글을 조회한다. db.get_post(conn, post_id) 를 감싸면 된다.

    data: db.get_post 결과 그대로. 없는 id 면 {"ok": False, "error": ...}
    """
    raise NotImplementedError("mcp_tools.get_post")


def summarize_thread(conn, post_id):
    """글과 댓글 흐름을 요약한다. 상세 화면의 "AI 요약" 버튼이 호출한다.

    data: {"summary": str}
    """
    raise NotImplementedError("mcp_tools.summarize_thread")


def suggest_tags(conn, title, body):
    """제목과 본문을 보고 태그를 추천한다. 기존 글에서 쓰던 태그를 우선하면 좋다.

    data: {"tags": [str]}
    """
    raise NotImplementedError("mcp_tools.suggest_tags")


def detect_duplicate(conn, title, body):
    """새 글과 비슷한 기존 글을 찾는다 (rag.search 재사용 가능).

    data: {"duplicate": bool, "candidates": [{"id", "title", "score"}]}
    """
    raise NotImplementedError("mcp_tools.detect_duplicate")
