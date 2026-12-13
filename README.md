# AI 프로필 사이트 (AI 게시판 도우미)

내 프로필 사이트 + 내가 쓴 글(TIL/회고/풀이) 게시판. 방문자가 질문하면 AI가 **내 글을 근거로** 답한다.
설계와 API 계약은 [docs/DESIGN.md](docs/DESIGN.md)를 참고.

## 실행
```bash
python -m venv .venv          # (선택) 폴더 경로에 한글이 있으면 실패할 수 있다. 그러면 이 두 줄은 건너뛴다
.venv\Scripts\activate        # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env        # macOS/Linux: cp, 그리고 OPENAI_API_KEY (또는 GEMINI_API_KEY) 입력
python seed.py                # seed/posts.json 형식 검사 후 -> board.db
python app.py                 # http://127.0.0.1:5000  (디버거는 FLASK_DEBUG=1 일 때만)
python -m pytest -m "not live"  # API · 화면 · RAG · MCP 테스트 (가짜 임베딩, 네트워크 없음)
python scripts/eval_rag.py    # RAG 평가 3단계 (실제 API, 처음 한 번 1분 남짓)
python mcp_server.py          # MCP 서버 (stdio). 확인: npx @modelcontextprotocol/inspector python mcp_server.py
```

| 환경 변수 | 설명 |
|---|---|
| `OPENAI_API_KEY` | OpenAI 키 (답변 `gpt-5.4-mini`, 임베딩 `text-embedding-3-large`) |
| `GEMINI_API_KEY` | OpenAI 키가 없을 때 쓰는 Gemini 키 |
| `LLM_CHAT_MODEL` / `LLM_EMBED_MODEL` | (선택) 모델 바꾸기 |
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
- [x] RAG (`ai/rag.py`) + 평가 스크립트 (`scripts/eval_rag.py`)
- [x] MCP tools 5개 + 입력 검증 · 오류 응답 · 호출 로그 (`ai/mcp_tools.py`), MCP 서버 (`mcp_server.py`)
- [ ] Agent: 요청 유형 4개 이상, 반복 제한, 실행 로그 (`ai/agent.py`)
- [ ] 통합 시나리오: 글쓰기 화면의 "AI로 점검"
- [x] 테스트 질문 5개와 결과 (RAG)
- [ ] 나머지 제출용 섹션 채우기

Agent 는 구현 전까지 501을 반환하고, 화면에 "AI 기능은 아직 준비 중"이 표시된다. AI 호출이 실패하면 502.

---
아래는 과제 제출용 섹션이다. 구현하면서 채운다.

## 사용 기술
## 웹 화면 설명
## API 목록
## 데이터 구조
## RAG 구현 방식
```
글(제목·태그·본문·댓글) ─► 문서 ─► 조각(1600자, 200자 겹침) ─► 임베딩(768차원) ─► SQLite rag_chunks
질문 ─► 임베딩 ─► 모든 조각과 코사인 ─► 상위 6조각 ─► 0.47 넘는 것만 ─► 글별로 묶어 최대 4개 글 ─► LLM ─► 답 + [#글번호]
                                                       └ 하나도 없으면 LLM 을 부르지 않고 "근거가 부족해 답하지 않겠습니다"
```
- **문서**: 조각마다 `제목: … / 태그: …` 머리말을 붙여 임베딩한다 (본문 중간 조각도 어느 글인지 알게). 댓글은 본문과 **다른 조각**으로 둔다.
- **조각 나누기**: 1600자로 자르되 문단(`\n\n`) · 줄 · 문장 끝에서 끊는다. 이웃 조각은 200자 겹친다.
- **저장**: numpy 벡터를 SQLite BLOB 으로 (글 43개 → 309조각이라 따로 벡터 DB 가 필요 없다). 글마다 내용 해시를 두고, 글 · 댓글이 바뀐 글만 다시 임베딩한다
  (질문이 올 때 확인). 같은 텍스트의 임베딩은 `embed_cache` 에 남겨 다시 돈을 쓰지 않는다.
- **출처**: LLM 이 본문에 단 `[#번호]` 중 **실제로 검색된 글만** 출처로 돌려준다. 없는 번호를 지어내도 출처에 들어가지 않는다
  (답에 번호가 하나도 없으면 LLM 에 준 글 전부를 출처로, "근거가 부족"이라고만 답하면 출처 없음).
- **LLM**: `ai/llm.py` 하나가 OpenAI / Gemini REST 를 부른다 (SDK 없음). 실패하면 `LLMError` → 화면에는 502.

### 설정을 숫자로 고른 과정 (`python scripts/eval_rag.py --grid`)
정답 글을 아는 질문 14개 + 게시판에 없는 질문 4개(쿠버네티스, 점심 메뉴, 주식, 장고 ORM)로 쟀다.
"관련/무관 간격"은 (관련 질문 1등 점수의 최솟값) − (무관 질문 1등 점수의 최댓값). **양수여야** 하나의 기준값으로 둘을 가를 수 있다.

