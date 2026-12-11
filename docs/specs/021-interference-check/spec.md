# 021: Interference check

**Status:** Verified (e2e), 2026-10-27: `uv run pytest` 496 passed, 1 skipped; `npx playwright test` 111 passed; shots 19 passed (only `print-checks` changed). Harness (T7): [Live] 2026-10-27 (session 4), Claude Code, plugin 0.1.6: `check_interference(examples/robot_arm.py)` gave the 5 pairs of Assumption 3 in the same order (turret/upper_arm 4310.613, forearm/gripper 3840, upper_arm/forearm 2348.16, elbow_servo/forearm 2312.8, shoulder_servo/upper_arm 2213.884 mm³); `pairs_total` 21, `pairs_tested` 10, `failed` and `part_warnings` empty, revision `9fe0c342f0d4bb8c` · **Owner approval:** 2026-10-27 · **Gates needed:** none (G-plugin only if the owner wants the
plugin updated after 021)
**Related:** spec 004 (gizmo), 005 (joints, preview), 006 (references), 008 (Checks tab, print checks), 013 (BOM
click: secondary highlight), 014 (explode), 019 (magenta `#FF00FF`, see-through 35 %), 018 and 020 R9 (docs shots).
Plan row 021 in `docs/research/vibe-cad-comparison.md`. Owner decision 2026-10-26 in `docs/OWNER_QUESTIONS.md`:
interference and motion checks go in now. Spec 022 (motion check) builds on this one. Critique:
`docs/review/021-spec-codex.md`.

## Why

In an assembly, two parts must not fill the same space: a servo in a pocket that is too small, or an arm that goes
through the turret. Today the agent can only find this with `measure(part, other_part)`, one pair at a time, and that
gives a distance (0 when the parts touch or overlap), not the shared volume. The owner sees overlaps only when they
look closely at the 3D view. This spec adds a `check_interference` tool that tests every part pair and lists the
pairs that share volume, largest first, and the same list in the viewer's Checks tab. A click on a pair shows only
those two parts, see-through, with the shared volume in magenta.

## Terms

- **Built pose:** the effective params and joint values of a build: the file values with the overrides of that call
  (`params`, `joints`). The viewer scene shows the built pose of the last published build (`run_model` can publish a
  trial pose, `instacad/server.py:203`).
- **Candidate pair:** two parts, a before b in the model's part order, whose bounding boxes overlap or touch, with a
  tolerance of 0.001 mm (unrounded boxes).
- **Shared volume:** the sum of the volumes of the solids in `a.intersect(b)`, after normalization (R2).
- **Interference:** a candidate pair whose unrounded shared volume is more than `MIN_SHARED_MM3` = 0.001 mm³.

## Assumptions

1. `Shape.intersect` (build123d 0.13.0) returns `ShapeList | None`
   (`.venv/Lib/site-packages/build123d/topology/shape_core.py:1683`). Two parts that only touch (a shared face) give
   no solid. — Checked in this session with a scratch script that uses the worker's `_load_parts`, `_place` and
   `_pose` (`instacad/worker.py:63`, `:117`, `:136`): `box_lid.py` box and lid touch and give 0.0; `robot_arm.py`
   base/turret and turret/shoulder_servo touch and give 0.0. Unit tests keep this (R2.b).
2. The check is fast for small models. — Measured in this session on `robot_arm.py` (7 parts, 21 pairs, 10
   candidates): 0.05 s for the 10 booleans, 1 to 11 ms each, against 2.8 s for the first build. Meshing the shared
   solids was not measured. Larger models: unknown. One slow boolean cannot be stopped inside the worker; R5 limits
   the number of booleans that start, not the time of one.
