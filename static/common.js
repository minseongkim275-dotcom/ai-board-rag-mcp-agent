// 모든 화면이 쓰는 공통 코드: API 호출, DOM 헬퍼, 사이트 머리/꼬리, 떠 있는 "AI에게 물어보기".
// 사용자 입력은 textContent/텍스트 노드로만 넣는다 (XSS 방지). 마크다운 본문만 DOMPurify 를 거쳐 innerHTML.

const SITE = {
  name: "김민성",
  github: "https://github.com/minseongkim275-dotcom",
  // TODO: 티스토리 주소가 있으면 넣기. 비워 두면 꼬리에 안 보인다
  blog: "",
  email: "",   // 공개해도 되는 메일 주소를 넣으면 홈 연락 영역에 "메일 보내기"가 생긴다
  resume: "",  // 이력서 PDF 주소 (예: "/resume.pdf")
  aiReady: false, // RAG 를 구현하면 true: 떠 있는 "AI에게 물어보기" 버튼이 나타난다
};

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

// "2026-10-15T00:00:00" -> "2026.10.15", 시각이 있으면 "2026.10.15 21:30"
const fmtDate = (s) => s.slice(0, 16).replace("T", " ").replaceAll("-", ".").replace(" 00:00", "");

const tagList = (tags) =>
  el("span", { className: "tags" }, ...tags.map((t) =>
    el("a", { className: "tag", href: `posts.html?tag=${encodeURIComponent(t)}`, textContent: "#" + t })));

const postLink = (p) => el("a", { href: `post.html?id=${encodeURIComponent(p.id)}`, textContent: p.title });

