# 013: Bill of materials (BOM)

**Status:** Verified (e2e): `npx playwright test` 68 passed + `e2e/print.spec.ts` 5 passed after its tab-order fix (BOM is now the last tab); `uv run pytest` 387 passed, 8 failed and not 013 (7 tests of 014, written before 014 was built; `test_project_mcp_json_starts_the_server`, the venv lock), Chromium, 2026-10-24 · **Owner approval:** owner, 2026-10-24 · **Gates needed:** none
**Related:** spec 012 (part kind, label, note, material, mass), 007 (standard parts), 011 (properties panel), 002
(Export ▾, selection). Owner request 2026-10-24 (Vibe CAD screenshot: BOM table with item, component, qty; "PRINT"
and "COTS" rows). Critique: `docs/review/012-014-spec-codex.md`.

## Why

The owner needs to know what to print and what to buy. Today the Parts tree lists part names only. A BOM groups the
parts into lines with a quantity, says which are printed and which are bought, and gives the mass of each line and
the total.

## Assumptions

1. Spec 012 is built first: every part result has `kind`, `label`, `note`, `material`, `mass_g` (012 R5). —
   Dependency; 013 starts after 012 is Verified.

## Requirements

| ID | Requirement | Label | Verify at | Gate |
|---|---|---|---|---|
| R1 | BOM lines: parts are grouped by (`kind`, line name, `material`), where the line name is `label`, else the standard part name (for example "SG90"), else the part name. Each line has `item` (1…n), `name`, `kind`, `qty`, `material` (or null), `parts` (part names in build order), `mass_each_g` (the parts' rounded masses when they are all equal and known, else null), `mass_g` (the full-precision sum of the line's masses, rounded to 0.1 g; null if any is unknown), and `note` (the distinct notes in build order, joined with " / ", or null). Order: printed lines, then bought; in each, by `name.casefold()`, then `name`. | [Prop] | unit | — |
| R2 | New MCP tool `bom(path, params?, joints?, timeout?, expect_revision?)` returns `lines`, `mass_total_g`, `mass_unknown` (012 R5, over all parts), and the usual `revision`, `params`, `log`. | [Prop] | unit | — |
| R3 | Viewer: a new Properties tab **BOM** after Checks, with a table (caption "Bill of materials", visually hidden): #, Name, Qty, Mass. A kind chip with the text "Print" or "Buy" is before each name. Material is under the name in muted text. A footer row: "Total mass <g> g", and "+ N parts with unknown mass" when `mass_unknown` is not empty. A click on a line selects its first part (as a click in the Parts tree, 002 R8; the server selection stays one part) and shows a secondary highlight on the other parts of the line. A new selection, Esc, or a new scene clears the secondary highlight. | [Prop] | e2e | — |
| R4 | The scene published to the viewer carries the BOM of the same build (same revision), so the tab needs no extra request. | [Prop] | unit, e2e | — |
| R5 | Export ▾ gets "BOM (CSV)", and `export(format="bom_csv")` does the same for the agent. The server writes `<model stem>_bom.csv` in the same folder as the other exports, with Python `csv` (RFC 4180 quoting, `\r\n`), UTF-8 with no BOM, to a temp file then replaced. Columns: item, name, kind, qty, material, mass_each_g, mass_g, parts (joined with ";"), note. A null is an empty cell. The `part` argument is a `params` error with this format. The stale-revision rule of 002 R12 applies. | [Prop] | unit, e2e | — |
| R6 | Keyboard: the BOM rows use a roving tabindex (one row in the Tab order). ArrowUp, ArrowDown, Home and End move between rows; Enter selects like a click. | [Prop] | e2e | — |

### Acceptance

- **R1.a** Given `robot_arm.py` (two SG90 servos), then the BOM has one line "SG90", kind `bought`, qty 2, with both
  part names in build order, and each printed part is a line with qty 1.
- **R1.b** Given two printed parts with the same `label` and material and masses 10.0 and 10.0 g, then one line, qty
  2, `mass_each_g` 10.0, `mass_g` 20.0. With 10.0 and 12.0 g, then `mass_each_g` null and `mass_g` 22.0.
- **R1.c** Given a line with one known and one unknown mass, then the line's `mass_g` is null, `mass_total_g` counts
  the known one, and `mass_unknown` lists the other.
- **R2.a** `bom` on `robot_arm.py` returns the same `revision` as `run_model` with the same arguments.
- **R3.a** Given `robot_arm.py` in the viewer, when the test opens the BOM tab, then it shows a row "SG90" with "Buy"
  and qty 2, and a footer with "Total mass". When the test clicks that row, the Parts tree shows the first servo as
  selected, `get_selection` returns that part, and the second servo has the secondary highlight.
- **R4.a** Given two quick `run_model` calls with different params, then the shown BOM matches `bom` for the shown
  revision.
- **R5.a** The CSV file has a header row and one row per line, and Python `csv` reads back the same values as `bom`
  (nulls as empty cells). `export(format="bom_csv", part="base")` gives a `params` error.
- **R6.a** Given focus on the first BOM row, when the test presses ArrowDown and Enter, then the second line's first
  part is selected.

## Approach

- `instacad/bom.py` (no build123d import): group the 012 per-part data into lines. `instacad/server.py`: the `bom`
  tool, a `bom_csv` branch in `export` before the CAD format check; `_publish` adds `bom` to the scene.
- `instacad/viewer/scene.js`: a secondary-highlight API (part outlines, separate from the selection highlight).
- `instacad/viewer/index.html`, `app.js`, `style.css`: the tab and table.
- Docs: `docs/MODEL_FORMAT.md` (tool table), the skill (use `label` and `kind` so the BOM reads well).

Rejected: a BOM in a separate file next to the model (it would drift from the model); grouping by geometry (two
parts with the same shape but different roles should not merge unless the agent gives them one `label`).

## Boundaries

- **Always:** a BOM comes from one build (one revision).
- **Ask first:** supplier links, prices or stock (network, G-net).
- **Never:** edit the model file from the BOM tab.

## Out of scope

- Prices, suppliers, stock, part numbers (a later spec, with G-net). Screws and other parts that are not modelled
  (the agent can model them as bought envelopes with `PART_INFO`). An assembly guide.

## Open questions

- Author decisions for the owner to confirm: the tab place (after Checks), CSV only (no XLSX), printed lines first.

## Approval record

2026-10-24 — owner: "approve 012–014". Approved as written, with the author decisions listed under Open questions.