3. **The robot arm example has overlaps today.** In its saved pose, `robot_arm.py` gives 5 interferences:
   turret/upper_arm 4310.61 mm³, forearm/gripper 3840.00, upper_arm/forearm 2348.16, elbow_servo/forearm 2312.80,
   shoulder_servo/upper_arm 2213.88 (same scratch script). So the Checks tab of the main example shows 5 rows after
   this spec. Fixing the example is not in this spec: it changes the 019 render hashes, the 020 revision fixtures
   and several docs shots. See Open questions.
4. A boolean can fail, or give a wrong result, on a part that is not a valid closed solid. — The result says so
   (R3); no candidate pair is left out without a reason.
5. References (006) are left out: an STL reference is a mesh, not a solid. — Out of scope.

## Requirements

| ID | Requirement | Label | Verify at | Gate |
|---|---|---|---|---|
| R1 | New MCP tool `check_interference(path, params?, joints?, parts?, expect_revision?, timeout?)`. The worker builds the model in the built pose (placements, then joints), as `mass_properties` does. `params`, `joints`, `expect_revision` and `timeout` have the same types and errors as in `mass_properties`. `parts`: a list of part names, duplicates removed; only pairs with at least one part in the list are in scope; default all pairs. A name that is a reference gives error `part` with "references are not checked"; another unknown name gives error `part`; `parts` not a list of strings, or empty, gives error `params`. The existing model errors stay (empty model, a reference with the name of a part). Standard and bought parts are checked like printed parts. The result has `joints` (the effective joint values, `{}` for a model with no joints). | [Prop] | unit | — |
| R2 | For each candidate pair in scope, the worker computes `a.intersect(b)`. Normalization: `None` gives no solids; else all solids of all items in the result. With more than one solid, they are fused into one shape before volume, box and mesh (so overlapping solids are not counted twice). The shared volume must be finite. The result `pairs` lists the interferences, each `{"parts": [a, b], "volume_mm3": <rounded to 0.001>, "bbox": {"min", "max", "size"}}` (the box of the shared shape, mm, rounded to 0.001). Order: unrounded volume, largest first; volumes that differ by less than 1e-6 mm³ keep the model order of a, then of b. Candidate pairs that are not in `pairs` or `failed` are not interferences. | [Prop] | unit | — |
| R3 | The result also has: `pairs_total` (pairs in scope), `pairs_tested` (candidate pairs in scope, failed ones included), `failed`: `[{"parts": [a, b], "message": "<ExceptionType>: <text>"}]` for each candidate pair where intersect, normalization, fuse, volume or box raised or gave a value that is not finite (that pair is not in `pairs`), and `part_warnings`: one line per part in a candidate pair that is not a valid closed solid ("<name> is not a valid closed solid: its shared volumes may be wrong"). The top-level `warnings` (model and printer warnings) stay as they are. A model with one part gives `pairs_total` 0 and empty lists. | [Prop] | unit | — |
| R4 | Scene builds only (the build call that makes meshes for the viewer, `_scene_args`): the same worker call computes the check for the built pose, as the 008 print checks. The scene gets `interference` with the R2/R3 fields and per pair `mesh` (the shared shape meshed with `mesh_part`, sent with the same encoding as part meshes in `viewer_server.py`) or `mesh: null` with `mesh_note`. A meshing error gives `mesh: null`, `mesh_note` "<ExceptionType>: <text>", and keeps the pair. The `run_model` reply keys and values do not change (`interference` goes to the scene only, like `checks`, `instacad/server.py:163`). Non-scene builds (BOM, BOM export) do not compute it. Revisions do not change. | [Prop] | unit | — |
| R5 | Scene limits. Pairs: when more than `MAX_SCENE_PAIRS` = 200 candidate pairs exist, the scene check does not run: `interference` is `{"skipped": "<n> part pairs to test; ask the agent to run check_interference"}`. Time: no new boolean starts after `SCENE_SECONDS` = 5 s from the first one; the pairs not started go to `failed` with "not checked: time limit". Meshes: they are added in list order after the part and reference meshes; the budget is min(5 000 000 bytes, 0.9 × the result cap − part and reference mesh bytes), counted with `_mesh_bytes`. The first mesh over the budget and every later one get `mesh: null`, `mesh_note` "mesh over the size limit". If the whole reply is still over the result cap, every overlap mesh is dropped the same way before the `too_large` rule (implementation finding, 2026-10-27: the budget counts mesh arrays only). The tool has none of these limits (its `timeout` applies). | [Prop] | unit | — |
| R6 | Viewer, Checks tab: a new section "Interference" between "Print checks per part" and "Printer bed", with the hint "For the pose of this build." It shows while a scene is loaded, also when the scene has no print checks. No interference, no failure, no part warning: one pass row "No parts overlap". Else, in this order: one warn row per interference in the R2 order, the name "a and b", the detail "<volume> mm³ shared" (2 decimals; "< 0.01 mm³ shared" for less); one warn row per failed pair, "a and b", "Not checked: <message>"; one warn row per part warning; for a skipped check, one warn row with the skipped text. When `failed` or `part_warnings` is not empty, a first warn row says "The check is incomplete" (failed pairs) or "Some shared volumes may be wrong" (part warnings). | [Prop] | e2e | — |
| R7 | Isolate. Each interference row is a `<button>` with `aria-pressed`. Click, Enter or Space isolates the pair: every other part, every reference and every BOM secondary overlay is hidden; the two parts are drawn see-through (surface opacity 0.35, in Shaded, X-ray and Wireframe; a display change while isolated keeps this); the shared shape is drawn in `#FF00FF`, opaque, not pickable. The camera does not move. Existing measurements are cleared, a placement preview is cancelled and the gizmo is detached; the selection does not change. A line under the heading says "Showing a and b." with a "Show all" button. A row whose mesh is null is a disabled button, with the reason "Shared-volume mesh not available: <mesh_note>" (`aria-describedby`). When isolation ends, every part, reference, overlay and display mode is as before (reference eye states kept). | [Prop] | e2e | — |
| R8 | Isolation ends with: a click on the pressed row; "Show all" (focus goes to the row that was pressed, or to the section heading when that row is gone); Esc; any change of tab away from Checks (click, arrow keys, Home/End, or code); a click in the tree on a hidden part or reference (isolation ends, then the item is selected); a new scene of another model; a new scene of the same model where the pair (unordered names) is not an interference with a mesh; the start of a joint preview; explode > 0. A new scene of the same model where the pair is still an interference with a mesh keeps the isolation with the new meshes; old overlap meshes are disposed. Esc order: an open form, menu, popover, gizmo drag or fullscreen takes Esc first (as today); then isolation; then measure and selection as today. One action per Esc press. | [Prop] | e2e | — |
| R9 | While isolated: hidden parts and references are not hit by face, part or edge picks, edge occlusion or the measure tool; Move, Rotate and Scale are disabled with the reason "Show all parts to move a part." While a joint preview differs from the scene or explode is > 0, the interference rows are disabled with the reason "The list is for the pose of this build. Save or reset the pose, and set explode to 0, to show a pair." (`aria-describedby`). | [Prop] | e2e | — |
| R10 | Docs and skill: `docs/MODEL_FORMAT.md` (the tool row with every result field, `MIN_SHARED_MM3`, the scene limits), `docs/FEATURES.md` (one row), `docs/ARCHITECTURE.md` (the scene field), `plugin/skills/instacad/SKILL.md`: after an assembly change, run `check_interference`. Text: "It reports parts that go into each other by more than 0.001 mm³, also an intended press fit. Parts that only touch, and gaps, are not reported (no clearance check). Tell the user which pairs are intended." | [Prop] | unit (doc check) | — |
| R11 | Docs shots: after the change, the shots compare (`npx playwright test -c playwright.shots.config.ts`) fails only for the shots that show the Checks tab (expected: `print-checks`, which gains the Interference section). These are made again with `--update-snapshots`; the compare then passes twice with no file change. | [Prop] | e2e | — |

