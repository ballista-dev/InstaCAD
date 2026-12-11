# 005: Joints and motion preview

**Status:** Verified (e2e) · **Owner approval:** delegated to Fable (2026-10-23), owner reviews in the morning · **Gates needed:** none
**Related:** spec 001 (model format, revision), 002 (viewer, scene, selection), 003 (history), 004 (`PLACEMENTS`,
byte-span rewrite, `history.write`, gizmo), the approved mock `docs/mockups/v1/project/Main.dc.html` (Joints section
in the left sidebar, Joint preview in the Params tab, Joints tab), `docs/OWNER_QUESTIONS.md` row "How far do robots go
in v1?" (multi-part assemblies with simple joints, hinge and slider, a slider to preview motion, each part exports on
its own, no physics and no URDF). Critique: `docs/review/005-spec-codex.md`.

## Why

The owner builds small robots. A robot is several parts joined by hinges and sliders. The owner wants to see the
assembly move before printing: drag a slider, and the arm turns. The agent must also be able to set joints and
check a pose, for example "is the gripper above the base at 90°?".

## Assumptions

1. A joint tree is enough for v1: each part has at most one parent joint. Closed loops (four-bar linkages) are not
   supported. — The owner's examples (robot arm, gripper) are trees.
2. The browser and the worker give the same pose when both use the matrix rule below. — R6.a compares them.

## Model format addition

```python
JOINTS = {                           # optional
    "shoulder": {"type": "hinge", "parent": "turret", "child": "upper_arm",
                 "origin": [0.0, 0.0, 40.0], "axis": [0.0, 1.0, 0.0],
                 "min": -90.0, "max": 90.0, "value": 30.0},
    "lift": {"type": "slider", "parent": "base", "child": "carriage",
             "origin": [0.0, 0.0, 0.0], "axis": [0.0, 0.0, 1.0], "min": 0.0, "max": 50.0, "value": 10.0},
}
```

- `JOINTS` is an optional top-level assignment, at most one, a literal dict read with `ast`.
- A `fixed` joint (`{"type": "fixed", "parent": …, "child": …}`, no other fields) attaches a child rigidly to
  its parent (`J = I`), for example a servo in a moving link (007). It has no slider and no value.
- Fields of a hinge or slider, all required: `type` (`hinge` or `slider`); `parent` and `child` (part names); `origin` (three finite
  numbers, mm) and `axis` (three finite numbers, not all 0, normalized by the reader), both in model coordinates in
  the **zero pose** (after `PLACEMENTS`, with every joint value at 0); `min`, `max`, `value` (finite numbers, `min ≤
  value ≤ max`; degrees for a hinge, mm for a slider). A bool is not a number.
- Rules: names match `[A-Za-z0-9_-]+`; a child has at most one parent joint; no cycles; parent and child are
  different. A break gives `params` with the line. Part names are checked by the worker after `build` (code `part`).
- **Pose rule** (column vectors, 4 × 4 matrices): a part that is no joint's child has `F = I`. For a joint with
  parent `P` and child `C`: `F_C = F_P · J`, where for a hinge `J = T(o) · R(a, value) · T(−o)` (rotation by `value`
  degrees about the unit axis `a`, right-hand rule), for a slider `J = T(a · value)`, and for a fixed joint `J = I`. `o` and `a` are the zero-pose
  values from the file. So a joint's axis moves with its parent. The worker applies `F` to each part after
  `PLACEMENTS`.

## Mock regions

| Mock region | This spec |
|---|---|
| Left: Joints section, "Joints · N", one row per joint with the name and "hinge · 30°" | Built |
| Params tab: Joint preview section, one slider per joint with the value, and the note "Preview only. Moves parts without rebuilding." | Built |
| Right: Joints tab: the selected joint's fields, Save pose and Reset | Built (the mock does not show this tab open; the layout follows the Part tab) |

## Requirements

