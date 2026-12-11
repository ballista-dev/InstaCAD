# 007: Standard parts

**Status:** Verified (e2e) · **Owner approval:** delegated to Fable (2026-10-23), owner reviews in the morning · **Gates needed:** none (bd_warehouse is named by the owner)
**Related:** spec 001 (model format, worker, `doctor`), 002 (Parts tree note), 005 (joints, the `fixed` type),
006 (`instacad.model`), 008 (print checks skip standard parts), the approved mock
`docs/mockups/v1/project/Main.dc.html` (parts `shoulder_servo` and `elbow_servo` with the note "SG90", Print checks
"2 parts are standard servos (not printed)"), `docs/OWNER_QUESTIONS.md` row "Standard parts?" (bd_warehouse gears,
threads, fasteners, bearings, plus a small set of common robot parts, for example SG90 and MG996R servos and the
NEMA17 stepper; the agent can also model parts; online catalog search later). Critique:
`docs/review/007-spec-codex.md`.

## Why

Robots use the same bought parts again and again. The agent should not model an SG90 servo from memory every time,
with wrong sizes. A small library of checked parts, with their mounting holes and a pocket shape, gives correct
mounts, and the owner sees which parts are bought and which are printed.

## Assumptions

1. `bd_warehouse==0.4.0` installs on Windows with Python 3.12 and build123d 0.13.0, and builds gears, threads,
   fasteners and bearings. — T1 checks it (R3.a). If it fails, R3 is Blocked with the error, and the InstaCAD parts
   continue without it.
2. Each part's interface sizes come from a named reference: a manufacturer datasheet for the TowerPro SG90 and
   MG996R, and the NEMA ICS 16 frame-size 17 sizes (or a named manufacturer's NEMA17 drawing). — T1 (with a research
   agent) records each size, the document and its URL in `docs/STANDARD_PARTS.md`. A size without a source is marked
   **Unverified** there and in the catalog.

## Requirements

| ID | Requirement | Label | Verify at | Gate |
|---|---|---|---|---|
| R1 | `instacad.parts` (worker side) gives `servo("SG90")`, `servo("MG996R")` and `stepper("NEMA17", length=40.0)` (`length` is the body length, a finite number from 20 to 80 mm, else `params`; NEMA ICS 16 does not fix it). Each returns a `StdPart` with `.shape` (a simplified solid of the outer shape: body, mounting tabs or flange, shaft or horn hub), `.holes` (mounting hole centers and diameter), `.cutout(clearance)` (a solid to subtract; servo: the body grown by `clearance` on each side, extended 50 mm down along −Z for insertion, plus the tab slots and the screw pilot holes; stepper: the pilot boss grown by `clearance`, extended 50 mm along +Z, plus the four screw clearance holes along +Z, for a plate on the flange face) and `.moved(location)` (a new `StdPart` with the shape, holes and cutout all moved). `clearance` is a finite number from 0 to 2 mm, else `params`. | [Prop] | unit | — |
| R2 | Frame: +Z is the output shaft direction. The origin is on the shaft axis, in the plane of the mounting face (the underside of the servo tabs; the front face of the stepper flange). The body is below Z = 0. Right-handed axes, mm. | [Prop] | unit | — |
| R3 | `bd_warehouse==0.4.0` is a dependency. Model files use it directly (`from bd_warehouse.fastener import ...`). | [Prop] | unit | — |
| R4 | Standard part marking: `StdPart.shape` has the label `std:<name>`. The worker reads each returned part's label before it applies placements and joints, and reports `standard: "<name>"`. A new shape made by a boolean or a fillet from a standard part has no such label, so it counts as printed. If a test shows that build123d keeps the label through a boolean, the worker reports `standard` only when the label is set **and** the shape's volume equals the catalog part's volume within 0.1 %. A bd_warehouse part is printed unless the agent sets the label with `instacad.parts.standard(shape, name)`. | [Prop] | unit | — |
| R5 | Catalog: `instacad/parts_catalog.py` holds the catalog data and imports neither build123d nor bd_warehouse. MCP tool `list_standard_parts()` returns, per InstaCAD part, the name, kind, key sizes with their source or **Unverified**, the frame, hole data and an example; and, for bd_warehouse, the module and class names with a one-line example for each of the four kinds. It works when the build123d import fails. | [Prop] | unit | — |
| R6 | `docs/STANDARD_PARTS.md` lists the parts, their sizes with the sources, the frame, `cutout`, and the rule for mounting a servo on a moving link (a `fixed` joint, 005). | [Prop] | unit | — |
| R7 | Viewer: a standard part shows its name as the note in the Parts tree (for example "SG90"), and the Part tab says "Standard part (not printed)". | [Prop] | e2e | — |
| R8 | `examples/robot_arm.py` (005) uses `servo("SG90")` twice, each in a pocket made with `.cutout(0.2)`, and each servo is attached to the link it sits in with a `fixed` joint, so it moves with the link. | [Prop] | unit | — |

