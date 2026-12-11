# 004: Parameter panel and move / rotate / scale gizmo

**Status:** Verified (e2e) · **Owner approval:** delegated to Fable (2026-10-23), owner reviews in the morning · **Gates needed:** none
**Related:** spec 001 (model format, `PARAMS` rules), 002 (viewer, generation, access control, Tier 2 Measure), 003
(capture, write order, labels), the approved mock `docs/mockups/v1/project/Main.dc.html` (Params tab, toolbar Move /
Rotate / Scale, Snap in the bottom bar), `docs/OWNER_QUESTIONS.md` rows "Which viewer tools?" (gizmo, parameter
panel) and the default "Source of truth" (the viewer writes only `PARAMS`, part positions and joint values, then
re-runs the file). Critique: `docs/review/004-spec-codex.md`.

## Why

The owner wants to change sizes and move parts without typing a prompt. The parameter panel edits the named sizes in
`PARAMS`. The gizmo moves, rotates and scales a part. Both write a small, readable part of the model file, so the
file stays the single source of truth and the agent sees the change.

## Assumptions

1. Three.js `TransformControls` (in the `three` npm package, `examples/jsm/controls/`) gives move, rotate and scale
   handles with snapping. — T1 proves it in Chromium.
2. build123d can scale a solid per axis and keep it a valid solid. — T1 checks it on `bracket.py`. If a per-axis
   scale gives an invalid solid, the part is reported `valid: false` (001), not changed silently.
3. Python `ast` column offsets are UTF-8 byte offsets in the line. — The rewrite works on bytes, and T1 tests a line
   with non-ASCII text before the value.

## Model format additions

```python
PARAMS = {"width": 40.0, "servo": "SG90", "holes": 4}

PARAMS_META = {                      # optional, written by the agent
    "width": {"min": 10, "max": 200, "step": 0.5, "unit": "mm", "label": "Width"},
    "servo": {"choices": ["SG90", "MG996R"]},
}

PLACEMENTS = {                       # optional, written by InstaCAD (comments in it are not kept)
    "lid": {"move": [0.0, 0.0, 25.0], "rotate": [0.0, 0.0, 90.0], "scale": [1.0, 1.0, 1.0]},
}
```

- Both are optional top-level assignments, at most one each, literal dicts read with `ast` without running the
  file. A break gives the code `params` and the line.
