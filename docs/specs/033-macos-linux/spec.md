# 033: macOS and Linux

**Status:** Verified (unit, CI) 2026-12-12: full suite green on Windows, Ubuntu and macOS (`b5ac5ec`); pinned renders pixel-identical; R6 (real Mac) open · Critiqued (Codex: 2 High, 3 Medium, 1 Low) · Approved 2026-12-12 (owner: "Approve") · **Gates needed:** G-push (CI runs, `main`)
**Related:** overhaul plan row 033; spec 034 (the `tests` workflow: fast tier on three systems, full suite nightly);
owner answer 2026-10-23 ("Windows and macOS. Linux is not tested."); 008 (slicer launch); 006 (import paths); 019
(render pins).

## Why

InstaCAD is published on PyPI and the plugin marketplaces, but the README says "Tested on Windows. macOS and Linux
are not tested yet." The target user is a student, and students use Macs (overhaul plan, section 5.1). Spec 034 gave
the first evidence from other systems: the fast tier passes on Ubuntu and macOS, and the full suite on Ubuntu has
three failures. The full suite has never run on macOS. This spec makes macOS a tested platform and Linux a
best-effort one, fixes what the runs show, and says so in the README and the package metadata.

## Measured today

| Run (`tests` workflow, `main`) | Result |
|---|---|
| Fast tier, Ubuntu / macOS / Windows (`bf5c7b7`) | green on all three; Ubuntu and macOS skip one Windows-only test |
| Full suite, Windows (`bf5c7b7`, run 48937793263) | 535 passed |
| Full suite, Ubuntu (same run) | 530 passed, 3 failed, 2 skipped |
| Full suite, macOS | never run |

The three Ubuntu failures:

1. `tests/test_import.py::test_r4a_helpers`: `mesh("C:/x.stl")` gives the "must resolve inside imports" error, not
   "must be relative". Cause [Code]: `instacad/model.py:48` checks `p.is_absolute() or p.drive or p.root` with the
   local path rules; on Linux `C:/x.stl` has no drive, so it counts as relative. Still a `path` error (nothing is
   read), but a model written on Windows gets a different message on Linux.
2. and 3. `tests/test_render_views.py::test_r10a_old_calls_keep_their_bytes_and_keys` and
   `::test_r10a_empty_new_arguments_keep_the_old_path`: they compare the SHA-256 of the PNG bytes with
   `tests/fixtures/render_hashes.json`, recorded on Windows with the code before spec 019. The cause of the byte
   difference on Linux is **Unverified** (candidates: OpenCascade tessellation, Pillow's default font, numpy
   rounding).

Platform branches in the product [Code]: Win32 std handles in the worker (`instacad/worker.py:26-43`), exclusive
port bind on Windows (`instacad/viewer_server.py:508`), mapped network drives (`instacad/server.py:910`), slicer
paths and launch (`instacad/printing.py:152-239`: macOS `.app` bundles and `open -a`, Linux `xdg-open`).

## Assumptions

1. GitHub's `macos-latest` runner is close enough to a student's Mac for the unit suite. It is not for the first run
   (the client finding `uvx`, the first download, the viewer in a browser, a real slicer): that needs a real Mac (R6).
2. The renderer may give different bytes on different systems while the image is the same to the eye. Found wrong if
   a Linux or macOS image, looked at, shows a defect.
3. A model file should open the same way on every system (a student writes it on a Mac, a friend opens it on
   Windows). So a path that is only valid on one system is refused on all.

## Requirements