### Tiers

- **Tier 1:** the SG90 (R1, R2 for it), R3–R8. Verified needs Tier 1 only.
- **Tier 2 (build last):** the MG996R and the NEMA17. The owner wrote "for example", so this order is allowed.

### Acceptance

- **R1.a** For each part, the tests check each interface size (hole centers and diameters, tab or flange size, shaft
  position and diameter, body size) against the numbers in `docs/STANDARD_PARTS.md` within 0.1 mm. The numbers in the
  test are typed from the document, not read from `instacad/parts.py`. Hole counts: SG90 2, MG996R 4, NEMA17 4.
- **R1.b** Given a plate minus `servo("SG90").cutout(0.2)`, then the volume of the servo shape intersected with the
  plate is 0 (≤ 0.01 mm³). The same for `stepper("NEMA17")` with a plate on its flange face. Given `cutout(0)` and a servo grown by 0.1 mm, then the intersection is more than 0 (the
  test can fail). Given `cutout(-1)`, then `params`.
- **R1.c** Given `servo("SG90").moved(Location((10, 0, 0), (0, 0, 90)))`, then the holes and the cutout match the moved
  shape (each hole center lies on the shape's tab, within 0.1 mm).
- **R2.a** For each part, the shaft axis is the Z axis, and the shape's bbox top below the shaft is at Z = 0 within
  0.1 mm (the mounting face).
- **R3.a** On Windows, with the pinned versions, the worker builds a spur gear, a threaded rod, a screw with a nut,
  and a bearing, each valid. The full `uv run pytest` still passes.
- **R4.a** Given `build` returns `{"s": servo("SG90").moved(loc).shape, "p": servo("SG90").shape + Box(5, 5, 5)}`,
  then `s` is `standard: "SG90"` and `p` has no `standard`. With a placement or a joint on `s`, then it is still
  standard.
- **R5.a** Through a real MCP session, `list_standard_parts` returns the three parts and the four bd_warehouse kinds.
  Given the build123d import is forced to fail (001 R7 fixture), then `list_standard_parts` still works, and
  `doctor` reports the failure.
- **R7.a** Given `robot_arm.py`, then the Parts tree shows "SG90" next to both servo parts.
- **R8.a** Given `robot_arm.py`, when the shoulder joint moves to 60, then the servo attached to the moving link moves
  with it: its shaft axis stays the same relative to the link (from `measure` of both).

## Approach

- `uv add bd_warehouse==0.4.0`.
- `instacad/parts.py` (worker side): `StdPart`, the three parts as plain build123d code, sizes from
  `parts_catalog.py`.
- `instacad/parts_catalog.py` (no CAD imports): sizes, sources, frame text, examples.
- `instacad/worker.py`: read the label before placements. `instacad/server.py`: `list_standard_parts`.
- Viewer: the note and the Part tab line.
- **Rejected:** vendor STEP files of the servos (licenses unclear, and online search is a later item); detailed
  models with gears inside (too slow, and not needed for mounts); keeping the label through booleans (a mixed shape
  must not hide printed material).

## Boundaries

- **Always:** a source or **Unverified** for every size; catalog data without CAD imports.
- **Ask first:** parts beyond the three named ones, besides bd_warehouse.
- **Never:** download a part file at run time (G-net).

## Out of scope

- Online catalog search for vendor STEP files (owner: later). Electronic parts (boards, batteries).

## Open questions

- None.

## Approval record

**2026-10-23 — Approved (delegated: Fable, 2026-10-23).** Verdict: APPROVE WITH CHANGES. Fable found the `StdPart`
design and the label-before-placement rule sound, and confirmed the `fixed` joint added to 005. Required changes, all
applied:

1. `cutout` per kind (servo as written; stepper for a plate on the flange face). R1.b runs for both.
2. `stepper("NEMA17", length=40.0)`; the default shaft length is Unverified unless a named motor drawing is cited.
3. A fallback rule if build123d keeps the label through a boolean (the volume check).
4. 005 R11.a now expects 6 joint rows for `robot_arm.py` (4 moving, 2 fixed).
5. Tiers: the SG90 first; the MG996R and the NEMA17 in Tier 2.

Non-binding notes taken: `export` with no `part` includes standard parts for now (say so in `MODEL_FORMAT.md`); the
research agent writes `docs/STANDARD_PARTS.md`, and the worker writes the tests from it.
