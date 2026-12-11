# 020 tasks

Ordered by dependency. Check a box only after its verification has run.

- [x] **T1** Baseline revisions before any code change (R5)
  - Acceptance: a fixture keeps the revisions of one model (PETG default material, joints, an import) with no print
    settings and with bad print settings, made on the code before 020.
  - Verify: `INSTACAD_WRITE_REV_HASHES=1 uv run pytest tests/test_mass_properties.py -k r5a_old` with `instacad/`
    unchanged, then commit (unit).
  - Files: `tests/test_mass_properties.py`, `tests/fixtures/rev020/`, `tests/fixtures/rev020_revisions.json`
- [x] **T2** Print settings and the revision rule (R1, R5)
  - Verify: `uv run pytest tests/test_mass_properties.py -k "r1 or r5"` (unit).
  - Files: `instacad/printing.py`, `instacad/runner.py`
- [x] **T3** Worker: printed mass, part centers, model totals, `mass_properties` op; server tool and scene fields
  (R2–R4)
  - Verify: `uv run pytest tests/test_mass_properties.py tests/test_weight.py tests/test_bom.py` (unit).
  - Files: `instacad/worker.py`, `instacad/server.py`, `tests/test_mass_properties.py`
- [x] **T4** Viewer: Part tab rows, the Model list, the preview-pose center (R6, R7)
  - Verify: `npx playwright test e2e/weight.spec.ts` (e2e, Chromium).
  - Files: `instacad/viewer/app.js`, `instacad/viewer/style.css` (if needed), `e2e/weight.spec.ts`
- [x] **T5** Docs and skill (R8)
  - Verify: `uv run pytest tests/test_mass_properties.py -k r8a tests/test_plugins.py` (unit).
  - Files: `docs/MODEL_FORMAT.md`, `docs/FEATURES.md`, `docs/ARCHITECTURE.md`, `plugin/skills/instacad/SKILL.md`
- [x] **T6** Shots, full runs, code review (R9)
  - Verify: shots compare, `--update-snapshots` for the changed shots, compare twice with SHA-256; `uv run pytest`;
    `npx playwright test`; Codex code review (read-only).
  - Files: `docs/media/shots/*.png`
- [x] **T7** Harness check (owner request, 2026-10-26): `mass_properties(robot_arm.py)` and with
  `joints={"elbow": 0}` through the plugin MCP server
  - Verify: [Live] 2026-10-26 (session 4): `center_of_mass` (11.78, 0.64, 38.61) → (10.57, 0.64, 43.09) mm;
    `mass_used_total_g` 205.4 in both.
