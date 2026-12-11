# 008 tasks

Ordered by dependency. Check a box only after its verification has run. Tier 1 is T1–T3. Tier 2 is T4.

- [x] **T1** Checks in the worker and `check_printable` (R1, R5)
  - Acceptance: zero-pose checks, the 6 orientations, `ok`, standard parts skipped; checks built in the same call as
    the scene; `printer.json` read with the schema.
  - Verify: `uv run pytest tests/test_print.py -k check` (R1.a, R1.b, R1.c)
  - Files: `instacad/worker.py`, `instacad/printing.py`, `instacad/server.py`, `tests/test_print.py`

- [x] **T2** `send_to_slicer` and slicer resolution (R2, R3)
  - Acceptance: one worker call, one 3MF, atomic replace, launch only after the file is complete, argument list, no
    shell, null streams, detached; the resolution order with warnings.
  - Verify: `uv run pytest tests/test_print.py -k slicer` (R2.a with a fake slicer at a path with a space and a
    non-ASCII character, R2.b, R3.a)
  - Files: `instacad/printing.py`, `instacad/worker.py`, `instacad/server.py`, `tests/fixtures/fake_slicer.py`

- [x] **T3** Params tab Print checks lines (R4 Tier 1 part)
  - Verify: `npx playwright test e2e/print.spec.ts -g lines`
  - Files: `instacad/viewer/ui.js`, `e2e/print.spec.ts`

- [ ] **T4** Tier 2: Checks tab, Edit bed, Send to slicer button, keyboard (R4, R6); Export ▾ if 002 deferred it
  - Verify: `npx playwright test e2e/print.spec.ts` (R4.a, R6.a)
  - Files: `instacad/viewer/*.js`, `instacad/viewer_server.py`, `e2e/print.spec.ts`
