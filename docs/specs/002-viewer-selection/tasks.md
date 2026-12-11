# 002 tasks

Ordered by dependency. Check a box only after its verification has run. Tier 1 first (T1–T8). Tier 2 (T9) only if
time remains.

`uv` below means the full path in the ledger header, because `uv` is not on PATH in the run's shell.

- [x] **T1** Viewer HTTP server next to stdio MCP (R1, R2, R3, R4, R5 server side)
  - Acceptance: `instacad/viewer_server.py` (starlette + uvicorn in the same anyio task group, its own error
    handling, port 47800–47819, 127.0.0.1 only, token, Host, Origin and JSON checks), `ViewerState` (scene,
    generation, `last_error`, selection), `GET /health`, `GET /api/model`, `GET /api/events` (SSE),
    `POST /api/selection`. Tools `open_viewer` and `get_selection`. `run_model` and `open_viewer` publish. `doctor`
    reports the viewer.
  - Verify: `uv run pytest tests/test_viewer_server.py` (R1.a, R1.b, R1.c, R2.a, R3.a, R4.a, R8.c, R9.a)
  - Files: `instacad/viewer_server.py`, `instacad/server.py`, `instacad/doctor.py`, `tests/test_viewer_server.py`

- [x] **T2** Mesh data and hints from the worker (R7)
  - Acceptance: per face tessellation with a per-triangle face index, edge polylines with an edge index, face and
    edge hints, all in model mm. The same mesh feeds `render_image`.
  - Verify: `uv run pytest tests/test_mesh.py` (R7.a)
  - Files: `instacad/worker.py`, `instacad/render.py`, `tests/test_mesh.py`

- [x] **T3** Front-end setup and vendored files (R17)
  - Acceptance: `package.json` with exact pins (`three`, `@fontsource/inter`, `@fontsource/jetbrains-mono`,
    `@playwright/test`), `scripts/vendor.mjs` copies `three.module.js`, `OrbitControls`, `TransformControls` (for
    004) and the woff2 fonts with their licenses into `instacad/viewer/vendor/`. `pyproject.toml` includes the viewer
    files in the wheel. Playwright Chromium installed (project-local).
  - Verify: `npm ci`; `node scripts/vendor.mjs`; `uv build` and list the wheel (R17.a second half)
  - Files: `package.json`, `package-lock.json`, `scripts/vendor.mjs`, `instacad/viewer/vendor/**`, `pyproject.toml`

- [x] **T4** Layout shell from the mock (R13, R15, R16 at 1440 × 900)
  - Acceptance: `index.html`, `style.css`, `ui.js` with every mock region in the mock's order and grouping (top bar,
    toolbar, left sidebar with Parts, Joints, References, History, the 3D view with the axis widget and the selection
    card, the bottom bar, the Properties tabs), the later-spec regions shown disabled or with an empty state, as in
    the spec's region table. Styles taken from the mock's inline styles.
  - Verify: e2e smoke test `npx playwright test e2e/layout.spec.ts`; `compare-vs-mock` by the orchestrator
  - Files: `instacad/viewer/index.html`, `instacad/viewer/style.css`, `instacad/viewer/ui.js`, `e2e/layout.spec.ts`

- [x] **T5** e2e harness (spec Approach: Tests)
  - Acceptance: `e2e/serve.py` is the single stdio MCP client of `instacad-mcp`, with a test-only control port
    (`POST /call {name, arguments}`). `playwright.config.ts` starts it and reads the viewer and control URLs.
  - Verify: `npx playwright test e2e/smoke.spec.ts`
  - Files: `e2e/serve.py`, `playwright.config.ts`, `e2e/helpers.ts`, `e2e/smoke.spec.ts`

- [x] **T6** Scene, live updates, notice, error banner (R5, R6, R14)
  - Acceptance: the page shows the scene with part colors, edges and grid, fits the first scene, keeps the camera
    later, disposes old meshes, follows the SSE and generation rules, shows the update notice and the error banner.
  - Verify: `npx playwright test e2e/scene.spec.ts` (R5.a, R6.a, R14.a) and a timing check for the 200k-triangle
    fixture
  - Files: `instacad/viewer/app.js`, `instacad/viewer/scene.js`, `e2e/scene.spec.ts`

- [x] **T7** Selection and the Part tab (R8, R9, R13)
  - Acceptance: Pick Part / Face / Edge, click versus drag, edge distance 6 px, highlight, selection card, Esc,
    tree selection, posting with the generation, 409 handling, stale state, Part tab values.
  - Verify: `npx playwright test e2e/select.spec.ts` (R8.a, R8.b, R9.a, R13.a, and R5.a of `get_selection` through
    the control port)
  - Files: `instacad/viewer/scene.js`, `instacad/viewer/ui.js`, `e2e/select.spec.ts`

- [x] **T8** View controls and keyboard (R10, R15 without tree arrows, R17.a first half)
  - Acceptance: orbit, pan, zoom, −/+ and %, Fit, presets, Shaded / Wireframe / X-ray, Grid, cursor position;
    keyboard for buttons, tabs, sections; `aria-live` regions; no request leaves the origin.
  - Verify: `npx playwright test e2e/view.spec.ts e2e/a11y.spec.ts` (R10.a, R15.a, R17.a)
  - Files: `instacad/viewer/scene.js`, `instacad/viewer/ui.js`, `e2e/view.spec.ts`, `e2e/a11y.spec.ts`

- [x] **T9** Tier 2: Measure, Export ▾, narrow layout, tree arrow keys (R11, R12, R16 at 760 × 900, R15)
  - Acceptance: as in the spec. Anything not built stays disabled and goes in the report.
  - Verify: `npx playwright test e2e/tier2.spec.ts` (R11.a, R12.a); `compare-vs-mock` at 760 × 900
  - Files: `instacad/viewer/*.js`, `instacad/viewer/style.css`, `instacad/viewer_server.py`, `e2e/tier2.spec.ts`
