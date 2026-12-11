# 030: Dogfood bug fixes (bought parts in print, stale pick from another model, 16 colours)

**Status:** Verified (unit, e2e, harness), 2026-12-11: `uv run --no-sync pytest` 508 passed; `npx playwright test` see the ledger `docs/ledger/2026-12-11-session1.md`; harness R5 [Live] 2026-12-11 in the Codex desktop app (build-T6). Review: `docs/review/030-impl-codex.md` (2 rounds) · **Owner approval:** 2026-12-10, the owner ("Approve 030"); overhaul plan row 030 approved
the same day · **Gates needed:** none (G-plugin only if R4 shows the Codex app runs an old copy)
**Related:** overhaul proposal `docs/research/overhaul-2026-12/PROPOSAL.md` (plan row 030), friction log F3, F14,
F15 (`docs/research/overhaul-2026-12/friction-log.md`), specs 002 R9, 006, 007 R4/R7, 008 R1–R5, 010, 012 R3–R7.
Critique: `docs/review/030-spec-codex.md`.

## Why

The dogfood run found three bugs that make a casual user stop trusting what InstaCAD says. A part that the model
marks as bought (`PART_INFO` `kind: "bought"`, for example a battery or a motor) is checked as printed and sent to the
slicer. After the agent switches to another model, the viewer still shows a pick from the old model, with a part name
that the new model does not have. Part colours repeat after 8 parts, so in a 14-part car a servo has the same colour as
the chassis. The owner also asked (2026-12-10) that the live check runs in the Codex desktop app on this PC, because
that is where the target user works.

## Assumptions

1. The InstaCAD plugin in Codex starts the server from this repo: its cached `.mcp.json`
   (`~/.codex/plugins/cache/instacad-local/instacad/0.1.6/.mcp.json`, read 2026-12-10) runs
   `uv run --directory %USERPROFILE%\Documents\Projects\InstaCAD instacad-mcp`. So a change to `instacad/*.py` or
   `instacad/viewer/*` reaches the Codex app at the next server start (a new Codex task) without a plugin update.
   This is the configured command only; R4 records which server answered (its `doctor` result).
2. The Codex desktop app is the Store package `OpenAI.Codex` 26.1201.5006.0, shown as "ChatGPT" in the Start menu
   (its executable is `app/ChatGPT.exe`). Computer use got `full` tier access to it on 2026-12-10 [Live]. Its sessions
   are written to `~/.codex/sessions/YYYY/MM/DD/rollout-*.jsonl` with `"originator":"Codex Desktop"` [Live, 4 such
   files among the last 40]. If a later app version changes either, R4 falls back to the owner's eyes and screenshots.
3. `kind` in `PART_INFO` is `printed` or `bought` (`instacad/params.py:188`), and `part_masses` already decides with
   `kind = i.get("kind") or ("bought" if n in standard else "printed")` [Code] `instacad/worker.py:223`. The print
   code takes the same rule. This narrows the blanket "standard parts are not printed" wording of 007 R7 and 008
   R1–R2: a standard part that `PART_INFO` marks `printed` is printed. 007 R4's catalog marker and 012's mass rules
   (a printed SG90 keeps its catalog mass) do not change.

## Requirements

