# 012: Part info and weight estimate

**Status:** Verified (e2e): `npx playwright test` 66 passed; `uv run pytest` 384 passed, 4 failed and not 012 (3 tests of 013, written before 013 was built; `test_project_mcp_json_starts_the_server`: a running `instacad-mcp.exe` from an open session locks the venv after the 0.1.2 bump, os error 32), Chromium, 2026-10-24 · **Owner approval:** owner, 2026-10-24 · **Gates needed:** none
**Related:** spec 001 (model format, runner, worker), 007 (standard parts, `docs/STANDARD_PARTS.md` source rules), 008
(print checks, `.instacad/printer.json`), 013 (BOM, uses this data). Owner request 2026-10-24 (Vibe CAD screenshot:
"Estimated 2.63 lb, leaving 168 g for weight margin"). Critique: `docs/review/012-014-spec-codex.md`.

## Why

A small robot has a weight limit (a 3 lb combat robot, a drone payload). Today `measure` gives the volume of each
part, but no mass, and InstaCAD does not know which parts are bought "envelopes" (a battery modelled as a box) and
what they weigh. The agent must do the sums by hand. This spec adds a per-part kind, label, material and mass, and a
total.

## Assumptions

1. `volume` from the worker (`worker.py:366`) is correct for valid closed solids. — [Code]; 001 tests cover it. For
   a part that is not valid or not closed, the mass is still computed and the note says so (R4).
2. Mass of a printed part = volume × material density is an **upper bound**. A slicer with infill gives less. —
   Accepted; the result says so (R4).
3. Datasheet masses can be found for SG90, MG996R and NEMA17 at some lengths. — **Unverified**. T1 researches them
   with sources in `docs/STANDARD_PARTS.md`. A mass without a source is `null` with the reason, never a guess.

## Requirements

| ID | Requirement | Label | Verify at | Gate |
|---|---|---|---|---|
| R1 | New optional top-level literal `PART_INFO = {"<part>": {...}}`, read with `ast` like `PLACEMENTS` (`parse_model` returns it). Fields, each optional: `kind` (`"printed"` or `"bought"`), `label` (str, 1–80 chars, the BOM name), `material` (a name in the R2 table, case-sensitive), `mass_g` (finite number > 0, not a bool), `note` (str ≤ 200 chars). A key that is not a part is a `part` error; an unknown field or a bad value is a `params` error with the line. | [Prop] | unit | — |
| R2 | Material table in `instacad/materials.py` (no build123d import): `PLA` 1.24, `PETG` 1.27, `ABS` 1.04, `ASA` 1.07, `TPU` 1.25, `PA12` 1.01, `PC` 1.19, `aluminium` 2.70, `steel` 7.85 g/cm³, each with a source (a manufacturer data sheet or a handbook) in a comment and in `docs/MODEL_FORMAT.md`. The default material of a printed part is `default_material` in `.instacad/printer.json`. A missing value gives `PLA`; a value that is not a name in the table (for example `42` or `"pla"`) gives `PLA` and a warning in `warnings` (as 008 does for a bad bed). | [Prop] | unit | — |
| R3 | Kind: a part with `kind` in `PART_INFO` uses it. Else a standard part (007 `standard`) is `bought`, any other part is `printed`. | [Prop] | unit | — |
| R4 | Mass per part, by the first rule that applies: (1) `mass_g` given: `mass_source` `"override"`; (2) `material` given: volume × density, `"volume"`; (3) a standard part with a sourced catalog mass (NEMA17: for its declared length): `"catalog"`; (4) kind `printed`: volume × density of the default material, `"volume"`; (5) else `mass_g` null, `mass_source` null. `mass_note`: for (2) and (4) of a printed part "solid, 100 % infill: an upper bound"; for (5) "bought part without mass_g or material" or "no source for this catalog part"; for a part that is not valid or not closed, " (the part is not a closed valid solid)" is added. The worker computes in full precision; each part's `mass_g` is rounded to 0.1 g (Python `round`). | [Prop] | unit | — |
| R5 | `run_model` and `measure` return, per part (not per reference), `kind`, `label`, `note` (null when unset), `material` (the material used, or null), `mass_g`, `mass_source`, `mass_note`. At the top level: `mass_total_g` = the full-precision sum of the known masses of the parts in that result, rounded to 0.1 g, and `mass_unknown` = the names of the parts in that result with a null mass. `measure(part=...)` totals only the returned part. Existing fields do not change. The viewer scene carries the same per-part fields and totals for its build. | [Prop] | unit | — |
| R6 | The catalog (`parts_catalog.py`) gets `mass_g` as the same `(value, status, source)` triple as its sizes. For NEMA17, `mass_g` is a dict from body length (mm, exact match) to a triple; a length that is not in the dict has no catalog mass. A part with no sourced mass has `mass_g: None`. `list_standard_parts` shows it. The worker reports the standard part's length with its name (`_standard_names` keeps it), so R4 (3) can use it. | [Prop] | unit | — |
| R7 | Viewer, Part tab: Kind, Material and Mass rows. The mass text: "<g> g, from volume (upper bound)", "<g> g, catalog", "<g> g, set in the file", or "unknown: <note>". | [Prop] | e2e | — |
| R8 | The runner reads the printer settings once per call, before the worker runs, and passes the default material to the worker. The revision hashes that effective default material (the source bytes already contain `PART_INFO`). | [Prop] | unit | — |

