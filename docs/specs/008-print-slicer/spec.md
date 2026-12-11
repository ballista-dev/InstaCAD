# 008: Print checks and send to slicer

**Status:** Verified (e2e) · **Owner approval:** delegated to Fable (2026-10-23), owner reviews in the morning · **Gates needed:** none
**Related:** spec 001 (`export`, `valid`, `closed`), 002 (viewer, Send to slicer button), 007 (standard parts are not
printed), the approved mock `docs/mockups/v1/project/Main.dc.html` (Print checks in the Params tab, the Checks tab,
the Send to slicer button), `docs/OWNER_QUESTIONS.md` row "Print help in v1?" (basic checks: valid closed solid, fits
the printer bed, sizes; and send to slicer: export 3MF and open it in the slicer; not in v1: fit and clearance
checks, overhang and thin-wall warnings). Critique: `docs/review/008-spec-codex.md`.

## Why

The owner prints the parts. Before printing, the owner and the agent need to know that each part is a valid closed
solid and fits the bed. Then one click should open the parts in the owner's slicer, without manual export and file
browsing.

## Assumptions

1. The owner's slicer opens a `.3mf` file given as its first command-line argument. — True for Bambu Studio,
   OrcaSlicer, PrusaSlicer and Cura (from their documented command lines; **Unverified** on this machine). When no
   slicer is found, the server opens the file with the operating system's default app for `.3mf`.
2. No slicer is installed on the dev machine, or it must not open during tests. — Tests use a fake slicer (a small
   Python script that writes its arguments to a file).

## Printer settings

`<model dir>/.instacad/printer.json` (optional): `{"bed": [256, 256, 256], "slicer": "<path>"}`. `bed`: three finite
numbers from 10 to 2000 mm. `slicer`: a path string. Other keys are kept when the file is written. A file that does
not parse or has a bad value gives a warning with the file name, and the checks use the defaults and say so. Writes
are atomic. Defaults: bed 256 × 256 × 256 mm, slicer auto-detect. The environment variable `INSTACAD_SLICER`
overrides the slicer path (tests use it).

## Mock regions

| Mock region | This spec |
|---|---|
| Params tab: Print checks section (3 lines with a status icon) | Built |
| Right: Checks tab: one row per part with each check, the bed size, and an Edit bed button | Built |
| Top bar: Send to slicer | Built |
| Top bar: Export ▾ | Built in 002 if 002 built its Tier 2; otherwise built here (Tier 2, the same pattern as `POST /api/slicer`) |

## Requirements

| ID | Requirement | Label | Verify at | Gate |
|---|---|---|---|---|
| R1 | MCP tool `check_printable(path, params?, part?, bed?)` checks the parts **in the zero pose** (the pose they are printed in: placements apply, joints do not). Per part: `printed` (false for standard parts, 007), `valid`, `closed`, `solids`, `size` (bbox), `volume`, `fits_bed`, and an overall `ok`: true when every printed part is `valid`, `closed`, and `fits_bed` is `yes` or `rotated` (a `rotated` part shows the warn icon in the Params tab line). With no printed parts, `ok` is true with the message "nothing to print". `fits_bed`: position is ignored; `yes` when the bbox fits the bed as it is, `rotated` when one of the 6 axis-aligned orientations of the bbox fits (tolerance 0.01 mm), else `no`. Messages say what failed in plain words. Standard parts are listed and skipped. | [Prop] | unit | — |
| R2 | MCP tool `send_to_slicer(path, params?, parts?, expect_revision?)`. `parts`: an unknown name gives `part`; a standard part in the list gives `params`; no printed parts at all gives `params` ("nothing to print"). One worker call builds once, checks, and exports the printed parts to one 3MF (each part its own object, in the zero pose, each moved so its lowest point is at Z = 0; XY placements are kept, so the result message says to use the slicer's arrange) at `<model dir>/exports/<model name>.3mf`. It replaces only that one file, through a temporary name and a rename (001 R5), so a failed export keeps the old file. The slicer starts only after the file is complete. The result has the file path, the slicer (path or "default app"), the check results as warnings, and a separate `error` for a build, export or launch failure. | [Prop] | unit | — |
| R3 | Slicer resolution, in order: `INSTACAD_SLICER`, `printer.json` `slicer`, known install paths (Windows: Bambu Studio, OrcaSlicer, PrusaSlicer, UltiMaker Cura under Program Files; macOS: the same apps in `/Applications`, started with `open -a <app> <file>`), then the default app (`os.startfile` on Windows, `open <file>` on macOS). A set source that does not exist is skipped with a warning in the result, and the next one is tried. The program starts with an argument list (no shell), detached, with stdin, stdout and stderr on the null device, so it can never write into the MCP stream. A launch error is the code `export` with the reason. | [Prop] | unit | — |
| R4 | Viewer: the Params tab Print checks section shows three lines (valid closed solids; fits the bed, with the bed size; standard parts not printed) with a pass or warn icon and text. The Checks tab shows each part's row. "Edit bed" shows three labeled number inputs. Save sends `POST /api/printer {bed, generation}` (002 access control, generation checked, only `bed` can be set from the browser, bad values show an `aria-live` error). Send to slicer sends `POST /api/slicer {generation}`. The server uses the shown scene's path, params and revision as `expect_revision` (a changed file gives `stale_revision`, and nothing starts). | [Prop] | e2e | — |
| R5 | Checks travel with the scene: the worker runs them in the same call that builds the scene, so they are part of the published scene (002 R4). A bed change runs the build again and publishes a new scene (a new generation), so every page gets the new checks through the 002 rule. | [Prop] | unit | — |
| R6 | Accessibility: Edit bed, its inputs and Send to slicer work with the keyboard. Focus goes back to Edit bed after Save. Results and errors are announced (`aria-live`). | [Prop] | e2e | — |

### Tiers

- **Tier 1:** R1, R2, R3, R5, and the three Print checks lines of R4. Verified needs Tier 1 only.
- **Tier 2 (build last):** the Checks tab, Edit bed and `POST /api/printer`, the Send to slicer button, R6. A Tier 2
  control that is not built stays shown and disabled, with a reason in the mock compare.

### Acceptance

- **R1.a** Given `bracket.py`, then both parts are `valid`, `closed`, `fits_bed: yes`, and `ok` is true. With a bed of
  256 × 256 × 256: a 300 × 10 × 200 part gives `no` (300 is longer than every bed side), and a part of exactly 256 ×
  256 × 256 gives `yes`. With a bed of 256 × 256 × 310: a 300 × 10 × 10 part gives `rotated` (300 fits along Z).
- **R1.b** The `closed` check: a unit test of the worker's check function on a shell with one face missing (a fixture
  built in the worker) gives `closed: false`. Through the tool, such a part is stopped earlier by 001 (`bad_result`),
  and the test checks that too.
