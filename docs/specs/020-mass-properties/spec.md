# 020: Mass properties

**Status:** Verified (e2e); harness [Live] 2026-10-26 (session 4, see R4.f) · **Owner approval:** 2026-10-26 · **Gates needed:** none (G-plugin only if the owner wants the
plugin updated after 020)
**Related:** spec 012 (part info, masses, `PART_INFO`, `default_material`), 013 (BOM), 005 (joints, preview), 006
(references), 008 (`.instacad/printer.json`), 018 (docs shots). Plan row 020 in
`docs/research/vibe-cad-comparison.md` (accepted 2026-10-26). Critique: `docs/review/020-spec-codex.md`.

## Why

A small robot must balance and must not tip over, and a motor must hold the arm. For this the agent needs the center
of gravity (CG) and the inertia of the robot in a given pose. Today `measure` gives the center of mass of each part
(uniform density), but no CG of the whole model and no inertia. Also, the mass of a printed part is the solid mass
(100 % infill, 012). A real print is lighter: walls plus a sparse infill. This spec adds an estimate of the printed
mass from the infill and the wall thickness, a `mass_properties` tool for the CG and the inertia, and new rows in the
viewer's Part tab.

## Assumptions

1. `Shape.matrix_of_inertia` (build123d 0.13.0) gives the inertia tensor for density 1 (mm⁵) about the shape's own
   center of mass, in model axes. — Checked in this session: a 10 × 20 × 30 box gives Ixx 650000 = 6000 × (20² + 30²)
   / 12, and the same box moved to x = 100 gives the same Iyy (500000). R4.c keeps this as a regression test.
2. The printed-mass estimate is a first-order approximation. With V the volume (mm³), A the surface area (mm²),
   f = `infill_percent` / 100 and w = `wall_mm`: shell = min(V, A × w); printed volume Vp = shell + f × (V − shell);
   printed mass = Vp / 1000 × density (g/cm³). A × w counts the wall on every face (top and bottom too) and counts
   the wall regions twice where they meet: for a 20 mm cube and 1 mm walls it gives 2400 mm³, the true inward shell
   is 8000 − 18³ = 2168 mm³. For thin features the shell is the whole part. — **Unverified** against a slicer. The
   result says "estimate" (R2). The owner can compare one part with the slicer's number (open question).
3. The CG and inertia of each part use a uniform density: mass used / V. This is not exact for a printed part: the
   shell and the sparse infill put the mass nearer to the outside. The inertia error can be large (at equal mass, a
   thin cubic shell has about 67 % more central inertia than a solid cube), and for a part that is not symmetric the
   CG can move. — Accepted; the tool description and the docs say "estimate, uniform density per part".
4. A bought part with a catalog or `mass_g` mass uses its modelled shape (often a box envelope) for its CG and
   inertia. — Accepted; same note.
5. References (006: imported STEP or STL shown in the scene) have no mass in 012. They stay out of all sums here.

## Requirements

