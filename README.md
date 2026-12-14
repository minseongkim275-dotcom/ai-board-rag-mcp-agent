# AI 프로필 사이트 (AI 게시판 도우미)

내 프로필 사이트 + 내가 쓴 글(TIL/회고/풀이) 게시판. 방문자가 질문하면 AI가 **내 글을 근거로** 답한다.
설계와 API 계약은 [docs/DESIGN.md](docs/DESIGN.md)를 참고.
실제 사용자 1000명 규모로 운영한다면 바꿀 설계는 [docs/OPERATIONS.md](docs/OPERATIONS.md)에 정리했다.

## 실행
```bash
python -m venv .venv          # (선택) 폴더 경로에 한글이 있으면 실패할 수 있다. 그러면 이 두 줄은 건너뛴다
.venv\Scripts\activate        # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env        # macOS/Linux: cp, 그리고 OPENAI_API_KEY (또는 GEMINI_API_KEY) 와 DB 비밀번호 입력
# PostgreSQL 17 + pgvector (Docker). 비밀번호는 .env 의 DATABASE_URL 과 같게
docker run -d --name ai-board-pg -e POSTGRES_PASSWORD=비밀번호 -e POSTGRES_DB=ai_board -p 127.0.0.1:5433:5432 -v ai-board-pgdata:/var/lib/postgresql/data pgvector/pgvector:pg17
docker exec ai-board-pg psql -U postgres -c "CREATE DATABASE ai_board_test"   # 테스트 전용 (테스트마다 임시 스키마)
python seed.py                # seed/posts.json 형식 검사 후 -> Postgres (예전 SQLite 파일은 python scripts/sqlite_to_pg.py board.db)
python app.py                 # http://127.0.0.1:5000  (디버거는 FLASK_DEBUG=1 일 때만)
python -m pytest -m "not live"  # API · 화면 · RAG · MCP · Agent 테스트 (가짜 임베딩, 외부 API 없음, TEST_DATABASE_URL 필요)
python scripts/eval_rag.py    # RAG 평가 3단계 (실제 API, 처음 한 번 1분 남짓)
python mcp_server.py          # MCP 서버 (stdio). 확인: npx @modelcontextprotocol/inspector python mcp_server.py
```

| 환경 변수 | 설명 |
|---|---|
| `OPENAI_API_KEY` | OpenAI 키 (답변 `gpt-5.4-mini`, 임베딩 `text-embedding-3-large`) |
| `GEMINI_API_KEY` | OpenAI 키가 없을 때 쓰는 Gemini 키 |
| `LLM_CHAT_MODEL` / `LLM_EMBED_MODEL` | (선택) 모델 바꾸기 |
| `DATABASE_URL` | PostgreSQL 주소 (`postgresql://postgres:비밀번호@127.0.0.1:5433/ai_board`). `localhost` 대신 `127.0.0.1`: Windows 에서 localhost 는 IPv6 를 먼저 시도해 연결마다 2초씩 늦었다 |
| `TEST_DATABASE_URL` | 테스트용 데이터베이스 (게시판 DB 와 따로) |
| `DB_SCHEMA` | (선택) `mcp_server.py` 가 쓸 스키마. Agent 는 자기 스키마를 자식 서버에 넘긴다 |
| `AGENT_TRANSPORT` | `mcp`(기본): Agent 가 요청마다 `mcp_server.py` 를 띄워 MCP 로 tool 을 부름. `direct`: 같은 프로세스에서 함수 호출 |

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
- [x] MCP tools 6개 (읽기 5 + 글 저장 1, 생성 AI 없음) + 입력 검증 · 오류 응답 · 호출 로그 (`ai/mcp_tools.py`), MCP 서버 (`mcp_server.py`)
- [x] Agent: 요청 유형 6개 ("글 써줘" 포함), 최대 5단계, 같은 tool + 같은 입력 반복 금지, 실행 로그 (`ai/agent.py`)
- [x] 통합 시나리오: 글쓰기 화면의 "AI로 점검"
- [x] 테스트 질문 5개와 결과 (RAG)
- [ ] 나머지 제출용 섹션 채우기

AI 호출이 실패하면 502. Agent 는 LLM 이 안 돼도 기본 순서로 tool 을 돌리고 실패 이유를 답에 적는다.

---
아래는 과제 제출용 섹션이다. 구현하면서 채운다.

