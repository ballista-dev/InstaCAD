# 011 tasks

Ordered by dependency. Check a box only after its verification has run.

- [x] **T1** Layout shell: rail at every width, grid with divider tracks, panel show and hide, narrow media query
  cleanup (R6, R7, R8, R9, R10)
  - Acceptance: R6.a–c, R7.a–c, R8.a, R9.a, R10.a
  - Verify: `npx playwright test e2e/panels.spec.ts e2e/layout.spec.ts e2e/params.spec.ts` (Chromium)
  - Files: `instacad/viewer/index.html`, `instacad/viewer/style.css`, `instacad/viewer/ui.js`, `e2e/layout.spec.ts`,
    `e2e/params.spec.ts`
- [x] **T2** Dividers: drag, limits, double-click, keyboard, ARIA (R1, R2, R3, R4)
  - Acceptance: R1.a–d, R2.a–b, R3.a, R4.a–b
  - Verify: `npx playwright test e2e/panels.spec.ts`
  - Files: `instacad/viewer/ui.js`, `instacad/viewer/style.css`, `e2e/panels.spec.ts`
- [x] **T3** Saved layout (R5)
  - Acceptance: R5.a–c
  - Verify: `npx playwright test e2e/panels.spec.ts`
  - Files: `instacad/viewer/ui.js`, `e2e/panels.spec.ts`
- [x] **T4** Full suite and mock comparison
  - Acceptance: every e2e and unit test passes; differences from the mock have reasons in
    `docs/review/011-mock-compare.md`
  - Verify: `npx playwright test`, `uv run pytest`
  - Files: `docs/review/011-mock-compare.md`
