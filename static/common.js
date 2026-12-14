// 글쓰기 · 댓글 · AI 화면이 쓰는 공통 코드. 화면 자체는 서버(templates/)가 그리고, 여기서는 fetch 로 API 만 부른다.
// 사용자 입력과 AI 응답은 textContent/텍스트 노드로만 넣는다 (XSS 방지).

async function api(path, body) {
  const opts = body === undefined ? {} : {
    method: "POST",
    // 배포 서버에 ADMIN_TOKEN 이 걸려 있으면 글쓰기 화면에서 저장한 토큰으로 쓰기 요청을 통과한다
    headers: { "Content-Type": "application/json", "X-Admin-Token": localStorage.getItem("adminToken") || "" },
    body: JSON.stringify(body),
  };
  const res = await fetch(path, opts);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

function el(tag, props = {}, ...children) {
  const e = document.createElement(tag);
  Object.assign(e, props);
  e.append(...children.filter((c) => c != null));
  return e;
}

// "2026-10-15T21:30:00" -> "2026.10.15 21:30" (서버의 date 필터와 같은 모양)
const fmtDate = (s) => s.slice(0, 16).replace("T", " ").replaceAll("-", ".").replace(" 00:00", "");

const tagList = (tags) =>
  el("p", { className: "tags" }, ...tags.map((t) =>
    el("a", { href: `/notes?tag=${encodeURIComponent(t)}`, textContent: "#" + t })));

const postLink = (p) => el("a", { href: `/notes/${encodeURIComponent(p.id)}`, textContent: p.title });

const KIND_NAMES = { question: "질문 답변", search: "글 찾기", summary: "요약", duplicate: "중복 확인", writing: "글쓰기 점검", compose: "글 작성" };

// RAG / Agent 응답을 그린다. 응답 모양은 docs/DESIGN.md 의 API 계약 참고.
function renderAI(box, data) {
  box.replaceChildren(el("div", { className: "answer", textContent: data.answer || "" }));
  const s = data.suggestion;
  if (s) {
    box.append(el("h3", { textContent: "제안" }),
      el("ul", {},
        el("li", { textContent: `중복 가능성: ${s.duplicate == null ? "확인하지 못함" : s.duplicate ? "높음" : "낮음"}` }),
        s.comment_on
          ? el("li", {}, "추천: 새 글 대신 이 글에 댓글로 남기기 → ", postLink(s.comment_on))
          : s.duplicate === false ? el("li", { textContent: "추천: 새 글로 올리기" }) : null,
        s.title ? el("li", { textContent: `추천 제목: ${s.title}` }) : null,
        s.tags?.length ? el("li", {}, "추천 태그: ", tagList(s.tags)) : null));
  }
  const w = data.publish;  // 글 작성: 올렸으면 링크, 안 올렸으면 이유와 초안
  if (w) {
    box.append(el("h3", { textContent: w.posted ? "올린 글" : "작성한 초안 (올리지 않음)" }),
      w.posted ? el("p", {}, postLink(w.post)) : el("p", { className: "muted", textContent: w.reason }),
      w.comment_on ? el("p", {}, "비슷한 글: ", postLink(w.comment_on)) : null,
      !w.posted && w.title ? el("p", { textContent: `제목: ${w.title}` }) : null,
      !w.posted && w.tags?.length ? tagList(w.tags) : null,
      !w.posted && w.body ? el("pre", { className: "draft-body", textContent: w.body }) : null);
  }
  // 출처 카드: 어떤 글을 근거로 답했는지 보여 준다
  box.append(el("h3", { textContent: s ? "관련 글" : "참고한 글" }),
    data.sources?.length
      ? el("ul", { className: "sources" }, ...data.sources.map((p) => el("li", {}, postLink(p),
          el("span", { className: "muted", textContent: ` #${p.id}${typeof p.score === "number" ? ` · 유사도 ${p.score.toFixed(2)}` : ""}` }))))
      : el("p", { className: "muted", textContent: "참고한 글이 없습니다" }));
  if (data.tools_used) {
    const kind = data.kind ? `요청 유형: ${KIND_NAMES[data.kind] || data.kind} · ` : "";
    box.append(el("p", { className: "muted small", textContent: `${kind}사용한 tool: ${data.tools_used.join(" → ") || "없음"}` }));
  }
}

function showError(box, e) {
  box.replaceChildren(el("p", { className: "error", role: "alert", textContent: e.message }));
}

const EXAMPLES = [
  "김민성은 어떤 프로젝트를 했나요?",
  "Mini-DBMS에서 인덱스 조회가 빠른 이유는?",
  "Pintos에서 priority donation은 어떻게 구현했나요?",
];

// 질문 폼: ask 화면이 쓴다
function askForm({ withAgent = false } = {}) {
  const q = el("textarea", { required: true, maxLength: 1000, rows: 3, placeholder: "궁금한 것을 물어보세요", ariaLabel: "질문" });
  const out = el("div", { className: "ai-result", ariaLive: "polite" });
  const ragBtn = el("button", { type: "submit", className: "btn-primary", textContent: "질문하기" });
  const agentBtn = withAgent ? el("button", { type: "submit", className: "btn-dark", textContent: "Agent 실행" }) : null;
  agentBtn && (agentBtn.dataset.mode = "agent");
  const chips = el("div", { className: "examples" },
    ...EXAMPLES.map((text) => el("button", { type: "button", textContent: text, onclick: () => { q.value = text; q.focus(); } })));
  const form = el("form", {}, chips, q, el("div", { className: "form-actions" }, ragBtn, agentBtn));
  form.onsubmit = async (ev) => {
    ev.preventDefault();
    const agent = ev.submitter?.dataset.mode === "agent";
    const buttons = form.querySelectorAll("button[type=submit]");
    buttons.forEach((b) => (b.disabled = true));
    out.replaceChildren(el("p", { className: "muted", textContent: "답변을 만들고 있어요..." }));
    try {
      renderAI(out, agent
        ? await api("/api/agent/run", { message: q.value })
        : await api("/api/rag/ask", { question: q.value }));
    } catch (e) { showError(out, e); }
    buttons.forEach((b) => (b.disabled = false));
  };
  return { form, out, q };
}