## 사용 기술
## 웹 화면 설명
## API 목록
## 데이터 구조
## RAG 구현 방식
```
글(제목·태그·본문·댓글) ─► 문서 ─► 조각(1600자, 200자 겹침) ─► 임베딩(768차원) ─► Postgres rag_chunks (pgvector)
질문 ─► 임베딩 ─► pgvector 코사인 거리(<=>) 순 ─► 상위 6조각 ─► 0.47 넘는 것만 ─► 글별로 묶어 최대 4개 글 ─► LLM ─► 답 + [#글번호]
                                                       └ 하나도 없으면 LLM 을 부르지 않고 "근거가 부족해 답하지 않겠습니다"
```
- **문서**: 조각마다 `제목: … / 태그: …` 머리말을 붙여 임베딩한다 (본문 중간 조각도 어느 글인지 알게). 댓글은 본문과 **다른 조각**으로 둔다.
- **조각 나누기**: 1600자로 자르되 문단(`\n\n`) · 줄 · 문장 끝에서 끊는다. 이웃 조각은 200자 겹친다.
- **저장**: PostgreSQL + pgvector 의 `vector` 컬럼. 유사도 계산과 정렬을 DB 가 한다 (`ORDER BY vec <=> 질문벡터`, 점수 = 1 - 거리).
  인덱스 없이 전체를 비교한다: 지금 309조각에서 1.7ms. 같은 벡터를 복제해 재 보면 1만 개 40ms, 3만 개 95ms 로 조각 수에 비례한다.
  검색이 100ms 를 넘기 시작하면(조각 약 3만 개) 컬럼을 `vector(768)` 로 고정하고 HNSW(`vector_cosine_ops`) 인덱스를 단다.
  지금 SQL 은 그대로 인덱스를 탄다 (동점 정렬 기준이 뒤에 붙어도 Postgres 가 Incremental Sort 로 처리하는 것을 `EXPLAIN` 으로 확인).
  그 전에 달지 않는 이유: HNSW 는 근사 검색이라 정답을 놓칠 수 있고, 차원을 고정하면 임베딩 모델 · 차원을 바꿀 때마다 마이그레이션이 필요하다.
- **글이 바뀌면 (최신 확인)**: 조각마다 그 글의 지문 `doc_hash` 를 저장한다.
  지문 = SHA-256(제목 · 태그 · 본문 · 댓글 + 조각 크기 · 겹침 + 임베딩 모델 · 차원). 검색 직전에 `sync_index` 가 지금 글로 지문을 다시 계산해
  다른 글은 다시 임베딩하고, 없어진 글은 인덱스에서 뺀다. 같으면 비교만 하고 끝난다. 모델이나 조각 설정을 바꿔도 지문이 바뀌어 전체가 다시 만들어진다.
  - `rag_chunks` 는 upsert 가 아니라 **그 글의 조각을 모두 지우고 다시 넣는다**: 글을 줄이면 조각 수가 줄어(5개 → 3개) upsert 로는 옛 조각 3 · 4 가 남는다.
    지우기와 넣기는 한 트랜잭션이라 중간에 실패해도 글이 검색에서 사라지지 않는다. 여러 프로세스(Agent 마다 MCP 서버)가 겹치면 DB advisory lock 으로 줄을 세운다.
  - `embed_cache` 는 upsert(`ON CONFLICT DO UPDATE`): 키가 (모델, 차원, 용도, 문장) 해시라 같은 키면 같은 벡터다. 고친 글에서도 내용이 그대로인 조각은 API 를 다시 부르지 않는다.
  - 한계: 고친 직후 첫 검색이 그 글을 임베딩하는 만큼 느리다. 옛 문장의 캐시는 지우지 않는다.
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

### CAG 를 쓰지 않은 이유
CAG(Cache-Augmented Generation)는 검색 대신 문서 전체를 모델에 한 번 넣어 **attention 의 KV 캐시를 미리 계산해 저장**하고,
질문마다 그 캐시를 불러 질문 토큰만 새로 계산한다 (다음 질문 전에는 캐시 뒤에 붙은 질문 · 답 부분을 잘라 되돌린다).
게시판 전체는 글 43편 + 댓글 34개, 약 36만 자라 크기만 보면 넣을 수 있다. 그래도 RAG 를 기본으로 둔 이유:
- **KV 캐시를 쥘 수 없다**: 진짜 CAG 는 모델을 직접 띄워야(transformers, vLLM) 캐시를 저장 · 재사용할 수 있다. 이 사이트는 OpenAI / Gemini API 라서
  업체의 프롬프트 캐시(같은 앞부분의 KV 를 업체 서버가 재사용)로 흉내 내는 것만 된다. 그래도 캐시된 입력 토큰에 질문마다 요금이 붙는다.
