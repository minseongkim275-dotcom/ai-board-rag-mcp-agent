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
python -m pytest              # API 테스트 + seed/posts.json 형식 검사
```

| 환경 변수 | 설명 |
|---|---|
| `OPENAI_API_KEY` | LLM/임베딩 API 키 |
| `DB_PATH` | SQLite 파일 경로 (기본 `board.db`) |

### seed 글 (옵시디언에서 가져오기)
`seed/posts.json`은 옵시디언 노트에서 만든다. 가져올 노트 목록은 [seed/sources.txt](seed/sources.txt).
```bash
python scripts/import_obsidian.py "C:/Users/<나>/OneDrive/문서/Obsidian Vault"   # posts.json 다시 만들기
python seed.py --reset                                                            # DB에 다시 넣기
```

## 진행 상황
- [x] 게시판 API, 화면, seed 로더, API 테스트
- [x] 포트폴리오 디자인 (홈: 소개 · 숫자 · About · Skills · Projects · 최근 글, 떠 있는 "AI에게 물어보기")
- [x] seed 글 35개 (옵시디언 블로그 글 12 + 정글 학습 노트 23)
- [ ] RAG (`ai/rag.py`)
- [ ] MCP tools 3개 이상 (`ai/mcp_tools.py`)
- [ ] Agent (`ai/agent.py`)
- [ ] 통합 시나리오: 글쓰기 화면의 "AI로 점검"

AI 함수는 구현 전까지 501을 반환하고, 화면에 "아직 구현되지 않았습니다"가 표시된다.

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