| ID | Requirement | Label | Verify at | Gate |
|---|---|---|---|---|
| R1 | Two new optional keys in `.instacad/printer.json`: `infill_percent` (finite number, 0–100, not a bool) and `wall_mm` (finite number, > 0 and ≤ 10, not a bool). The print settings are valid only when both keys are present and valid; the values are stored as floats (so `20` and `20.0` are the same). Warnings, in `warnings` with key `print_settings`: one per key with a bad value; one more that names the missing key when only one of the two keys is present. No key: no warning (the estimate is off). A bad print setting does not change the bed, the slicer or `default_material`. | [Prop] | unit | — |
| R2 | Per part, two new fields. `printed_mass_g`: for a part whose 012 `mass_source` is `"volume"` and whose `kind` is `printed`, with valid print settings, the Assumption 2 formula with the density of its material, rounded to 0.1 g; else null. `printed_mass_note`: "estimate: <infill> % infill, <wall> mm walls" when `printed_mass_g` is set; "set infill_percent and wall_mm in .instacad/printer.json" for a printed volume part without valid settings; else null. A part that is not valid or not closed gets the estimate too, with the 012 text " (the part is not a closed valid solid)" added to the note. When the area cannot be computed or is not finite, `printed_mass_g` is null and the note is "cannot compute the surface area". The 012 fields (`mass_g`, `mass_source`, `mass_note`), `mass_total_g`, `mass_unknown` and the BOM do not change. | [Prop] | unit | — |
| R3 | `run_model` and `measure` return `printed_mass_g` and `printed_mass_note` per part; `run_model` also returns `center_of_mass` per part (`measure` has it). The viewer scene carries these fields, plus per part `mass_used_g` at full precision (for R7), and the model totals `mass_used_total_g` and `center_of_mass` of R4. A part whose center of mass cannot be computed has null there; the build does not fail because of a new field. References get none of the new fields. Existing fields do not change. | [Prop] | unit | — |
| R4 | New MCP tool `mass_properties(path, params?, parts?, joints?, expect_revision?, timeout?)`. The worker builds and poses the whole model (as `measure`), then filters. `parts`: a list of part names, in the given order, duplicates removed; default all parts in model order. An unknown name or a reference name is a `part` error ("is a reference; references have no mass"); an empty list is a `params` error. Result: `parts`, per part: `name`, `kind`, `valid`, `closed`, `mass_g`, `mass_note`, `printed_mass_g`, `printed_mass_note`, `mass_used_g` (= `printed_mass_g` when not null, else `mass_g`), `mass_used_source` (`"printed"`, `"volume"`, `"catalog"`, `"override"` or null), `center_of_mass` [x, y, z] mm, `inertia_g_mm2` (3 × 3, about the part's own center of mass, model axes). Totals over the parts with a known `mass_used_g` and a computed center and inertia: `mass_used_total_g`, `mass_total_g` (012 rule, solid), `center_of_mass`, `inertia_g_mm2` = Σ [I_part + m (d·d E − d dᵀ)] with d = part center − model center and E the identity, `left_out` (`[{name, reason}]`: "unknown mass", or "cannot compute center or inertia: <error>"). Also `print_settings` (`{"infill_percent", "wall_mm"}` used, or null), `joints` (the effective joint values), `revision`, `params`, `warnings`, `log`. All weighting and sums use full-precision values; only the output is rounded: masses 0.1 g, positions 0.01 mm, inertia 0.1 g·mm². When no part is left in the totals: masses 0.0, `center_of_mass` and `inertia_g_mm2` null. The tool uses the existing timeout and result size limit; the worker computes inertia only for the selected parts. | [Prop] | unit | — |
| R5 | One revision rule for every path: `revision_of` gets the effective print settings, and the build path, `file_revision` (edit guards, scene reuse) and the zero-pose requested revision all pass them. The settings are hashed only when valid; when they are absent or not valid, the hash input bytes are the same as before 020, so every older revision stays the same (with a non-PLA material, joints and imports too). The runner reads `printer.json` once for the default material and the print settings, and puts both warnings in `warnings`. The scene build still reads the bed in `_scene_args` (008, unchanged). | [Prop] | unit | — |
| R6 | Viewer, Part tab, selected part: a "Center of mass" row "(x, y, z) mm", 1 decimal, or "unknown"; for a part with a `printed_mass_note`, a "Printed mass" row: "<g> g, estimate (<infill> % infill, <wall> mm walls)" or "set infill_percent and wall_mm in .instacad/printer.json". The 012 rows do not change. | [Prop] | e2e | — |
| R7 | Viewer, Part tab, no part selected, with a scene: the text "Select a part to see its details." stays, and below it a "Model" list. "Mass": `mass_total_g` "g, solid" and "+ N parts with unknown mass" as in the BOM tab. "Estimated mass": only when the print settings are valid and at least one part has a `printed_mass_g`: `mass_used_total_g` "g, estimate (printed parts at <infill> % infill, <wall> mm walls; other parts as known)". "Center of mass": "(x, y, z) mm, estimate", plus ", N parts left out" when N > 0, or "unknown: no part has a known mass". During a joint preview (005) the viewer computes the center from the scene's per-part `mass_used_g` and `center_of_mass` and the preview transforms of the moved parts, and adds "(preview pose)"; after reset it shows the built value again. No scene: only the empty text. Inertia is not shown in the viewer. | [Prop] | e2e | — |
| R8 | Docs and skill: `docs/MODEL_FORMAT.md` (the two keys and their warnings, the formula and its limits from Assumptions 2–4, the `mass_properties` row with every result field, the new per-part fields), `docs/FEATURES.md` (one row), `docs/ARCHITECTURE.md` (the revision inputs), and one line in `plugin/skills/instacad/SKILL.md`: use `mass_properties` for CG and inertia (estimate, uniform density per part), and set `infill_percent` and `wall_mm` for a printed mass. | [Prop] | unit | — |
| R9 | Docs shots: after the change, the shots compare (`npx playwright test -c playwright.shots.config.ts`) fails only for the shots that show the Part tab (expected: `part-weight`, which gains "Center of mass"). These are made again with `--update-snapshots`; then the compare passes twice with no file change. The byte compare and the token guard (`docs/media/shots/guard.ts`) do not change. No new shot. | [Prop] | e2e | — |

### Acceptance

- **R1.a** Given `printer.json` `{"infill_percent": 20, "wall_mm": 1}`, then the settings are `{20.0, 1.0}` and there
  is no warning. Given `{"infill_percent": 120, "wall_mm": 1}`, `{"infill_percent": true, "wall_mm": 1}`,
  `{"infill_percent": "nan", "wall_mm": 1}` or `{"infill_percent": 20, "wall_mm": 0}`, then one warning and no
  estimate. Boundaries: infill 0 and 100, wall 10 are valid; wall 10.01 is not. Given `{"infill_percent": 20}`, then
  one warning that names `wall_mm`; given `{"infill_percent": 120}`, then two warnings. Given both bad, then two.
  Given a valid bed and `"default_material": "PETG"` with a bad infill, then the bed and PETG are still used.
- **R1.b** The warnings reach the result of `run_model`, `measure` and `mass_properties`, each once.
- **R2.a** Given a printed 20 × 20 × 20 mm cube, PLA, and settings 20 % and 1 mm: shell = 2400 mm³, Vp = 2400 +
  0.2 × 5600 = 3520 mm³, so `printed_mass_g` = 4.4 (3.520 × 1.24 = 4.3648). `mass_g` stays 9.9.
- **R2.b** Given a printed 40 × 40 × 1 mm plate and 1 mm walls: A × w = 3360 > V = 1600, so shell = V and
  `printed_mass_g` = `mass_g` = 2.0 at any infill.
- **R2.c** Given infill 100 %, then `printed_mass_g` = `mass_g` for every printed volume part. Given infill 0 %, then
  the 20 mm cube gives 2400 / 1000 × 1.24 = 2.976 → 3.0.
- **R2.d** Given a bought part, a `PART_INFO` `mass_g` override or a catalog part, then `printed_mass_g` and
  `printed_mass_note` are null. Given no `printer.json`, then a printed volume part has a null `printed_mass_g` and
  the "set infill_percent ..." note.
- **R2.e** Given `robot_arm.py` with and without valid print settings, then every 012 field, `mass_total_g` and the
  `bom` result are equal in both runs.
- **R2.f** Given a printed part that is not a closed valid solid (a fixture whose part has `is_valid` or `is_manifold`
  false; if no such part can be built, a unit test of `part_masses` with a stub shape, and the ledger says so), then `printed_mass_g` is a number and the note ends with "(the part is not a closed valid
  solid)", and the build succeeds.
