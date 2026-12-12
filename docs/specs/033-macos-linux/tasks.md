# 033 tasks

Ordered by dependency. Check a box only after its verification has run.

- [x] **T1** Portable helper paths (R2)
  - Verify: new unit test; `tests/test_import.py` on Windows; Ubuntu and macOS in CI
  - Files: `instacad/model.py`, `tests/test_import.py`
- [x] **T2** Render checks on every system (R3)
  - Verify: `tests/test_render_views.py`, `tests/test_render.py` on Windows; CI; one PNG artifact run on the branch
  - Files: `tests/test_render_views.py`, `tests/test_render.py`, `.github/workflows/tests.yml` (branch-only step)
- [x] **T3** macOS in the full run, fast job required (R1); `~/Applications` slicers (R8)
  - Files: `.github/workflows/tests.yml`, `instacad/printing.py`, `tests/test_printing.py`
- [x] **T4** README, classifiers, release check (R5, R6 text, R7)
  - Files: `README.md`, `pyproject.toml`, `tests/test_package.py`, `docs/RELEASING.md`
- [x] **T5** Suites alone, Codex code review; with G-push: `ci/033`, full dispatch on the branch, fix, land `main`
- [ ] **T6** R6 on the owner's Mac (after the release that ships 033, or on 0.3.0 as a first pass)

Report: `build-T1-T5.md`; R6 results in `build-T6.md`.
