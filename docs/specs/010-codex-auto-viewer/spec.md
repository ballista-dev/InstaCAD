# 010: Open the viewer automatically in the Codex app

**Status:** Verified (harness): R5 [Live] in the Codex app 2026-10-23 12:15 (R8 prompt-free run in a mode that asks: Unverified; the live task ran in Full access) · Approved (delegated: Fable, 2026-10-23; owner decision for R8) · **Owner approval:** delegated to Fable, plus the owner's answer for R8 · **Gates needed:** G-plugin (a plugin update in the owner's
Codex and Claude Code; the owner asked for this change on 2026-10-23)
**Related:** spec 002 (viewer server, `open_viewer`, token), spec 009 (plugin, skill, install, records), the morning
report option A (2026-10-23), `docs/OWNER_QUESTIONS.md` rows "Where does the user type prompts?" and "How does the
agent connect?". Critique: `docs/review/010-spec-codex.md`.

## Why

The owner works in the Codex desktop app. Today the agent gives a viewer URL, and the owner must open it. The owner
wants the viewer to appear by itself when the agent starts working on a model. The Codex app has an in-app browser
that the agent can drive and show. This spec makes the agent open the viewer there at the right moment, and reuse
it after that.

## Assumptions

1. The Codex desktop app's bundled `browser` plugin (`browser@openai-bundled` 26.1016.62342, enabled in the owner's
   `config.toml`) gives the agent a `browser` object with `browser.tabs.list()`, `browser.tabs.get(id)`,
   `browser.tabs.new()`, `tab.goto(url)` and `browser.capabilities.get("visibility").set(true)`. — Read in the
   plugin's `docs/api.json` and `docs/capabilities/browser/visibility.md` on 2026-10-23. How the agent reaches this
   object is defined by that plugin's own tool and instructions, which the agent sees in the app. Our skill only says
   to use them. **Unverified** until R5.
2. The in-app browser can load `http://127.0.0.1:<port>/?t=<token>`. — The plugin's `local-web-development.md`
   covers localhost pages. **Unverified** until R5.
3. `codex exec` (the CLI) and Claude Code have no such browser tool. There the agent gives the URL as today.
4. A connected event stream is only a hint: another browser, or a hidden tab, also counts. So the agent decides from
   its own tabs first, and uses the server's `connected` only as advice.

## Requirements

| ID | Requirement | Label | Verify at | Gate |
|---|---|---|---|---|
| R1 | Viewer info: these tools add `viewer: {url, connected}` to every result, success or error: `run_model`, `open_viewer`, `set_params`, `set_placement`, `set_joints`, `set_reference`, `import_file`, `undo`, `redo`, `restore`. `connected` is true when at least one authenticated event stream (`GET /api/events` with the right token) is open. Each stream is counted once and removed in the handler's cleanup (normal close, cancel, error, server stop). When the HTTP server is down, `viewer` is `{url: null, connected: false}`. `open_viewer` keeps the 002 contract: with the server down it also returns the error code `viewer`. Existing fields stay the same. | [Prop] | unit | — |
| R2 | The skill replaces its viewer line with a "Show the viewer" section: after the first successful build in a task, show the viewer once. In the Codex desktop app, if a browser tool is available: look for an open tab whose URL starts with the viewer's `http://127.0.0.1:<port>/`; if one exists, select it and make the browser visible; if not, open a new tab at `viewer.url` and make it visible. Use the browser plugin's own tool and instructions to run these calls. "Once" means: at most one viewer tab per task, reused after that. If the owner closes it, do not reopen it unless asked. Make the browser visible on purpose: the owner wants to watch the model, so showing the viewer is the request (the browser plugin otherwise keeps pages hidden). If a viewer tab is found and `viewer.connected` is false, also `goto(viewer.url)` on that tab, because the server may have restarted with a new port or token and the page removes `t` from its address. If no viewer tab is found, open one even when `connected` is true (another browser does not count). "Once per task" depends on the agent's memory of the task; after a long task it may open the tab again, which is accepted in v1. If the browser tool is missing, blocked or fails, give the URL in one line. In Claude Code and the Codex CLI, give the URL in one line. Do not call `open_viewer` only to get the URL when a build result already has it (it rebuilds). The worked example follows this. | [Prop] | unit | — |
| R3 | The `open_viewer` description and the `viewer` info carry a one-line `hint` with the same rule, so an agent without the skill still does it. | [Prop] | unit | — |
| R4 | `scripts/plugins.py update`: rebuild, then refresh each installed harness with the same backup and record rules as `install` (009 R3): back up the files the commands may change, record their sha256 before and after in `dist/plugin-installs/update-<time>.json` (copied to the ledger), run `claude plugin update instacad@instacad-local` and, for Codex, `codex plugin remove` then `codex plugin add instacad@instacad-local`. After it, it checks that each harness's loaded `SKILL.md` (Claude: the plugin folder; Codex: the cache copy) equals the built one. `restore <time>` works with update records too. | [Prop] | unit | G-plugin |
| R5 | Live check in the Codex desktop app, by the owner with the orchestrator: a new task in a folder outside the repo, "make a 40 mm cube". The viewer opens in the in-app browser without a request and shows the cube. A second build reuses the tab. This feature is called working only if R5 passes. | [Prop] | harness | — |
| R7 | Living docs: `README.md` replaces the "run `claude plugin update` after a rebuild" text with `scripts/plugins.py update`, says that the viewer opens by itself in the Codex app, and describes R8. `docs/ARCHITECTURE.md` gets the `viewer` result field and the token rule (R6). | [Prop] | unit | — |
| R8 | **Owner decision 2026-10-23:** InstaCAD's tools run without an approval prompt in the owner's Codex. `scripts/plugins.py install` and `update` set the approval mode for the InstaCAD plugin's MCP server only (the exact config key is found in the Codex docs or `--help` for 0.164.0 first and named in the code), with the 009 backup and sha records. `uninstall` removes it. `restore <time>` returns `config.toml` to its state before that record (owner decision 2026-10-23): restoring the install record removes the key, and restoring an update record keeps it if it was there before the update. Other servers and the global approval policy stay as they are. | [Prop] | unit, harness | G-plugin |
| R6 | Tokens in kept files: ledger transcripts, screenshots, logs and reports replace the token with `<token>`. The token stays only in live tool results, the browser and the URL given to the owner. | [Prop] | unit | — |

