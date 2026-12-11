# 007 tasks

Ordered by dependency. Check a box only after its verification has run. Tier 1 is T1–T4. Tier 2 is T5.

- [x] **T1** `docs/STANDARD_PARTS.md` from the research (R6) — research agent, not the worker
  - Acceptance: every size with its source document and URL, or **Unverified**; the frame; `cutout`; the `fixed`
    joint rule. Source: `%TEMP%\claude\research-007\dims.md` (2026-10-23).
  - Files: `docs/STANDARD_PARTS.md`

- [x] **T2** bd_warehouse (R3)
  - Acceptance: `uv add bd_warehouse==0.4.0`; a gear, a threaded rod, a screw with a nut, a bearing build in the worker;
    the full suite passes. If it fails: R3 Blocked with the error, the rest continues.
  - Verify: `uv run pytest tests/test_parts.py -k warehouse` (R3.a); `uv run pytest`
  - Files: `pyproject.toml`, `uv.lock`, `tests/test_parts.py`

- [x] **T3** `StdPart`, SG90, catalog, marking (R1, R2, R4, R5)
  - Acceptance: `instacad/parts.py` (worker side), `instacad/parts_catalog.py` (no CAD imports), the label read before
    placements and joints, `list_standard_parts`.
  - Verify: `uv run pytest tests/test_parts.py` (R1.a–c for SG90, R2.a, R4.a, R5.a); the test numbers are typed from
    `docs/STANDARD_PARTS.md`
  - Files: `instacad/parts.py`, `instacad/parts_catalog.py`, `instacad/worker.py`, `instacad/server.py`,
    `tests/test_parts.py`

- [x] **T4** Viewer note and Part tab line (R7); `robot_arm.py` with servos and `fixed` joints (R8)
  - Verify: `npx playwright test e2e/parts.spec.ts` (R7.a); `uv run pytest tests/test_parts.py -k robot_arm` (R8.a)
  - Files: `instacad/viewer/ui.js`, `examples/robot_arm.py`, `e2e/parts.spec.ts`

- [x] **T5** Tier 2: MG996R and NEMA17 (R1, R2 for them)
  - Verify: `uv run pytest tests/test_parts.py -k "mg996r or nema17"`