### Acceptance

Fixtures (new, `tests/fixtures/`): `overlap_pair.py`: two 10 mm cubes `a` at (0, 0, 0) and `b` at (`offset`, 0, 0),
`PARAMS = {"offset": 5.0}`, a slider joint `slide` (parent `a`, child `b`, axis x, 0 to 20 mm, value 0). Others as
named below.

- **R1.a** Given `parts=["nope"]`, then error `part`; given `parts=["motor"]` on `motor_mount.py`, then error `part`
  with "references are not checked"; given `parts=[]` or `parts="a"`, then error `params`.
- **R1.b** Given `overlap_pair.py` and `joints={"slide": 3}`, then one pair with `volume_mm3` 200.000 (± 0.001)
  (overlap 2 × 10 × 10) and `joints` `{"slide": 3}`; with `joints={"slide": 10}`, then `pairs` is empty. Given
  `robot_arm.py` and `joints={"elbow": -60}`, then error `params` (out of range, unchanged behavior).
- **R1.c** Given `parts=["gripper"]` on `robot_arm.py`, then each pair in `pairs` and `failed` has `gripper`, and
  `pairs_total` is 6. Given `parts=["turret", "upper_arm", "turret"]`, then `pairs_total` is 11 (pairs with either
  part) and turret/upper_arm is in `pairs` once.
