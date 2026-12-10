// 모든 화면이 쓰는 공통 함수. 사용자 입력은 textContent/텍스트 노드로만 넣는다 (XSS 방지).

async function api(path, body) {
  const opts = body === undefined ? {} : {
    method: "POST",
    headers: { "Content-Type": "application/json" },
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

const fmtDate = (s) => s.replace("T", " ").slice(0, 16);

const tagList = (tags) =>
  el("span", { className: "tags" }, ...tags.map((t) => el("span", { className: "tag", textContent: "#" + t })));

const postLink = (p) => el("a", { href: `post.html?id=${encodeURIComponent(p.id)}`, textContent: p.title });

// RAG / Agent 응답을 그린다. 응답 모양은 docs/DESIGN.md 의 API 계약 참고.
function renderAI(box, data) {
  box.replaceChildren(el("div", { className: "answer", textContent: data.answer || "" }));
  const s = data.suggestion;
  if (s) {
    box.append(el("h3", { textContent: "제안" }),
      el("ul", {},
        el("li", { textContent: `중복 가능성: ${s.duplicate ? "높음 (기존 글에 댓글 추천)" : "낮음 (새 글 작성 추천)"}` }),
        s.title ? el("li", { textContent: `추천 제목: ${s.title}` }) : null,
        s.tags?.length ? el("li", {}, "추천 태그: ", tagList(s.tags)) : null));
  }
  box.append(el("h3", { textContent: "참고 글" }),
    data.sources?.length
      ? el("ul", {}, ...data.sources.map((p) => el("li", {}, postLink(p), ` (#${p.id})`)))
      : el("p", { className: "muted", textContent: "참고한 글이 없습니다" }));
  if (data.tools_used) {
    box.append(el("p", { className: "muted", textContent: `사용한 tool: ${data.tools_used.join(", ") || "없음"}` }));
  }
}

function showError(box, e) {
  box.replaceChildren(el("p", { className: "error", textContent: e.message }));
}
