# 009 tasks

Ordered by dependency. Check a box only after its verification has run. The real install (T4) runs only after T1–T3
pass.

- [x] **T1** `scripts/plugins.py build` and the package templates (R1, R5 Codex package test)
  - Acceptance: `dist/plugins/` with both manifests, both marketplace files, `.mcp.json`, the skill; JSON written with
    `json.dumps`; absolute repo path; version from `pyproject.toml`; `dist/` in `.gitignore`.
  - Verify: `uv run pytest tests/test_plugins.py -k build` (R1.a, R5 Codex part)
  - Files: `scripts/plugins.py`, `plugin/templates/*`, `tests/test_plugins.py`, `.gitignore`

- [x] **T2** `install`, `uninstall`, `restore` (R3, R4)
  - Acceptance: config folders from `CLAUDE_CONFIG_DIR` and `CODEX_HOME`; preflight; backups; sha records in
    `dist/plugin-installs/`; stop on a failed command; a second install changes nothing; restore with the sha rule.
  - Verify: `uv run pytest tests/test_plugins.py -k "install or restore"` (R3.a, R4.a, fake home and fake CLIs)
  - Files: `scripts/plugins.py`, `tests/test_plugins.py`, `tests/fixtures/fake_cli.py`

- [x] **T3** The skill (R2) — after the tool list is final (after 008)
  - Acceptance: `plugin/skills/instacad/SKILL.md`, ≤ 300 lines, self-contained, absolute paths, the loop, the
    measuring rule, one worked example; every public tool named; every argument shown exists in the schema.
  - Verify: `uv run pytest tests/test_plugins.py -k skill` (R2.a); `claude plugin validate` (R5.a)
  - Files: `plugin/skills/instacad/SKILL.md`, `tests/test_plugins.py`

- [x] **T4** Real install and harness checks (R3.b, R6, R7) — orchestrator
  - Verify: `scripts/plugins.py install` on the owner's machine; `claude plugin list`; `codex plugin list`; headless
    runs from a temp folder; results and backups in the ledger.

- [x] **T5** Living docs (R8)
  - Acceptance: `README.md` and `docs/ARCHITECTURE.md`; the README commands run as written.
  - Files: `README.md`, `docs/ARCHITECTURE.md`