- **R1.d** Given a model with one part, then `pairs_total` 0, `pairs_tested` 0 and empty lists. Given a stale
  `expect_revision`, then error `stale_revision`. Given `standard_parts.py` moved so that two catalog parts overlap
  (a fixture), then that pair is in `pairs`. Given `box_lid.py` (no joints), then `joints` is `{}`.
- **R2.a** Given `overlap_pair.py` with `offset` 5, then one pair with `volume_mm3` 500.000 (± 0.001) and
  `bbox.size` [5, 10, 10].
- **R2.b** Given `offset` 10 (a shared face), then `pairs` is empty and `pairs_tested` 1. A fixture with two cubes
  that share only one edge, and one that share only one corner: the same. Given `offset` 11, then `pairs_tested` 0.
- **R2.c** Given a fixture with a 4 mm cube fully inside a 10 mm cube, then `volume_mm3` 64.000.
- **R2.d** Given a fixture with an L-shaped part and a bar that crosses both legs (two separate shared solids of 100
  and 50 mm³), then one pair with 150.000. Given a part made of two overlapping solids (a compound) and a cube that
  covers both, then the volume is that of their union, not the sum.
- **R2.e** Given a fixture with three parts and overlaps of 125, 500 and 500 mm³, then the order is 500, 500, 125,
  and the two 500 pairs are in model order. Given two parts whose boxes overlap and whose solids do not (an L and a
  cube in its corner), then `pairs_tested` 1 and `pairs` empty.
- **R2.f** With a stub intersect that returns a solid of 0.001 mm³, then no pair; of 0.0011 mm³, then one pair with
  `volume_mm3` 0.001.
- **R3.a** With a stub that raises, in turn, in intersect, fuse, volume and box for one pair, then each time that
  pair is in `failed` with the exception type and text, the other pairs are checked, and the call does not fail.
  With a stub volume of NaN, then the pair is in `failed`.
- **R3.b** Given a part that is not a valid closed solid in a candidate pair (a real fixture, or the 020 R2.f stub
  when no real one can be made), then `part_warnings` names it. Given also a printer warning, then `warnings` still
  has the printer warning.
- **R4.a** Given `robot_arm.py`, then the scene `interference.pairs`, without `mesh` and `mesh_note`, equals the
  tool's `pairs` with the same inputs; each pair has a mesh; the scene JSON (`/api/model`) decodes each mesh. The
  `run_model` reply has no `interference` key and the same keys as before this spec. Also with `params` and
  `joints` overrides on `overlap_pair.py` (`run_model(..., joints={"slide": 3})`): the scene pair is 200 mm³.