// 마크다운을 미리보기용 한 줄 글로
const plain = (md) => (md || "")
  .replace(/```[\s\S]*?(```|$)/g, " ")
  .replace(/!?\[([^\]]*)\]\([^)]*\)/g, "$1")
  .replace(/[#>*_`|~-]+/g, " ")
  .replace(/\s+/g, " ").trim();

function postCard(p) {
  const cat = p.tags.find((t) => !/^week\d+$/i.test(t)) || p.tags[0] || "note";
  return el("article", { className: "note-card" },
    el("span", { className: "cat", textContent: cat }),
    el("h3", {}, postLink(p)),
    el("p", { className: "ex", textContent: plain(p.excerpt) }),
    el("footer", {}, el("time", { textContent: fmtDate(p.created_at) }),
      p.comment_count ? el("span", { textContent: `댓글 ${p.comment_count}` }) : null));
}

function renderMarkdown(box, md) {
  if (window.marked && window.DOMPurify) {
    box.className = "prose";
    box.innerHTML = DOMPurify.sanitize(marked.parse(md));
  } else { // CDN 이 막혀도 글은 읽을 수 있게 원문 그대로
    box.className = "prose plain";
    box.textContent = md;
  }
}

// RAG / Agent 응답을 그린다. 응답 모양은 docs/DESIGN.md 의 API 계약 참고.
function renderAI(box, data) {
  box.replaceChildren(el("div", { className: "answer", textContent: data.answer || "" }));
  const s = data.suggestion;
  if (s) {
    box.append(el("h3", { textContent: "제안" }),
      el("ul", {},
        el("li", { textContent: `중복 가능성: ${s.duplicate ? "높음" : "낮음"}` }),
        s.comment_on
          ? el("li", {}, "추천: 새 글 대신 이 글에 댓글로 남기기 → ", postLink(s.comment_on))
          : el("li", { textContent: "추천: 새 글로 올리기" }),
        s.title ? el("li", { textContent: `추천 제목: ${s.title}` }) : null,
        s.tags?.length ? el("li", {}, "추천 태그: ", tagList(s.tags)) : null));
  }
  box.append(el("h3", { textContent: s ? "관련 글" : "참고 글" }),
    data.sources?.length
      ? el("ul", {}, ...data.sources.map((p) => el("li", {}, postLink(p),
          ` (#${p.id}${typeof p.score === "number" ? `, 유사도 ${p.score.toFixed(2)}` : ""})`)))
      : el("p", { className: "muted", textContent: "참고한 글이 없습니다" }));
  if (data.tools_used) {
    box.append(el("p", { className: "tools", textContent: `사용한 tool: ${data.tools_used.join(", ") || "없음"}` }));
  }
}

function showError(box, e) {
  box.replaceChildren(el("p", { className: "error", textContent: e.message }));
}

const EXAMPLES = [
  "Pintos에서 priority donation은 어떻게 구현했나요?",
  "malloc lab에서 점수를 올린 방법은?",
  "가상 메모리 공부하면서 헷갈렸던 점은?",
];

function exampleChips(onPick) {
  return el("div", { className: "examples" },
    ...EXAMPLES.map((q) => el("button", { type: "button", textContent: q, onclick: () => onPick(q) })));
}

// 질문 폼 하나를 만든다: 떠 있는 서랍과 ask.html 이 같이 쓴다
function askForm({ withAgent = false } = {}) {
  const q = el("textarea", { required: true, maxLength: 1000, placeholder: "궁금한 것을 물어보세요", ariaLabel: "질문" });
  const out = el("div", { className: "ai-result", ariaLive: "polite" });
  const ragBtn = el("button", { type: "submit", className: "btn-primary", textContent: "질문하기" });
  const agentBtn = withAgent ? el("button", { type: "submit", className: "btn-dark", textContent: "Agent 실행" }) : null;
  agentBtn && (agentBtn.dataset.mode = "agent");
  const form = el("form", {}, exampleChips((text) => { q.value = text; q.focus(); }), q,
    el("div", { className: "form-actions" }, ragBtn, agentBtn));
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

function mountChrome() {
  document.documentElement.classList.add("js");
  const here = location.pathname.split("/").pop() || "index.html";
  const home = here === "index.html";
  const links = [["#about", "About"], ["#projects", "Projects"], ["#awards", "Awards"], ["posts.html", "Notes"], ["ask.html", "Ask AI"]]
    .map(([href, label]) => [href.startsWith("#") && !home ? "/" + href : href, label]);

  const progress = el("span", { className: "progress", ariaHidden: "true" });
  const header = el("header", { className: "site-header" }, progress, el("div", { className: "wrap" },
    el("a", { className: "logo", href: "/" }, "minseong", el("span", { textContent: ".log" })),
    el("nav", { ariaLabel: "주요 메뉴" },
      ...links.map(([href, label]) => {
        const a = el("a", { href, textContent: label });
        if (href === here) a.setAttribute("aria-current", "page");
        return a;
      }),
      el("a", { className: "pill-btn", href: SITE.github, target: "_blank", rel: "noopener", textContent: "GitHub ↗" }))));

  const footer = el("footer", { className: "site-footer" }, el("div", { className: "wrap" },
    el("span", { textContent: `© ${new Date().getFullYear()} ${SITE.name} · Flask + RAG · MCP · Agent` }),
    el("span", {},
      el("a", { href: SITE.github, target: "_blank", rel: "noopener", textContent: "GitHub" }),
      SITE.blog ? el("a", { href: SITE.blog, target: "_blank", rel: "noopener", textContent: "Blog" }) : null,
      el("a", { href: "posts.html", textContent: "Notes" }))));

  // 떠 있는 "AI에게 물어보기" 서랍 (ask.html 에서는 페이지 자체가 질문 화면이라 생략)
  const extras = [el("button", { className: "fab-top", type: "button", ariaLabel: "맨 위로", textContent: "↑",
    onclick: () => scrollTo({ top: 0 }) })];
  if (SITE.aiReady && here !== "ask.html") {
    const { form, out } = askForm();
    const drawer = el("aside", { className: "ask-drawer", hidden: true, ariaLabel: "AI에게 물어보기" },
      el("div", { className: "head" }, el("strong", { textContent: "AI에게 물어보기" }),
        el("button", { type: "button", className: "icon-btn", ariaLabel: "닫기", textContent: "×", onclick: () => toggle(false) })),
      el("p", { className: "muted", textContent: "제가 쓴 글을 근거로 답하고, 참고한 글을 같이 보여줘요." }),
      form, out);
    const fab = el("button", { className: "fab-ask", type: "button", ariaExpanded: "false" }, "✦ ", el("span", { textContent: "AI에게 물어보기" }));
    const toggle = (open = drawer.hidden) => {
      drawer.hidden = !open;
      fab.setAttribute("aria-expanded", String(open));
      if (open) drawer.querySelector("textarea").focus();
    };
    fab.onclick = () => toggle();
    document.addEventListener("keydown", (e) => e.key === "Escape" && !drawer.hidden && (toggle(false), fab.focus()));
    extras.push(drawer, fab);
  }

  document.body.prepend(header);
  document.body.append(footer, ...extras);

  // 스크롤: 머리 그림자, 읽기 진행 막대, 맨 위로 버튼, (홈) 지금 보는 섹션 표시
  const spy = home ? [...header.querySelectorAll('nav a[href^="#"]')].map((a) => [a, document.querySelector(a.hash)]) : [];
  let ticking = false;
  const onScroll = () => {
    ticking = false;
    const y = scrollY, max = document.documentElement.scrollHeight - innerHeight;
    header.classList.toggle("scrolled", y > 8);
    progress.style.transform = `scaleX(${max > 0 ? y / max : 0})`;
    extras[0].classList.toggle("show", y > innerHeight * .8);
    let current = null;
    for (const [a, sec] of spy) if (sec && sec.getBoundingClientRect().top < innerHeight * .4) current = a;
    spy.forEach(([a]) => a === current ? a.setAttribute("aria-current", "true") : a.removeAttribute("aria-current"));
  };
  addEventListener("scroll", () => ticking || (ticking = true, requestAnimationFrame(onScroll)), { passive: true });
  onScroll();
}

// .reveal 이 화면에 들어오면 나타나게
function reveal() {
  const io = new IntersectionObserver((entries) => entries.forEach((e) => {
    if (e.isIntersecting) { e.target.classList.add("in"); io.unobserve(e.target); }
  }), { threshold: 0.12 });
  document.querySelectorAll(".reveal:not(.in)").forEach((x) => io.observe(x));
}

function countUp(node, to) {
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) { node.textContent = to; return; }
  const start = performance.now();
  const step = (t) => {
    const k = Math.min((t - start) / 1200, 1);
    node.textContent = Math.round(to * (1 - (1 - k) ** 3));
    if (k < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}

mountChrome();