| ID | Requirement | Label | Verify at | Gate |
|---|---|---|---|---|
| R1 | The full suite runs in the `tests` workflow on macOS too (nightly and on dispatch), and the macOS fast job is required (no `continue-on-error`) | [Prop] | CI | G-push |
| R2 | Helper paths are portable: a backslash is a separator on every system (as on Windows today), and a Windows drive (`C:/x.stl`, `C:x.stl`, `C:\x.stl`), a leading `/` or `\`, or a UNC path is refused with "must be relative" on every system, before the path is resolved; the resolved check of spec 006 stays. Valid paths (`imports/a.step`, `imports\a.step`, also given as a `Path`) work on every system; Windows behaviour does not change | [Prop] | unit | — |
| R3 | Render pin (spec 019 R10.a): the byte hashes stay and run on Windows. On every system, for every pinned call: the result keys equal the fixture keys, the PNG decodes at the expected size, and the call with explicit empty modifiers gives the same bytes as the call without them (same system). A new content check fails when the scale label or the legend text is not drawn (text-coloured pixels in the label box) | [Prop] | unit, CI | — |
| R4 | Every failure of the macOS and Ubuntu full runs is fixed (product or test) or written in the build report with its cause and the owner's decision; none is skipped silently. The expected skips are listed | [Prop] | CI | — |
| R5 | `README.md` states the evidence: "Tested on Windows. macOS and Ubuntu run the full test suite in CI" until R6 passes, then "Tested on Windows and macOS". Linux is best effort. `pyproject.toml` classifiers add `Operating System :: MacOS` and `Operating System :: POSIX :: Linux` | [Prop] | unit (`tests/test_package.py`) | — |
| R6 | Real-Mac release check (a step in `docs/RELEASING.md` from now on): with an empty uv cache, the README's pinned `uvx --python 3.12 --from instacad==<version> instacad-mcp --version`; the Claude Code or Codex plugin from the marketplace; one `run_model`; the model visible at the returned viewer URL and one pick read back with `get_selection`; `send_to_slicer` with a named slicer if one is installed. Recorded: macOS version, chip, client, browser, the times to version, to MCP connected, to the model shown; how the slicer was found (detected, `printer.json`, or the default app) | [Prop] | harness | — |
| R7 | README "Install" gets a macOS note: where `uvx` lives and what to do when a desktop client cannot find it, that the first start downloads the CAD kernel (minutes), and `doctor` for a missing viewer URL. Each sentence is checked in R6 before it is published; until then it is marked in this spec as **Unverified** | [Prop] | harness | — |
| R8 | macOS slicer detection also looks in `~/Applications` (the same four apps) | [Prop] | unit | — |

### Acceptance

- **R1.a** A dispatch of the full run gives three jobs; each reaches pytest and uploads its XML.
- **R1.b** The workflow file has no `continue-on-error` on the fast job.
- **R2.a** A unit test of the helper path check (no build) refuses `C:/x.stl`, `C:x.stl`, `C:\x.stl`, `/x.stl`,
  `\x.stl` and `\\server\share\x.stl` with code `path` and "relative" on every system, and accepts
  `imports/a.step` (string and `Path`) and `imports\a.step` on every system. `tests/test_import.py::test_r4a_helpers`
  passes on Ubuntu and macOS.
- **R3.a** On Windows the two hash tests pass unchanged. On every system the new tests check keys, size and the
  empty-modifier equality for every pinned call.
- **R3.b** The content check fails on an image whose label box is blanked (test on a doctored PNG) and passes on the
  real render on every system.
- **R3.c** Once, on the branch: the Linux and macOS PNGs of all pinned calls are uploaded as an artifact; the build
  report says what was seen, side by side with the Windows render of the same calls.
- **R4.a** The build report lists each full-run failure and expected skip per system.
- **R5.a** `tests/test_package.py` asserts the two classifiers; the README sentence matches the R6 state.
- **R6.a** With the owner's Mac: each step and time recorded [Live]; a failure is a finding for this spec. Without a
  Mac: R6 stays open, R5 keeps the "CI" wording, and the release check is written but not run.
- **R8.a** `known_slicer_paths(platform="darwin")` lists `/Applications/...` and `~/Applications/...` for each app.

## Approach

- `.github/workflows/tests.yml`: `full` matrix gets `macos-latest`; the `fast` matrix drops the `experimental` entry.
- `instacad/model.py`: before the resolve, read the text as `PureWindowsPath` (both slashes are separators): a
  drive or a root is refused; the parts are then joined with `/`. On Windows this is what happens today.
- `tests/test_render_views.py`: hash tests Windows-only; new tests for keys, size, empty-modifier equality on every
  system; a label-pixel check in `tests/test_render.py`; a branch-only CI step that uploads the pinned PNGs.
- `instacad/printing.py`: `_MAC_SLICERS` also under `~/Applications`.
- `README.md` (R5, R7), `pyproject.toml`, `tests/test_package.py`, `docs/RELEASING.md` (R6 as a release step).
- Landing: push `ci/033`, dispatch the full run on that branch (the workflow is on `main` now, so a dispatch can name
  the branch), fix, then fast-forward `main`.

Rejected: per-system hash files (they would need the code from before spec 019 on each system, and would pin noise); a
pixel tolerance against a stored Windows PNG (a new instrument with no measured resolution); Linux as supported (owner
2026-10-23); checking the exit status of `open` for the slicer message (out of scope; R6 records what the student
sees).

### Prior art

No design choice beyond the test and path rules above. The CI matrix follows spec 034 (GitHub Docs, read
2026-12-11). Python's `pathlib.PureWindowsPath` gives the drive of a Windows path on any system (Python docs,
`pathlib`, **Unverified**: not read in this session; T2's test is the check).

## Boundaries

- **Always:** the Windows suite stays green; the Windows render pin keeps its bytes.
- **Ask first:** dropping or loosening any other test to make macOS or Linux pass; a fix larger than the failing
  behaviour; anything that changes what Windows users get.
- **Never:** skip a failing macOS test without the owner's decision in the build report.

## Out of scope

- Playwright (viewer e2e) in CI. Apple notarisation or a Mac app. Linux desktop integration beyond `xdg-open`.

## Open questions

- Settled 2026-12-12: the owner has a 2019 Mac (expected Intel, x86_64: the CI runners are Apple silicon, so it
  covers the other architecture). The kernel wheel needs macOS 11 or newer. R6 runs on it.

## Go/no-go

`Go/no-go:` the full suite passes in the `tests` workflow on Windows, macOS and Ubuntu on the candidate branch's
commit before `main` moves, with the required tests run and the expected skips listed (R4). The README says "tested
on macOS" only after R6 passes on a real Mac; until then it says "macOS runs the full suite in CI".

## Verification plan

| Level | Command or check | Covers |
|---|---|---|
| unit | `uv run --no-sync pytest -m fast`; `uv run --no-sync pytest` (alone) on Windows | R2, R3, R5, R8 |
| CI | `tests` on `ci/033`: fast on three systems; full by dispatch on the branch (three systems); the PNG artifact once | R1, R3, R4 |
| harness | a real Mac, by or with the owner (release check) | R6, R7 |

## Approval record

2026-12-12 — the owner approved the spec as critiqued ("Approve"); R6 on the owner's 2019 Mac. G-push for `ci/033`
and `main` is asked separately.
