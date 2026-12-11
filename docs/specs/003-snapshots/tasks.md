# 003 tasks

Ordered by dependency. Check a box only after its verification has run.

- [x] **T1** History store (R1, R2, R3, R5, R6, R7, R8)
  - Acceptance: `instacad/history.py` with `capture`, `undo`, `redo`, `restore`, `tree`, and the shared
    `write(path, new_bytes_fn, author, label, retry)` that 004 and 005 use. Write order blob → `tree.json` → file;
    `redo_child`; the sha check before the rename; the `history` error code; labels; one lock per model.
  - Verify: `uv run pytest tests/test_history.py` (R1.a, R2.a, R3.a, R4.a, R5.a, R6.a, R6.b, R7.a, R8.a)
  - Files: `instacad/history.py`, `tests/test_history.py`, `.gitignore` (`.instacad/`)

- [x] **T2** Capture in the tools and the runner `source` argument (R3, R9)
  - Acceptance: every model tool captures under the model lock and builds the captured bytes. Tools `history`,
    `undo`, `redo`, `restore` through MCP; a successful undo, redo or restore publishes the scene (002).
  - Verify: `uv run pytest tests/test_history_mcp.py` (R9.a, real MCP session)
  - Files: `instacad/server.py`, `instacad/runner.py`, `tests/test_history_mcp.py`

- [x] **T3** HTTP routes and SSE `history` event (R10)
  - Acceptance: `GET /api/history`, `POST /api/undo`, `/api/redo`, `/api/restore` with the generation and head check
    before the capture, 409, and 002 access control. The `history` event with its `version`.
  - Verify: `uv run pytest tests/test_viewer_server.py -k history` (R10.a)
  - Files: `instacad/viewer_server.py`, `tests/test_viewer_server.py`

- [x] **T4** Viewer: History section, Undo and Redo (R11, R12)
  - Acceptance: the list with the main line and indented "undone branch" steps, `aria-current="step"`, Undo and Redo
    buttons, the shortcuts (Ctrl and Cmd), no shortcut in text fields, keyboard restore, focus kept.
  - Verify: `npx playwright test e2e/history.spec.ts` (R11.a, R11.b)
  - Files: `instacad/viewer/ui.js`, `instacad/viewer/app.js`, `instacad/viewer/style.css`, `e2e/history.spec.ts`