| ID | Requirement | Label | Verify at | Gate |
|---|---|---|---|---|
| R1 | The print checks (`check_printable`, and the checks that travel with a build to the viewer, 008 R5) and `send_to_slicer` decide printed or bought with one rule, the one in `part_masses`: the `PART_INFO` kind if it is given, else bought for a standard part, else printed. A bought part is listed with `printed: false`, plus `standard` when it is a catalog part; it is not in the validity or bed-fit warnings or in `ok`. `send_to_slicer` with no `parts` sends exactly the printed parts. `send_to_slicer` with a bought part in `parts` fails with a `params` error that names the part and says it is bought; nothing is written and no slicer starts. When every part is bought, `check_printable` answers as it does today for "nothing to print" and `send_to_slicer` fails with "nothing to print: every part is bought". References stay outside the print rows, the slicer and the BOM (006). The tool help of `check_printable` and `send_to_slicer` and `docs/MODEL_FORMAT.md` say "bought parts" where they say "standard parts" today. | [Prop] | unit, e2e | — |
| R2 | The viewer tells a bought part from a catalog part: the Checks rows and the print summary say "Bought part, not printed" for a bought part that is not a catalog part, and keep "Standard part (<name>), not printed" for a catalog part. When nothing is printed, the Send to slicer button is off with the reason "Nothing to print: every part is bought". | [Prop] | e2e | — |
| R3 | When a new scene is published for a different model file (compared as resolved paths, the same way the server resolves `path` today) than the one the current pick came from, the pick is cleared: `get_selection` returns `{kind: null}` and every connected viewer tab hides the selection card and the highlight. A publish of the same file (a rebuild, a viewer write, or a history move on that file) keeps 002 R9: the pick stays, marked stale. 002 R9 is narrowed to "the same model file". After a viewer write, the page reselects the old part or reference only when the new scene is for the same model file as the pick. | [Prop] | unit, e2e | — |
| R4 | Parts get distinct colours up to at least 16 parts, in the viewer and in `render_image` (one palette, `instacad/render.py`). The first 8 colours keep their exact RGB values (listed in R4.b). Each new colour (index 8–15) meets the Go/no-go distance to every other palette colour and to the overlay colours: the viewer pick orange `#f08c3a`, pick purple `#7c3aed`, pick line `#c2410c`, reference gray, and `#ff00ff` (render highlight and viewer overlap). A model with 9 or more parts gets new colours from the 9th part on; that change to existing pictures is intended. | [Prop] | unit, e2e | — |
| R5 | Live check in the Codex desktop app on this PC (owner request 2026-12-10), with the fixture and steps in Acceptance R5. | [Prop] | harness | — |

### Acceptance

One unit fixture, `tests/fixtures/bought_mix.py`: `body` (a printed box), `battery` (a plain box larger than the
bed, `PART_INFO` `kind: "bought"`), `motor` (a plain cylinder, `kind: "bought"`), `servo_a` (SG90, `PART_INFO`
`kind: "printed"`), `servo_b` (SG90, no `PART_INFO`), and a display reference.

- **R1.a** Given `bought_mix.py` and a bed, when `check_printable` runs, then `battery`, `motor` and `servo_b` have
  `printed: false`; `servo_b` has `standard`, `battery` and `motor` do not; the battery's bed size is not a warning
  and does not make `ok` false; `body` and `servo_a` are checked as printed; the reference is not a row.
- **R1.b** Given the same model and a fake slicer (`INSTACAD_SLICER`, as `test_r2a` does today), when `send_to_slicer`
  runs with no `parts`, then the 3MF objects are exactly `body` and `servo_a`.
- **R1.c** Given an existing 3MF from R1.b, when `send_to_slicer` runs with `parts: ["battery"]`, then it fails with
  a `params` error that names `battery` and says it is bought, the existing 3MF is byte-for-byte unchanged, and the
  fake slicer was not started.
- **R1.d** Given `bought_mix.py`, then `run_model`, `bom` and `check_printable` agree on the kind of every part, and
  `servo_a` keeps its catalog mass (012).
- **R1.e** Given a model where every part is bought, when `check_printable` runs, then it gives the "nothing to
  print" result; when `send_to_slicer` runs, then it fails with "nothing to print: every part is bought".
- **R2.a** Given `bought_mix.py` built in the viewer (Chromium, e2e), then the Checks rows for `battery` and `motor`
  say "Bought part, not printed", the row for `servo_b` says "Standard part (SG90), not printed", and no row says
  "undefined".
- **R2.b** Given the same scene, when the user clicks Send to slicer (fake slicer), then the 3MF objects are exactly
  `body` and `servo_a`.
- **R2.c** Given a model where every part is bought, then Send to slicer is off and its reason is "Nothing to print:
  every part is bought".
