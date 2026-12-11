# 018: Docs screenshots

**Status:** Verified (e2e), 2026-10-26: shots 19 passed, compare twice with no byte or time change; `npx playwright test` 95 passed; `uv run pytest` 398 passed; R11.a passed after `uv sync` · **Owner approval:** owner, 2026-10-26 · **Gates needed:** none
**Related:** `docs/media/README.md` (shot list), `docs/FEATURES.md` (shot IDs), `docs/research/vibe-cad-comparison.md`
(plan, accepted 2026-10-26), `docs/OWNER_QUESTIONS.md` rows of 2026-10-26 (plan, MIT). Spec 002 T5 (`e2e/serve.py`),
spec 003 (history), spec 010 R6 (token rule). Critique: `docs/review/018-spec-codex.md`.

## Why

A project website and the docs need screenshots of each viewer feature. Taken by hand, they drift from the product
and are hard to repeat. One command must make all of them from the examples, the same way each time, and a second
command must show which ones are out of date. The owner also chose the MIT license (2026-10-26). The package metadata
must say so.

## Assumptions

1. Headless Chromium on the owner's Windows machine draws the WebGL view the same way on each run. — [Prop],
   Unverified. R3.a finds out with an exact pixel compare. If it is wrong, see Open questions.
2. The baselines are valid only for one capture environment: Windows, the Chromium of Playwright 1.64.1
   (`package.json`), the vendored Inter and JetBrains Mono fonts. A change of any of them can change pixels.
3. The viewer removes the token from the address bar ([Code] `instacad/viewer/app.js:12-13`), and
   `page.screenshot` has no address bar. The live token is still in the URL that the test opens
   ([Code] `e2e/helpers.ts:50`), so a failure message or a Playwright artifact can contain it.
4. The top bar shows only the last folder name, `examples/` ([Code] `app.js:127-130`). The full model path is in the
   `title` of `#file-name` ([Code] `app.js:131`). A tooltip is not drawn in a screenshot.
5. The viewer fits the camera only for its first scene ([Code] `app.js:69`, `scene.js:250`). So each shot opens a
   new page after its build.
6. History rows show `now` for the head when it is the newest node, else the browser-local HH:MM of the server time
   ([Code] `app.js:1343-1346`, `app.js:1377`). An undo moves the head and makes no node ([Code]
   `instacad/history.py:178`, `:332`). A fork shows as "undone branch".
7. The revision text (`rev xxxxxx`, `app.js:133`) depends on the modification times of the files in `imports/`
   ([Code] `instacad/runner.py:43`, `:64`).
8. A model update shows a notice for 6 s ([Code] `app.js:141`). The pointer position shows in `#cursor`
   ([Code] `app.js:24`).
9. `render_image` returns its PNG as MCP image content. `e2e/serve.py` returns only the structured content
   ([Code] `instacad/server.py:495`, `e2e/serve.py:56-58`).
10. Hatchling 1.27.0 and later write PEP 639 `License-Expression` and `License-File` (Hatchling release history).

## Requirements

