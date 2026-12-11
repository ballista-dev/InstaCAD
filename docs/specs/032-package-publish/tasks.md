# 032 tasks

- [x] **T1** Metadata, `instacad` script, `--version` (R1). Verify: `tests/test_package.py`.
- [x] **T2** Public marketplace: templates, `plugins.py build --public`, generated files committed (R2). Verify: `tests/test_package.py`, `tests/test_plugins.py`.
- [x] **T3** `server.json` and the README `mcp-name` line (R3). Verify: `tests/test_package.py`.
- [x] **T4** `release.yml`, hand-started (R4). Verify: review; first real run is the owner's.
- [x] **T5** README for users, developer setup in CONTRIBUTING (R5). Verify: the owner reads it.
- [x] **T6** `scripts/smoke_install.py` (R6). Verify: cold-cache run passes.
- [x] **T7** Demo GIF (R7). Verify: `npx playwright test -c playwright.demo.config.ts`, then `scripts/make_demo_gif.py`.
- [x] **T8** Full suites (ledger 2026-12-11-session1), then push with the tag `v0.2.0` (G-push, owner OK 2026-12-11).
