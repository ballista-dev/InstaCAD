# 005 tasks

Ordered by dependency. Check a box only after its verification has run.

- [x] **T1** `JOINTS` parser, pose math and worker (R1, R2, R3, R4, R6, R13)
  - Acceptance: the schema with `fixed`; `instacad/joints.py` (numpy, `F_C = F_P · J`, parents first); the worker
    poses after placements; the `joints` argument checked before any run; the revision includes the effective joint
    values; export `pose="zero"`; the scene has `F` per part and the joint list; `examples/robot_arm.py`.
  - Verify: `uv run pytest tests/test_joints.py` (R1.a, R2.a with an independent numpy computation, R2.b, R3.a, R4.a)
  - Files: `instacad/params.py`, `instacad/joints.py`, `instacad/worker.py`, `instacad/runner.py`,
    `examples/robot_arm.py`, `tests/test_joints.py`

- [x] **T2** `set_joints` and `POST /api/joints` (R5, R9 server side)
  - Acceptance: whole-request check, byte-span rewrite through `history.write`, labels, generation check inside the
    model lock.
  - Verify: `uv run pytest tests/test_joints.py -k "set_joints or api"` (R5.a, R9.a hook test)
  - Files: `instacad/server.py`, `instacad/viewer_server.py`, `instacad/params.py`, tests

- [x] **T3** Viewer: Joints section, Joint preview, Joints tab (R7, R8, R9, R10, R11, R12)
  - Acceptance: sliders move parts with `F_preview · F⁻¹`; axis line; "moving" note; unsaved-pose rules; Save pose
    and Reset; reset notice rule; gizmo disabled for jointed parts; keyboard and labels.
  - Verify: `npx playwright test e2e/joints.spec.ts` (R6.a, R7.a, R8.a, R9.a, R10.a, R11.a, R12.a)
  - Files: `instacad/viewer/joints.js`, `instacad/viewer/ui.js`, `instacad/viewer/scene.js`, `e2e/joints.spec.ts`
