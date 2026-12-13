# 설계: AI 프로필 사이트 (AI 게시판 도우미 과제)

## 한 줄 컨셉
내 프로필 사이트 + 내가 쓴 글(TIL/회고/풀이) 게시판. 방문자가 "저에 대해 물어보세요"에 질문하면
AI가 **내 글을 근거로** 답한다. 겉은 프로필 사이트, 속은 과제의 게시판 요건을 그대로 충족한다.

## 역할 분담
| 영역 | 담당 | 위치 |
|---|---|---|
| 게시판 CRUD, DB, seed 로더, 화면 | 뼈대 완성 | `app.py`, `db.py`, `seed.py`, `templates/`, `static/` |
| RAG | 구현 완료 (평가: `scripts/eval_rag.py`) | `ai/rag.py`, `ai/llm.py` |
| MCP tools (+ MCP 서버) | 구현 완료 | `ai/mcp_tools.py`, `mcp_server.py` |
| Agent | **직접 구현** | `ai/agent.py` |
| seed 글 30개 | **직접 작성** (실제 공부한 내용) | `seed/posts.json` |

Agent 는 아직 `NotImplementedError`를 던진다. Flask가 이를 **501**로 바꿔 화면에 "아직 구현 안 됨"이 뜬다.
LLM 호출이 실패하면(`ai/llm.LLMError`) **502**.

## 구조
```
브라우저 ── 읽기 화면은 Flask 가 templates/ 로 그림 (검색·미리보기에 잡히고 JS 없이도 읽힘)
   │       쓰기·댓글·AI 는 static/common.js 가 fetch 로 /api 호출
   │
   ▼
Flask app.py ──── db.py ──── SQLite (board.db)
   │                  ▲
   ├─ /api/rag/ask ──► ai/rag.py ───────┤  (numpy 코사인, 벡터는 SQLite rag_chunks)
   ├─ /api/agent/run ► ai/agent.py ─┬─► ai/mcp_tools.py ──┤
   │                                └─► ai/rag.py
   └─ /api/posts/<id>/summary ► ai/mcp_tools.summarize_thread

mcp_server.py ── MCPServer(mcp 2.x)로 ai/mcp_tools.py 함수를 tool로 노출 ── MCP 클라이언트/Inspector
ai/rag.py · ai/mcp_tools.py ── ai/llm.py ── OpenAI 또는 Gemini REST
```
`db.py`의 함수는 Flask 없이 `sqlite3` 연결만 받는다. 그래서 MCP 서버처럼 별도 프로세스에서도
`db.connect()`로 같은 함수를 재사용할 수 있다. `DB_PATH`가 상대 경로면 실행 위치가 아니라 프로젝트 폴더
기준이라, MCP 클라이언트가 다른 폴더에서 서버를 띄워도 같은 `board.db`를 연다.

## 화면
| 경로 | 화면 | 과제 요건 |
|---|---|---|
| `/` | 프로필 홈 (소개, 스택, 프로젝트) | 추가 |
| `/notes` (`?tag=`, `?q=`) | 글 목록: 제목·작성자·태그·작성일, 태그·검색 거르기 | 게시글 목록 |
| `/notes/N` | 본문(마크다운을 서버에서 변환 + nh3 정화), 댓글, 댓글 작성, AI 요약 버튼, "이 글에 대해 묻기" | 게시글 상세 |
| `/notes/new` | 제목·본문·태그 입력, **AI로 점검** 버튼 (중복 가능성, 새 글/댓글 추천, 추천 제목·태그, 관련 글, 사용한 tool), 저장 | 게시글 작성 + 통합 시나리오 |
| `/ask` (`?q=`) | 질문 입력 → 답변 + 참고 글 (RAG / Agent 선택) | AI 도우미 |

## 데이터 모델 (SQLite)
```sql
posts(id, title, body, author, tags /* JSON 배열 문자열 */, created_at)
comments(id, post_id → posts.id, author, body, created_at)
```
태그는 단순화를 위해 JSON 문자열로 저장한다. 태그 통계(주간 리포트)가 필요해지면 `post_tags` 테이블로 분리한다.

AI 테이블:
- `rag_chunks(post_id, idx, doc_hash, text, vec)`: RAG 조각과 벡터 (float32 BLOB)
- `embed_cache(key, vec)`: 같은 텍스트를 다시 임베딩하지 않게
- `tool_logs(id, tool, input_json, ok, output, ms, created_at)`: MCP 호출 로그
- `agent_runs(id, message, steps_json, tools_used, final_answer, created_at)`: Agent 실행 로그
- 파일(`logs/*.jsonl`)로 남겨도 된다.

