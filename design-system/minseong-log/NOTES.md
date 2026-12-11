# 이 사이트에서 정한 것 (MASTER.md 보다 우선)

MASTER.md 는 UI UX Pro Max 가 만든 원본이라 그대로 두고, 서로 부딪히는 부분은 여기서 정한다.
`static/style.css` 맨 위 토큰이 실제 값이다.

생성 명령 (다시 만들 때, 기존 결정을 지우지 않으려면 --force 없이):
```
python ~/.claude/skills/ui-ux-pro-max/scripts/search.py "developer portfolio personal minimal technical case study" \
  --design-system --persist --tokens css -p "minseong.log" --variance 4 --motion 2 --density 3 --output-dir <프로젝트 폴더>
```

| 항목 | MASTER.md | 이 사이트 | 이유 |
|---|---|---|---|
| 스타일 | Brutalism | 그대로 | 모노크롬 + 파란 강조, 2px 테두리, 모서리 0 |
| 버튼 · 카드 예시 | 모서리 8~12px, 부드러운 그림자 | 모서리 0, 딱딱한 오프셋 그림자 `4px 4px 0` | Brutalism 규칙(sharp corners)과 맞춤 |
| 글꼴 | Archivo / Space Grotesk (Google Fonts) | 받지 않음. 본문은 시스템 한글, 숫자 · 라벨 · 날짜는 시스템 고정폭 | Brutalism 데이터의 "default system fonts / monospace", 한글이 없는 글꼴, Lighthouse 95 예산 |
| 전환 | Brutalism 은 즉시(0s), 체크리스트는 150~300ms | 150ms, 움직임 줄이기 설정이면 0 | 체크리스트 우선, 대신 짧게 |
| 움직임 | GSAP 스크롤 등장 | CSS 스크롤 타임라인만 (첫 화면 제외, JS 0) | 의존성 · LCP 비용 없이 같은 효과 |
| 페이지 패턴 | 스크롤 스토리텔링 | 홈 섹션 번호 00~04, 대표 프로젝트는 문제 → 결정 → 결과 → 한계 | 같은 흐름을 콘텐츠로 |
| 아이콘 | SVG (이모지 금지) | Lucide 모양 SVG, `app.py` 의 `icon()` | 새 창 링크에는 "(새 창)" 화면 낭독기 문구 |
| 다크 모드 | 지원 | `prefers-color-scheme` 로 토큰만 바꿈 | 대비 4.5:1 이상 확인한 값 |
