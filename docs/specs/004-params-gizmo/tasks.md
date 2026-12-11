# 004 tasks

Ordered by dependency. Check a box only after its verification has run. Tier 1 is T1–T4. Tier 2 is T5–T6.

- [x] **T1** Parser and rewrites (R1, R2, R3)
  - Acceptance: `PARAMS_META` and `PLACEMENTS` schemas; byte-span `rewrite_params` (CRLF, multi-line, inline comment,
    non-ASCII, negative numbers, two keys on a line); `rewrite_placements` with the merge, identity removal, insertion
    rule and `;` refusal.
  - Verify: `uv run pytest tests/test_params.py tests/test_rewrite.py` (R1.a, R2.a, R3.a)
  - Files: `instacad/params.py`, `tests/test_rewrite.py`, `tests/test_params.py`

- [x] **T2** Placements in the worker; tools `set_params`, `set_placement` (R4, R5, R6, R7)
  - Acceptance: the transform `T(c + move) · Rz · Ry · Rx · S · T(−c)`; `PLACEMENTS` keys checked as parts; writes
    through `history.write` with the retry; no overrides in the rebuild; scene fields `param_order`, `params_meta`,
    `placements`, `warnings`, `centers`.
  - Verify: `uv run pytest tests/test_placements.py tests/test_set_tools.py` (R4.a, R5.a, R6.a without the preview)
  - Files: `instacad/worker.py`, `instacad/server.py`, `instacad/viewer_server.py`, tests

- [x] **T3** HTTP writes (R11, R12)
  - Acceptance: `POST /api/params`, `POST /api/placement`, generation checked inside the model lock, 409, labels.
  - Verify: `uv run pytest tests/test_viewer_server.py -k "params or placement"` (R11.a server side)
  - Files: `instacad/viewer_server.py`, tests

- [x] **T4** Params tab and Part tab placement fields (R8, R10, R12)
  - Acceptance: rows in file order, input types, commit rules (one send), field errors, trial-values note; placement
    fields; error banner after a failed build; Undo works.
  - Verify: `npx playwright test e2e/params.spec.ts` (R8.a, R10.a, R11.a, R12.a)
  - Files: `instacad/viewer/ui.js`, `instacad/viewer/app.js`, `e2e/params.spec.ts`

- [x] **T5** Tier 2: gizmo (R9, R6.a preview comparison)
  - Acceptance: `TransformControls` in world space on a pivot at `c`, Euler `ZYX`, snap, Esc cancels, orbit restored,
    disabled with a reason, "moving" note.
  - Verify: `npx playwright test e2e/gizmo.spec.ts` (R9.a, R6.a preview)
  - Files: `instacad/viewer/scene.js`, `instacad/viewer/ui.js`, `e2e/gizmo.spec.ts`

- [x] **T6** Tier 2: Measure, if 002 deferred it (R13)
  - Verify: `npx playwright test e2e/measure.spec.ts` (002 R11.a)
