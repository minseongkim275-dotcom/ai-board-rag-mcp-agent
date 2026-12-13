CREATE TABLE IF NOT EXISTS posts (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  title TEXT NOT NULL,
  body TEXT NOT NULL,
  author TEXT NOT NULL,
  tags TEXT NOT NULL DEFAULT '[]', -- JSON array of strings
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS comments (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  post_id INTEGER NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
  author TEXT NOT NULL,
  body TEXT NOT NULL,
  created_at TEXT NOT NULL
);

-- RAG 인덱스: 글을 나눈 조각(chunk)과 임베딩. 글 내용이나 설정이 바뀌면 그 글만 다시 만든다 (ai/rag.py)
CREATE TABLE IF NOT EXISTS rag_chunks (
  post_id INTEGER NOT NULL,
  idx INTEGER NOT NULL,
  doc_hash TEXT NOT NULL,   -- 글 내용 + 청크 설정 + 임베딩 모델의 해시
  text TEXT NOT NULL,
  vec BLOB NOT NULL,        -- float32 정규화 벡터
  PRIMARY KEY (post_id, idx)
);

-- MCP tool 호출 로그 (ai/mcp_tools.py)
CREATE TABLE IF NOT EXISTS tool_logs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  tool TEXT NOT NULL,
  input_json TEXT NOT NULL,
  ok INTEGER NOT NULL,
  output TEXT NOT NULL,     -- 성공 시 결과 일부, 실패 시 오류 메시지
  ms INTEGER NOT NULL,
  created_at TEXT NOT NULL
);

-- 임베딩 캐시: (모델, 차원, 용도, 텍스트) 해시 → 벡터. 같은 조각·질문은 API 를 다시 부르지 않는다 (무료 등급 한도 절약)
CREATE TABLE IF NOT EXISTS embed_cache (
  key TEXT PRIMARY KEY,
  vec BLOB NOT NULL
);

-- Agent 실행 로그 (ai/agent.py): 단계마다 무엇을 왜 했는지
CREATE TABLE IF NOT EXISTS agent_runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  message TEXT NOT NULL,
  draft_json TEXT,          -- 글쓰기 점검일 때만
  kind TEXT NOT NULL,       -- 요청 유형
  steps_json TEXT NOT NULL, -- [{step, action, input, ok, result 또는 error}]
  tools_used TEXT NOT NULL, -- JSON 배열
  answer TEXT NOT NULL,
  ms INTEGER NOT NULL,
  created_at TEXT NOT NULL
);