### Acceptance

- **R1.a** Given `PART_INFO = {"lid": {"material": "PETG"}}` and a part `lid`, when `run_model` runs, then `lid` has
  `material: "PETG"`. Given `PART_INFO = {"nope": {}}`, then the error code is `part`. Given
  `{"lid": {"mass_g": -1}}` or `{"lid": {"colour": "red"}}`, then `params` with the line.
- **R2.a** Given a printed 10 × 10 × 10 mm cube and no `PART_INFO`, then `mass_g` is 1.2 (1 cm³ × 1.24) and
  `mass_source` is `"volume"`. With `printer.json` `default_material: "PETG"`, then 1.3. With `"pla"`, then 1.2 and
  one warning.
- **R3.a** Given `servo("SG90")` as a part, then its `kind` is `bought`. With
  `PART_INFO = {"servo": {"kind": "printed"}}`, then `printed`.
- **R4.a** Given a bought box `battery` with `PART_INFO = {"battery": {"kind": "bought", "mass_g": 52}}`, then
  `mass_g` 52.0 and `mass_source` `"override"`. Without `mass_g`, then `mass_g` null and `battery` is in
  `mass_unknown`. With `material: "aluminium"` and no `mass_g`, then volume × 2.70 and `"volume"`.
- **R4.b** Given an SG90 with `PART_INFO = {"servo": {"material": "PLA"}}`, then rule (2) wins over the catalog.
- **R5.a** Given `examples/robot_arm.py`, then `mass_total_g` equals the rounded full-precision sum of the known
  masses (±0.05), every part has the seven fields, and references have none of them. `measure(part="base")` gives
  a total equal to that part's mass.
- **R6.a** `list_standard_parts` gives SG90 a `mass_g` triple whose source id is in `docs/STANDARD_PARTS.md`, or
  `None`. A NEMA17 with a length not in the table has `mass_source` null and the note "no source for this catalog
  part".
- **R7.a** Given `robot_arm.py` in the viewer, when the test selects a printed part, then the Part tab shows
  "Material PLA" and a mass with "from volume (upper bound)".
- **R8.a** Given a change of `default_material` in `printer.json` and no other change, then the revision changes.

## Approach

- `instacad/params.py`: read `PART_INFO` in `parse_model`, with the same literal checks as `PLACEMENTS`.
- `instacad/runner.py`: read the printer settings once (`printing.read_printer_settings`), hash the effective
  default material into the revision, pass `part_info` and the density to the worker request, and put the per-part
  fields in `model_info` for the scene.
- `instacad/materials.py`: the table. `instacad/parts_catalog.py`: `mass_g`. `instacad/worker.py`: `_standard_names`
  keeps the length; `op_build` and `op_measure` add the fields.
- `instacad/viewer/app.js`: Part tab rows.
- Docs: `docs/MODEL_FORMAT.md` (`PART_INFO`, materials), `docs/STANDARD_PARTS.md` (masses), the skill
  `plugin/skills/instacad/SKILL.md` (one line: set `PART_INFO` for bought envelopes).

Rejected: an infill-based estimate (needs walls and infill settings, and still differs from the slicer; the slicer
gives the real number); a separate `mass` tool (`run_model` and `measure` already return per-part data).

## Boundaries

- **Always:** say when a mass is an upper bound or unknown; never invent a catalog mass.
- **Ask first:** adding a material that is not in R2; online lookups of part masses (G-net).
- **Never:** change a model file to add `PART_INFO` by itself (the agent writes it, as with any model code).

## Out of scope

- A mass limit or margin check (the agent compares `mass_total_g` to a limit). Center of mass of the whole assembly.
  Pounds (the agent converts; R7 shows grams).

## Open questions

- Author decisions for the owner to confirm: upper-bound mass only (no infill estimate); grams only; the R2 material
  list.

## Approval record

2026-10-24 — owner: "approve 012–014". Approved as written, with the author decisions listed under Open questions.

2026-10-24 — implementation: TPU 1.21 → 1.25 and PC 1.20 → 1.19 to match their sources (Prusament TPU 95A TDS, Polymaker PolyLite PC TDS). R2 asks for a sourced value per material, so the list did not change; the owner is told in the report.
