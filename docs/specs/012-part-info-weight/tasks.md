# 012 tasks

Ordered by dependency. Check a box only after its verification has run.

- [x] **T1** Sources: masses of SG90, MG996R, NEMA17 by length, and the material densities (R2, R6)
  - Acceptance: each value has a source in `docs/STANDARD_PARTS.md` or `docs/MODEL_FORMAT.md`; no guessed value
  - Verify: research agent report 2026-10-24 (read-only), values copied into `instacad/materials.py` and
    `instacad/parts_catalog.py`
  - Files: `instacad/materials.py`, `instacad/parts_catalog.py`, `docs/STANDARD_PARTS.md`, `docs/MODEL_FORMAT.md`
- [x] **T2** `PART_INFO` parsing, default material, revision (R1, R2, R8)
  - Acceptance: R1.a, R2.a, R8.a
  - Verify: `uv run pytest tests/test_weight.py`
  - Files: `instacad/params.py`, `instacad/runner.py`, `instacad/materials.py`
- [x] **T3** Masses in the worker, `run_model` and `measure`, the catalog list (R3–R6)
  - Acceptance: R3.a, R4.a, R4.b, R5.a, R6.a
  - Verify: `uv run pytest tests/test_weight.py`
  - Files: `instacad/worker.py`, `instacad/server.py`, `instacad/parts_catalog.py`, `tests/test_weight.py`
- [x] **T4** Part tab rows (R7) and docs
  - Acceptance: R7.a; `docs/MODEL_FORMAT.md` and the skill describe `PART_INFO`
  - Verify: `npx playwright test e2e/weight.spec.ts`
  - Files: `instacad/viewer/app.js`, `e2e/weight.spec.ts`, `docs/MODEL_FORMAT.md`, `plugin/skills/instacad/SKILL.md`
- [x] **T5** Full suites
  - Verify: `uv run pytest`, `npx playwright test`