| 임베딩 | 댓글 | 조각/겹침 | recall@1 | recall@3 | 관련/무관 간격 |
|---|---|---|---|---|---|
| 3-small | 본문 끝에 붙임 | 800/150 | 0.86 | 0.86 | −0.062 |
| 3-small | 본문 끝에 붙임 | 1600/200 | 0.86 | 0.93 | −0.084 |
| 3-small | 따로 조각 | 800/150 | 1.00 | 1.00 | −0.034 |
| 3-large | 따로 조각 | 800/150 | 0.93 | 1.00 | +0.034 |
| 3-large | 따로 조각 | 1200/200 | 0.93 | 1.00 | +0.034 |
| **3-large** | **따로 조각** | **1600/200** | **1.00** | **1.00** | **+0.051** |

- 댓글을 본문 끝에 붙이면 긴 글에서 댓글이 본문 조각에 묻혀 "스레드 문맥 교환" 질문(댓글에만 답이 있음)을 못 찾았다 → 댓글을 따로 조각으로.
- small 은 찾기는 잘하지만 무관한 질문(쿠버네티스 0.36)이 관련 질문(0.33)보다 점수가 높아 "근거 부족"을 가를 기준값이 없었다 → large.
- 조각이 클수록 간격이 넓고 조각 수(=임베딩 비용)도 적어 1600/200. 기준값 `MIN_SCORE` 는 관련 최저 0.499 와 무관 최고 0.448 사이인 **0.47**.
- 1단계 저장 확인: 예상 조각 309 = 저장 309, 차원 768, 같은 문장을 두 번 임베딩한 코사인 1.0000.
- 3단계 답변 확인: 18/18 (출처가 모두 검색 결과 안 + 정답 글 포함, 무관 질문 4개는 모두 근거 부족).

## MCP tool 목록
`ai/mcp_tools.py` 의 함수가 tool 이다. 웹(`app.py`)은 함수를 바로 부르고, `mcp_server.py` 는 같은 함수를 MCP(stdio)로 내보낸다.
모든 tool 은 `{ok: true, data}` 또는 `{ok: false, error}` 를 돌려주고 예외를 밖으로 던지지 않는다. 호출마다 `tool_logs` 테이블에
(tool, 입력, 성공 여부, 결과 앞 2000자, 걸린 ms, 시각)을 남긴다.

| tool | 입력 | 하는 일 | 입력 검증 |
|---|---|---|---|
| `search_posts` | keyword, tag, since, until, limit | 제목·본문 키워드, 태그(대소문자 무시), 날짜 범위로 글 찾기 | 날짜는 `YYYY-MM-DD`, since ≤ until, limit 1~50 |
| `get_post` | post_id | 글 + 댓글 | 1 이상 정수 (bool · 문자열 거절), 없는 글이면 오류 |
| `summarize_thread` | post_id | 본문과 댓글 흐름 요약 (상세 화면 "AI 요약" 버튼) | 위와 같음 |
| `suggest_tags` | title, body | 게시판에 이미 있는 태그를 우선해 최대 5개 추천 | 비어 있지 않은 문자열, title 200자 · body 20000자 이하 |
| `detect_duplicate` | title, body | RAG 검색으로 비슷한 글 후보와 중복 여부 | 위와 같음 |

`detect_duplicate` 기준값도 재서 정했다: 글을 그대로 베낌 0.96, 이미 답이 있는 같은 질문 0.65~0.72, 주제만 비슷함 0.53~0.60 → 중복 0.62, 후보 0.47.

## 테스트 질문 5개와 결과
(`board.db`, gpt-5.4-mini + text-embedding-3-large, 1600/200, MIN_SCORE 0.47. 글 번호는 DB 마다 다를 수 있어 제목으로 적는다)

| 질문 | 1등 점수 | 답변 요약 | 출처 |
|---|---|---|---|
| 스레드 문맥 교환이 프로세스보다 싼 이유가 뭐예요? | 0.570 | 주소 공간을 공유해 페이지 테이블 교체 · TLB 비우기가 없고, 레지스터 · 스택만 바꾼다 | Pintos Threads 시작 자료와 개념 정리 (댓글), CS:APP 캐시와 운영체제의 추상화 |
| malloc으로 16GB를 잡았는데 RAM은 거의 안 쓰는 이유는? | 0.630 | malloc 은 주소 범위만 예약하고, 처음 쓸 때 페이지 폴트로 4KB씩 RAM 을 받는다 (VmSize ↑, VmRSS 그대로) | 16GB를 할당했는데 RAM은 1MB |
| 이미 커밋한 파일을 .gitignore에 넣었는데 계속 추적돼요 | 0.674 | .gitignore 는 추적 전 파일에만 적용, `git rm --cached` 로 빼고 이전 커밋에는 남는다 | Git 명령어 정리 |
| 김민성은 어떤 프로젝트를 했나요? | 0.636 | Mini-DBMS, Mini-React, 찍밥 JjikBap 과 각 기술 | 김민성 프로필 |
| 쿠버네티스로 서비스를 배포하는 방법 | 0.445 | "근거가 부족해 답하지 않겠습니다" (기준값 0.47 미만이라 LLM 을 부르지 않음) | 없음 |
## Agent 처리 흐름
## 통합 시나리오 실행 결과
## 구현하며 배운 점
## 한계점과 개선 아이디어