## API 계약
게시판 API (구현 완료)
| Method | Path | 요청 | 응답 |
|---|---|---|---|
| GET | `/api/posts` | – | `[{id,title,author,tags,created_at,excerpt,comment_count}]` (excerpt: 본문 앞 300자, 카드 미리보기용) |
| GET | `/api/posts/<id>` | – | `{id,title,body,author,tags,created_at,comments:[{id,author,body,created_at}]}` / 404 |
| POST | `/api/posts` | `{title,body,author,tags:[str]}` | 201 + 생성된 글 / 400 |
| POST | `/api/posts/<id>/comments` | `{author,body}` | 201 + 댓글 / 400 / 404 |

입력 제한: title 200자, body 20000자, author 50자, 댓글 5000자, 태그는 30자 이하 문자열 최대 10개
(앞뒤 공백·빈 값·중복 제거), 요청 본문 1MB.

AI API (라우트는 완료, 안쪽 함수가 직접 구현할 부분)
| Method | Path | 요청 | 응답 (프론트가 기대하는 모양) |
|---|---|---|---|
| POST | `/api/rag/ask` | `{question}` | `{answer, sources:[{id,title}]}` |
| POST | `/api/agent/run` | `{message, draft?:{title,body,tags}}` | `{answer, tools_used:[str], sources:[{id,title,score?}], suggestion?:{duplicate, comment_on:{id,title}\|null, title, tags}}` |
| POST | `/api/posts/<id>/summary` | – | `{summary}` |

- `draft`는 글 저장과 같은 규칙으로 검증·정리된 뒤 `agent.run`에 넘어간다 (title/body 필수).
- `suggestion`은 `draft`가 있을 때만: `duplicate`=중복 가능성, `comment_on`=새 글 대신 댓글을 달 기존 글
  (`null`이면 새 글 추천), `title`=개선 제목, `tags`=추천 태그. `sources`는 관련 글, `score`는 유사도(선택).

오류는 항상 `{error: "..."}` 형식이다 (`/api/` 아래 없는 주소·메서드 포함). 400은 입력 오류, 404는 글/주소 없음,
413은 요청이 너무 큼, 501은 미구현(Agent), 502는 AI 호출 실패 또는 AI 요약 tool 이 `{ok:false}`를 돌려줌.
응답 모양을 바꾸면 `static/common.js` 의 `renderAI` 도 같이 고쳐야 한다.

예전 주소(`/posts.html`, `/post.html?id=N` 등)는 새 주소로 301 이동한다.
AI 요청(`/api/rag/ask`, `/api/agent/run`, 요약)은 IP당 분당 `AI_PER_MIN`(기본 10)회로 제한되고, 넘으면 429.

## AI 구현 가이드 (직접 할 부분, 추천 순서)
**Day 2: LLM 연결과 문서 변환** (`ai/rag.py`)
1. LLM 호출 함수 하나 만들기 (OpenAI 등, 키는 `.env`)
2. `build_documents(posts)`: 제목+본문+태그+댓글 → 문서
3. `chunk(text)`: 길이 기준 분할 + overlap

**Day 3: RAG**
4. `embed()` → 벡터 저장 (Chroma/FAISS/numpy 코사인 중 택1)
5. `search(question, k)`: top-k + **유사도 임계값** (넘는 게 없으면 "근거 부족")
6. `ask(question)`: context 구성 → LLM → `{answer, sources}`
7. 글이 새로 써지면 인덱스를 갱신하는 시점을 정하기 (요청마다 재빌드 / 저장 시 추가)

**Day 4: MCP** (`ai/mcp_tools.py`)
8. tool 3개 이상: `summarize_thread`(상세 화면 AI 요약 버튼이 씀), `get_post`, `detect_duplicate` 또는 `search_posts` 추천 (+ `suggest_tags`)
9. 각 tool에 입력 검증 → 실패 시 `{ok:false, error}`, 성공 시 `{ok:true, data}`, 호출 로그
10. (선택) `mcp_server.py`: `mcp` 패키지의 FastMCP로 같은 함수를 tool로 노출하고 MCP Inspector로 확인

**Day 5: Agent** (`ai/agent.py`)
11. 요청 유형 분류 (최소 4개: 질문 답변 / 중복 확인 / 글쓰기 보조 / 댓글 요약 …)
12. 루프: LLM이 tool 선택 → 실행 → 결과 관찰. `MAX_STEPS`, 같은 tool+같은 입력 반복 금지
13. tool 실패 이유를 최종 답변에 포함하고, `tools_used`를 반환하고, 실행 로그를 저장
14. 통합 시나리오: `/notes/new` 의 "AI로 점검" → `draft`를 받아 비슷한 글 검색 → MCP `get_post`로 상세 확인 →
    `suggestion`(중복 가능성, 새 글/댓글 `comment_on`, 개선 제목, 추천 태그) + `sources`(관련 글) + `tools_used`

## 결정해 둔 것 / 미룬 것
- 로그인 없음. 작성자는 자유 문자열 (과제 범위 밖).
- 프레임워크 없는 HTML+JS. 사용자 입력은 `textContent`로만 넣어서 XSS를 막는다.
- 페이지네이션, 글 수정/삭제는 뺐다. 필요하면 추가한다.
