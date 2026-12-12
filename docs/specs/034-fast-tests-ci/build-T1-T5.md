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

## CI (after G-push, 2026-12-12 UTC)

| Run | Result |
|---|---|
| `tests` 48927542491, push `ci/034` at `58a86a5` | fast: Ubuntu 206 passed, 1 skipped (37 s); macOS 206 passed, 1 skipped (54 s); Windows 207 passed (45 s); every required test ran (check step) |
| `tests` 48927768472, red commit `c2cf404` | cancelled by the next push (R3.b) |
| `tests` 48927794671, `f40b4e1` (red on purpose) | failure; summary lists `tests/test_fast_tier.py::test_ci_red_on_purpose`; three XML artifacts. Branch reset to `58a86a5` after |
| `main` fast-forwarded to `58a86a5` | `docker` 48927983278 success; `tests` 48927983296 success |
| `tests` 48927989418, dispatch on `main` (full) | both jobs reached pytest and uploaded XML. Windows: 533 passed, 2 failed (14.8 min); Ubuntu: 530 passed, 3 failed, 2 skipped (12.1 min) |

Full-run failures, sorted (R4):
- Fixture, Windows checkout line endings (inferred: the runner converts LF to CRLF): `test_set_tools.py::test_r3a_set_placement_adds_merges_and_removes`, `test_mass_properties.py::test_r5a_old_revisions_stay`. Fix: `git config --global core.autocrlf false` before checkout (needs a push: owner).
- Product or test platform rules, for 033 (Linux): `test_import.py::test_r4a_helpers` (a `C:/x.stl` path), `test_render_views.py::test_r10a_old_calls_keep_their_bytes_and_keys`, `test_render_views.py::test_r10a_empty_new_arguments_keep_the_old_path` (image hashes saved from Windows).

After the line-ending fix (`bf5c7b7`, owner: "Yes, push"): `tests` 48937791138 (push) fast green on three systems;
`tests` 48937793263 (full, dispatch): Windows 535 passed (15.4 min); Ubuntu the same three failures for 033.

Deviations: the full-run dispatch on the branch is not possible before landing (amendment A1, waiting for the owner).
Worked around: none.
Hindsight: I edited test files while a full run was in progress (the review came back mid-run); that run was voided
and repeated. Review fixes wait until the suite finishes.

## Handoff
- Branch and head: main 463bc98 + uncommitted 034 change (committed next)
- Done: T1-T4; fast tier and full suite as above
- Not done: the Windows checkout line-ending fix (needs a push); the three Linux failures (033)
- Files touched: pyproject.toml, tests/conftest.py, tests/fast_required.txt, tests/test_fast_tier.py, tests/test_plugins.py, tests/test_print.py, scripts/check_junit.py, .github/workflows/tests.yml, docs/TESTING.md, AGENTS.md, docs/specs/034-fast-tests-ci/*
- Next step: owner decides the autocrlf fix push; then 033 starts from the Linux failures and macOS being green
- Method: agent-skills eb9be4c