- **글이 바뀌면 캐시가 깨진다**: KV 캐시는 앞에서부터의 순서에 묶여 있어, 글 하나를 고치면 그 글부터 뒤쪽을 모두 다시 계산해야 한다.
  RAG 는 고친 글의 조각만 다시 임베딩한다(`doc_hash`). 글이 계속 늘고 고쳐지는 게시판에는 RAG 가 맞다.
- **근거 부족을 가를 수 없다**: RAG 는 유사도 0.47 로 "모르겠다"를 가르지만, CAG 에는 그런 점수가 없다. 긴 문맥 가운데 내용은 놓치기 쉽고 출처도 흐려진다.

CAG 를 붙인다면 "전체 요약", "주차별 흐름"처럼 원래 전체를 봐야 하는 요청에만 Agent 유형으로 더한다. 그때 문서는 글 번호 순으로 넣어
새 글은 끝에 붙게 하고(앞부분 캐시 재사용), 캐시 키는 글 지문(`doc_hash`)을 순서대로 이은 해시로 해서 하나라도 바뀌면 낡은 캐시로 본다.
같은 평가 질문 18개로 RAG 와 정확도 · 비용을 비교해 정한다.

## MCP tool 목록
`ai/mcp_tools.py` 의 함수 6개가 tool 이다 (읽기 5개 + 쓰기 `create_post`). `mcp_server.py` 가 이 함수를 MCP(stdio) 서버로 내보내고,
Agent 는 **MCP 클라이언트**(`ai/mcp_client.py`)로 요청마다 서버 프로세스를 띄워 `list_tools` 로 tool 이름 · 설명 · 입력 스키마를 받고 `call_tool` 로 실행한다.
서버는 결과를 `structuredContent`(JSON)로, 실패는 `isError` + 이유로 돌려주고, 클라이언트가 이걸 다시 `{ok, data | error}` 로 바꾼다.
같은 서버를 Claude Desktop · MCP Inspector 같은 외부 MCP 클라이언트도 그대로 쓸 수 있다.

**설계 원칙: tool 은 사실(데이터)만 돌려주고, 요약 · 답 · 추천 같은 판단과 글쓰기는 부른 쪽 AI(Agent, MCP 클라이언트)가 한다.**
처음에는 `summarize_thread` · `suggest_tags` · `rag_ask` 가 tool 안에서 생성 모델을 불렀는데, 그러면 tool 안 LLM 이 쓴 글을 Agent LLM 이 다시 쓰는
이중 호출이 되고 Agent 는 원문 대신 남이 쓴 요약만 보게 된다. 그래서 생성 모델은 tool 에서 빼고 Agent 의 최종 답 한 번에 모았다.
(생성 모델이 남은 곳: Agent 의 분류 · tool 고르기 · 최종 답, 질문하기 버튼의 RAG 답, 상세 화면 AI 요약 버튼. 뒤의 둘은 Agent 없이 부르는 화면 전용 경로다)

모든 tool 은 `{ok: true, data}` 또는 `{ok: false, error}` 를 돌려주고 예외를 밖으로 던지지 않는다. 호출마다 `tool_logs` 테이블에
(tool, 입력, 성공 여부, 결과 앞 2000자, 걸린 ms, 시각)을 남긴다.

| tool | 입력 | 하는 일 | 입력 검증 |
|---|---|---|---|
| `search_posts` | keyword, tag, since, until, limit | 제목·본문 키워드, 태그(대소문자 무시), 날짜 범위로 글 찾기 | 날짜는 `YYYY-MM-DD`, since ≤ until, limit 1~50 |
| `get_post` | post_id | 글 + 댓글 | 1 이상 정수 (bool · 문자열 거절), 없는 글이면 오류 |
| `search_chunks` | query, k | RAG 검색: 의미가 가까운 글 조각 + 유사도. 0.47 미만은 빼서 빈 배열 = 근거 없음 | query 1000자 이하, k 1~10 |
| `detect_duplicate` | title, body | RAG 검색으로 비슷한 글 후보와 중복 여부 | 비어 있지 않은 문자열, title 200자 · body 20000자 이하 |
| `list_tags` | limit | 게시판에서 쓰는 태그와 글 수 (많이 쓴 순). 태그 추천 때 기존 태그를 우선하는 재료 | limit 1~200 |
| `create_post` | title, body, tags | 부른 쪽 AI 가 쓴 글을 저장만 한다 (작성자 "AI 도우미"). 인덱스는 다음 검색 때 자동 반영 | 웹 글쓰기와 같은 길이 제한, 태그 30자 · 최대 10개 |