- `PARAMS_META` schema: keys are keys of `PARAMS`. Fields: `min`, `max` (finite numbers, `min ≤ max`), `step`
  (a finite number > 0; it sets the input increment only, values between steps are allowed), `unit`, `label`
  (strings), `choices` (a non-empty list of values of the parameter's type). `min`, `max` and `step` are allowed
  only on int and float parameters. Without `unit`, a float shows "mm" and an int shows no unit.
- `PLACEMENTS` schema: keys are part names. The parser cannot know the part names, so the worker checks them after
  `build`, and a wrong key is the code `part` from the tool. Fields, each optional: `move` (three finite
  numbers, mm), `rotate` (three finite numbers, degrees), `scale` (three finite numbers > 0). A bool is not a number
  here.
- **Transform:** for a part with the bounding-box center `c` of its shape from `build` (before placement), the worker
  applies `T(c + move) · Rz · Ry · Rx · S · T(−c)`. So it scales and rotates about `c` (first X, then Y, then Z, about
  the fixed model axes), then moves. In Three.js this is a pivot at `c` with `Euler(rx, ry, rz, "ZYX")`.

## Mock regions

| Mock region | This spec |
|---|---|
| Right: Params tab, "Parameters · PARAMS" section: one row per key, label, input, unit; a select for `choices`; the note "Edits rewrite PARAMS in <file> and rebuild." | Built |
| Right: Part tab, Placement fields (move, rotate, scale) | Built (not shown in the mock; the keyboard route for R7) |
| Toolbar: Move, Rotate, Scale; Parts tree note "moving" | Built |
| Bottom bar: Snap (1 mm; 15° for rotate; 0.1 for scale) | Built |
| Params tab: Joint preview section, Print checks section | 005, 008 |

## Requirements

| ID | Requirement | Label | Verify at | Gate |
|---|---|---|---|---|
| R1 | The parser reads `PARAMS_META` and `PLACEMENTS` with the schemas above. A value outside `min`/`max` or not in `choices` is an error (`params`) when it comes from an override or a write. A value already in the file outside its range, or not in `choices`, is a warning: the result and `/api/model` have `warnings: [{key, message}]`. | [Prop] | unit | — |
| R2 | Parameter rewrite: `set_params` works on the file bytes. It replaces only the byte span of each changed value inside `PARAMS`. Every other byte stays the same: comments, spacing, line endings (LF or CRLF), other code. A float is written with `repr` (an int sent for a float parameter is written as a float, `70.0`), an int with `str`, a bool as `True` or `False`, a str as a double-quoted Python literal. A negative number's span includes its sign. | [Prop] | unit | — |
| R3 | Placement rewrite: `set_placement` merges the given fields into the part's entry (omitted fields keep their value). It removes an entry whose merged value is the identity (move 0, rotate 0, scale 1). It rewrites the whole `PLACEMENTS` assignment in one fixed format (one part per line, keys sorted, the file's line ending). If there is none, it adds it on new lines right after the line where the `PARAMS` statement ends. If that line has another statement after `PARAMS` (a `;`), the call fails with `params`. Every other byte stays the same. | [Prop] | unit | — |
| R4 | Writes use the 003 write path: under the model lock, capture what is on disk (author `agent`), and compute the new bytes from the captured bytes. Then, before the blob write, read the sha again. If it changed, capture that content as a child of head (author `agent`) and compute the rewrite again on it, once. If it changes again, the call fails with `history`. Then write blob → `tree.json` (the rewrite node is a child of the last captured node, with its author and label) → model file. With `expect_revision` and a changed file, the code is `stale_revision`, and nothing is written. | [Prop] | unit | — |
| R5 | MCP tools: `set_params(path, values, note?)` and `set_placement(path, part, move?, rotate?, scale?, note?)`. Each checks the values, writes with R4 (author `agent`, the 003 label or `note`), rebuilds with no overrides, publishes the scene and returns the 001 result. A value that fails the check writes nothing. | [Prop] | unit | — |
| R6 | The worker applies `PLACEMENTS` with the transform above, after `build` and before measure, render, export and mesh. All tools see the placed parts. | [Prop] | unit | — |
| R7 | Scene data: `/api/model` adds `param_order`, `params_meta`, `placements`, `warnings` and `centers` (each part's `c`), for the revision it describes. | [Prop] | unit | — |
| R8 | Params tab: one row per `PARAMS` key in file order, with the label (`label` or the key, linked to the input with `for`), a number input (`min`, `max`, `step`), a checkbox for a bool, a text input for a str, or a select for `choices`, and the unit. Commit: number and text on Enter or on leaving the field, once (no second send for Enter plus blur); checkbox and select on change. Invalid input is shown under the field in an `aria-live` message and is not sent. If the shown scene used overrides from the agent, a note says "Trial values from the agent: … Edits save the file values." | [Prop] | e2e | — |
| R9 | Gizmo: Move, Rotate and Scale modes attach `TransformControls` to the selected part (a part pick, or the part of a selected face or edge). With no selected part, or a stale selection (002 R9), the modes are disabled with the reason "Select a part first". The pivot is `c` with the current placement. The part moves live during the drag, and orbit is off during the drag. Release sends the merged placement of that part. Esc during a drag cancels it and puts the part back. Orbit always comes back on. Snap rounds move to 1 mm, rotate to 15°, scale to 0.1. The Parts tree shows "moving" next to the gizmo's part. | [Prop] | e2e | — |
| R10 | Part tab placement fields: move X Y Z, rotate X Y Z, scale X Y Z for the selected part, committed like R8. This is the keyboard route for the gizmo. | [Prop] | e2e | — |
| R11 | GUI writes: `POST /api/params {values, generation}` and `POST /api/placement {part, move, rotate, scale, generation}` (002 access control). An old generation gets 409, and nothing is written. Otherwise they do R5 with author `you`. Labels: `<key> <old> → <new>` (003) and, for the field that changed most, `Moved <part> +10 Z`, `Rotated <part> 90° Z` or `Scaled <part> ×1.5 X`. After a 409 or a failed build, the page shows the server's scene again (no preview is kept). | [Prop] | unit, e2e | — |
| R12 | A write that leads to a failed build keeps the write and its snapshot. The viewer shows the 002 error banner. Undo (003) goes back. | [Prop] | e2e | — |
| R13 | If 002 deferred Measure (002 Tier 2), this spec builds it with 002 R11 and R11.a. | [Prop] | e2e | — |

### Tiers

- **Tier 1:** R1–R8, R10, R11, R12, and R6.a without the browser preview comparison. Verified needs Tier 1 only.
- **Tier 2 (build last):** R9 gizmo, R13 Measure, the R6.a preview comparison. A deferred Tier 2 item keeps its
  toolbar buttons disabled, gets a reason in the mock compare, and goes in the morning report. The gizmo is a tool
  the owner asked for in v1, so it is deferred only if the night runs out.

### Acceptance

- **R1.a** Given `PARAMS_META = {"width": {"min": 10}}` and an override `width=5`, then the code is `params`. Given a
  `PARAMS_META` key that is not in `PARAMS`, `step: 0`, `min > max`, or a `PLACEMENTS` move with two numbers, then the
  code is `params` with the line, and the file bytes are the same.
- **R2.a** Given a file with comments, CRLF line endings, a multi-line `PARAMS`, an inline comment after a value and
  non-ASCII text earlier on the value's line, a negative value (`-5`), and two keys on one line, when
  `set_params(width=50.5)` runs, then a byte diff of the old and new
  file shows only the width value changed.
- **R3.a** Given a file without `PLACEMENTS`, when `set_placement(lid, move=[0,0,25])` runs, then the file has a
  `PLACEMENTS` block right after `PARAMS`, `run_model` shows the lid's bbox moved +25 in Z, and the rest of the file
  is unchanged. Given an entry with move, rotate and scale, when `set_placement(lid, move=[0,0,5])` runs, then rotate
  and scale are the same. When every field is the identity, then the `lid` entry is gone.
- **R4.a** Given a test hook that changes the file between the capture and the rename, then the outside content is a
  history node by `agent`, and the final file has both the outside change and the new value.
- **R5.a** Through a real MCP session, `set_params` on `box_lid.py` gives a new revision, a new history node with the
  label `width 60.0 → 70.0` by `agent`, and a bbox of 70 in X.
- **R6.a** Given a 40 × 10 × 10 part centered at (100, 50, 5), and `rotate=[0,0,90]`, then `measure` shows a bbox of
  10 × 40 × 10 with the same center. Given `scale=[2,1,1]`, then the bbox is 80 in X and the volume doubles (± 0.1 %).
  Given move, a three-axis rotation and a per-axis scale together, then the browser preview's world bbox (from the
  Three.js pivot) equals the rebuilt bbox within 0.05 mm.