- **R4.b** The 020 revision fixtures (`tests/fixtures/rev020_revisions.json`) and the 019 render hashes pass. A
  `bom` call does not compute the check (a stub intersect that counts calls: 0).
- **R4.c** With a stub mesher that raises for one pair, then that pair has `mesh: null` and a `mesh_note`, and it
  stays in `pairs`.
- **R5.a** With `MAX_SCENE_PAIRS` patched to 9 and `robot_arm.py` (10 candidates), then the scene has `skipped`;
  patched to 10, then the check runs. The tool still returns all 5 pairs.
- **R5.b** With `SCENE_SECONDS` patched to 0, then the first boolean runs and every other candidate is in `failed`
  with "not checked: time limit".
- **R5.c** With the mesh budget patched to the size of the first pair's mesh, then the first pair has a mesh and the
  rest have `mesh: null`; patched to one byte less, then no pair has a mesh.
- **R5.d** With a result cap where the reply fits without the overlap meshes and not with them (and the R5 budget
  lets them in), then the build succeeds and the overlap meshes are null.
- **R6.a** Given `robot_arm.py` in the viewer, when the test opens the Checks tab, then the section has 5 rows in
  the R2 order and the first is "turret and upper_arm" (text). A unit test checks the volumes against Assumption 3
  (± 0.1 %).
- **R6.b** Given `box_lid.py`, then one pass row "No parts overlap". Given a scene with a failed pair (a test
  fixture with a stub), then the first row is "The check is incomplete".
- **R7.a** Given `robot_arm.py`, with `base` selected, when the test clicks the first row, then it has
  `aria-pressed="true"`, only `turret` and `upper_arm` are visible (a test hook returns the visible part and
  reference names), their surface opacity is 0.35, one magenta mesh is shown, and the camera matrix is unchanged.
  The same in X-ray and in Wireframe, and after a display change while isolated. Given a BOM line with 2 parts
  selected first, then its secondary overlay is hidden while isolated and back after.
- **R7.b** Given a row with `mesh: null` (R5.c setup), then the button is disabled and its description has the
  reason.
- **R8.a** Given `base` selected and a pair isolated, when the test presses Esc, then all parts are visible and
  `base` is still selected; a second Esc clears the selection. With the export menu open, the first Esc closes the
  menu and the pair stays isolated.
- **R8.b** Given `overlap_pair.py` with pair a/b isolated, when the test sets `offset` 8 through the viewer params,
  then the isolation stays and the magenta box is 2 mm wide; when it sets `offset` 12, then the isolation ends and
  focus is on the section heading. When the test opens another model, the isolation ends.
- **R8.c** Given an isolated pair, when the test moves to the BOM tab with a click, and again with the arrow keys,
  then all parts are visible. Given an isolated pair, when the test clicks `base` in the tree, then all parts are
  visible and `base` is selected.
- **R8.d** Keyboard only: Tab to the first row, Enter isolates, Space on it ends, Enter again, Tab to "Show all",
  Enter ends and focus is on the first row.
- **R9.a** Given an isolated pair, when the test clicks a screen point on `base` (hidden) where nothing visible is
  in front, then nothing is selected; when it clicks a point on `turret`, then `turret` is selected. Edge mode: the
  same with an edge of `base`. The measure tool cannot pick `base`. Move is disabled with the reason.
- **R9.b** Given an unsaved elbow preview, then the rows are disabled with the R9 reason; given explode 50, the
  same. Starting a preview or explode while a pair is isolated ends the isolation.
- **R10.a** A unit test checks that `SKILL.md` and `docs/MODEL_FORMAT.md` name `check_interference` and
  `volume_mm3`, and that `SKILL.md` has "Parts that only touch".
- **R11.a** The ledger lists the shots that changed, and the SHA-256 of every other shot before and after (equal).

## Approach