AI 사용: `search_posts` · `get_post` · `list_tags` 는 SQL 만, `search_chunks` · `detect_duplicate` 는 임베딩(질문을 벡터로) + pgvector 검색. 생성 모델은 없다.

`detect_duplicate` 기준값도 재서 정했다: 글을 그대로 베낌 0.96, 이미 답이 있는 같은 질문 0.65~0.72, 주제만 비슷함 0.53~0.60 → 중복 0.62, 후보 0.47.

## 테스트 질문 5개와 결과
(SQLite 시절 `board.db`, gpt-5.4-mini + text-embedding-3-large, 1600/200, MIN_SCORE 0.47. 글 번호는 DB 마다 다를 수 있어 제목으로 적는다.
Postgres 로 옮긴 뒤 같은 벡터로 평가 질문 18개를 다시 검색해 상위 6조각의 순서 · 점수가 18개 모두 같은 것을 확인했다 (API 호출 없음))

| 질문 | 1등 점수 | 답변 요약 | 출처 |
|---|---|---|---|
| 스레드 문맥 교환이 프로세스보다 싼 이유가 뭐예요? | 0.570 | 주소 공간을 공유해 페이지 테이블 교체 · TLB 비우기가 없고, 레지스터 · 스택만 바꾼다 | Pintos Threads 시작 자료와 개념 정리 (댓글), CS:APP 캐시와 운영체제의 추상화 |
| malloc으로 16GB를 잡았는데 RAM은 거의 안 쓰는 이유는? | 0.630 | malloc 은 주소 범위만 예약하고, 처음 쓸 때 페이지 폴트로 4KB씩 RAM 을 받는다 (VmSize ↑, VmRSS 그대로) | 16GB를 할당했는데 RAM은 1MB |
| 이미 커밋한 파일을 .gitignore에 넣었는데 계속 추적돼요 | 0.674 | .gitignore 는 추적 전 파일에만 적용, `git rm --cached` 로 빼고 이전 커밋에는 남는다 | Git 명령어 정리 |
| 김민성은 어떤 프로젝트를 했나요? | 0.636 | Mini-DBMS, Mini-React, 찍밥 JjikBap 과 각 기술 | 김민성 프로필 |
| 쿠버네티스로 서비스를 배포하는 방법 | 0.445 | "근거가 부족해 답하지 않겠습니다" (기준값 0.47 미만이라 LLM 을 부르지 않음) | 없음 |
## Agent 처리 흐름
```
요청 ─► 분류(LLM, 실패하면 키워드 규칙) ─► [ 다음 tool 고르기(LLM) ─► 실행 ─► 결과 관찰 ] × 최대 5 ─► 최종 답변(LLM)
                                              └ LLM 이 안 되면 유형별 기본 순서로 이어 간다
```
| 요청 유형 | 예 | 주로 쓰는 tool |
|---|---|---|
| question 질문 답변 | 스레드 문맥 교환이 왜 싸요? | `search_chunks` (RAG 검색) |
| search 글 찾기 | OS 태그 글 목록 보여줘 | `search_posts` |
| summary 요약 | 140번 글 댓글 요약해줘 | `get_post` (요약은 최종 답 LLM) |
| duplicate 중복 확인 | 프로세스와 스레드 차이 글 이미 있어? | `detect_duplicate` |
| writing 글쓰기 점검 | (글쓰기 화면 "AI로 점검") | `detect_duplicate` → (중복이면) `get_post` → `list_tags` |
| compose 글 작성 | Git rebase 정리 글 써줘 | `search_chunks` → `list_tags` → (최종 답이 글을 씀) → `detect_duplicate` → `create_post` |

