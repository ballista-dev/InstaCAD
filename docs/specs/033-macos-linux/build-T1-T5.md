# 033 build report: T1 to T5 (local part)

Agent: Claude Code (desktop app), model claude-opus-5-5 · Date: 2026-12-12 · Base: `d7924a9` · Machine: the owner's
Windows 11 PC. The CI part waits for G-push; R6 waits for the owner's Mac.

## Changes

- `instacad/model.py` `resolve`: the text is read as a Windows path on every system; a drive or a root (also UNC) is
  refused; the path is one string with `\` turned into `/` (on Windows the same `Path` as before).
- `tests/test_import.py`: refused forms (7) and valid forms (4, also a `Path`), helper-level, every system.
- `tests/test_render_views.py`: the two hash tests run on Windows only (reason in the skip); a new test for every
  pinned call: keys of both forms, a decoded 800 x 600 PNG, explicit empty modifiers give the same bytes; it writes the
  PNGs when `INSTACAD_RENDER_PINS_DIR` is set.
- `tests/test_render.py`: text-pixel check per legend row and for the scale label, with a blanked-box negative case.
- `.github/workflows/tests.yml`: macOS in both matrices, the fast job required; the full job uploads the pinned PNGs.
- `instacad/printing.py`: macOS candidates also under `~/Applications` (`posixpath`); `tests/test_printing.py`.
- `README.md` (platform sentence), `pyproject.toml` (MacOS, POSIX :: Linux), `tests/test_package.py`,
  `docs/RELEASING.md` (step 9: the real-Mac check).

## Verification (Windows)

| Check | Result |
|---|---|
| New path tests, new code and old code | pass on both (Windows already read paths this way); Ubuntu and macOS show the change in CI |
| Full suite, alone, before the review fixes | 546 passed, 1 failed (27.8 min): `test_project_mcp_json_starts_the_server`, os error 32 (another session's `instacad-mcp.exe` holds the venv) |
| Affected files after the review fixes (`test_import`, `test_printing`, `test_render`, `test_render_views`, `test_package`) | 133 passed |
| Codex code review | 4 Medium (accepted; one test idea dropped as wrong), 5 Low |

R7 (the macOS install note in the README) is not written: each sentence is checked on the Mac first (R6).

## CI on `ci/033` (`b5ac5ec`, owner: "Yes, push")

| Run | Result |
|---|---|
| `tests` 49005268964 (push, fast) | Ubuntu and Windows green; macOS green on the third attempt (two attempts got no runner: "The job was not acquired by Runner of type hosted even after multiple attempts", GitHub notes macOS arm64 capacity limits) |
| `tests` 49005268543 (dispatch, full) | Windows green; Ubuntu green; macOS 544 passed, 4 skipped, 0 failed (16.4 min), on attempt 5 (attempts 1-4 got no runner) |
| R3.c, pinned renders (10 calls, artifacts of 49005268543) | pixel-identical on Windows, Ubuntu and macOS: 0 pixels differ in each of the 10 images. The byte hashes differ only in the PNG encoding, so the Windows-only byte pin is right |

Expected skips (R4): Ubuntu and macOS skip the Windows-only tests (the `.cmd` slicer shim, path alias cases, the byte pin), listed in the job summaries.

Risk for the owner: with the macOS fast job required, a GitHub macOS capacity outage (as on 2026-12-12) makes a push red until a rerun gets a runner.

Deviations: none.
Worked around: the locked venv (os error 32): left running, test not counted.
Hindsight: the label check first used a tolerance that also matched the edge colour; reading render.py's constants
before writing a pixel check would have caught it.

## Handoff
- Branch and head: main d7924a9 + uncommitted 033 change (committed next)
- Done: T1-T4; suites as above
- Not done: CI on `ci/033` (fast, full by dispatch on the branch, PNG review); landing; R6 on the Mac; R7
- Files touched: instacad/model.py, instacad/printing.py, tests/test_import.py, tests/test_printing.py, tests/test_render.py, tests/test_render_views.py, tests/test_package.py, .github/workflows/tests.yml, README.md, pyproject.toml, docs/RELEASING.md, docs/specs/033-macos-linux/*
- Next step: with G-push, push `ci/033`, dispatch the full run on it, read the three systems and the PNGs, then fast-forward `main`
- Method: agent-skills eb9be4c
