# 013 tasks

Ordered by dependency. Check a box only after its verification has run.

- [x] **T1** BOM lines and CSV (R1, R5 file format)
  - Acceptance: R1.a–c (pure part), CSV quoting and nulls
  - Verify: `uv run pytest tests/test_bom.py -k "r1b or r1_ or r1c"`
  - Files: `instacad/bom.py`, `tests/test_bom.py`
- [x] **T2** Worker BOM in the build result, the `bom` tool, the scene BOM, `export(format="bom_csv")` (R2, R4, R5)
  - Acceptance: R1.a, R2.a, R4.a, R5.a
  - Verify: `uv run pytest tests/test_bom.py`
  - Files: `instacad/worker.py`, `instacad/server.py`, `instacad/viewer_server.py`
- [x] **T3** BOM tab, secondary highlight, keyboard, Export ▾ BOM (CSV) (R3, R5, R6)
  - Acceptance: R3.a, R5.a (viewer), R6.a
  - Verify: `npx playwright test e2e/bom.spec.ts`
  - Files: `instacad/viewer/index.html`, `instacad/viewer/app.js`, `instacad/viewer/scene.js`,
    `instacad/viewer/style.css`, `e2e/bom.spec.ts`
- [x] **T4** Docs and full suites
  - Verify: `uv run pytest`, `npx playwright test`
  - Files: `docs/MODEL_FORMAT.md`, `plugin/skills/instacad/SKILL.md`, `README.md`
