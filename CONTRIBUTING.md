# Contributing to InstaCAD

InstaCAD is an open-source project under the [MIT License](LICENSE). It is documented so that another person, or
another agent, can understand it without help. By contributing, you agree that your work is under the same license.

## Set up

1. Install [uv](https://docs.astral.sh/uv/). Install Node.js for the browser tests.
2. Run `uv sync`. On Windows, close every Claude Code or Codex session that runs InstaCAD first: a running
   `instacad-mcp.exe` locks the venv, and `uv sync` after a version bump fails with os error 32.
3. Run `npm ci` and `npx playwright install chromium`.
4. Run the tests. See [`docs/TESTING.md`](docs/TESTING.md).

## Run your checkout in Claude Code and Codex

Users install the public plugin (README). To try your own changes, build a local plugin that starts the server
from this checkout with `uv run --directory <repo>`.

### The local plugin (from this checkout)

```sh
uv run python scripts/plugins.py build
uv run python scripts/plugins.py install
```

`install` backs up each config file it changes (`<file>.instacad-backup-<time>`), then adds the local marketplace
`instacad-local` and the plugin `instacad` to Claude Code and to Codex (each one only if it is on PATH; pass
`--codex <path to codex.exe>` if `codex` is not on PATH). In Codex it also lets the InstaCAD tools run without an
approval prompt: it sets `default_tools_approval_mode = "approve"` in the table
`[plugins."instacad@instacad-local".mcp_servers.instacad]` of `config.toml`. Only the InstaCAD server gets this.
Other servers and your global approval policy stay as they are. It prints the undo commands.

- **Undo:** `uv run python scripts/plugins.py uninstall` (it also removes the approval setting), or
  `uv run python scripts/plugins.py restore <time>` to put back the exact config files of one install or update (it
  refuses a file that you changed after it).
- **After a change** (for example a new skill text), run `uv run python scripts/plugins.py update`. Both harnesses
  keep a copy of the plugin. `update` rebuilds, backs up the config files, runs `claude plugin update` and, in
  Codex, `codex plugin remove` and `codex plugin add`, sets the approval again, and checks that both loaded copies
  of the skill equal the built one. Its record is in `dist/plugin-installs/update-<time>.json` and the private ledger.
- **If you move this repo,** run `build` and `install` again: the plugin starts the server with the repo's absolute
  path.
- **Codex** runs InstaCAD tool calls without asking, after `install` or `update` (see above).
- Inside this repo, the plugin and the project `.mcp.json` both start a server, so you get two viewer ports. That is
  harmless.

### This repo only

Open Claude Code in this folder. The project `.mcp.json` starts `uv run instacad-mcp`. Approve the server when
Claude Code asks.

The public marketplace in `.claude-plugin/`, `.agents/plugins/` and `plugins/instacad/` is generated: change the
templates in `plugin/templates/` and run `uv run python scripts/plugins.py build --public` (spec 032).

## Releases

See [`docs/RELEASING.md`](docs/RELEASING.md).

## Where things are

| Path | Contents |
|---|---|
| `instacad/` | MCP server, viewer server, worker, history, model file tools |
| `instacad/viewer/` | The viewer: plain ES modules, vendored Three.js, no bundler |
| `plugin/` | The skill and templates for the Claude Code and Codex plugin |
| `scripts/` | Plugin build and install, fixtures, checks |
| `examples/` | Example model files |
| `tests/`, `e2e/` | pytest and Playwright tests |
| `docs/` | Docs map: [`docs/README.md`](docs/README.md) |

## How a change is made

Every change to code, build config, scripts, the MCP tool surface, the model file format or the plugin needs a spec.
Typo fixes, link fixes and content-only Markdown edits do not. The rules are in [`AGENTS.md`](AGENTS.md).

1. Write a spec in `docs/specs/<id>-<name>/spec.md`. Add it to `docs/specs/README.md`.
2. Get an independent critique (Codex, read-only). Save it in the review dir (see `AGENTS.md`).
3. Get the owner's approval. Open questions go to the owner questions file (see `AGENTS.md`).
4. Write the tasks, then the code and the tests.
5. Run the checks at the level the spec asks for (unit, e2e or harness).
6. Get a code review. Save it in the review dir (see `AGENTS.md`).
7. Record the commands and results in the ledger (see `AGENTS.md`).
8. Update the living docs: `README.md`, `docs/ARCHITECTURE.md`, `docs/FEATURES.md`, `docs/TESTING.md`.

## Rules

- Units are millimetres. Z is up.
- Give each claim an evidence label: [Prop], [Code], [Test] or [Live] (`AGENTS.md`).
- Never write the viewer token into a kept file. Write `?t=<token>`.
- Do not copy code or text from other CAD projects. Write the feature from its own spec.
- Write docs in short, plain technical English: one meaning per word, short sentences, active voice.
- Keep the line endings of each file. Some files use CRLF and some use LF.
