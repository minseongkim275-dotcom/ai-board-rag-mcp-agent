// 모든 화면의 움직임 (7c87338 의 mountChrome · reveal · countUp 과 같은 동작). 내용은 서버가 이미 그려 두었다.
(() => {
  const header = document.querySelector(".site-header");
  const progress = header.querySelector(".progress");
  const top = document.querySelector(".fab-top");
  top.onclick = () => scrollTo({ top: 0 });

  // 스크롤: 머리 그림자, 읽기 진행 막대, 맨 위로 버튼, (홈) 지금 보는 섹션 표시
  const spy = [...header.querySelectorAll('nav a[href^="#"]')].map((a) => [a, document.querySelector(a.hash)]);
  let ticking = false;
  const onScroll = () => {
    ticking = false;
    const y = scrollY, max = document.documentElement.scrollHeight - innerHeight;
    header.classList.toggle("scrolled", y > 8);
    progress.style.transform = `scaleX(${max > 0 ? y / max : 0})`;
    top.classList.toggle("show", y > innerHeight * .8);
    let current = null;
    for (const [a, sec] of spy) if (sec && sec.getBoundingClientRect().top < innerHeight * .4) current = a;
    spy.forEach(([a]) => a === current ? a.setAttribute("aria-current", "true") : a.removeAttribute("aria-current"));
  };
  addEventListener("scroll", () => ticking || (ticking = true, requestAnimationFrame(onScroll)), { passive: true });
  onScroll();

  // .reveal 이 화면에 들어오면 나타나게
  const io = new IntersectionObserver((entries) => entries.forEach((e) => {
    if (e.isIntersecting) { e.target.classList.add("in"); io.unobserve(e.target); }
  }), { threshold: 0.12 });
  document.querySelectorAll(".reveal").forEach((x) => io.observe(x));

  // 숫자 카드: 화면에 들어올 때 한 번 올라간다
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const countUp = (node) => {
    const to = +node.dataset.count, start = performance.now();
    const step = (t) => {
      const k = Math.min((t - start) / 1200, 1);
      node.textContent = Math.round(to * (1 - (1 - k) ** 3));
      if (k < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  };
  const stats = document.querySelector(".stats");
  if (stats && !reduce) {
    new IntersectionObserver((es, o) => es[0].isIntersecting && (stats.querySelectorAll("[data-count]").forEach(countUp), o.disconnect()),
      { threshold: .3 }).observe(stats);
  }

  // 홈 프로젝트 분류
  const filters = document.querySelectorAll("[data-filter]");
  filters.forEach((btn) => btn.onclick = () => {
    filters.forEach((b) => { b.classList.toggle("on", b === btn); b.setAttribute("aria-pressed", String(b === btn)); });
    document.querySelectorAll("#projects [data-cat]").forEach((card) =>
      card.hidden = btn.dataset.filter !== "all" && card.dataset.cat !== btn.dataset.filter);
  });

  // 홈 공책: 마우스를 올리면 펼치고(터치 · 키보드는 눌러서 펼치고 접는다), 마우스를 따라 살짝 기운다.
  // 넘김 · 노드 움직임은 CSS 가 data-open 을 보고 한다. 여기서는 상태와 기울기만
  const nb = document.querySelector(".nb-visual");
  if (nb) {
    const book = nb.querySelector(".nb-book"), hit = nb.querySelector(".nb-hit");
    const lines = nb.querySelectorAll(".nb-lines line"), cards = nb.querySelectorAll(".nb-node .nb-card");
    const cur = { x: 0, y: 0, o: 0 }, goal = { x: 0, y: 0, o: 0 };
    let open = false, pointer = "mouse", raf = 0;
    const draw = () => {
      raf = 0;
      let moving = false;
      for (const k in cur) {
        cur[k] += (goal[k] - cur[k]) * (reduce ? 1 : .12);
        if (Math.abs(goal[k] - cur[k]) > .001) moving = true; else cur[k] = goal[k];
      }
      // 펼치면 조금 더 위에서 내려다본다: 펼친 면과 노드가 잘 보이게
      book.style.transform = `rotateX(${56 - cur.o * 10 - cur.y * 4}deg) rotateZ(${-38 + cur.o * 8 + cur.x * 5}deg)`;
      if (moving) raf = requestAnimationFrame(draw);
    };
    const kick = () => raf || (raf = requestAnimationFrame(draw));
    const setOpen = (v) => {
      if (v === open) return;
      open = v;
      nb.dataset.open = v;
      hit.setAttribute("aria-expanded", v);
      cards.forEach((c) => c.tabIndex = v ? 0 : -1);
      goal.o = v ? 1 : 0;
      kick();
    };
    nb.onpointermove = (e) => {
      if (reduce || e.pointerType !== "mouse") return;
      const r = nb.getBoundingClientRect();
      goal.x = ((e.clientX - r.left) / r.width - .5) * 2;
      goal.y = ((e.clientY - r.top) / r.height - .5) * 2;
      kick();
    };
    nb.onpointerleave = () => { goal.x = goal.y = 0; setOpen(false); kick(); };
    hit.onpointerdown = (e) => pointer = e.pointerType;
    hit.onpointerenter = (e) => e.pointerType === "mouse" && setOpen(true);
    hit.onclick = (e) => (e.detail === 0 || pointer !== "mouse") && setOpen(!open);
    nb.addEventListener("focusout", (e) => nb.contains(e.relatedTarget) || setOpen(false));  // 펼친 카드로 Tab 이동은 유지
    cards.forEach((c, i) => {
      c.onpointerenter = () => lines[i]?.classList.add("hot");
      c.onpointerleave = () => lines[i]?.classList.remove("hot");
    });
  }
})();
