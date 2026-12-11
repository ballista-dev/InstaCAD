# 030 T4 build report: clear the pick on another model file (R3)

- Agent: Claude Code (desktop app), model claude-opus-5-5 · Date: 2026-12-10 · Base: overnight/v1 c2517d0 (uncommitted) · Machine: owner's Windows 11 PC

## Changes
- `instacad/viewer_server.py` `ViewerState.publish`: when the selection's `model_path` differs from the new scene's, the selection is set to none; on the same file it is marked stale as before (002 R9). Both paths are the server's resolved `Path(path).resolve()` strings.
- `instacad/viewer/app.js` `doWrite`: the reselect after a successful write runs only when the shown scene has the same `model_path` as the old pick (`same`).
- `tests/test_viewer_server.py`: R3.a (another model clears), R3.b (rebuild and undo of the same file keep a stale pick with the old hints), R3.c (restore of another file clears a reference pick), R3.e (upper-case path with forward slashes is the same file; Windows only).
- `e2e/select.spec.ts`: R3.a (two tabs) and R3.d (a held `/api/placement` answer while another model with a part `lid` is built).

## Verification
- Old server: R3.a and R3.c unit tests failed (pick kept); R3.b and R3.e passed (guards). R3.a e2e failed (card visible); R3.d e2e failed (`get_selection` kind "part", B's lid picked). [Test]
- Server fix only: R3.a e2e passed, R3.d still failed (the viewer reselected by name). Then the `doWrite` fix: passed. [Test]
- `uv run --no-sync pytest tests/test_viewer_server.py`: 20 passed. `npx playwright test e2e/select.spec.ts e2e/gizmo.spec.ts e2e/references.spec.ts`: 15 passed (Chromium). [Test]

Deviations: none
Worked around: R3.d needed Snap on and a two-frame wait before the drag, and a 30 s wait for the held answer (the write and B's build run inside the route handler), as the 004 gizmo test does.
Hindsight: same

## Handoff
- Branch and head: overnight/v1 c2517d0 (uncommitted)
- Done: T4, commands above
- Not done: full suites running (T5)
- Files touched: instacad/viewer_server.py, instacad/viewer/app.js, tests/test_viewer_server.py, e2e/select.spec.ts
- Next step: T5, full pytest and Playwright, then the Codex code review
- Method: agent-skills eb9be4c
