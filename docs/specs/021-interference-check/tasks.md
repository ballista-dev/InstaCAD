# 021 tasks

Ordered by dependency. Check a box only after its verification has run.

- [x] **T1** Worker: candidate pairs, intersect, normalize, threshold, order, failures, part warnings; the
  `check_interference` op and tool (R1–R3)
  - Acceptance: R1.a–R1.d, R2.a–R2.f, R3.a, R3.b.
  - Verify: `uv run --no-sync pytest tests/test_interference.py` (unit).
  - Files: `instacad/worker.py`, `instacad/server.py`, `tests/test_interference.py`, `tests/fixtures/` (new
    fixtures)
- [x] **T2** Scene: `interference` in scene builds, meshes, limits; out of the `run_model` reply (R4, R5)
  - Acceptance: R4.a–R4.c, R5.a–R5.d.
  - Verify: `uv run --no-sync pytest tests/test_interference.py tests/test_render_views.py
    tests/test_mass_properties.py` (unit).
  - Files: `instacad/worker.py`, `instacad/server.py`, `instacad/viewer_server.py`, `tests/test_interference.py`
- [x] **T3** Viewer: the Interference section and its rows (R6)
  - Acceptance: R6.a, R6.b.
  - Verify: `npx playwright test e2e/interference.spec.ts` (e2e, Chromium).
  - Files: `instacad/viewer/index.html`, `instacad/viewer/app.js`, `instacad/viewer/style.css`,
    `e2e/interference.spec.ts`
- [x] **T4** Viewer: isolate, end routes, Esc order, hidden picks, locks (R7–R9)
  - Acceptance: R7.a, R7.b, R8.a–R8.d, R9.a, R9.b.
  - Verify: `npx playwright test e2e/interference.spec.ts` (e2e, Chromium).
  - Files: `instacad/viewer/app.js`, `instacad/viewer/scene.js`, `instacad/viewer/ui.js` (if needed),
    `e2e/interference.spec.ts`
- [x] **T5** Docs and skill (R10)
  - Verify: `uv run --no-sync pytest tests/test_interference.py -k r10a tests/test_plugins.py` (unit).
  - Files: `docs/MODEL_FORMAT.md`, `docs/FEATURES.md`, `docs/ARCHITECTURE.md`, `plugin/skills/instacad/SKILL.md`
- [x] **T6** Shots (R11), full runs, code review
  - Verify: shots compare, `--update-snapshots` for the changed shots, compare twice with SHA-256;
    `uv run --no-sync pytest`; `npx playwright test`; Codex code review (read-only).
  - Files: `docs/media/shots/*.png`
- [x] **T7** Harness check (after a plugin update, only with G-plugin): `check_interference(robot_arm.py)` in Claude
  Code gives the 5 pairs of Assumption 3.
  - [Live] 2026-10-27 (session 4), Claude Code, plugin 0.1.6: `check_interference(examples/robot_arm.py)` gave the 5 pairs of Assumption 3 in the same order (turret/upper_arm 4310.613, forearm/gripper 3840, upper_arm/forearm 2348.16, elbow_servo/forearm 2312.8, shoulder_servo/upper_arm 2213.884 mm³); `pairs_total` 21, `pairs_tested` 10, `failed` and `part_warnings` empty, revision `9fe0c342f0d4bb8c`.
