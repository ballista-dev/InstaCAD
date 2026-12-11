# 009: Plugins for Claude Code and Codex

**Status:** Verified (harness) · **Owner approval:** delegated to Fable (2026-10-23), owner reviews in the morning · **Gates needed:** G-plugin (allowed for the overnight run:
install into the owner's Claude Code and Codex, with a backup of each config file, and a record of what changed and
how to undo it)
**Related:** spec 001 (server, `.mcp.json`, `docs/MODEL_FORMAT.md`), 002–008 (the tools the skill teaches),
`docs/OWNER_QUESTIONS.md` rows "How does the agent connect?" (one MCP server, thin plugin packages for Claude Code
and Codex: MCP config + a skill that teaches the model conventions, no CLI in v1), "Platforms?", "Which gates may
the overnight run use without asking?". Research of 2026-10-23 (ledger): Claude Code 2.1.309 and Codex 0.164.0
plugin formats. Critique: `docs/review/009-spec-codex.md`.

## Why

Today the server works only inside this repo, through the project `.mcp.json`. The owner wants to open any folder
in Claude Code or Codex and say "make me a bracket", and the agent must know the tools and the model conventions.
A plugin per harness gives the MCP server and a skill, installed once.

## Assumptions

1. Claude Code 2.1.309: a plugin is a folder with `.claude-plugin/plugin.json`, `.mcp.json` and `skills/<name>/
   SKILL.md`. A local marketplace has `.claude-plugin/marketplace.json`. `claude plugin marketplace add <path>` and
   `claude plugin install instacad@<marketplace>` work without prompts. `claude -p --plugin-dir <dir>` loads a plugin
   for one session. — From `claude plugin --help` and the docs (research, 2026-10-23). T1 checks with `claude plugin
   validate`.
2. Codex 0.164.0: a plugin has `.codex-plugin/plugin.json` (`skills`, `mcpServers`) and `.mcp.json`. A local
   marketplace has `.agents/plugins/marketplace.json`. `codex plugin marketplace add <path>` and `codex plugin add
   instacad@<marketplace>` install it. Codex copies a plugin into its cache, so the MCP command must use an absolute
   path to the repo. — From `codex plugin --help` and the bundled plugins (research). T1 checks it.
3. `codex exec` can call the plugin's MCP tools without a prompt when the server's `default_tools_approval_mode` is
   `approve`, passed with `-c` for that run only. — **Unverified**. If it fails, R7 stays Unverified, and the report
   says so.

## Requirements

| ID | Requirement | Label | Verify at | Gate |
|---|---|---|---|---|
| R1 | `scripts/plugins.py build` writes `dist/plugins/` (`dist/` is added to `.gitignore`): a marketplace `instacad-local` with one plugin `instacad`, with both manifests (`.claude-plugin/plugin.json`, `.codex-plugin/plugin.json`), both marketplace files (`.claude-plugin/marketplace.json`, `.agents/plugins/marketplace.json`), `.mcp.json` and `skills/instacad/SKILL.md`. All JSON is written with `json.dumps` (no text substitution of paths). The MCP command is `uv run --directory <absolute repo path> instacad-mcp`. The version is the `pyproject.toml` version. The skill is self-contained (no links to repo files). | [Prop] | unit | — |
| R2 | The skill teaches: the model file format in short (all blocks); **absolute model paths** in every tool call (the server's working directory is the repo, not the user's folder); the loop (write the file → `run_model` → `render_image` → `measure` / `inspect` → fix); `open_viewer` and telling the user the URL; `get_selection` when the user says "this face"; millimetres and axes; standard parts; `check_printable` and `send_to_slicer`; `set_params` and the history tools; and the rule "never claim a size without measuring it". It has one complete worked example. At most 300 lines. | [Prop] | unit | — |
| R3 | `scripts/plugins.py install`: (1) Preflight: each harness on PATH; an existing marketplace `instacad-local` that points somewhere else stops the install with a message (it is never replaced). (2) For each file the commands may change (Claude, in `CLAUDE_CONFIG_DIR` or `~/.claude`: `settings.json`, `plugins/known_marketplaces.json`, `plugins/installed_plugins.json`; Codex, in `CODEX_HOME` or `~/.codex`: `config.toml`), it records whether the file exists and its sha256, and copies an existing file to `<file>.instacad-backup-<timestamp>`. (3) It runs `claude plugin marketplace add`, `claude plugin install instacad@instacad-local`, `codex plugin marketplace add` and `codex plugin add instacad@instacad-local`, and records each exit code and output. (4) It records the sha256 of each file after the install in `dist/plugin-installs/install-<timestamp>.json` (a folder that `build` never touches), and a copy goes to `docs/ledger/`. A failed command stops the rest, and the script prints what ran and the undo commands. Running it again when already installed changes nothing. A harness not on PATH is skipped. It never changes approval settings. | [Prop] | unit | G-plugin |
| R4 | `uninstall` runs the matching remove commands. `restore <timestamp>` (the timestamp must match an install record) puts back each backup only if the file's current sha256 equals the recorded after-install sha256. Otherwise it stops and says which file changed since. Before it replaces a file, it saves the current one as `<file>.instacad-before-restore-<time>`. A file that did not exist before the install is removed only under the same sha rule. | [Prop] | unit | — |
| R5 | Package checks: `claude plugin validate dist/plugins/instacad` and `claude plugin validate dist/plugins` pass. A test checks the Codex package: the marketplace entry points to the plugin folder, the manifest's `skills` and `mcpServers` paths exist, the version matches, and the MCP command and arguments are well formed. The test copies the plugin to a temporary "cache" folder and checks again. | [Prop] | unit | — |
| R6 | Claude Code, installed plugin: from a temporary folder outside the repo, after R3, `claude -p "<prompt>" --allowedTools "<instacad tools>"` (no `--plugin-dir`) builds the 001 R10.a box with a lid in that folder. The transcript shows that the plugin's tools were called and that the skill was loaded (a skill tool call or the harness's skill listing). A `--plugin-dir` run with the absolute path is a separate smoke check. | [Prop] | harness | G-plugin |
| R7 | Codex, installed plugin: from a temporary folder outside the repo, `codex exec` builds the same box. Any approval setting needed for the run is passed only on that command line (`-c`), never written to the owner's config. | [Prop] | harness | G-plugin |
| R8 | Living docs: `README.md` (what InstaCAD is, `uv sync`, the plugin install, uninstall and restore, that moving the repo means build and install again, that after a rebuild the owner runs `claude plugin update instacad@instacad-local` (and the Codex equivalent), that the user plugin also starts a server (and a viewer port) in this repo next to the project `.mcp.json` one, how to open the viewer, the tool list) and `docs/ARCHITECTURE.md` (the one process, the worker, the viewer server, the token in the URL, the model file blocks, the history store). | [Prop] | unit | — |

