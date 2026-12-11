# 032: Package and public install routes (part 1: no `setup` command)

**Status:** Verified (unit, harness), 2026-12-11: pushed to public `ballista-dev/InstaCAD` (`master`, tag `v0.2.0`). Public checks from the pushed tag, in throwaway config folders: `uvx --python 3.12 --from git+https://github.com/ballista-dev/InstaCAD@v0.2.0 instacad-mcp --version` → `instacad 0.2.0` (empty uv cache, 42 s); `claude plugin marketplace add ballista-dev/InstaCAD` + `claude plugin install instacad@instacad` installed 0.2.0; `codex plugin marketplace add ballista-dev/InstaCAD` + `codex plugin add instacad@instacad`, `codex mcp list` shows the uvx launcher. Not yet: PyPI, MCP Registry (owner steps) · **Owner approval:** 2026-12-11. The owner asked for stage 3 "make it installable, research the
best distribution route, write the README" and said to keep going without stops unless a decision is his; this spec
implements that request at the narrow scope below. · **Gates needed:** G-push (owner OK 2026-12-11: public repo
`ballista-dev/InstaCAD`); PyPI and MCP Registry publishing are owner actions (accounts) and are not done by the agent.
**Related:** overhaul proposal `docs/research/overhaul-2026-12/PROPOSAL.md` §7 and plan rows 032, 036; friction log F5.
Research: `docs/research/2026-12-11-distribution.md`.

## Why

Nobody but the owner can install InstaCAD today: it needs a clone, `uv sync`, and a plugin built with the repo's
absolute path (F5). The repo goes public now. A user with Claude Code or Codex must get from the README to a working
model in a few commands, with no clone.

## Assumptions

1. The wheel already holds the viewer and its vendor files (built 2026-12-11 into the scratchpad: 40 files, 19 under
   `instacad/viewer/`) [Live]. The server finds every file next to its own module
   (`instacad/viewer_server.py:32`, `instacad/worker.py:23`) [Code]. So the server can run from an installed wheel.
2. `uvx --from <source> instacad-mcp` runs a console script from a package source: a PyPI name, a wheel file or
   `git+https://…@<tag>` (uv tools guide, read 2026-12-11). `--python 3.12` is needed because the package requires
   `>=3.12,<3.13`.
3. Claude Code reads a marketplace from `.claude-plugin/marketplace.json` in a GitHub repo
   (`claude plugin marketplace add owner/repo`). Codex reads `.agents/plugins/marketplace.json`
   (`codex plugin marketplace add owner/repo`). Both: research note, links there.
4. PyPI name `instacad` returned 404 on 2026-12-11 (free), but a name is not reserved until the first upload. Until
   the owner publishes, the plugins start the server from the pinned git tag, which works as soon as the repo is
   public.
5. A ChatGPT directory listing needs a public HTTPS server; InstaCAD is a local server with a localhost viewer. Not
   in scope (research note §4).

## Requirements

