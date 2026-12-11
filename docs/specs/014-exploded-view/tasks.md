# 014 tasks

Ordered by dependency. Check a box only after its verification has run.

- [x] **T1** Viewer: explode offsets composed with the joint preview, highlight under the part group, edge picking
  through the group matrix, Fit (R2, R3, R4, R6)
  - Acceptance: R2.a, R3.a, R4.a, R6.a
  - Verify: `npx playwright test e2e/explode.spec.ts`
  - Files: `instacad/viewer/scene.js`
- [x] **T2** Control, tool lock, narrow popover (R1, R5, R8)
  - Acceptance: R1.a, R5.a, R8.a
  - Verify: `npx playwright test e2e/explode.spec.ts`
  - Files: `instacad/viewer/index.html`, `instacad/viewer/app.js`, `instacad/viewer/style.css`
- [x] **T3** `render_image(explode=...)` (R7)
  - Acceptance: R7.a
  - Verify: `uv run pytest tests/test_explode.py`
  - Files: `instacad/server.py`, `instacad/worker.py`, `tests/test_explode.py`
- [x] **T4** Docs and full suites
  - Verify: `uv run pytest`, `npx playwright test`
  - Files: `docs/MODEL_FORMAT.md`, `plugin/skills/instacad/SKILL.md`
