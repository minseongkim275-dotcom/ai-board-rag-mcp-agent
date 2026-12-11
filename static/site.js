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
})();