| ID | Requirement | Label | Verify at | Gate |
|---|---|---|---|---|
| R1 | One command, `npx playwright test -c playwright.shots.config.ts --update-snapshots`, writes the 15 shots of the shot list in `docs/media/README.md` (all rows except the two "by hand" rows) to `docs/media/<id>.png`. It uses the `webServer` of `playwright.config.ts` (`e2e/serve.py`) and the `call`/`viewerUrl` helpers of `e2e/helpers.ts`. The normal `npx playwright test` does not run the shots. | [Prop] | e2e | — |
| R2 | The shots config overrides the Chromium project's `use`: viewport 1600 × 1000, device scale 1, `timezoneId: 'UTC'`, `updateSnapshots: 'none'` (so a missing baseline fails and is not written). Each shot test asserts the effective viewport. | [Prop] | e2e | — |
| R3 | Compare mode (the R1 command without `--update-snapshots`) compares every shot pixel by pixel with `threshold: 0` and `maxDiffPixels: 0`, and fails with the shot ID when one differs or is missing. | [Prop] | e2e | — |
| R4 | Each shot uses a fresh temp folder `<temp>/examples/` with only its model file and the `imports/` files it needs, never a `.instacad/` folder. The copy sets the modification time of every copied file to a fixed value (2026-01-01 00:00 UTC). | [Prop] | e2e | — |
| R5 | Each shot test, in this order: builds its model with `call('run_model', ...)`; opens a new page at the viewer URL and waits for that build's generation; asserts the shown file name; sets the state of its shot list row and asserts it; moves the pointer to the fixed point (8, 8) of the top bar; blurs the focused element; waits until `#notice` is hidden (timeout 10 s) and the fonts Inter and JetBrains Mono are loaded (`document.fonts.check`); then captures its target. A failed assertion writes no file. | [Prop] | e2e | — |
| R6 | Token and path guard before each capture: the guard fails when the page text or any attribute value contains the token, or the visible text (`innerText`) contains the user's home folder path. It returns only true or false, with the fixed messages "token in page" and "home path in page". No assertion message, test title or log line contains the token. | [Prop] | e2e | — |
| R7 | After the shots run, a global teardown scans the Playwright output folder (`test-results/`, `playwright-report/` when present) for the token. If it finds the token, it deletes those files and fails the run with "token in test output". | [Prop] | e2e | — |
| R8 | History times are fixed: a `page.route` on `/api/history`, set before the page opens, rewrites each node's `time` to 2026-01-01T10:00:00Z plus one minute per node, in tree order. Nothing else in any server answer is changed. | [Prop] | e2e | — |
| R9 | The `render-image` shot is the PNG of `render_image(robot_arm.py, view="iso", size="1600x1000")`. `e2e/serve.py` `/call` also returns each image content, base64, in `images`. The test compares it with `expect(buffer).toMatchSnapshot('render-image.png')`, so update and compare modes work as for the other shots. | [Prop] | e2e | — |
| R10 | A new example, `examples/standard_parts.py`, places SG90, MG996R and NEMA17 side by side, 20 mm apart. | [Prop] | unit | — |
| R11 | `pyproject.toml`: `license = "MIT"`, `license-files = ["LICENSE"]`, build requirement `hatchling>=1.27.0`. `package.json`: `"license": "MIT"`. | [Prop] | unit | — |
| R12 | `README.md` shows `docs/media/viewer-overview.png`. `docs/media/README.md` gives each row a capture target, marks each made shot "Made" with the date, gives the two commands and the capture environment (Assumption 2). | [Prop] | — (doc check) | — |

### Acceptance

- **R1.a** Given no PNG in `docs/media/`, when the owner runs the R1 command, then the 15 files exist. A full-window
  shot is 1600 × 1000 px. A panel shot has the size of its target element.
- **R1.b** When the owner runs `npx playwright test`, then no shot test runs, and the test count is the same as
  before this spec (95 on 2026-10-24).
- **R2.a** Given one PNG deleted, when compare mode runs, then it fails for that ID and the file is still absent.
- **R3.a** Given the 15 files from R1.a, when compare mode runs twice, then both runs pass, and the SHA-256 and the
  modification time of each PNG are the same before and after each run.
- **R3.b** Given `view-cube.png` replaced by a copy with one pixel changed, when compare mode runs, then it fails and
  names `view-cube`.
- **R5.a** Given the `joints` shot with its elbow preview value changed to 0° in the test, when it runs, then it fails
  before the capture, and the SHA-256 and the modification time of `joints.png` do not change.
- **R6.a** A separate guard test puts a fixed fake token into the `title` of a hidden element and runs the guard with
  that fake token: it returns false, and the failure text is "token in page" without the fake token.
