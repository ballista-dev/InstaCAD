# 031 tasks

Ordered by dependency. Check a box only after its verification has run.

- [x] **T1** Gate instrument and baseline; clean log; compact JSON text (R3, R4, R8)
  - Acceptance: `tests/test_compact.py` measures `run_model` text bytes over stdio; the base-commit numbers are in the
    spec; R3.a and R4.a pass.
  - Verify: `uv run --no-sync pytest tests/test_compact.py -k "log or serial" tests/test_mcp_session.py`
  - Files: `instacad/worker.py`, `instacad/server.py`, `tests/test_compact.py`, `tests/fixtures/log_sources.py`
- [x] **T2** `closed_hint` and its use in build, print checks and overlap warnings (R5)
  - Acceptance: R5.a–R5.d pass.
  - Verify: `uv run --no-sync pytest tests/test_compact.py -k hint tests/test_print.py tests/test_interference.py`
  - Files: `instacad/worker.py`, `tests/test_compact.py`, `tests/fixtures/edge_touch.py`
- [x] **T3** `detail` on the ten build tools; `compact()`; `problems` and `checks` from the same call (R1, R2, R3a)
  - Acceptance: R1.a–d, R2.a–b, R3a.a–c pass; existing tests that read full fields use `detail="full"`.
  - Verify: `uv run --no-sync pytest tests/test_compact.py` and the touched test files
  - Files: `instacad/server.py`, `tests/test_compact.py`, existing tests, `e2e/weight.spec.ts`, `e2e/serve.py` if needed
- [x] **T4** `check` tool and `check_all` worker op; inventory and package count (R6)
  - Acceptance: R6.a–e pass; inventory includes `check`.
  - Verify: `uv run --no-sync pytest tests/test_check.py tests/test_mcp_session.py tests/test_package.py`
  - Files: `instacad/server.py`, `instacad/worker.py`, `tests/test_check.py`, `tests/test_mcp_session.py`, `tests/test_package.py`
- [x] **T5** Skill text and tool descriptions (R7)
  - Acceptance: R7.a passes.
  - Verify: `uv run --no-sync python scripts/plugins.py build --public`; `uv run --no-sync pytest tests/test_plugins.py`
  - Files: `plugin/skills/instacad/SKILL.md`, generated plugin files, `docs/` mentions of the tools
- [x] **T6** Full suites alone, go/no-go, Codex code review, living docs
  - Verify: `uv run --no-sync pytest`; `npx playwright test` (one at a time, no edits during runs)

Report: one `build-T<n>.md` per task (provenance, changes with `path:line`, commands and results, Deviations, Worked
around, Hindsight, Handoff).

Required reviews: Codex code review of the whole change before the commit that closes 031 (two rounds at most).
