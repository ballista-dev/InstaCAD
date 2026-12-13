# Specs

Every change that the workflow profile in `AGENTS.md` says needs a spec starts here. Workflow: the `spec-driven`
skill. Owner decisions, Codex reviews (`docs/review/…`) and ledgers (`docs/ledger/…`) named in the specs are private notes, not in this repo.

**Independent critic:** Codex, read-only, CLI default model, effort `high`, run with `codex` (fallback path in
`AGENTS.md`). Owner choice 2026-10-23.

| ID | Title | Status | Gates | Notes |
|---|---|---|---|---|
| [001](001-core-engine-mcp/spec.md) | Core engine + MCP server | Verified (harness) | G-install (done) | Split agreed 2026-10-23: 001–009, see OWNER_QUESTIONS.md |
| [002](002-viewer-selection/spec.md) | Viewer + selection | Verified (e2e) | G-install (npm, Playwright Chromium: allowed) | Tier 2 items may be deferred |
| [003](003-snapshots/spec.md) | Snapshots, undo, history tree | Verified (e2e) | — | — |
| [004](004-params-gizmo/spec.md) | Params panel + gizmo | Verified (e2e) | — | — |
| [005](005-joints/spec.md) | Joints + motion preview | Verified (e2e) | — | `fixed` type added after approval, confirmed in 007 review |
| [006](006-import/spec.md) | Import STEP and STL | Verified (e2e) | — | — |
| [007](007-standard-parts/spec.md) | Standard parts | Verified (e2e) | — | — |
| [008](008-print-slicer/spec.md) | Print checks + slicer | Verified (e2e) | — | — |
| [009](009-plugins/spec.md) | Plugins | Verified (harness) | G-plugin (allowed) | — |
| [010](010-codex-auto-viewer/spec.md) | Open the viewer automatically in the Codex app | Verified (harness) | G-plugin (owner asked) | Option A of the morning report |
| [011](011-resizable-panels/spec.md) | Resizable side panels, panels beside the view at every width | Verified (e2e) | — | Owner request 2026-10-24; supersedes 002 R16 for the work area |
| [012](012-part-info-weight/spec.md) | Part info and weight estimate | Verified (e2e) | — | Owner request 2026-10-24 (Vibe CAD comparison) |
| [013](013-bom/spec.md) | Bill of materials (BOM) | Verified (e2e) | — | Depends on 012 |
| [014](014-exploded-view/spec.md) | Exploded view | Verified (e2e) | — | Owner request 2026-10-24 |
| [015](015-small-robot-example/spec.md) | Small robot example | Implemented (visual check blocked) | — | User-requested model; was a second 010, renumbered 2026-10-24 |
| [016](016-view-cube/spec.md) | Clickable view cube | Verified (e2e) | — | Owner request 2026-10-24 (Vibe CAD comparison) |
| [017](017-fullscreen-view/spec.md) | Fullscreen view button | Verified (e2e) | — | Owner request 2026-10-24 (Vibe CAD comparison) |
| [018](018-docs-screenshots/spec.md) | Docs screenshots, MIT in the package metadata | Verified (e2e) | — | Plan accepted 2026-10-26 (`docs/research/vibe-cad-comparison.md`) |
| [019](019-render-image-views/spec.md) | Better `render_image`: views, directions, see-through, highlight, hidden lines | Verified (e2e, harness) | G-plugin (owner: update after 019) | Plan row 019 |
| [020](020-mass-properties/spec.md) | Mass properties: center of gravity, inertia, printed mass estimate | Verified (e2e, harness) | — | Plan row 020 |
| [021](021-interference-check/spec.md) | Interference check: part pairs with shared volume, Checks tab list, isolate a pair | Verified (e2e, harness) | G-plugin (owner OK 2026-10-27, plugin 0.1.6) | Plan row 021 |
| [030](030-dogfood-fixes/spec.md) | Dogfood fixes: bought parts in print, stale pick from another model, 16 colours | Verified (unit, e2e, harness) | — | Overhaul plan row 030 (owner OK 2026-12-10); live check in the Codex app passed 2026-12-11 |
| [031](031-compact-results-check/spec.md) | Compact build results (`detail="full"` for today's), one `check` tool (print + overlaps), a located hint for a solid that is not closed | Verified (unit, e2e) 2026-12-11; harness open (after 0.3.0) | G-plugin (skill) | Overhaul plan row 031 (F8, F12) |
| [032](032-package-publish/spec.md) | Package and public install routes (part 1): PyPI metadata, public plugin marketplace, server.json, release workflow, README, install smoke check, demo | Verified (unit, harness; public install checked) 2026-12-11 | G-push (given) | Plan rows 032 (part), 027, 036 (part) |
| [033](033-macos-linux/spec.md) | macOS and Linux: macOS full suite in CI and required, Windows-drive paths refused on every system, render byte pin on Windows only, README and classifiers, a real-Mac check | Verified (unit, CI) 2026-12-12; R6 (real Mac) open | G-push (given) | Overhaul plan row 033 |
| [034](034-fast-tests-ci/spec.md) | Fast test tier (`pytest -m fast`, under 2 min) and CI: fast tier on Windows, Linux, macOS per push and PR; full suite nightly | Verified (unit, CI) 2026-12-12; full run: Windows green, Ubuntu 3 failures (033) | G-push (given) | Overhaul plan row 034 |
| [050](050-docker-glama/spec.md) | Docker image for Glama's checks: Dockerfile from uv.lock, offline stdio smoke in GitHub Actions, glama.json | Verified (CI) 2026-12-11; R6 Glama Deploy open (owner) | G-push (given) | Glama submission 2026-12-11 |
| [051](051-tool-descriptions-annotations/spec.md) | Tool descriptions and annotations (Glama TDQS tier A): one description pattern with usage lines, behaviour and results; `ToolAnnotations` and titles on all 24 tools | Verified (unit, CI, Glama) 2026-12-12: Glama TDQS A 4.4, all 24 tools A | G-push, G-plugin, G-install and G-net (TDQS scorer, given) | Glama score B to A; drafted with Fable |
