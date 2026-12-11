# 019 tasks

Ordered by dependency. Check a box only after its verification has run.

- [x] **T1** Baseline hashes before any code change (R10)
  - Verify: `INSTACAD_WRITE_RENDER_HASHES=1 uv run pytest tests/test_render_views.py`, commit `4131dad` (unit).
  - Files: `tests/test_render_views.py`, `tests/fixtures/render_hashes.json`
- [x] **T2** Renderer: directions, see-through, highlight, styles (R1, R4–R6)
  - Verify: `uv run pytest tests/test_render.py tests/test_render_views.py` (unit).
  - Files: `instacad/render.py`
- [x] **T3** Worker and tool: views, checks, result shape, size limits (R2, R3, R7–R9)
  - Verify: `uv run pytest tests/test_render_views.py` (unit).
  - Files: `instacad/worker.py`, `instacad/server.py`, `tests/fixtures/two_boxes.py`, `tests/fixtures/build_mark.py`
- [x] **T4** Docs and skill (R12)
  - Verify: `tests/test_render_views.py::test_r12a_skill_text`, `tests/test_plugins.py` (unit).
  - Files: `plugin/skills/instacad/SKILL.md`, `docs/MODEL_FORMAT.md`, `docs/FEATURES.md`
- [x] **T5** Full runs, plugin 0.1.4 update (G-plugin, owner 2026-10-26), harness check (R11). Full runs and plugin
  update done; R11.a [Live] 2026-10-26 (session 4, plugin 0.1.5): 2 images received
  - Verify: `uv run pytest`, `npx playwright test`, shots compare; `scripts/plugins.py update`; R11.a in Claude Code.
  - Files: `pyproject.toml`, `uv.lock`