- **R3.a** Given two viewer tabs and a pick on a face of model A, when the agent builds model B (another file), then
  after both tabs show B, `get_selection` returns `{kind: null}` and both tabs hide the card.
- **R3.b** Given a pick on model A, when model A is rebuilt, or a history move (undo) on A publishes, then the pick
  stays, `stale: true`, with its old hints, and the card says "From an older build" (002 R9; the existing test in
  `e2e/select.spec.ts` still passes).
- **R3.c** Given a pick on a reference in B, when the agent restores an older revision of model A, then the pick is
  cleared.
- **R3.d** Given a pick on part `motor` in A and a viewer write (move) whose answer is held, when B (which also has a
  part `motor`) is published before the answer arrives, then after the answer the pick is not on B's `motor`
  (`get_selection` gives `{kind: null}`).
- **R3.e** Given a pick on A, when the agent builds A again through a path that differs only in letter case or
  separators (Windows), then the pick is kept as stale, not cleared.
- **R4.a** Given a model with 16 parts, when it is built, then the 16 colours in the scene, the 16 viewer materials
  and the 16 `render_image` legend swatches are all different, and the new colours meet the Go/no-go distance.
- **R4.b** The first 8 palette entries are exactly (76,120,168), (245,133,24), (84,162,75), (228,87,86),
  (114,183,178), (178,121,162), (238,202,59), (157,117,93).
- **R5.a** In the Codex desktop app, a new task in the scratch folder
  `%USERPROFILE%\Documents\Projects\scratch-2026-12-10-030`:
  1. Prompt 1 asks for model A, `rover.py`: 10 parts, each a visible separate solid, two of them (`battery`,
     `motor`) plain solids marked bought in `PART_INFO`; then `check_printable`; then show the viewer.
  2. In the viewer tab in the Codex in-app browser, pick a face of `chassis`. Screenshot: the card says "Selected:
     face of chassis", and the Checks tab shows `battery` and `motor` as "Bought part, not printed". `get_selection`
     (asked of Codex) gives the face, `stale: false`.
  3. Prompt 2 asks for model B, `gearplate.py`, in the same task, with a part name that A does not have.
  4. In the same viewer tab: screenshot of B with no selection card; `get_selection` gives `{kind: null}`.
  5. Screenshot of A's 10 parts: no two parts share a colour.
  Evidence: the Codex session file (originator "Codex Desktop") with the tool calls and results of steps 1–4 (the
  same task, so the same MCP server), and the screenshots. Labeled [Live] with the date and the session file name.
  The 3MF contents are proven by R1.b and R2.b, not by R5.
- **R5.b** If the Codex app shows the old behaviour, then R5 fails. The report says what was seen; a cause (old
  server process, plugin copy, a real bug) is named only with evidence for it. R5 is never called passed from a
  `codex exec` run or from Claude Code.

## Approach

- **R1.** One small function in `instacad/worker.py` gives the bought names (the `part_masses` rule). `part_masses`,
  `check_parts`, `op_check`, `op_slicer` and the build path that attaches checks (`worker.py:1067`) use it.
  `check_parts` takes the bought set; a bought row keeps `standard` only for a catalog part. No change to the tool
  signatures. Tool help and `docs/MODEL_FORMAT.md` get the new wording.
- **R2.** `checkDetail` and `printCheckLines` in `instacad/viewer/app.js` (near 605, 655) and the slicer reason in
  `updateSlicer` (near 882) use `p.standard` only when it is set.
- **R3.** In `ViewerState.publish` (`instacad/viewer_server.py:147-150`): if the selection's `model_path` differs
  from the new scene's, set `selection = None`, else mark it stale as today. Both values come from the server's
  resolved path, so case and separator aliases resolve to one value (R3.e tests it). In `doWrite`
  (`instacad/viewer/app.js:1000-1018`), reselect only when `page.scene.model_path` equals the old pick's
  `model_path`.
- **R4.** Add 8 colours to `PALETTE` in `instacad/render.py` (16 in all). The viewer gets its colours from the server
  (`instacad/viewer_server.py:57`), so one list serves both. Past 16 the colours repeat; that is accepted here (spec
  024 adds colour per part).
