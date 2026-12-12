# 034 tasks

Ordered by dependency. Check a box only after its verification has run.

- [x] **T1** Marker, required list, tier test, saved collection (R1, R2)
  - Acceptance: R1.a-c, R2.a.
  - Verify: `uv run --no-sync pytest -m fast`; `uv run --no-sync pytest tests/test_fast_tier.py`; collect-only diff
  - Files: `pyproject.toml`, `tests/conftest.py`, `tests/fast_required.txt`, `tests/test_fast_tier.py`
- [x] **T2** POSIX twins of the Windows-only fixtures (R6)
  - Acceptance: the shims are chosen by `sys.platform`; Windows behaviour unchanged.
  - Verify: `uv run --no-sync pytest tests/test_plugins.py tests/test_print.py` (Windows); Linux in CI
  - Files: `tests/test_plugins.py`, `tests/test_print.py`
- [x] **T3** `tests` workflow and `scripts/check_junit.py` (R3, R4, R7)
  - Acceptance: R3, R4, R7 as written; the hardening guide read first.
  - Verify: review; CI on `ci/034` (after G-push)
  - Files: `.github/workflows/tests.yml`, `scripts/check_junit.py`
- [x] **T4** Docs (R5)
  - Files: `docs/TESTING.md`, `AGENTS.md`
- [x] **T5** Timing (3 runs), full suite alone, Codex code review; then, with G-push: branch `ci/034`, CI runs, `docker`
  dispatch, a red run on purpose, fast-forward `main`

Report: `build-T1-T5.md` (provenance, changes, commands and results, Deviations, Worked around, Hindsight, Handoff).