- **MCP 로 부른다**: Agent 는 `mcp_server.py` 자식 프로세스와 stdio 로 MCP 세션을 연다. 계획 프롬프트의 tool 설명도 서버가 `list_tools` 로 알려 준 것이다
  (쓰기 tool 은 클라이언트가 목록에서 뺀다). 서버 띄우기가 요청마다 약 2초 든다. 하는 일은 같은 함수 호출이라 학습 · 구조 확인용 선택이다.
- tool: 읽기 tool 5개 (데이터만). 최종 답 LLM 이 tool 결과 원문(검색 조각, 글 본문 · 댓글, 태그 목록)을 보고 답 · 요약 · 추천 제목 · 태그를
  **한 번에** 쓴다. 글을 언급하면 `[#번호]`, 출처는 답이 인용한 글만. 검색 조각이 하나도 없으면 최종 LLM 도 부르지 않고 "근거가 부족해 답하지 않겠습니다".
- 질문하기 버튼(`/api/rag/ask`)은 Agent 없이 RAG 혼자 검색 → 답 생성까지 한다 (`ai/rag.py` 의 `ask`).
- **반복 제한**: tool 호출은 최대 `MAX_STEPS = 5`. `(tool, 입력)` 을 집합에 넣어 같은 호출이 오면 막고, 남은 단계는 기본 순서로 넘긴다.
- **실패 처리**: tool 은 예외 대신 `{ok:false, error}` 를 준다. 실패한 tool 과 이유는 LLM 답변과 상관없이 답 끝에 `실패한 tool: …` 으로 붙는다.
  분류 · 고르기 · 최종 답 LLM 이 실패해도 규칙 분류 → 기본 순서 → tool 결과로 만든 답으로 끝까지 간다 (테스트: LLM 없이 글쓰기 점검).
- 글쓰기 점검은 LLM 이 일찍 끝내거나 딴 tool 로 새도 중복 확인 · (중복 글 확인) · 태그 목록을 채운다. 초안이 있으면 `title`/`body` 는 LLM 이 옮겨 적지 않고 초안을 그대로 넣는다.
- **글 작성 (compose)**: 최종 답 LLM 이 제목 · 본문 · 태그를 쓰고, 게시는 **코드 규칙**이 정한다.
  쓴 글로 `detect_duplicate` → 중복이면 올리지 않고 그 글에 댓글을 권함 → 쓰기 권한(배포 서버는 `ADMIN_TOKEN`, 글쓰기 API 와 같은 규칙)이 없으면 초안만 → 둘 다 통과하면 `create_post`.
  `create_post` 는 Agent 가 계획 단계에서 고를 수 있는 목록에 없다 (LLM 이 엉뚱한 요청에서 글을 올리지 못하게. 테스트로 확인).
- **실행 로그**: `agent_runs` 테이블에 요청, 유형, 단계별 (tool, 입력, 왜, 성공 여부, 결과 또는 오류), tools_used, 답, 걸린 ms.
- 응답: `{answer, kind, tools_used, sources, steps, suggestion(글쓰기만), publish(글 작성만: posted, post, reason, 초안)}`. 화면은 답, 제안, 관련 글, "요청 유형 · 사용한 tool: a → b" 를 보여 준다.

## 통합 시나리오 실행 결과
글쓰기 화면 `/notes/new` 에서 제목 "스레드 문맥 교환 질문", 본문 "프로세스와 스레드 차이를 공부했는데 문맥 교환 비용이 아직 헷갈립니다. 스레드끼리는 왜 싸죠?" → "AI로 점검"

| 항목 | 결과 |
|---|---|
| 사용한 tool | `detect_duplicate` → `get_post` → `list_tags` (LLM 호출 4번: tool 고르기 3 + 최종 답 1, 5.8초) |
| 중복 가능성 | 높음 (Pintos Threads 시작 자료와 개념 정리, 유사도 0.65: 같은 질문이 댓글로 이미 답해져 있음) |
| 추천 | 새 글 대신 그 글에 댓글로 남기기 |
| 추천 제목 | Pintos에서 스레드 문맥 교환이 프로세스보다 싼 이유 |
| 추천 태그 | pintos, threads, OS, 개념정리 |

새 주제 초안("git rebase 와 merge 차이")은 `detect_duplicate` → `list_tags` 만 돌고 "중복 아님", 추천 태그는 기존 태그인 Git, 브랜치, 버전관리, 개념정리.
## 구현하며 배운 점
## 한계점과 개선 아이디어