- **R5.** Claude drives the Codex app with computer use (the app is "ChatGPT" in the Start menu). Screenshots and
  clicks on listed buttons work in the background. Typing the prompts into the Codex chat box and clicking in the 3D
  view need full-screen control, which takes the owner's screen for a few minutes; Claude asks for it at the time.
  If the owner prefers, the owner types the two prompts (written in `tasks.md`) and picks the face, and Claude does
  the rest. Claude reads only the R5 task's session file, not other Codex chats.
- Rejected: a colour from a hash of the part name (colours jump on rename; docs pictures change); clearing the pick
  on every publish (breaks 002 R9); `codex exec` for R5 (that is spec 035, and the owner asked for the app).

### Prior art

| Choice | Platform docs | Other prior art | This spec |
|---|---|---|---|
| A categorical palette that grows past 8 | **Unverified:** matplotlib's `tab20` (Tableau 20) adds a light shade of each `tab10` colour; today's 8 are `tab10` without gray and pink [Code] `instacad/render.py:14-15`. T1 reads the matplotlib colormap page and records the date. | ColorBrewer "Paired" and "Set3" (12 colours) — **Unverified**, read in T1 | R4 |
| Clear the selection when the document changes | No platform rule; the viewer's own rule is 002 R9 | Desktop CAD clears the selection when another document becomes active — **Unverified** (general knowledge) | R3 |
| Printed or bought | The project's own rule in `part_masses` [Code] `instacad/worker.py:223` | — | R1, R2 |

## Boundaries

- **Always:** keep the first 8 colours; keep 002 R9 for the same model file; keep the tool signatures; add a failing
  test before each fix; use the Codex app, not `codex exec`, for R5.
- **Ask first:** a plugin update (G-plugin) if R5 shows that the Codex app runs an old copy; full-screen control of
  the owner's screen for R5 (asked at the time).
- **Never:** change the owner's Codex or Claude Code config; read Codex chats other than the R5 task; open the real
  slicer from a test; push.

## Out of scope

- Grouping parts as Printed and Bought in the parts tree (038), hide/isolate/colour per part (024), print orientation
  (043), `codex exec` approval (035).

## Open questions

- None. (Who types the R5 prompts is asked at run time, see Approach R5.)

## Go/no-go

`Go/no-go:` R4: the smallest CIE76 ΔE (Lab, D65) from each new colour (index 8–15) to every other palette colour and
to the overlay colours in R4. Floor: 20 [Prop]. The critique measured the closest pair among today's 8 at 35.3, and
today's orange to the pick orange at 12.2 (that pair is handled by `PICK_ALT` and is not changed here). T1 measures
these numbers again with the test's own function and records them; if 20 cannot be met for 8 new colours, T1 stops
and brings the owner the best palette found and its number. Instrument: a unit test in `tests/test_render.py` with a
small sRGB→Lab function. Runs in `uv run pytest`. R1, R2, R3 and R5 have no measured target.

## Verification plan

| Level | Command or check | Covers |
|---|---|---|
| unit | `uv run pytest tests/test_print.py tests/test_weight.py tests/test_bom.py tests/test_viewer_server.py tests/test_render.py`, then the full `uv run pytest` | R1, R3 (server), R4 |
| e2e | `npx playwright test e2e/select.spec.ts e2e/print.spec.ts e2e/scene.spec.ts` (Chromium, local server), then the full suite | R2, R3, R4 |
| harness | Codex desktop app on this PC, steps in R5.a, driven by Claude with computer use (or the owner types the prompts); evidence: the Codex Desktop session file and viewer screenshots | R5 |

## Approval record

2026-12-10 — the owner, in chat: "Approve 030". Scope: R1–R5 as written after the Codex critique
(`docs/review/030-spec-codex.md`). Decisions: the live check (R5) runs in the Codex desktop app; who types the R5
prompts is asked at run time. No gate approved.