- **R3.a** Given `examples/robot_arm.py`, then each part in `run_model` has `center_of_mass` equal (±0.001 mm) to
  `measure`'s for that part. Given `examples/motor_mount.py` (it has references), then the references have none of
  the new fields and are not in any total.
- **R4.a** Unequal masses on more than one axis: given a PLA 10 mm cube centered at (0, 0, 0) and a PLA 20 mm cube
  centered at (60, 30, −20), no print settings, then `center_of_mass` and all nine entries of `inertia_g_mm2` equal
  a numpy calculation in the test from the box formulas (m (a² + b²) / 12 and the R4 rule) within 0.1 %; the
  off-diagonal entries are not zero.
- **R4.b** Rotation: given a PLA 10 × 20 × 40 box rotated 30° about z and 20° about x by `PLACEMENTS`, then all
  nine entries of its `inertia_g_mm2` equal R · diag(Ixx, Iyy, Izz) · Rᵀ (computed in the test) within 0.1 %.
- **R4.c** Given one PLA 10 × 20 × 30 box centered at (0, 0, 0) and the same box moved to (100, 0, 0), then the two
  part tensors are equal (no second parallel-axis term on the part tensor).
- **R4.d** Small parts: given PLA cubes of 1 mm and 2 mm centered at x = 0 and x = 100, then each `mass_used_g`
  shows 0.0, `mass_used_total_g` 0.0, and `center_of_mass` x = 88.89 (from full-precision masses).