### Tiers and order

- **Tier 1:** R1, R2, R3, R4, R5, R8, and the Claude Code half of R3.b. Verified needs Tier 1 only.
- **Tier 2:** the Codex half of R3.b, R6, R7. If time runs out, the Codex install is skipped and logged, never left
  half done.
- **Order:** the real install (R3.b) runs only after R3.a and R4.a pass, so restore is proven before the owner's
  config changes.

### Acceptance

- **R1.a** Given `scripts/plugins.py build` in a test copy of the repo at a path with a space and a non-ASCII
  character, then `dist/plugins/` has the files of R1, the JSON parses, and the `.mcp.json` `--directory` value equals
  the repo path.
- **R2.a** A test reads `SKILL.md`: it names every public MCP tool in the server's tool list; each argument it shows
  for a tool exists in that tool's schema; it contains the measuring rule and an absolute-path example.
- **R3.a** Given a fake home (`HOME`, `USERPROFILE`, `CLAUDE_CONFIG_DIR` and `CODEX_HOME` set to temp folders) and fake `claude` and `codex` programs
  that record their arguments and change the config files: from a clean home, the install works and records "did
  not exist"; from a configured home, the backups exist; a fake command that fails stops the rest; a second install
  changes nothing; an `instacad-local` that points elsewhere stops the install.
- **R3.b** The real install on the owner's machine: the ledger records each command, its output, each backup path,
  and `claude plugin list` and `codex plugin list` after it.
- **R4.a** In the fake home: restore after an unrelated edit to `settings.json` stops and names the file; restore
  without the edit puts the backup back; a bad timestamp (`../x`) is refused; uninstall leaves other plugins in place.
- **R5.a** Both validate commands exit 0, and the Codex package test passes.
- **R6.a** The headless Claude Code run leaves an STL in the temp folder whose `inspect` result is 60 × 40 × 20 ± 0.1
  with 2 ± 0.1 walls and the parts `box` and `lid`. The transcript is in the ledger. [Live] only if the tools were
  called.
- **R7.a** The same in Codex, or Unverified with the reason.
- **R8.a** The README commands run as written on Windows (checked by running them).

## Approach

- `plugin/skills/instacad/SKILL.md` and `plugin/templates/` (manifests and marketplace files with a `{{REPO}}`
  placeholder) in the repo. `scripts/plugins.py` (stdlib only) with `build`, `install`, `uninstall`, `restore`.
- `tests/test_plugins.py`: R1.a, R2.a, R3.a.
- The orchestrator runs R3.b, R5, R6 and R7 and records them.
- **Rejected:** one plugin folder used in place by both harnesses (Codex copies plugins into its cache, so a path
  relative to the plugin breaks); `codex mcp add` plus a loose skill folder (the owner asked for a plugin package);
  publishing to a public marketplace (G-push and the owner's "decide about publishing later").

## Boundaries

- **Always:** back up before any change to the owner's config; print the undo commands; record every change in the
  ledger and the morning report.
- **Ask first:** changing any config key that the install commands do not change themselves.
- **Never:** edit `~/.claude/settings.json` or `~/.codex/config.toml` by hand; turn on a bypass-approvals mode in the
  owner's config; publish the plugin.

## Out of scope

- A CLI (owner: no CLI in v1). MCP Apps (UI in the chat). Auto-update of the plugin.

## Open questions

- None.

## Approval record

**2026-10-23 — Approved (delegated: Fable, 2026-10-23).** Verdict: APPROVE WITH CHANGES. Required changes, all applied:

1. Config folders from `CLAUDE_CONFIG_DIR` and `CODEX_HOME` (defaults `~/.claude`, `~/.codex`).
2. Install records in `dist/plugin-installs/`, which `build` never touches, with a copy in the ledger.
3. The real install only after R3.a and R4.a pass. Tiers: the Codex install, R6 and R7 are Tier 2.
4. `dist/` in `.gitignore`.

Non-binding notes taken into R8: `claude plugin update` after a rebuild; the user plugin starts a second server in
this repo next to the project `.mcp.json` one (also in the morning report).
