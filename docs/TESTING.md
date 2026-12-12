# How InstaCAD is tested

This page lists the test levels, what each suite covers and how to run it. It is the source for the "how we test"
part of a project website.

## Latest full runs

| Level | Command | Result | Date and record |
|---|---|---|---|
| unit | `uv run --no-sync pytest -q` | 529 passed, 3 failed (29.5 min). Two failures (a test's fake part made the new hint import OpenCascade in the test process) fixed after; the affected files then 137 passed. One is `test_project_mcp_json_starts_the_server`: another session's `instacad-mcp.exe` locked the venv (os error 32) | 2026-12-11, spec 031 build report |
| e2e | `npx playwright test` | 117 passed (14.2 min), Chromium | 2026-12-11, spec 031 build report |
| docs shots | `npx playwright test -c playwright.shots.config.ts` | 19 passed (1.4 min), twice, no file changed | 2026-10-26, `docs/ledger/2026-10-25-session1.md` |
| docker (spec 050) | GitHub Actions `docker` workflow: builds the `Dockerfile`, then `scripts/smoke_docker.py` runs it offline (discovery calls, a `run_model` build, temp dir, `docker diff`). The image is for Glama's checks, not a user install route | see the workflow runs | — |
| harness | The plugin in a real Claude Code and Codex session | Specs 001, 009, 010 verified | `docs/specs/README.md` |

Update this table after each full run. Copy the numbers from the ledger. Do not round them.

## Fast tier and CI (spec 034)

- **Fast tier:** `uv run pytest -m fast` (with a synced venv: `uv run --no-sync pytest -m fast`). 205 tests in about
  70 s on the owner's Windows PC (three runs 2026-12-11: 67.3, 72.8, 64.7 s). It is every test of the modules that
  start no worker process, plus the tests named in `tests/fast_required.txt`: the worker, a stdio MCP session, the
  viewer server and the skill contract, where Windows, Linux and macOS differ. `tests/test_fast_tier.py` checks that
  every named test exists and is in the tier.
- **CI, workflow `tests`:** the fast tier on every push and pull request, on Ubuntu, Windows and macOS (macOS may fail
  until spec 033). A step reads the JUnit XML and fails the job when a named test did not run or was skipped. The
  full suite runs every night (03:17 UTC) and on demand on Ubuntu and Windows; each job uploads its JUnit XML and
  writes the failed and slowest tests to the job summary.
- The `docker` workflow (spec 050) is separate: it checks the image Glama builds.

## Three levels

1. **unit** (`uv run pytest`): the Python kernel, the MCP tools through real MCP stdio sessions, and the viewer HTTP
   server. No browser.
2. **e2e** (`npx playwright test`): the viewer in headless Chromium against a real server. `e2e/serve.py` is the
   only MCP client of the server under test. It has a test-only control port to build models and read state.
3. **harness**: the installed plugin in a real Claude Code or Codex session, checked by the agent or the owner. A
   passing tool call does not prove that the viewer opened in the harness. That is recorded as [Live] evidence.

## What the suites cover

### Python (`tests/`)

| Area | Files |
|---|---|
| Worker process: build, timeout, crash, print flood, spare process, server never imports OpenCascade | `test_runner.py` |
| Revision, `expect_revision`, writes to literal blocks | `test_set_tools.py`, `test_rewrite.py`, `test_params.py`, `test_placements.py` |
| History: snapshots, outside edits, write order, lock, undo/redo/restore | `test_history.py`, `test_history_mcp.py` |
| MCP tools in a real stdio session | `test_mcp_session.py`, `test_tools.py` |
| Viewer server: access control, ports, events, selection, routes | `test_viewer_server.py` |
| Joints and their math | `test_joints.py`, `test_joints_math.py` |
| Import (STEP, STL) | `test_import.py` |
| Standard parts | `test_standard.py`, `test_parts.py` |
| Print checks and slicer | `test_print.py`, `test_printing.py` |
| Render images: views, directions, see-through, highlight, styles | `test_render.py`, `test_render_views.py` |
| Weight, BOM, exploded view | `test_weight.py`, `test_bom.py`, `test_explode.py` |
| Example models build | `test_examples.py` |
| Plugin build, install, update, restore | `test_plugins.py` |

### Browser (`e2e/`)

| Area | Files |
|---|---|
| Scene load, live rebuild, failed build banner | `smoke.spec.ts`, `scene.spec.ts` |
| Pick part, face, edge; stale selection | `select.spec.ts` |
| Params panel, 409 on old state | `params.spec.ts` |
| Move, rotate, scale gizmo | `gizmo.spec.ts` |
| Joints and pose preview | `joints.spec.ts` |
| History tree, keyboard undo and redo | `history.spec.ts` |
| References (imported STL) | `references.spec.ts` |
| Print checks, send to slicer | `print.spec.ts`, `tier2.spec.ts` |
| Weight, BOM, explode | `weight.spec.ts`, `bom.spec.ts`, `explode.spec.ts` |
| Layout, resizable panels, view presets | `layout.spec.ts`, `panels.spec.ts`, `view.spec.ts` |
| View cube, fullscreen | `viewcube.spec.ts`, `fullscreen.spec.ts` |
| Accessibility (roles, focus, keys) | `a11y.spec.ts` |

## Concurrent edits and failure recovery

These tests show that the agent and the viewer can change one model at the same time without loss. Details:
[`HOW_IT_WORKS.md`](HOW_IT_WORKS.md).

- An old revision or generation fails and writes nothing: `tests/test_set_tools.py`, `e2e/params.spec.ts` "R11.a",
  `e2e/joints.spec.ts` "R9.a", `e2e/print.spec.ts` "R4.a", `e2e/tier2.spec.ts` "R12.a".
- A change during a write stops the write: `tests/test_history.py::test_r6_change_while_temp_file_is_written`.
- Two calls on one model run one at a time: `tests/test_history.py::test_model_lock_serializes_same_model`.
- A crash or hang in model code stops only the worker: `tests/test_runner.py::test_worker_death`,
  `test_timeout_then_next_call_works`.
- A failed build keeps the last good scene: `e2e/scene.spec.ts` "R14.a".

## Docs screenshots

`npx playwright test -c playwright.shots.config.ts` checks the 15 docs screenshots against the viewer, pixel by
pixel (spec 018). It also checks that no shot shows the viewer token or a home folder path, and that no test output
file contains a token. Details: [`media/README.md`](media/README.md).

## How a change is verified

Each spec has a Verification section with a level per requirement. A spec is "Verified" only when its checks pass at
that level. The record of each run is in the ledger and the Codex reviews are in the review dir; both are private notes (see `AGENTS.md`). The
workflow is in [`../CONTRIBUTING.md`](../CONTRIBUTING.md).

## Run the tests

```sh
uv sync
uv run pytest -m fast             # the fast tier, about 70 s
uv run pytest                     # the full suite, about 30 min on the owner's Windows machine
npm ci
npx playwright install chromium
npx playwright test               # about 10 min
npx playwright test e2e/viewcube.spec.ts   # one file
```

**CAUTION:** Close other InstaCAD sessions before `uv sync`. A running `instacad-mcp` process locks the virtual
environment on Windows.
