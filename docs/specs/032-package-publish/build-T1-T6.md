Status: done

# 032 T1–T6 build report

- Agent: Claude Code (desktop app), model claude-opus-5-5 · Date: 2026-12-11 · Base: overnight/v1 c625d05 · Machine: owner's Windows 11 PC

## Verification
- `uv run --no-sync pytest -q tests/test_package.py tests/test_plugins.py tests/test_mcp_session.py`: 37 passed, 1 failed: `test_project_mcp_json_starts_the_server` (its `uv run` must sync the version bump, and this session's running `instacad-mcp.exe` locks the venv: os error 32, in the captured stderr). In a fresh venv (`UV_PROJECT_ENVIRONMENT` in the scratchpad) that test passed; `test_r8a` there took 4.5 s against its 3 s bound twice (cold venv under Temp; it passed in the main venv in both full runs). [Test]
- `uv run --no-sync python scripts/smoke_install.py` (empty uv cache): build 1.0 s, warm-up 29.5 s (`instacad 0.2.0`), server start 2.2 s, `run_model` → box, lid 5.7 s, viewer files index.html 20255 B, app.js 76728 B, vendor/three.module.js 662772 B. Passed. [Test]
- Full runs on bf6ace7 (030), during which 032 files were being edited: pytest 505 passed, 3 failed (two `test_plugins` cache paths at 0.1.6 after the mid-run bump to 0.2.0, and `test_project_mcp_json` as above; `test_plugins` passed on the final state). Playwright 116 passed, 1 failed: `panels.spec.ts` R6.a read the boxes before the panels settled after a resize (1 of 3 repeats). The test now waits for the expected width; `--repeat-each=5`: 70 passed. [Test]

Deviations: R7 (demo) was added after the critique as an amendment. The repo venv keeps 0.1.6 metadata until `uv sync` can run with no InstaCAD server open.
Worked around: none
Hindsight: do not edit tracked files while a full suite runs; it costs a rerun.

## Handoff
- Next step: T7 demo, T8 full suites and push.

## T7 (demo, R7)
- `npx playwright test -c playwright.demo.config.ts`: 1 passed (24 s) after three fixes to the script (the iframe frame looked up too early; a hidden Face button at 880 px, so the stage is 1440 × 810; the chassis face center is covered by the motor, so the pick clicks a visible chassis point). `scripts/make_demo_gif.py`: `docs/media/demo.gif` 3.03 MB, `docs/media/demo.mp4` 0.33 MB. Frames checked by eye: rover built, print checks, face pick card, chassis_length 100 → 120 with a History step. [Test]

## 0.2.1: PyPI cutover (R2)
- 0.2.0 was published to PyPI by the release workflow (owner approved). 0.2.1 switches `PUBLIC_SOURCE` to `instacad==<version>`, so the plugins and the README install from PyPI; git is no longer needed. The tag is pushed and released before `main`, so the marketplaces never point at a version PyPI does not have.
