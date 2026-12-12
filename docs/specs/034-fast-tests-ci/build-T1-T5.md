# 034 build report: T1 to T5 (local part)

Agent: Claude Code (desktop app), model claude-opus-5-5 · Date: 2026-12-11 · Base: `463bc98` · Machine: the owner's
Windows 11 PC. The CI part of T5 waits for G-push.

## Changes

- `pyproject.toml`: `addopts = "--strict-markers"`, marker `fast`.
- `tests/conftest.py`: `FAST_MODULES` (six worker-free modules and `test_fast_tier.py`), `fast_required()`,
  `pytest_collection_modifyitems` (`tryfirst`), and `shim()`: a `.cmd` launcher on Windows (`%~dp0` when the script is
  next to it: cmd.exe reads the file in the OEM code page, so a non-ASCII folder name broke the first version), an
  executable `sh` script elsewhere (`shlex.join`).
- `tests/fast_required.txt`: 20 test ids (worker build, errors, timeout, crash, native output, path with spaces, OCP
  rule, spare, stdio session, viewer access and ports, stdin close, tools, skill contract, JS parity).
- `tests/test_fast_tier.py`: the required ids are collected with `-m fast`; `scripts/check_junit.py` on synthetic XML
  (ran, skipped, absent, setup error, failure, no XML).
- `tests/test_plugins.py`, `tests/test_print.py`: fake `claude`/`codex` and fake slicer through `shim()` (R6).
- `scripts/check_junit.py`: job summary (failed, 15 slowest); `--required` fails when a named test did not run.
- `.github/workflows/tests.yml`: `fast` (Ubuntu, Windows; macOS with `continue-on-error`), `full` (schedule 03:17 UTC,
  dispatch; Ubuntu, Windows); read-only, `persist-credentials: false`, `setup-uv` pinned to `36300bab…` (v10.4.2),
  Node 22, per-OS artifacts, separate concurrency groups.
- `docs/TESTING.md`, `AGENTS.md` (verification level `fast`; "Test runs" covers the fast tier).

## Verification

| Check | Result |
|---|---|
| Collection before (`b32121b`) vs after | same 533 ids plus the 034 tests; fast + not-fast = all (`--collect-only -q`, sorted diff) |
| `--strict-markers` with `@pytest.mark.fsat` | collection error "'fsat' not found in `markers`" |
| Fast tier, three timed runs (`Measure-Command`, before the review fixes) | 67.3, 72.8, 64.7 s (median 67.3 s): under the 120 s target |
| Fast tier after the review fixes, with the JUnit check | 207 passed in 51.9 s; 0 failed, 0 skipped; every required test ran |
| Full suite, alone, after all edits | 534 passed, 1 failed (26 min): `test_project_mcp_json_starts_the_server`, os error 32 (another session's `instacad-mcp.exe` holds the venv; not caused by 034) |
| Codex code review round 1 | 1 High (amendment A1), 5 Medium (4 fixed, 1 partly), Lows partly |

Deviations: the full-run dispatch on the branch is not possible before landing (amendment A1, waiting for the owner).
Worked around: none.
Hindsight: I edited test files while a full run was in progress (the review came back mid-run); that run was voided
and repeated. Review fixes wait until the suite finishes.

## Handoff
- Branch and head: main 463bc98 + uncommitted 034 change (committed next)
- Done: T1-T4; fast tier and full suite as above
- Not done: CI on `ci/034` and `main` (G-push); amendment A1 (owner); macOS result; Linux R6.a
- Files touched: pyproject.toml, tests/conftest.py, tests/fast_required.txt, tests/test_fast_tier.py, tests/test_plugins.py, tests/test_print.py, scripts/check_junit.py, .github/workflows/tests.yml, docs/TESTING.md, AGENTS.md, docs/specs/034-fast-tests-ci/*
- Next step: with G-push, push `ci/034`, read the fast jobs, push one red commit and revert, then fast-forward `main` and dispatch the full run
- Method: agent-skills eb9be4c
