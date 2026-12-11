# 031 build report: T1 to T6

Agent: Claude Code (desktop app), model claude-opus-5-5 · Date: 2026-12-11 · Base commit: `58bbb6b` (spec), work
uncommitted until the 031 commit · Machine: the owner's Windows 11 PC.

One report for the six tasks: they were built in one session, in order, each verified before the next.

## T1: gate instrument, clean log, compact JSON text (R3, R4, R8)

- `instacad/worker.py` `_fresh_logging()`, called in `main` after `_redirect_output`: root handlers removed, level
  WARNING. Cause measured: `from instacad import server` leaves the root logger at INFO with a stderr handler (the
  MCP SDK); the spawn child imports the server module again.
- `instacad/server.py` `_reply`: `json.dumps(out, separators=(",", ":"))`.
- `tests/test_compact.py::test_stdio_log_and_text`, `tests/fixtures/log_sources.py`.
- Base over stdio (scratch script, `python -m instacad.server`): 8 258 / 10 780 / 13 156 bytes; written into the spec.
- The log test fails on the base worker (`lib-info` in `log`) and passes on the new one. A first in-process version of
  the test passed on the base too (under pytest the child does not import the server), so it was removed.

## T2: located hint (R5)

- `instacad/worker.py` `closed_hint`, `closed_text`; used in `op_build` (`not_closed` on the row), `check_parts`
  (message) and `interference` (part warning).
- Fixture `tests/fixtures/edge_touch.py`: a post that touches a wall along a line (the F12 case): one solid,
  `is_manifold` false. Two fused boxes that touch along an edge stay two closed solids, so they do not reproduce it.
- `test_hint_on_build_print_and_overlap`, `test_hint_helper_open_shell_and_failure` (fresh Python).

## T3: compact build results (R1, R2, R3a)

- `instacad/server.py`: `Detail`, `_compact_part`, `problems_of`, `compact`, `_detail_error`, `_build_reply`;
  `_SCENE_CHECKS` (ContextVar) filled in `_result` for the tool's own call only; the ten build tools take `detail`.
- Older tests: `tests/conftest.py` `_full_results` (compaction off outside `test_compact`/`test_check`);
  `e2e/helpers.ts` asks build tools for `detail: "full"` unless a test sets it; two stdio calls in
  `tests/test_set_tools.py` pass `detail="full"`.

## T4: `check` tool (R6)

- `instacad/worker.py` `op_check_all`; `instacad/server.py` `check`, `_pair_parts` (shared with
  `check_interference`); "prefer check" in both old descriptions.
- Inventory `tests/test_mcp_session.py` (also read by `scripts/smoke_docker.py`), count 24 in `tests/test_package.py`.
- `tests/test_check.py` (R6.a-e).

## T5: skill (R7)

- `plugin/skills/instacad/SKILL.md`: loop step 2 (no error = built; `problems`; `detail="full"`), step 9 (`check`),
  Printing (`check`, the hint), one line for the two old tools.
- Release preparation (code review 1, finding 1): version 0.3.0 in `pyproject.toml`, `server.json`, `uv.lock`, README
  pins; `scripts/plugins.py build --public` (`.claude-plugin/`, `plugins/instacad/`). Nothing tagged or pushed.

## T6: suites, reviews, docs

| Run | Command | Result |
|---|---|---|
| pytest, full, alone | `uv run --no-sync pytest -q -p no:cacheprovider` | 526 passed, 6 failed: skill word `volume_mm3`; stdio `bbox`; public plugin copy; OCP loaded by a helper test (2 tests); os error 32 (`test_project_mcp_json_starts_the_server`) |
| Playwright, full, alone | `npx playwright test` | 117 passed (14.2 min) |
| pytest, full, alone, after fixes | same | 529 passed, 3 failed: os error 32; OCP loaded by `closed_hint` on a fake part in `test_r3b` (2 tests) |
| after the `wrapped` guard | `pytest tests/test_interference.py tests/test_compact.py tests/test_check.py tests/test_runner.py tests/test_tools.py` | 85 passed |
| plugins and package | `pytest tests/test_package.py tests/test_plugins.py` | 38 passed |
| after code review 2 fixes | `pytest tests/test_interference.py tests/test_compact.py tests/test_check.py tests/test_print.py tests/test_runner.py tests/test_tools.py tests/test_package.py tests/test_plugins.py` | 137 passed |
| go/no-go | `tests/test_compact.py::test_stdio_size_go_no_go` | 1 259 / 2 958 / 1 737 bytes = 15 % / 27 % / 13 % of base: **go** |

`test_project_mcp_json_starts_the_server`: `uv run` cannot replace `.venv\Scripts\instacad-mcp.exe`, held by a server
process started at 10:47 by another session (not by this work). Same failure and cause as the 2026-12-11 ledger; it
passed in a fresh venv then. Not rerun.

Living docs: `README.md`, `docs/MODEL_FORMAT.md`, `docs/FEATURES.md`, `docs/HOW_IT_WORKS.md`.
Reviews (private notes): spec critique, code review round 1 and round 2 with dispositions. Round 2: two Medium
findings fixed (overlap warning kept for a part that is not closed; bed warnings only when they apply), one rejected
(a raising stub of the whole hint function is not a real path: only an attribute lookup is outside its `try`).

Deviations: (1) R5.c and R5.d are tested at helper level (a failing scan returns no hint; the scan runs only for
parts that are not closed, by its call sites), not with a spy in the worker process. (2) Older tests see the full
result through a conftest switch instead of `detail="full"` on each call. (3) The skill change ships with a version
bump to 0.3.0 (release preparation), because the public plugin copy must match the source and must not reach users
before PyPI has the server that matches it.
Worked around: the locked venv (os error 32) by another session's server process: left running, test not counted.
Hindsight: build the stdio size and log tests first and run them on the base commit before any code: the first
in-process log test could not fail. And a scan that imports the CAD kernel needs a guard for shapes with no OCC
topology, because tests feed fakes to the same functions.

## Handoff
- Branch and head: main 58bbb6b + uncommitted 031 change
- Done: T1-T6; pytest full (see table); Playwright 117 passed; go/no-go met
- Not done: release 0.3.0, push and plugin install (owner: G-push, G-plugin); harness token check (R8); Playwright not rerun after the review-2 fixes (they touch only the agent reply and `check`, not the viewer path)
- Files touched: instacad/server.py, instacad/worker.py, plugin/skills/instacad/SKILL.md, plugins/instacad/*, .claude-plugin/marketplace.json, pyproject.toml, server.json, uv.lock, README.md, docs/*.md, e2e/helpers.ts, tests/*
- Next step: owner decides the 0.3.0 release (docs/RELEASING.md steps 4-9), then the harness check (R8)
- Method: agent-skills eb9be4c (`git -C <agent-skills> rev-parse --short HEAD`)
