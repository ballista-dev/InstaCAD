# AGENTS.md

InstaCAD: a lightweight, AI-native mini-CAD. An agent in Claude Code or Codex builds models with build123d through an MCP server, and a human views and edits them in a Three.js viewer on localhost. Owner decisions: `.private/docs/OWNER_QUESTIONS.md` (private).

## Workflow profile

Read by the agent-skills skills. Format: PROFILE.md in the agent-skills repo.

- **Specs dir:** `docs/specs/`
- **Owner questions file:** `.private/docs/OWNER_QUESTIONS.md`
- **Review dir:** `.private/docs/review/`
- **Ledger dir:** `.private/docs/ledger/`
- **Mocks dir:** `.private/docs/mockups/`
- **Private notes:** `.private/` is git-ignored and is its own git repo with a private remote. Reviews, ledgers, owner
  questions, research and mocks go there, never into the public repo. Specs stay public: write them without local
  paths or personal details
- **Living docs:** `README.md`, `docs/ARCHITECTURE.md`
- **Needs a spec:** any change to code, build config, scripts, MCP tool surface, model file format or plugin packaging
- **Exempt:** typo and link fixes, content-only Markdown edits, ledger entries, read-only research
- **Critic CLI:** `codex`
- **Critic model:** none (CLI default)
- **Critic effort:** `high`
- **Compare-vs-mock adapter:** `web`

### Verification levels

| Level | Command or check | Gate |
|---|---|---|
| fast | `uv run pytest -m fast` (spec 034: about 70 s; also CI on Windows, Linux, macOS per push) | — |
| unit | `uv run pytest` (Python kernel and MCP tools; nightly in CI on Windows and Linux) | — |
| e2e | `npx playwright test` (viewer in Chromium against a running local server) | — |
| harness | The MCP server used from a real Claude Code or Codex session, checked by the agent or the owner | — |

### Gates

| Gate | What the owner approves | Meaning |
|---|---|---|
| G-install | Installing a global tool or a system package (uv, Playwright browsers, a slicer path) | Changes the owner's machine. Ask first |
| G-push | `git push` or opening a PR | Publishes the work. Ask first |
| G-net | A new network call from the product to a third party (for example catalog search) | New data flow. Ask first |
| G-plugin | Installing the InstaCAD plugin into the owner's Claude Code or Codex config | Changes the harness setup. Ask first |

### Evidence labels

| Label | Meaning |
|---|---|
| [Prop] | Proposed, not built |
| [Code] | Read in the code (cite `path:line`) |
| [Test] | Shown by a passing test (name the test and the command) |
| [Live] | Seen in a real Claude Code or Codex session (date and how) |

## Agent rules

- **Public repo.** This repo is public. Never commit a person's name, email, local paths (`C:\Users\<name>\…`) or
  machine names; write `%USERPROFILE%` or "the owner". Before every push, scan the staged diff for them. Process
  notes (ledgers, reviews, owner questions) go to `.private/` (see the profile above), never to the public tree.
- **Test runs.** Run the full pytest and Playwright suites one at a time, never in parallel with each other or with
  another heavy job (browser crashes and timeouts follow). Do not edit tracked files while a suite runs, the fast tier included: pytest
  workers import `instacad/` fresh and the e2e server serves the viewer from disk. A test that fails only in a full
  run is rerun alone with `--repeat-each=3` before it is called flaky.
- **Releases.** Follow `docs/RELEASING.md` (tag first, PyPI, then `main`, then the MCP Registry).
- **`main` stays green.** The `docker` workflow (spec 050) must pass on `main`: Glama rebuilds from it.
- **External facts.** A requirement of an outside service (PyPI, GitHub, Glama, a registry) is stated only after it
  was read on that service's page or seen live; otherwise mark it Unverified.