- **R4.e** Given the R4.a model with the 20 mm cube a bought box without mass, then `left_out` is
  `[{"name": ..., "reason": "unknown mass"}]`, the model center is the 10 mm cube's center, and the left-out part
  still has its own `center_of_mass` and a null `inertia_g_mm2`. Given only bought parts without mass, then both
  totals are 0.0, and the center and tensor are null.
- **R4.f** Given `robot_arm.py` and two different elbow joint values, then the model `center_of_mass` differs, the
  `joints` field echoes the values, and `mass_used_total_g` is the same.
  - [Live] 2026-10-26 (session 4), Claude Code, plugin 0.1.5: `mass_properties(examples/robot_arm.py)` (elbow 90)
    gives `center_of_mass` (11.78, 0.64, 38.61) mm; with `joints={"elbow": 0}` (10.57, 0.64, 43.09) mm.
    `mass_used_total_g` 205.4 in both, `left_out` empty.
- **R4.g** Given valid print settings, then a printed volume part has `mass_used_g` = `printed_mass_g` and
  `mass_used_source` `"printed"`, and its `inertia_g_mm2` is the solid one × `printed_mass_g` / `mass_g` (full
  precision, ±0.1 %).
- **R4.h** Given `parts=["nope"]`, then error `part`; a reference name, then error `part`; `parts=[]`, then error
  `params`; `parts=["base", "base"]`, then one part and totals equal to that part's values.
- **R4.i** Given a result size limit smaller than the result, then error `too_large` (as other tools).
- **R5.a** Given a change of `infill_percent` only (`wall_mm` stays valid), then the revision changes. Given
  `infill_percent` `20` then `20.0`, then the revision is the same. A test fixture keeps old revision strings (made
  on the code before 020) for a model with non-PLA `default_material`, joints and an import, with no print settings
  and with bad print settings: the revisions do not change.
- **R5.b** Given valid print settings and an unchanged model, when `run_model` returns a revision and then
  `set_params` gets it as `expect_revision`, then the edit is accepted. The same for a `pose="zero"` export
  `requested_revision`.
- **R6.a** Given `robot_arm.py` and a `printer.json` with 20 % and 1 mm in the test model folder, when the test
  selects a printed part, then the Part tab shows "Center of mass" with the scene's values at 1 decimal, and
  "Printed mass" with the scene's `printed_mass_g` and "estimate (20 % infill, 1 mm walls)". Without `printer.json`,
  the "set infill_percent ..." text.