- **R8.a** Given the viewer, when the test types 70 in `width` and presses Enter, then exactly one request is sent,
  the scene rebuilds with the new width, and the history shows `width 60.0 → 70.0` by `You`. Given 5 with `min` 10,
  then the field shows the error and no request is sent. Given a select change, then one request is sent.
- **R9.a** Given Move mode on `lid` with Snap on, when the test drags the Z handle up, then on release the file has an
  integer Z move for `lid`, and the scene shows the lid at that height after the rebuild. Given Rotate mode and a drag
  on the Z ring with Snap on, then the file has a Z rotation that is a multiple of 15. Given Esc during a drag, then
  nothing is sent, and the part is back.
- **R10.a** Given keyboard only, the test selects `lid` in the Parts tree, types 25 in move Z in the Part tab and
  presses Enter, then the file has the move.
- **R11.a** Given a POST with an old generation, then 409, the file bytes are the same, and the page shows the server
  scene.
- **R12.a** Given a param value that makes `build` raise, then the banner shows `build`, the history has the node, and
  Undo restores the last good model.

## Approach

- `instacad/params.py`: read `PARAMS_META` and `PLACEMENTS`; `rewrite_params(source_bytes, values)` replaces byte
  spans from the `ast` positions; `rewrite_placements(source_bytes, placements)`.
- `instacad/history.py`: one `write(path, new_bytes_fn, author, label, retry)` used by 003 restore, by this spec and
  by 005. `retry=False` for 003 undo, redo and restore (a changed sha fails with `history`, as in 003 R6, because a
  restore cannot be computed again). `retry=True` for 004 and 005 writes.
- `instacad/worker.py`: apply placements after `build`.
- `instacad/server.py`: `set_params`, `set_placement`. `instacad/viewer_server.py`: `POST /api/params`,
  `POST /api/placement`.
- Viewer: the Params tab rows, the Part tab placement fields, `TransformControls` from the vendored `three` package
  (added to `scripts/vendor.mjs`).
- **Rejected:** re-formatting the whole file with a code formatter (changes bytes the owner did not touch); storing
  placements outside the file (breaks the single source of truth and 003 snapshots); fault-injection tests for each
  write step (003 R2 and R3 already define the repair).

## Boundaries

- **Always:** change only the bytes of the edited values or of the `PLACEMENTS` block; capture before every write;
  use the 003 write path.
- **Ask first:** any change to the 001 model format beyond `PARAMS_META` and `PLACEMENTS`.
- **Never:** change model code other than these blocks from the GUI; drop comments outside the `PLACEMENTS` block.

## Out of scope

- Joint values and the Joint preview (005). Print checks (008).
- Sketch and extrude (v2). Gizmo on faces or edges. Multi-part gizmo (one part at a time).
- Keyboard control of the gizmo handles (R10 gives the keyboard route).

## Open questions

- None.

## Approval record

**2026-10-23 — Approved (delegated: Fable, 2026-10-23).** Verdict: APPROVE WITH CHANGES. Fable checked the
transform (`T(c+move)·Rz·Ry·Rx·S·T(−c)` with a Three.js pivot and Euler order `ZYX`) and found it correct. Required
changes, all applied:

1. R4: the sha check and the one retry come before the blob write. The parent chain is defined.
2. `history.write` has a `retry` setting: off for 003 undo, redo and restore, on for 004 and 005.
3. Tiers: the gizmo, Measure and the preview comparison are Tier 2.
4. R1: a file value not in `choices` is a warning. `PLACEMENTS` keys are checked by the worker (`part`).
5. R2: write rules for int, bool, an int for a float (`70.0`), and negative numbers.

Non-binding notes for the worker: `TransformControls.space = "world"`; `setRotationSnap` takes radians; a negative
value is an `ast.UnaryOp`; per-axis scale turns cylinders into B-splines (say so in `MODEL_FORMAT.md`); "moving" in
the mock is next to `gripper` (record the reason in the mock compare).