- `instacad/worker.py`: `interference(parts, names=None, scene=False)`: candidate pairs from unrounded boxes, then
  per pair intersect, normalize, fuse, volume and box in one `try`; constants `MIN_SHARED_MM3`, `MAX_SCENE_PAIRS`,
  `SCENE_SECONDS`. `op_check_interference` for the tool. The build op with `mesh` adds `interference` after the
  reference meshes, with the R5 limits; each mesh in its own `try`.
- `instacad/server.py`: the `check_interference` tool (argument checks as in `mass_properties`); `_result` moves
  `interference` into the scene info, like `checks`. `instacad/viewer_server.py`: encode the overlap meshes as part
  meshes are encoded.
- `instacad/viewer/index.html`, `app.js`, `style.css`: the section, the row buttons, the end-of-isolation routes,
  the Esc order, the disabled reasons. `instacad/viewer/scene.js`: `isolate(names, mesh)` / `clearIsolate()`
  (visibility, opacity over display mode, overlays, magenta mesh), hit tests and edge occlusion on visible parts
  only, and a test hook for the visible names.
- Docs and skill as in R10. Tests: `tests/test_interference.py`, fixtures in `tests/fixtures/`,
  `e2e/interference.spec.ts`.

Rejected:
- Only on demand (a "Check" button): the owner would not see overlaps unless they ask. The check is cheap for small
  models (Assumption 2), so it runs with each scene build, with limits (R5).
- A second, separate worker call for the scene check (its own timeout): it stops a slow boolean, but it needs a
  second publish and generation matching. Not now; R5 limits the work instead. If a real model shows slow builds,
  a later spec can do it.
- A mesh-based overlap test in the viewer: not exact, and the agent needs the same numbers as the owner.
- Minimum clearance between parts that do not touch: spec 022.
- An "allowed overlaps" list in the model file: a file format change. See Open questions.

## Boundaries

- **Always:** report every candidate pair in scope as an interference, a failed pair, or (by its absence) not an
  interference; say when the check is incomplete; keep the `run_model` reply, revisions, `warnings` and the 008 print
  checks as they are.
- **Ask first:** a change to `examples/robot_arm.py`; a new docs shot; a plugin update after 021 (G-plugin).
- **Never:** hide a failed boolean; change the camera on isolate; change the selection on isolate; put the viewer
  token in a kept file.

## Out of scope

- References in the check. Clearance (gap) between parts and swept motion (022). An allowed-overlaps list. A
  permanent hide or isolate per part (024). `render_image` changes (the agent can use 019 `highlight` and
  `transparent` with the two names). The check during a joint preview or with explode. A stop for one slow boolean.

## Open questions

- Author decisions for the owner to confirm:
  1. The check runs with every scene build, in the built pose, with the R5 limits (200 candidate pairs, 5 s, 5 MB
     of meshes).
  2. Threshold 0.001 mm³ (`MIN_SHARED_MM3`), fixed, not a tool argument.
  3. Isolate shows the two parts see-through with the shared volume in magenta, hides all else, and does not move
     the camera.
  4. Isolation ends when the owner leaves the Checks tab.
- Owner chose (a), 2026-10-27. `robot_arm.py` has 5 interferences (Assumption 3). Options: (a) accept that the example shows them
  (a real test case); (b) a later small spec fixes the example and updates the hashes, fixtures and shots; (c) an
  "allowed overlaps" block in the model file (a file format change, a later spec). Author's suggestion: (a) now,
  then (b).
- Owner, optional: a new docs shot `interference` (robot arm, first pair isolated).

## Approval record

2026-10-27 — owner: "Approve 021 with option (a), confirm all four decisions". The spec as critiqued; the four
author decisions (check with every scene build in the built pose with the R5 limits; fixed 0.001 mm³ threshold;
isolate see-through with magenta shared volume and no camera move; isolation ends when leaving the Checks tab);
robot arm option (a): the example keeps its 5 interferences and shows them. No new docs shot (not asked). No gate
approved.