### Acceptance

- **R1.a** Through a real MCP session: with no page connected, `run_model` returns `viewer.connected: false` and the
  URL. With two authenticated stream clients open, `true`. When one closes, still `true`; when both close, `false`
  on the next call (the server sees the disconnect when the stream's send fails or the client closes; the test
  waits for the server-side cleanup, at most 2 s). A stream with a wrong token is refused and not counted. A failed
  build result also has `viewer`. `open_viewer()` before any scene has `viewer`.
- **R1.b** Given the HTTP server could not start, then `run_model` works with `viewer: {url: null, connected:
  false}`, and `open_viewer` returns the code `viewer`.
- **R2.a** The 009 skill test also checks: the "Show the viewer" section, the sentence that showing the viewer is the request, the stale-tab `goto` rule, the tab reuse rule, the three browser calls,
  the fallback to the URL, no older "give the user the URL" line elsewhere, and at most 300 lines.
- **R3.a** The `open_viewer` description and `viewer.hint` name the in-app browser and the reuse rule.
- **R4.a** In a fake home with fake CLIs (as 009 R3.a): `update` makes backups, records sha256 before and after, runs
  the commands in order, stops on a failure, and `restore <update time>` follows the 009 sha rule. On the owner's
  machine: the ledger has the commands and backups, and both loaded `SKILL.md` copies equal the built one.
- **R5.a** The owner sees the viewer open by itself in the Codex app, and the second build reuses it. Labeled [Live]
  with the date. If not, the transcript (tokens replaced) goes in the ledger, and R5 stays Unverified with the
  reason.
- **R7.a** The README commands for update run as written; ARCHITECTURE names the `viewer` field.
- **R8.a** In the fake home, `install` and `update` write only the InstaCAD approval key, `uninstall` removes it, and
  `restore <install time>` removes it. On the owner's machine, a Codex app task calls `run_model` without a prompt (part of R5).
- **R6.a** A test scans every file under `docs/ledger/` (transcripts included) and `docs/OVERNIGHT_REPORT.md` for
  `t=` followed by a token and finds none. Existing ledger files from 002 and 009 are scrubbed once, in this spec.

## Approach

- `instacad/viewer_server.py`: a set of open authenticated streams, changed in the SSE handler and its `finally`.
- `instacad/server.py`: one `_viewer_info()` added to the listed tools' results; the `hint`; the `open_viewer`
  description.
- `scripts/plugins.py`: `update` (reuses the install backup and record code).
- `plugin/skills/instacad/SKILL.md`: the section and the worked example.
- Tests: `tests/test_viewer_server.py` (R1), `tests/test_plugins.py` (R2.a, R4.a, R6.a).
- **Rejected for now:** MCP Apps (option B: larger, unverified support; a later spike); the server opening the system
  browser (option C: outside the Codex app, and also during tests); a server-side "opening in progress" flag (the
  agent's own tab list is the source of truth, Assumption 4).

## Boundaries

- **Always:** back up configs and record sha256 before the plugin update; replace tokens in kept files.
- **Ask first:** any change to the owner's Codex or Claude Code settings beyond the plugin update.
- **Never:** turn on auto-approval for anything other than the InstaCAD server (R8); change the global approval
  policy; open the system browser from the server; edit a harness cache by hand.

## Out of scope

- MCP Apps (option B). The Claude desktop app's browser pane. Opening the viewer in the Codex CLI.

## Open questions

- None.

## Approval record

**2026-10-23 — Approved (delegated: Fable, 2026-10-23).** Verdict: APPROVE WITH CHANGES. Required changes, all
applied:

1. R2: the skill says why it shows the browser (the owner wants to watch the model), against the plugin's default.
2. R2: how to use `connected`: `goto(viewer.url)` on a found tab when it is false; open a tab when none is found.
3. R6: the scan covers every file under `docs/ledger/` and the report; old files are scrubbed once.
4. New R7: README and ARCHITECTURE.

Non-binding notes taken: the printed undo for `update` includes the `add` command; the `hint` is very short; R5 runs
after R4 on the owner's machine; "once per task" can repeat after a long task (accepted in v1).

**2026-10-23 — Owner decision (interview):** "Auto-approve InstaCAD only" in Codex. Added as R8, after the Fable
approval. It replaces the earlier "Never: turn on auto-approval" line for the InstaCAD server only.

**2026-10-23 — Owner decision (010 code review, finding 2):** `restore <time>` returns `config.toml` to its state
before that record. So the undo of an update keeps the approval key that the install set. R8 and R8.a reworded.