| ID | Requirement | Label | Verify at | Gate |
|---|---|---|---|---|
| R1 | Package metadata for PyPI: version `0.2.0`, `readme = "README.md"`, project URLs (GitHub), authors, keywords, classifiers. A second console script `instacad` runs the same server as `instacad-mcp`; `instacad --version` prints the version and exits. | [Prop] | unit | — |
| R2 | Public marketplace in the repo: `.claude-plugin/marketplace.json` and `.agents/plugins/marketplace.json` at the root name the marketplace `instacad` and the plugin at `plugins/instacad/` (paths relative to the repo root). `scripts/plugins.py build --public` writes `plugins/instacad/` from the same templates as the local plugin. Its `.mcp.json` runs `uvx --python 3.12 --from <source> instacad-mcp`, where `<source>` is `git+https://github.com/ballista-dev/InstaCAD@v<version>` until the owner publishes on PyPI, then `instacad==<version>`. Every day-one command in the README uses the same git source. The tag `v<version>` is pushed with the branch, so the source exists before the marketplace is public. The local build (`build`, `install`, `update`) does not change. | [Prop] | unit | — |
| R3 | MCP Registry files: `server.json` (name `io.github.ballista-dev/instacad`, PyPI package `instacad`, `runtimeHint` `uvx`, `runtimeArguments` `--python 3.12`, stdio) and the README line `<!-- mcp-name: io.github.ballista-dev/instacad -->`. No publish by the agent. | [Prop] | unit | — |
| R4 | Release workflow `.github/workflows/release.yml`, started by hand only (`workflow_dispatch` with the tag as input): check that the tag equals `v` + the package version, build the sdist and wheel with uv, install the wheel in a clean venv and run `instacad --version`, then publish those same files with PyPI Trusted Publishing in the environment `pypi`. A tag push alone never uploads. The owner adds the trusted publisher on pypi.org and a required reviewer on the `pypi` environment. | [Prop] | review | — |
| R5 | README for users: what it is (3 lines), a demo GIF, a warm-up command (the exact launcher with `--version`, run once in a terminal so the first download of about 300 MB shows progress and does not hit a client's startup timeout), install for Claude Code (plugin, 2 commands), Codex (plugin, or `codex mcp add` with a raised `startup_timeout_sec`), any MCP client (stdio command, an absolute model path, the viewer URL from `open_viewer`); first prompt to try; what you need (uv; Windows tested, macOS and Linux not tested yet; `codex exec` approvals pending spec 035); links to docs as GitHub URLs. The developer setup moves to `CONTRIBUTING.md`. | [Prop] | owner reads it | — |
| R6 | Install smoke check (also the accepted 027 package check): with an empty uv cache and from an empty folder outside the repo, `uvx --python 3.12 --from <built wheel> instacad-mcp` starts, `run_model` is listed and builds `examples/box_lid.py` copied into that folder (parts `box`, `lid`), and the viewer URL from `open_viewer` serves `index.html`, `app.js` and `vendor/three.module.js` from the installed package. Each phase has a deadline and the script names the phase that failed; the viewer token is not printed. | [Prop] | harness (script) | — |

| R7 | README demo (amendment 2026-12-11, after the critique; owner stage 5 "a GIF of InstaCAD in action"): `docs/media/demo.gif` and `demo.mp4`, recorded by Playwright (`playwright.demo.config.ts`, `docs/media/demo/demo.spec.ts`) against the e2e server: real `run_model`, `check_printable`, a real face pick, `get_selection` and `set_params` on `docs/media/demo/rover.py`. The agent chat beside the viewer is a reenacted script and says so on screen. `scripts/make_demo_gif.py` converts the video with ffmpeg. Not part of the e2e suite. | [Prop] | demo run | — |

### Acceptance

- **R1.a** `instacad --version` prints `0.2.0`. The built wheel's metadata has the README as its long description.
- **R2.a** `plugins.py build --public` writes `plugins/instacad/.mcp.json` with `uvx` and the git source; running it
  twice gives the same files. The local `build` output is unchanged (existing `tests/test_plugins.py` pass).
- **R3.a** `server.json` parses, its `name` equals the README `mcp-name` line, its version equals `pyproject.toml`.
- **R6.a** `uv run --no-sync python scripts/smoke_install.py` prints the phases with their times, the part names of
  the built model and the viewer files' sizes, and exits 0. The cold-cache time is recorded in the build report.

## Approach

- `pyproject.toml`: metadata and the second script. `instacad/server.py` `main()`: `--version` before the server
  starts.
- `scripts/plugins.py`: `build --public` with substitutions `{{UV}}` → `uvx` and args from a new public template
  (`plugin/templates/public/.mcp.json`); marketplace JSON at the root from new templates. A constant `PUBLIC_SOURCE`
  (git tag now, PyPI later) is the one line to change after the first PyPI upload.
- `server.json` at the root; a unit test checks R3.a and R2.a.
- `scripts/smoke_install.py`: `uv build` to a temp folder, then the MCP Python client (`mcp` package, already a
  dependency) starts `uvx … --from <wheel> instacad-mcp` over stdio in a temp folder.

## Boundaries

- **Always:** keep the local plugin flow working; pin Python 3.12; no new runtime dependency.
- **Ask first:** none beyond the gates above.
- **Never:** create a PyPI or registry account, upload, or store a token; change the owner's Claude Code or Codex
  config.

## Out of scope

Plan drift, recorded: this is part 1 of plan row 032 and takes on 027; README and public repo advance 036. Still pending: `instacad setup` / `doctor --undo` (rest of plan row 032), macOS and Linux fixes (033), CI test matrix (034),
Codex `exec` approvals (035), gallery and docs pages (036), a ChatGPT app.

## Verification plan

Unit (`uv run --no-sync pytest tests/test_plugins.py tests/test_package.py`), harness script R6, and the full
suites before the push. Codex critique: `docs/review/032-spec-codex.md` (round 1).
