# 018 tasks

Ordered by dependency. Check a box only after its verification has run.

- [x] **T1** License metadata (R11). R11.a passed after `uv sync` (2026-10-26).
  - Acceptance: R11.a.
  - Verify: `uv sync`, then the R11.a command (unit).
  - Files: `pyproject.toml`, `uv.lock`, `package.json`
- [x] **T2** Standard parts example (R10)
  - Acceptance: R10.a.
  - Verify: `uv run pytest tests/test_examples.py` (unit).
  - Files: `examples/standard_parts.py`, `tests/test_examples.py`
- [x] **T3** Images from the control port (R9)
  - Acceptance: `/call` for `render_image` has `images` with one base64 PNG; the e2e suite still passes.
  - Verify: `npx playwright test e2e/smoke.spec.ts` (e2e), then the full run in T6.
  - Files: `e2e/serve.py`
- [x] **T4** Shots config and guard (R2, R4, R6, R7, R8)
  - Acceptance: R6.a, R7.a pass; `npx playwright test` does not list shot tests (R1.b).
  - Verify: `npx playwright test -c playwright.shots.config.ts docs/media/shots/guard.spec.ts` (e2e).
  - Files: `playwright.shots.config.ts`, `docs/media/shots/guard.ts`, `docs/media/shots/guard.spec.ts`,
    `docs/media/shots/teardown.ts`
- [x] **T5** The 15 shots (R1, R3, R5, R8, R9)
  - Acceptance: R1.a, R2.a, R3.a, R3.b, R5.a, R8.a, R9.a.
  - Verify: the R1 command, then compare mode twice with hashes and times (e2e).
  - Files: `docs/media/shots/shots.spec.ts`, `docs/media/*.png`
- [x] **T6** Docs and full runs (R12, R1.b). e2e 95 passed; pytest 398 passed
  - Acceptance: R12; `npx playwright test` 95 passed; `uv run pytest` 0 failed.
  - Verify: both full runs (unit, e2e).
  - Files: `README.md`, `docs/media/README.md`, `docs/TESTING.md`, `docs/FEATURES.md`