- **R7.a** Given the same model with no selection and print settings, then the "Model" list shows "Mass", "Estimated
  mass" and "Center of mass" with the scene's numbers. Without print settings, no "Estimated mass" row.
- **R7.b** When the test moves the elbow preview slider, then "Center of mass" changes and ends in "(preview pose)";
  after reset, it equals the built value. The new value equals `mass_properties` at that joint value ±0.1 mm.
- **R8.a** A unit test checks that `SKILL.md` names `mass_properties` and `infill_percent`, and that
  `docs/MODEL_FORMAT.md` names `mass_properties`, `infill_percent`, `wall_mm` and `printed_mass_g`.
- **R9.a** The ledger lists the shots that changed, and the SHA-256 of every other shot before and after (equal).

## Approach

- `instacad/printing.py`: read and check `infill_percent` and `wall_mm` in `read_printer_settings` (stdlib only).
- `instacad/runner.py`: one function returns (default material, print settings, warnings) from one read; the build
  path, `file_revision` and the requested revision pass it to `revision_of`, which hashes the settings only when
  valid. The worker request gets the settings.
- `instacad/worker.py`: `part_masses` adds `printed_mass_g`, `printed_mass_note` and the full-precision mass used
  (needs `s.area`); the build op adds `center_of_mass` per part and the model totals; a new `op_mass_properties`
  scales `matrix_of_inertia` by mass used / V and sums by the R4 rule (numpy). Each new value is computed in a
  `try`, so a failure gives null for that value, not a failed call.
- `instacad/server.py`: the `mass_properties` tool (same `params`, `joints`, `expect_revision` and `timeout` types
  as `measure`, plus `parts`).
- `instacad/viewer/app.js`: Part tab rows, the "Model" list, and the preview-pose center.
- Docs and skill as in R8. Tests: `tests/test_mass_properties.py`, `tests/fixtures/` (new small models),
  `e2e/weight.spec.ts`.

Rejected:
- An inward offset of the solid (OCC thick solid) for the shell: closer to a slicer for thick parts, but it fails or
  is slow on fillets and thin features, so it needs a fallback anyway. Area × wall is fast and never fails.
- Inertia in `run_model` and the viewer: larger scene, and the agent asks for it only in some tasks.
- Hiding the center during a preview: the preview is where the owner checks balance.
- A CG marker in the 3D view: useful, but a separate viewer change (later, if the owner wants it).

## Boundaries

- **Always:** say "estimate" for a printed mass and for the CG and inertia ("uniform density per part"); keep 012
  masses, the BOM and old revisions as they are.
- **Ask first:** default print settings when `printer.json` has none; a plugin update after 020 (G-plugin); a new
  docs shot.
- **Never:** write `printer.json` by itself (the agent or the owner writes it); claim the estimate matches a slicer;
  put the viewer token in a kept file.

## Out of scope

- Infill or walls per part (`PART_INFO`). A weight limit or margin check. Principal axes. Pounds or kg·m² (the agent
  converts: 1 g·mm² = 1e-9 kg·m²). A CG marker in the view. The BOM with printed masses. One read of `printer.json`
  for the bed and the rest in the same call (008 path unchanged).

## Open questions

- Author decisions for the owner to confirm:
  1. No default print settings: without `infill_percent` and `wall_mm` there is no printed estimate (no guessed
     slicer defaults).
  2. Area × wall for the shell (Assumption 2), not an inward offset.
  3. The BOM and `mass_total_g` stay solid (upper bound); the printed estimate is in `printed_mass_g`,
     `mass_used_total_g`, the tool and the Part tab.
  4. During a joint preview the viewer computes the model center from the preview pose (R7).
- Owner, optional: compare the printed mass of one part with the slicer's estimate at the same settings.

## Approval record

2026-10-26 — owner: "Approve all." The spec as critiqued, and the four author decisions in Open questions
(no default print settings; area × wall for the shell; BOM and `mass_total_g` stay solid; preview-pose center in
the viewer). No gate approved.
