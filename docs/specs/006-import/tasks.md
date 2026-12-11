# 006 tasks

Ordered by dependency. Check a box only after its verification has run. Tier 1 is T1–T3. Tier 2 is T4.

- [x] **T1** `instacad.model` helpers and `REFERENCES` in the worker (R3, R4, R5)
  - Acceptance: `step`, `mesh`, `ref` with the `imports/` path rule, the closed-mesh and triangle limits; `REFERENCES`
    parser and rewrite; reference display meshes; `measure` on references; `render_image` draws references; the
    revision hashes the `imports/` file list.
  - Verify: `uv run pytest tests/test_import.py -k "helpers or references or revision"` (R3.a, R4.a, R5.a)
  - Files: `instacad/model.py`, `instacad/params.py`, `instacad/worker.py`, `instacad/runner.py`,
    `instacad/render.py`, `tests/test_import.py`

- [x] **T2** `import_file` and `set_reference` tools (R1, R2, R7 tool part)
  - Acceptance: the input checks, the four steps under the model lock, cleanup, the junction check, the history node.
  - Verify: `uv run pytest tests/test_import.py -k "import_file or set_reference"` (R1.a through MCP, R2.a)
  - Files: `instacad/server.py`, `instacad/worker.py`, tests

- [x] **T3** Viewer: References section, reference meshes and selection (R6), example (R8)
  - Acceptance: gray 50 % meshes, `kind: "reference"` selection in Part mode, eye buttons with `aria-pressed`,
    hidden means not pickable; `examples/motor_mount.py` and `scripts/make_fixtures.py`.
  - Verify: `npx playwright test e2e/references.spec.ts` (R6.a); `uv run pytest tests/test_examples.py` (R8.a)
  - Files: `instacad/viewer/*.js`, `examples/motor_mount.py`, `examples/imports/nema17_ref.stl`,
    `scripts/make_fixtures.py`, `e2e/references.spec.ts`

- [ ] **T4** Tier 2: placing references from the viewer (R7 GUI)
  - Verify: `npx playwright test e2e/references.spec.ts -g place` (R7.a)