| ID | Requirement | Label | Verify at | Gate |
|---|---|---|---|---|
| R1 | The parser reads `JOINTS` with the rules above. | [Prop] | unit | — |
| R2 | The worker applies the pose rule after `PLACEMENTS` and before measure, inspect, render, export, checks and mesh. All tools see the posed parts. An optional `joints` argument on `run_model`, `open_viewer`, `render_image`, `measure`, `inspect` and `export` overrides values for that call only. The whole argument is checked before the worker runs (unknown joint, wrong type, out of range): any break gives `params` and nothing runs. | [Prop] | unit | — |
| R3 | Revision: the 001 revision also hashes the canonical effective joint values (the file values with the overrides). Results and `/api/model` return `joints` with the effective values. `expect_revision` compares this revision. | [Prop] | unit | — |
| R4 | `export` writes each part on its own file in the effective pose. With `pose="zero"`, it writes the zero pose. | [Prop] | unit | — |
| R5 | MCP tool `set_joints(path, values, note?)`: checks the whole request first (nothing is written on any break), then writes the new `value` fields with the 004 byte-span rewrite and `history.write` (retry on, author `agent`, label `shoulder 30° → 45°` or `lift 10 mm → 20 mm`, first two joints then `+N more`), then rebuilds with no overrides and publishes. | [Prop] | unit | — |
| R6 | Scene: meshes, edges and hints are in the effective pose (as all tools see them). The scene also has, per part, the pose matrix `F` and, per joint, its fields and the parts it moves (the child and every part below it). Selection and `get_selection` use these posed coordinates, as in 002. | [Prop] | unit | — |
| R7 | Preview: each slider in Joint preview moves, in the browser, the child and every part below it, live while dragging, without a rebuild, with the pose rule (the page applies `F_preview · F⁻¹` to each part's mesh). The shown value updates. Parts that the active slider moves get the note "moving" in the Parts tree. A joint row (a button) selects the joint and draws its axis as a line in the current preview pose: through `F_P,preview · o`, with the direction `F_P,preview` applied to `a`. The page sets `mesh.matrix` from `F_preview · F⁻¹` (`matrixAutoUpdate = false`). Fixed joints have no slider. | [Prop] | e2e | — |
| R8 | Unsaved preview: while any slider differs from the shown scene's effective joint value (`joints` in `/api/model`), the page shows "Unsaved pose" next to Save pose, and Pick (the canvas and the Parts tree), Measure, the gizmo and Export ▾ are disabled with the reason "Save or reset the pose first". So the owner and the agent never point at different poses. When the first slider moves, the current selection is marked stale (002 R9). | [Prop] | e2e | — |
| R9 | Save pose and Reset: the Joints tab shows the selected joint's fields, Save pose and Reset. Save pose sends all preview values with the shown generation to `POST /api/joints`. The server takes the model lock, then checks the generation (an old one gets 409 and nothing changes), then writes like R5 with author `you`. During the request the sliders are read-only. On success, the new scene comes as usual. On a 409 or a failure, the preview values stay, and the page shows the error. Reset puts the sliders back to the shown scene's effective values. Save pose writes the shown slider values; if the scene used joint overrides, the Joint preview shows the 004 R8 trial note. A new scene resets the preview; the notice "Pose preview reset: the model changed" shows only when the new effective values differ from the slider values (so not after the page's own save). | [Prop] | e2e | — |
| R10 | Gizmo on jointed parts: the 004 gizmo and the Part tab placement fields are disabled for a part that a joint moves, with the reason "This part moves with joint <name>. Change the joint, or ask the agent.", and for a part that is a joint's parent, with the reason "This part is in joint <name>. Ask the agent to move it." The agent's `set_placement` stays allowed. | [Prop] | e2e | — |
| R11 | The Joints section lists every joint with "hinge · 30°", "slider · 10 mm" or "fixed", from the shown scene's effective values. Empty state: "No joints. Ask the agent to add one." | [Prop] | e2e | — |
| R12 | Accessibility: joint rows are buttons. Each slider has a label with the joint name, `min`, `max`, a step of 1 (degree or mm), and `aria-valuetext` such as "30 degrees" or "10 mm". Save pose and Reset keep focus after the update. | [Prop] | e2e | — |
| R13 | `examples/robot_arm.py`: a base, a turret on a hinge (Z), an upper arm on a hinge (Y), a forearm on a hinge (Y), and a gripper on a slider. It uses `PARAMS` and builds valid closed solids. | [Prop] | unit | — |

### Acceptance

- **R1.a** Given a joint whose child is already the child of another joint, a cycle, a zero axis, an origin with two
  numbers, or `min > max`, then the code is `params` with the line. Given an unknown part, then the code is `part`.
- **R2.a** Given a test model with two hinges in a chain on non-parallel axes, both at non-zero values, an offset
  origin, a slider below them, and a non-identity placement on the first part, then three marked points on the last
  part (from `inspect`) equal the points from an independent numpy computation of the pose rule in the test, within
  0.01 mm, and a marked edge's direction matches within 0.01°.
- **R2.b** Given `joints={"shoulder": 200}` with `max` 90, or an unknown joint, or `{"shoulder": "x"}`, then the code
  is `params`, and no worker runs.
- **R3.a** Given the same file and params, when `run_model` runs with `joints={"shoulder": 0}` and then with
  `{"shoulder": 45}`, then the revisions differ, and each result shows its joint values.
- **R4.a** Given `export(format="stl")`, then one file per part exists, in the file pose. With `pose="zero"`, the
  upper arm's bbox equals its zero-pose bbox.
- **R5.a** Through a real MCP session, `set_joints({"shoulder": 45})` changes only the value bytes in the file, adds
  a history node with the label `shoulder 30° → 45°`, and `measure` shows the new pose. Given `{"shoulder": 45,
  "elbow": 999}`, then nothing is written, and the history is the same. Undo goes back to 30.
- **R6.a** Given `robot_arm.py` saved with the shoulder at 30, then the first scene shows the posed parts, and a face
  selected on the forearm has a center and normal equal to the worker's posed face within 0.01.
- **R7.a** Given the viewer with `robot_arm.py`, when the test moves the shoulder slider to 60, then the forearm
  mesh's world bbox in the page equals the worker's `measure` result for `joints={"shoulder": 60}` within 0.05 mm,
  and no request was sent.
- **R8.a** Given an unsaved preview, then the Pick, Measure, Move and Export ▾ controls are disabled with the reason.
  After Reset, they work again.
- **R9.a** Given the slider at 60, when the test clicks Save pose, then the file says `"value": 60.0` for the
  shoulder, and the history has the node by `You`. Given a test hook that publishes another scene while the save
  waits for the lock, then the answer is 409, and the file and history are the same. Given the agent publishes a new
  scene while the owner drags, then the preview resets with the notice.
- **R10.a** Given the forearm selected, then Move is disabled with the reason.
- **R11.a** Given `robot_arm.py`, then the Joints section shows 6 rows (4 moving joints and 2 `fixed` joints for the servos, 007 R8) with the types
  and values from the file.
- **R12.a** Given keyboard only, the test selects a joint row, moves its slider with the arrow keys, saves, and
  resets.

## Approach

- `instacad/params.py`: read `JOINTS`, check the rules, `rewrite_joint_values` with the 004 span rewrite.
- `instacad/joints.py` (pure Python, numpy only): the pose rule. The worker uses it. The same rule is in
  `instacad/viewer/joints.js` for the preview.
- `instacad/runner.py`: the revision includes the effective joint values.
- `instacad/worker.py`: build → placements → pose → the operation.
- `instacad/server.py`: `set_joints`; the `joints` argument. `instacad/viewer_server.py`: `POST /api/joints`, with the
  generation check inside the model lock (004 writes get the same order).
- Viewer: the Joints section, the Joint preview sliders, the Joints tab, the R8 and R10 rules.
- **Rejected:** URDF (owner: not in v1); a physics engine (owner: no physics); build123d `RigidJoint` objects (they
  live inside model code, so the viewer could not preview them without a rebuild); a gizmo on jointed parts that
  converts world moves into zero-pose placements (hard to predict for the owner; R10 disables it instead).

## Boundaries

- **Always:** the browser preview never writes the file; only Save pose and `set_joints` write; check a whole request
  before any write.
- **Ask first:** closed-loop joints; joint types other than hinge and slider.
- **Never:** collision response or physics.

## Out of scope

- Collision and interference checks (owner: not in v1).
- URDF export, animation recording, inverse kinematics.

## Open questions

- None.

## Approval record

**2026-10-23 — Approved (delegated: Fable, 2026-10-23).** Verdict: APPROVE WITH CHANGES. Fable checked the pose rule
(`F_C = F_P · J`, column vectors, zero-pose origin and axis) and found it correct, and found that R8 does not go
against the owner's viewer-tools answer. Required changes, all applied:

1. R8, R9, R11: "unsaved" and Reset compare with the shown scene's effective joint values, not the file values.
2. R10: the gizmo is also disabled for a joint's parent part.
3. R9: no reset notice after the page's own save.
4. R7: the axis line is drawn in the current preview pose.

Non-binding notes taken: compute `F` parents first; set `mesh.matrix` directly; Pick disabled includes the tree; the
selection goes stale on the first slider move; the slider label form; the mock shows 2 joints, `robot_arm.py` has
more (reason in the mock compare); the R2.a test must not import `instacad/joints.py`.

**Orchestrator addition after the approval (2026-10-23):** the `fixed` joint type, needed by 007 R8 (a servo must move
with the link it sits in). Sent to Fable with the 007 review: **confirmed** (2026-10-23). With it, R11.a expects 6 rows.
