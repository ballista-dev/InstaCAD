# 030 tasks

Ordered by dependency. Check a box only after its verification has run.

- [x] **T1** Palette: 8 new colours, the ΔE test, first 8 pinned (R4)
  - Acceptance: R4.a (scene colours and `render_image` legend), R4.b; Go/no-go floor 20 for new colours, numbers
    recorded. Read the matplotlib colormap page for `tab20` and record the date (prior art).
  - Verify: `uv run --no-sync pytest tests/test_render.py` (unit).
  - Files: `instacad/render.py`, `tests/test_render.py`
- [x] **T2** Worker and tools: one printed-or-bought rule for checks and slicer; tool help; MODEL_FORMAT (R1)
  - Acceptance: R1.a–R1.e with fixture `tests/fixtures/bought_mix.py`.
  - Verify: `uv run --no-sync pytest tests/test_print.py tests/test_weight.py tests/test_bom.py` (unit).
  - Files: `instacad/worker.py`, `instacad/server.py`, `docs/MODEL_FORMAT.md`, `tests/test_print.py`,
    `tests/fixtures/bought_mix.py`
- [x] **T3** Viewer: bought labels, slicer reason, Send to slicer sends printed parts only (R2)
  - Acceptance: R2.a–R2.c.
  - Verify: `npx playwright test e2e/print.spec.ts` (e2e, Chromium).
  - Files: `instacad/viewer/app.js`, `e2e/print.spec.ts`
- [x] **T4** Clear the pick on another model file; same-file reselect only after a write (R3)
  - Acceptance: R3.a–R3.e; the existing R9 test in `e2e/select.spec.ts` still passes.
  - Verify: `uv run --no-sync pytest tests/test_viewer_server.py` (unit); `npx playwright test e2e/select.spec.ts`
    (e2e, Chromium).
  - Files: `instacad/viewer_server.py`, `instacad/viewer/app.js`, `tests/test_viewer_server.py`, `e2e/select.spec.ts`
- [x] **T5** Full runs and code review
  - Verify: `uv run --no-sync pytest`; `npx playwright test`; Codex code review (read-only, at most two rounds).
- [x] **T6** Live check in the Codex desktop app (R5)
  - Steps: R5.a. Prompt 1 (typed into a new Codex task in `%USERPROFILE%\Documents\Projects\scratch-2026-12-10-030`):
    "Use InstaCAD. Make rover.py: a small rover with 10 separate parts (chassis, 4 wheels, 2 axles, a bumper, a
    battery and a motor). Mark battery and motor as bought in PART_INFO. Build it, run check_printable, and show me the
    viewer." Prompt 2 (same task, after the pick): "Now make gearplate.py: a plate with two meshing spur gears. Build
    it, then call get_selection and tell me what it returns."
  - Evidence: the R5 task's Codex session file, screenshots of steps 2, 4, 5.
- [x] **T7** Living docs (`docs/FEATURES.md`, `README.md` tool table if wording changes), status, archive.

Required reviews: Codex implementation review after T4, before T6 (`codex` skill; at most two rounds).