- **R1.c** Given `robot_arm.py` with the shoulder at 60, then the two servos are listed with `printed: false`, and the
  sizes are those of the zero pose.
- **R2.a** Given `INSTACAD_SLICER` set to a fake slicer at a path with a space and a non-ASCII character, when
  `send_to_slicer` runs on `robot_arm.py`, then the 3MF exists, it reads back with one object per printed part and
  none for the servos, each object's lowest Z is 0, and the fake slicer got the file path. The fake slicer prints 1
  MB to stdout and stderr, and the next MCP call works.
- **R2.b** Given an existing 3MF and a model whose export fails, then the old file is unchanged, and the fake slicer
  was not started. Given `parts=["servo1"]` (a standard part), then `params`.
- **R3.a** In a patched environment: given `INSTACAD_SLICER` pointing to a missing file and a `printer.json` slicer
  that exists, then the `printer.json` slicer is used, with a warning. Given nothing set and no known slicer, then the
  default app is used (the call is patched, so nothing opens).
- **R4.a** Given the viewer with the fake slicer, when the test clicks Send to slicer, then the page shows the 3MF
  path, and the fake slicer got it. Given the file was edited after the scene was shown, then `stale_revision`, and
  the fake slicer was not started. Given Edit bed to 180 × 180 × 180, then `printer.json` has it (other keys kept), a
  new scene is published, and the checks show 180.
- **R6.a** Keyboard only: the test opens Edit bed, types the sizes, saves, and starts Send to slicer.

## Approach

- `instacad/worker.py`: a `check` step (validity, closed, bbox, the 90° rotations); a `3mf_bundle` export with
  `Mesher` (one object per part).
- `instacad/printing.py` (server side, no OCP): settings, slicer detection and the detached start.
- `instacad/server.py`: `check_printable`, `send_to_slicer`. `viewer_server.py`: `POST /api/printer`,
  `POST /api/slicer`.
- Viewer: Print checks section, Checks tab, Send to slicer.
- **Rejected:** a slicer's own API or CLI slicing (different per slicer, and the owner asked only to open the file);
  auto-arranging the parts on the bed (every slicer does this).

## Boundaries

- **Always:** a fake slicer in tests; start the slicer detached.
- **Ask first:** writing settings outside the model folder.
- **Never:** start a real slicer during tests; upload a file to a printer or a cloud service.

## Out of scope

- Fit and clearance checks, overhang and thin-wall warnings (owner: not in v1). Print orientation advice beyond
  "fits when rotated".

## Open questions

- None.

## Approval record

**2026-10-23 — Approved (delegated: Fable, 2026-10-23).** Verdict: APPROVE WITH CHANGES. Required changes, all applied:

1. R1: no `joints` argument (the checks use the zero pose), and a definition of `ok`.
2. Tiers: the Checks tab, Edit bed, the Send to slicer button and R6 are Tier 2.
3. The Export ▾ row in the mock-region table.

Non-binding notes taken: the bed-change rebuild shows the update notice (acceptable); the result message says to use
the slicer's arrange.
