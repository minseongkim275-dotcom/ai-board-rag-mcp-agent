# AI 프로필 사이트 (AI 게시판 도우미)

내 프로필 사이트 + 내가 쓴 글(TIL/회고/풀이) 게시판. 방문자가 질문하면 AI가 **내 글을 근거로** 답한다.
설계와 API 계약은 [docs/DESIGN.md](docs/DESIGN.md)를 참고.

## 실행
```bash
python -m venv .venv          # (선택) 폴더 경로에 한글이 있으면 실패할 수 있다. 그러면 이 두 줄은 건너뛴다
.venv\Scripts\activate        # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env        # macOS/Linux: cp, 그리고 OPENAI_API_KEY 입력
python seed.py                # seed/posts.json 형식 검사 후 -> board.db
python app.py                 # http://127.0.0.1:5000  (디버거는 FLASK_DEBUG=1 일 때만)
python -m pytest              # API · 화면 테스트 + seed 형식 검사
```

| 환경 변수 | 설명 |
|---|---|
| `OPENAI_API_KEY` | LLM/임베딩 API 키 |
| `DB_PATH` | SQLite 파일 경로 (기본 `board.db`) |

### seed 데이터
| 파일 | 내용 | 만드는 법 |
|---|---|---|
| `seed/posts.json` | 옵시디언 노트 (목록은 [seed/sources.txt](seed/sources.txt)) | `python scripts/import_obsidian.py "<옵시디언 vault 경로>"` |
| `seed/blog.json` | 티스토리에만 있는 글 | `python scripts/import_tistory.py` |
| `seed/profile.json` | 프로필 글 (AI 도우미의 근거) | 직접 편집 |
| `seed/comments.json` | 댓글 `{글 제목: [댓글]}` | 직접 편집 |

가져오기 스크립트는 글 속 그림을 `static/img/notes/` 로 복사한다. 파일을 고친 뒤 `python seed.py --reset` 으로 DB에 다시 넣는다
(직접 쓴 글과 댓글도 지워진다).

## 진행 상황
- [x] 게시판: 목록(분류 · 태그 · 검색) · 상세(댓글, AI 요약 버튼) · 작성 화면과 API, API 테스트
- [x] seed 글 43개 (옵시디언 노트 35 + 티스토리 블로그 7 + 프로필 1), 댓글 34개 (14개 글)
- [x] 글 속 그림: 가져올 때 `static/img/notes/` 로 복사
- [x] 프로필 홈 (소개 · 경력 · 수상 · 프로젝트 · 기술 · 대표 글). 과제 범위 밖 추가 화면
- [ ] RAG (`ai/rag.py`)
- [ ] MCP tools 3개 이상 + 입력 검증 · 오류 응답 · 호출 로그 (`ai/mcp_tools.py`)
- [ ] Agent: 요청 유형 4개 이상, 반복 제한, 실행 로그 (`ai/agent.py`)
- [ ] 통합 시나리오: 글쓰기 화면의 "AI로 점검"
- [ ] 테스트 질문 5개와 결과, 아래 제출용 섹션 채우기

AI 함수는 구현 전까지 501을 반환하고, 화면에 "AI 기능은 아직 준비 중"이 표시된다.

---
아래는 과제 제출용 섹션이다. 구현하면서 채운다.

## 사용 기술
## 웹 화면 설명
## API 목록
## 데이터 구조
## RAG 구현 방식
## MCP tool 목록
## Agent 처리 흐름
## 통합 시나리오 실행 결과
## 테스트 질문 5개와 결과
## 구현하며 배운 점
## 한계점과 개선 아이디어
