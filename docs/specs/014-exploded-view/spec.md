# 014: Exploded view

**Status:** Verified (e2e): `npx playwright test` 76 passed (then `e2e/panels.spec.ts` + `e2e/bom.spec.ts` 17 passed after the code-review fixes); `uv run pytest` 395 passed, 1 failed and not 014 (`test_project_mcp_json_starts_the_server`, the venv lock), Chromium, 2026-10-24 · **Owner approval:** owner, 2026-10-24 · **Gates needed:** none
**Related:** spec 002 (viewer, canvas bar, selection, measure), 004 (gizmo), 005 (joint preview, poses), 006
(references), 011 (layout), 013 (secondary highlight). Owner request 2026-10-24 (Vibe CAD screenshot: "Exploded
view" slider). Critique: `docs/review/012-014-spec-codex.md`.

## Why

In an assembly, inner parts (a servo in its pocket, a battery under a lid) are hidden. An exploded view moves the
parts apart so the owner sees each one and how they go together.

## Assumptions

1. A viewer-only move of the part meshes, like the 005 joint preview, is enough: no rebuild, no file change. —
   [Code] `scene.js:653` sets each part group matrix for the joint preview (`F_preview · F_shown⁻¹`, `app.js:974`).

## Terms

- **Preview matrix** of a part: the matrix the joint preview sets today (identity when there is no preview).
- **Posed box** of a part: its bounding box with the preview matrix applied and no explode offset.

## Requirements

| ID | Requirement | Label | Verify at | Gate |
|---|---|---|---|---|
| R1 | The canvas bar gets an **Explode** control: a range input 0–100 % (step 1) with the label "Explode" and the value shown as text. At 0 % the view is as today. | [Prop] | e2e | — |
| R2 | Let `C` be the center of the union of the posed boxes of all parts, and `c_i` the center of part i's posed box. At value `t` (0–1), part i's offset is `t · 1.5 · (c_i − C)`; when `|c_i − C| < 0.5 mm` the offset is 0. A model with one part never moves. Part i's group matrix is `T(offset_i) · preview_i`. The offsets are computed again after every preview change and every new scene, always from the posed boxes (never from exploded places). References (006) do not move. | [Prop] | e2e | — |
| R3 | The selection highlight, the 013 secondary highlight and the measure marker of a part move with that part (they use the part's group matrix). A new scene keeps the explode value; a different model path sets it to 0. | [Prop] | e2e | — |
| R4 | Picking works when exploded: face and part picks raycast the moved meshes; edge picking projects each edge point through its part's group world matrix. The selection sent to the server has the same part, kind and index as at 0 %. | [Prop] | e2e | — |
| R5 | While the value is above 0 %: Measure, Move, Rotate and Scale are disabled with the title "Set Explode to 0 % first" at every width (the tool group has no narrow `<select>`), the cursor position (002 R10) is cleared at once and stays blank, and an active Measure or gizmo is cleared and the tool goes back to Select. One function holds the lock reasons, so this works with the 005 pose lock at the same time. | [Prop] | e2e | — |
| R6 | Fit (002 R10) fits the exploded parts. | [Prop] | e2e | — |
| R7 | `render_image` gets an optional `explode` (a finite number 0–100, not a bool, default 0; else `params`). The worker computes the offsets from all posed parts (R2, before the `parts` filter, so `parts=` does not change `C`), moves the shapes before meshing (so faces and outlines move together), and the result returns `explode` and `explode_offsets` (`{part: [dx, dy, dz]}` in mm). | [Prop] | unit | — |
| R8 | At 960 px or less, the control is a compact "Explode" button that opens the slider in a small popover. Esc closes it and focus goes back to the button. | [Prop] | e2e | — |

### Acceptance

- **R1.a** Given `robot_arm.py`, when the test sets Explode to 60 %, then at least one part's world box moved; when
  it sets 0 %, then every part's group matrix equals its value before (exact).
- **R2.a** Given `bracket.py` (two parts) and Explode 100 %, then each part's world box center is moved by 1.5 × (its
  posed box center − `C`) (±0.01 mm), read from the scene in the page. Given the one-part `filleted_plate.py`,
  then nothing moves.
- **R3.a** Given `robot_arm.py` with a joint slider moved in the preview and Explode 50 %, then each part matrix is
  `T(offset) · preview` (±1e-6). When `run_model` publishes a new scene of the same file, Explode is still 50 %. A
  selected face's highlight has the same world box as the face in its moved place.
- **R4.a** Given Explode 100 %, a click on the moved screen point of face 0 of part `bracket` gives `get_selection`
  part `bracket`, kind `face`, index 0. In Edge mode, a click on the moved screen point of an edge gives that edge.
- **R5.a** Given Measure active with one point set, when the test sets Explode to 20 %, then the tool is Select, the
  measure marker is gone, the cursor text is empty, and Move, Rotate, Scale and Measure have `aria-disabled="true"`
  and the title, also at 760 px. Back to 0 %, Measure is enabled. With an unsaved joint pose and Explode 20 %, Move is
  disabled; Explode back to 0 % keeps Move disabled for the pose reason.
- **R6.a** Given Explode 100 %, when the test clicks Fit, then every part's projected box is inside the canvas.
- **R7.a** Given `render_image(path, explode=100)` on `bracket.py`, then `explode_offsets` equals 1.5 × (center −
  `C`) per part (±0.01), and with `parts=["bracket"]` the offset of `bracket` is the same. `explode=true` or `150` is
  a `params` error.
- **R8.a** At 760 px, the Explode button opens a popover with the slider; Esc closes it and focus goes back to the
  button.

## Approach

- `instacad/viewer/scene.js`: keep each part's preview matrix; one `applyExplode()` that computes the offsets from
  the posed boxes and sets `group.matrix = T(offset) · preview`; the preview setter calls it. Highlights and the
  measure marker hang under the part group. Edge picking applies `p.group.matrixWorld`.
- `instacad/viewer/index.html`, `ui.js`, `app.js`: the control, the central tool lock, the popover at narrow width.
- `instacad/server.py` (the `render_image` argument and check), `instacad/worker.py` (offsets before the `parts`
  filter, move the shapes), `docs/MODEL_FORMAT.md` (tool table).

Rejected: explode directions per joint axis (better for some assemblies, but needs more data and is not general);
an animated explode (no gain for the owner's task).

## Boundaries

- **Always:** keep the model file unchanged; explode is a view.
- **Never:** export or slice the exploded positions.

## Out of scope

- Explode lines (dashed trails), per-part explode distance, saving the explode value in the file.

## Open questions

- Author decisions for the owner to confirm: the factor 1.5; the control in the canvas bar (Vibe CAD has it under
  the BOM); R5 disables Measure and the gizmo while exploded.

## Approval record

2026-10-24 — owner: "approve 012–014". Approved as written, with the author decisions listed under Open questions.