- **R7.a** A separate teardown test writes the fake token into a file in a temp output folder and runs the scan on
  that folder: the scan fails with "token in test output" and deletes the file.
- **R8.a** The `history-tree` shot: build, three `set_params` changes, `undo`, one other `set_params` change. Then
  the tree has five nodes and one fork. The rows show the real labels and authors, "undone branch" on the undone
  node, `now` on the head, and 10:00 to 10:03 on the other nodes.
- **R9.a** The bytes of `docs/media/render-image.png` equal the base64-decoded image of the `render_image` result.
- **R10.a** A new test in `tests/test_examples.py` builds `standard_parts.py` and asserts: three parts, valid and
  closed; their catalog labels are SG90, MG996R and NEMA17; their bounding boxes do not overlap.
- **R11.a** After `uv sync`, this command exits 0:
  `uv run python -c "import importlib.metadata as m, json; d = m.metadata('instacad'); assert d['License-Expression'] == 'MIT'; assert 'LICENSE' in d.get_all('License-File'); assert json.load(open('package.json'))['license'] == 'MIT'"`.

## Approach

- `playwright.shots.config.ts`: imports the e2e config, replaces `testDir` (`docs/media/shots`), `projects` (one
  Chromium project with the R2 `use`), `snapshotPathTemplate: 'docs/media/{arg}{ext}'`, `updateSnapshots: 'none'`,
  `expect.toHaveScreenshot: { threshold: 0, maxDiffPixels: 0, animations: 'disabled' }`, `globalTeardown`.
- `docs/media/shots/shots.spec.ts`: the 15 shots, driven by one table (ID, model, state function, target).
- `docs/media/shots/guard.ts`: the R4 copy, the R6 guard, the R8 route, the R7 scan. `guard.spec.ts`: R6.a, R7.a.
- `e2e/serve.py`: `images` in the `/call` answer. Test-only file.
- `examples/standard_parts.py`, `tests/test_examples.py` (list entry and the R10.a test).
- `pyproject.toml`, `uv.lock` (from `uv sync`), `package.json`, `README.md`, `docs/media/README.md`.

Alternatives rejected:

- A Python script with its own browser: a second way to start the viewer, and no compare mode.
- Masking the history times: the mask paints boxes into the docs image.
- Shots inside `e2e/`: they would make the normal test run longer and fail on each UI change.
- Replacing the `#file-name` tooltip: a tooltip is not drawn, so the path guard checks the visible text only.

## Boundaries

- **Always:** Use fresh copies (R4). Run the guard (R6) before each capture.
- **Ask first:** Add a dependency. Change any viewer file. Accept a pixel tolerance.
- **Never:** Change a server answer except the history times (R8). Write the token to a kept file. Commit a shot
  that failed its state check.

## Out of scope

- `agent-build` and `round-trip.gif` (harness, by hand).
- Dark theme, other browsers, other sizes, other machines.
- Putting the images into `docs/FEATURES.md` (the website project does this from the IDs).
- A `LICENSE` copy in the built plugin folder.

## Open questions

(none: settled 2026-10-26, see the approval record)

## Implementation notes

- Code review 1 (`docs/review/018-code-codex.md`): Playwright's image compare skips antialiasing differences even at
  `threshold: 0`. The shots therefore compare PNG bytes with the file (`guard.ts` `matchFile`), after two equal
  screenshots in a row. This meets R3 with a stricter check. `toHaveScreenshot`, `toMatchSnapshot` and
  `snapshotPathTemplate` are not used.
- `setup.ts` reads the viewer token before the tests (code review 6). Traces, screenshots and videos are off, and the
  scan deletes any zip or gzip file in the output (code review 5).

## Approval record

2026-10-26 — owner: "Approve" (the spec as critiqued). Open question: "Find the cause first": keep the exact
compare. If R3.a finds pixel noise, find the cause and ask again before any tolerance.
