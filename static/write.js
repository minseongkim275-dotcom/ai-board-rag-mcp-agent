// 글쓰기 편집기: 서식 도구는 마크다운 기호를 넣고, 사진 · 파일은 /api/files 로 올려 링크를 넣는다.
// 본문은 마크다운 그대로 저장한다 (글 화면과 RAG 가 같은 글을 읽는다).
(() => {
  const $ = (x) => document.getElementById(x);
  const body = $("body"), KEY = "writeDraft";
  const draft = () => ({
    title: $("title").value,
    body: body.value,
    tags: $("tags").value.split(",").map((t) => t.trim()).filter(Boolean),
    font: $("font").value,
  });

  // ---- 본문 고치기: execCommand 로 넣어야 Ctrl+Z 되돌리기가 된다 (안 되는 브라우저는 setRangeText) ----
  function put(text, s, e, selFrom, selTo) {
    body.focus();
    body.setSelectionRange(s, e);
    if (!document.execCommand("insertText", false, text)) body.setRangeText(text, s, e, "end");
    if (selFrom != null) body.setSelectionRange(s + selFrom, s + selTo);
    changed();
  }
  function wrap(pre, post, hint) {
    const s = body.selectionStart, e = body.selectionEnd;
    const [, lead, sel, tail] = (body.value.slice(s, e) || hint).match(/^(\s*)([\s\S]*?)(\s*)$/);  // "**글 **" 은 굵게가 안 되니 앞뒤 공백은 밖으로
    put(lead + pre + (sel || hint) + post + tail, s, e, lead.length + pre.length, lead.length + pre.length + (sel || hint).length);
  }
  function lines(fn) {  // 커서가 걸친 줄마다 앞머리를 바꾼다
    const v = body.value, s = v.lastIndexOf("\n", body.selectionStart - 1) + 1;
    let e = v.indexOf("\n", body.selectionEnd);
    if (e < 0) e = v.length;
    const out = v.slice(s, e).split("\n").map(fn).join("\n");
    put(out, s, e, 0, out.length);
  }
  function block(text) {  // 앞뒤를 빈 줄로 띄운 한 덩어리
    const s = body.selectionStart, v = body.value;
    const pre = s === 0 || v.slice(0, s).endsWith("\n\n") ? "" : v[s - 1] === "\n" ? "\n" : "\n\n";
    put(pre + text + "\n\n", s, body.selectionEnd);
  }
  const strip = (l) => l.replace(/^(#{1,6}\s+|>\s?|[-*]\s+|\d+\.\s+)/, "");
  const ACTS = {
    bold: () => wrap("**", "**", "굵은 글자"),
    italic: () => wrap("*", "*", "기울인 글자"),
    code: () => wrap("`", "`", "code"),
    quote: () => lines((l) => "> " + strip(l)),
    ul: () => lines((l) => "- " + strip(l)),
    ol: () => lines((l, i) => `${i + 1}. ${strip(l)}`),
    codeblock: () => wrap("```\n", "\n```", "코드"),
    link: () => wrap("[", "](https://)", "링크 글자"),
    table: () => block("| 항목 | 내용 |\n| --- | --- |\n|  |  |"),
    hr: () => block("---"),
    image: () => $("pick-image").click(),
    file: () => $("pick-file").click(),
  };
  document.querySelectorAll("[data-act]").forEach((b) => b.onclick = () => ACTS[b.dataset.act]());
  $("block").onchange = (e) => {
    const p = e.target.value === "p" ? "" : e.target.value;
    lines((l) => p + l.replace(/^#{1,6}\s+/, ""));
    e.target.selectedIndex = 0;
  };
  body.onkeydown = (e) => {
    const k = (e.ctrlKey || e.metaKey) && !e.altKey && { b: "bold", i: "italic", k: "link" }[e.key.toLowerCase()];
    if (k) { e.preventDefault(); ACTS[k](); }
  };

  // ---- 글꼴: 편집 칸과 미리보기에 같은 글꼴 ----
  const setFont = (f) => [body, $("preview")].forEach((x) => x.className = x.className.replace(/font-\w+/, "font-" + f));
  $("font").onchange = (e) => { setFont(e.target.value); changed(); };

  // ---- 사진 · 파일 올리기 (버튼, 끌어다 놓기, 붙여 넣기) ----
  const token = () => $("token").value || localStorage.getItem("adminToken") || "";
  const kb = (n) => n < 1024 * 1024 ? `${Math.ceil(n / 1024)}KB` : `${(n / 1024 / 1024).toFixed(1)}MB`;
  async function upload(files) {
    for (const f of files) {
      const fd = new FormData();
      fd.append("file", f);
      $("saved").textContent = `${f.name} 올리는 중...`;
      try {
        const res = await fetch("/api/files", { method: "POST", headers: { "X-Admin-Token": token() }, body: fd });
        const d = await res.json().catch(() => ({}));
        if (!res.ok) throw new Error(res.status === 413 ? "파일은 10MB 이하여야 합니다" : d.error || `HTTP ${res.status}`);
        const label = d.name.replace(/[[\]]/g, "");
        block(d.image ? `![${label.replace(/\.\w+$/, "")}](${d.url})` : `[첨부: ${label} (${kb(d.size)})](${d.url})`);
        $("files").append(el("li", {}, el("a", { href: d.url, target: "_blank", textContent: d.name }), el("span", { className: "muted", textContent: kb(d.size) })));
        $("saved").textContent = `${d.name} 올림`;
      } catch (err) {
        $("saved").textContent = "";
        showError($("msg"), err);
      }
    }
  }
  ["pick-image", "pick-file"].forEach((id) => $(id).onchange = (e) => { upload([...e.target.files]); e.target.value = ""; });
  body.ondragover = (e) => { if (e.dataTransfer.types.includes("Files")) { e.preventDefault(); body.classList.add("drop"); } };
  body.ondragleave = () => body.classList.remove("drop");
  body.ondrop = (e) => {
    body.classList.remove("drop");
    if (e.dataTransfer.files.length) { e.preventDefault(); upload([...e.dataTransfer.files]); }
  };
  body.onpaste = (e) => {
    if (e.clipboardData.files.length) { e.preventDefault(); upload([...e.clipboardData.files]); }
  };

  // ---- 작성 / 미리보기: 서버가 글 화면과 같은 방식(마크다운 → nh3 로 거른 HTML)으로 그려 준다 ----
  async function showPreview(on) {
    $("tab-write").setAttribute("aria-pressed", !on);
    $("tab-preview").setAttribute("aria-pressed", on);
    body.hidden = on;
    $("preview").hidden = !on;
    if (!on) return body.focus();
    if (!body.value.trim()) return $("preview").replaceChildren(el("p", { className: "muted", textContent: "본문이 비어 있어요." }));
    try { $("preview").innerHTML = (await api("/api/preview", { body: body.value })).html; }  // 서버에서 nh3 로 거른 HTML
    catch (err) { showError($("preview"), err); }
  }
  $("tab-write").onclick = () => showPreview(false);
  $("tab-preview").onclick = () => showPreview(true);

  // ---- 글자 수 · 임시저장 (이 브라우저에만) ----
  const hhmm = (t) => new Date(t).toLocaleTimeString("ko-KR", { hour: "2-digit", minute: "2-digit" });
  function save() {
    const d = draft();
    if (!d.title.trim() && !d.body.trim()) return;
    localStorage.setItem(KEY, JSON.stringify({ ...d, at: Date.now() }));
    $("saved").textContent = `임시저장 ${hhmm(Date.now())}`;
  }
  let timer;
  function changed() {
    $("count").textContent = `${body.value.length.toLocaleString()} / 20,000자`;
    clearTimeout(timer);
    timer = setTimeout(save, 1000);
  }
  ["title", "tags"].forEach((id) => $(id).oninput = changed);
  body.oninput = changed;
  $("draft-save").onclick = save;

  const old = JSON.parse(localStorage.getItem(KEY) || "null");
  if (old) {
    $("restore").hidden = false;
    $("restore-at").textContent = `(${new Date(old.at).toLocaleString("ko-KR")})`;
    $("restore-yes").onclick = () => {
      $("title").value = old.title;
      body.value = old.body;
      $("tags").value = old.tags.join(", ");
      $("font").value = old.font || "sans";
      setFont($("font").value);
      $("restore").hidden = true;
      changed();
    };
    $("restore-no").onclick = () => { localStorage.removeItem(KEY); $("restore").hidden = true; };
  }

  // ---- 발행 ----
  $("form").onsubmit = async (ev) => {
    ev.preventDefault();
    if (!body.value.trim()) {  // 미리보기 중엔 본문 칸이 숨어 있어 required 대신 여기서 확인한다
      showPreview(false);
      return showError($("msg"), new Error("본문을 입력하세요"));
    }
    ev.submitter.disabled = true;
    if ($("token").value) localStorage.setItem("adminToken", $("token").value);
    try {
      const p = await api("/api/posts", { ...draft(), author: $("author").value });
      clearTimeout(timer);
      localStorage.removeItem(KEY);
      location.href = `/notes/${p.id}`;
    } catch (e) {
      showError($("msg"), e);
      ev.submitter.disabled = false;
    }
  };
})();
