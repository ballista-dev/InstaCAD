# Standard parts

Reference for `instacad.parts`: `servo("SG90")`, `servo("MG996R")`, `stepper("NEMA17", length=40.0)`. Spec: `docs/specs/007-standard-parts/spec.md`.

2026-10-23: values updated from public CAD sources (owner decision).

Units are mm. The shapes are simplified outer shapes. The sizes are interface sizes: they are for mounts, pockets and screw holes. They are not a faithful copy of the part.

Every value has a status.

- **Sourced**: the number is printed on a dimensioned drawing, or in text, of the named source. It can also be a number read from a well-known public CAD model (see Sources). The Source column names the source and any spread between sources.
- **Unverified**: nominal, not from a datasheet; measure before relying on it.

Research on 2026-10-23 found no dimensioned official document for the SG90 or the NEMA ICS 16 frame-size 17 table. The SG90 and MG996R drawings (S1 to S3) are third-party copies of vendor sheets. TowerPro has its own MG996R product page (S11). Its size table has letters A to F with no labels, so it is not used for any value. The remaining SG90 and NEMA17 sizes now come from public CAD models (S6 to S10). No public model of the MG996R with numbers was found, so its tab, hole, shaft offset and spline sizes stay Unverified. Clone servos vary in tab and shaft position.

The numbers from S6 to S10 are facts cited from those sources. No code was copied.

## Frame (spec R2)

- +Z is the output shaft direction.
- The origin is on the shaft axis, in the plane of the mounting face.
  - Servo: the underside of the tabs.
  - Stepper: the front face of the flange.
- Servo: the body is below Z = 0. The tabs lie at Z = 0 up to the tab thickness. The shaft and horn hub are above.
- Stepper: the body is behind the flange, at Z < 0. The pilot boss and the shaft are at Z > 0.
- Axes are right-handed. Servo length runs along X. Servo width runs along Y.
- The shaft is not centered on the servo body. The shaft offset from the body end is on the X axis, so the body spans X = -offset to X = length - offset.

## Servo height ambiguity

The drawings give one height from the bottom of the case to "the tab" (SG90: 16, MG996R: 26.6). The arrow ends at the tab. The drawings do not show if this is the tab top or the tab underside.

Decision for the code: treat it as the tab **underside**. So the body below Z = 0 is 16 mm (SG90) or 26.6 mm (MG996R) tall. If a real part shows the other case, the error is the tab thickness. Mark: **Unverified**.

SG90 support for this reading: the MCAD model (S6) puts the tab underside 15.9 mm above the body bottom and the tab top at 18.4 mm. This fits "16" as the underside. MG996R has no such check.

## SG90

| Dimension | Value (mm) | Source | Status |
|---|---|---|---|
| Body length (no tabs) | 22.2 | S1, S2 (drawing) | Sourced |
| Body width | 11.8 | S1, S2 (drawing) | Sourced |
| Length across tabs | 32.2 | S1, S2 (drawing) | Sourced |
| Height, bottom to horn top | 31 | S1, S2 (drawing) | Sourced |
| Height, bottom to tab (used as tab underside) | 16 | S1, S2 (drawing) | Sourced (see ambiguity above) |
| Tab thickness | 2.5 | S6 (2.5), S8 SG90 clone table (2.46) | Sourced |
| Mounting hole diameter | 2.0 | S6 (2.0), S9 (2.0); S8 clone table says 2.6 | Sourced (a screw size, not a fit) |
| Mounting hole spacing (along X, center to center) | 27.9 | S8 SG90 clone table (27.94, measured on real clones) | Sourced. Conflict: S6 gives 27.1 and S9 gives 28.6 (S9 marks its tabs "to check"). Clones vary by about 0.7 mm. The old value was 28.0 |
| Shaft offset from body end | 6.0 | S6 (5.9), S8 (6.19), S9 (6.35) | Sourced with a range of 5.9 to 6.35. 6.0 is inside it |
| Spline (shaft) diameter | 4.8 | S9 (4.8); S6 gives 4.6, S8 gives 4.0 | Sourced with a note: the sources spread from 4.0 to 4.8. S6 is a stylised value |
| Shaft top above tab underside (Z of the shaft top) | 14.0 | S6 (14.0), S9 (14.4) | Sourced. Correction: the old value was 15.0 (from 31 - 16, where 31 includes the horn) |
| Screw pilot hole diameter (in `cutout`) | 1.6 | none | Unverified: nominal, not from a datasheet; measure before relying on it. It is a design choice for a self-tap pilot; no public CAD gives it |

Conflict: text in S1 says 22.2 x 11.8 x 31. Text in S2 says 23 x 12.2 x 29. The S2 drawing agrees with S1, so S1 is used.

Holes: 2. One at each end of the tab span, on the body centerline (Y = 0), at X = -offset + (body length / 2) +/- spacing / 2. The ears in the drawing are open slots, so the hole is a nominal circle in the slot.

## MG996R

| Dimension | Value (mm) | Source | Status |
|---|---|---|---|
| Body length (between tab faces) | 40.3 | S3 (drawing) | Sourced (text says 40.7) |
| Body width | 20 | S3 (drawing) | Sourced (text says 19.7) |
| Length across tabs | 53.6 | S3 (drawing) | Sourced |
| Height, bottom to horn top | 47.6 | S3 (drawing) | Sourced |
| Height, bottom to top of gear housing | 36.6 | S3 (drawing) | Sourced |
| Height, bottom to tab (used as tab underside) | 26.6 | S3 (drawing) | Sourced (see ambiguity above) |
| Tab thickness | 3.0 | none | Unverified: nominal, not from a datasheet; measure before relying on it |
| Mounting hole diameter | 4.5 | none | Unverified: nominal, not from a datasheet; measure before relying on it |
| Hole spacing along X (center to center) | 49.5 | none | Unverified: nominal, not from a datasheet; measure before relying on it |
| Hole spacing along Y (center to center) | 10.0 | none | Unverified: nominal, not from a datasheet; measure before relying on it |
| Shaft offset from body end | 10.0 | none | Unverified: nominal, not from a datasheet; measure before relying on it |
| Spline (shaft) diameter | 5.8 | none | Unverified: nominal, not from a datasheet; measure before relying on it |
| Screw pilot hole diameter (in `cutout`) | 3.0 | none | Unverified: nominal, not from a datasheet; measure before relying on it |

All 7 Unverified MG996R values stay Unverified. No public model of the MG996R with numbers was found. The only related data is the S8 model of a standard-size S3003 clone, which is a different servo and is not used as a source. TowerPro's own product page (S11) has a size table with unlabeled letters A to F, so it is not used.

Shaft top above tab underside: 47.6 - 26.6 = 21.0. This is derived from two Sourced numbers, but it depends on the ambiguity above.

Conflict: text in S3 says 40.7 x 19.7 x 42.9. The 42.9 height is not on the drawing. The drawing values are used.

Holes: 4. Two per tab, at X = -offset + (body length / 2) +/- 49.5 / 2 and Y = +/- 10.0 / 2.

## NEMA17

Frame: the origin is the center of the front face of the flange. The face is square, 42.3 mm, centered on the Z axis. The body is at Z < 0.

| Dimension | Value (mm) | Source | Status |
|---|---|---|---|
| Face size (square) | 42.3 | S4 (drawing, "max") | Sourced |
| Default body length | 40.0 | S5 (text); S4 drawing says 39.5 max | Sourced (text) |
| Hole pattern (square, center to center) | 31 +/- 0.2 | S4 (drawing) | Sourced |
| Hole thread | M3 | S4 (drawing) | Sourced |
| Pilot boss diameter | 22 (0 / -0.052) | S4 (drawing) | Sourced |
| Pilot boss height (Z = 0 to 2) | 2 +/- 0.2 | S4 (drawing) | Sourced |
| Shaft diameter | 5 (0 / -0.012) | S4 (drawing) | Sourced |
| Shaft length | 23 +/- 1 | S4 (drawing) | Sourced |
| D-flat length | 20 +/- 0.3 | S4 (drawing) | Sourced |
| D-flat height (across flat to far side) | 4.5 +/- 0.1 | S4 (drawing) | Sourced |
| Flange thickness | 8.0 | none | Unverified: nominal, not from a datasheet; measure before relying on it |
| Screw clearance hole diameter (in `cutout`) | 3.5 | S6 motors.scad (`bolt_hole_size` 3.5); S10 NEMA ICS 16 table (3.81 +/- 0.25, so 3.56 to 4.06) | Sourced. The old value 3.4 was below the NEMA minimum 3.56 |

Notes:

- The shaft length 23 +/- 1 is from the drawing 42HD4027-01-A ("Nema17HS4401.pdf", S4). Its electrical table does not match the usual 17HS4401 rating. Treat S4 as a related 40 mm-class model. A Newegg listing gives a 22 x 5 D-shaft (text only).
- The drawing does not say if "from face" is the flange face or the boss end. The code measures it from the flange front face (Z = 0), so the shaft top is at Z = 23. This reading is **Unverified**.
- The D-flat is on the shaft: it runs 20 mm from the shaft tip and is about 0.5 mm deep.
- Flange thickness stays Unverified. No public model gives it. S7 has no flange thickness field, S6 has none, and S10 gives only the pilot depth T (0.76 to 2.29 mm), which is not the flange thickness.
- Cross-check: the S7 `NEMA17_40` line agrees with the Sourced values for face 42.3, hole pitch 31, pilot boss diameter 22 (radius 11), pilot boss height 2, M3 thread and shaft diameter 5. S6 agrees on hole spacing 31.0.
- Shaft length spread: S7 gives 20, S6 gives about 24 (0.945 in), our S4 value is 23 +/- 1.
- The full NEMA ICS 16 standard was not obtained (paywalled); the S10 copy gives the free-hole size. The standard fixes the face, hole pattern and pilot. It does **not** fix the body length.

### The `length` argument

`stepper("NEMA17", length=40.0)`. `length` is the body length in mm (the body spans Z = -length to Z = 0). Default 40.0. Allowed: a finite number from 20 to 80. Else the tool returns `params`. Other sizes do not change with `length`.

Holes: 4, at (+/-15.5, +/-15.5) (31 / 2), diameter 3.5 for clearance (the thread is M3).

## `cutout(clearance)` (spec R1)

`clearance` is a finite number from 0 to 2 mm, else `params`. The result is a solid to subtract from a plate.

Servo:

- The body (L x W, from Z = -body height up to Z = 0), grown by `clearance` on each side, and extended 50 mm along -Z so the servo can be inserted.
- Tab slots: the tab outline (length across tabs x body width x tab thickness, at Z = 0 up to the tab thickness), grown by `clearance` on each side. Decision of this document: the plate must reach above Z = 0 for the slot to cut. If the plate top is at Z = 0, the slot cuts nothing and the tabs rest on the plate.
- Screw pilot holes at each hole center, along Z through the tab zone. Diameter: SG90 1.6, MG996R 3.0 (both Unverified).

Stepper (for a plate on the flange face):

- The pilot boss circle (diameter 22), grown by `clearance` (diameter 22 + 2 x clearance), from Z = 0 extended 50 mm along +Z.
- Four screw clearance holes, diameter 3.5 (Sourced), along +Z through the plate, at the hole pattern.

`.moved(location)` returns a new `StdPart`. The shape, the holes and the cutout all move with it.

## Hole counts

| Part | Holes |
|---|---|
| SG90 | 2 |
| MG996R | 4 |
| NEMA17 | 4 |

## Marking rule (spec R4)

- `StdPart.shape` has the label `std:<name>`, for example `std:SG90`. A stepper label also has its body length, for example `std:NEMA17:40`: the worker compares the part with a stepper of that length.
- The worker reads the label of each returned part before it applies placements and joints. It reports `standard: "<name>"`.
- A new shape made from a standard part by a boolean or a fillet has no such label. It counts as printed.
- If build123d keeps the label through a boolean, the worker reports `standard` only if the label is set **and** the shape volume equals the catalog part volume within 0.1 %.
- A bd_warehouse part counts as printed, unless the agent sets the label with `instacad.parts.standard(shape, name)`.

## Servo on a moving link (spec 005)

A servo in a pocket must move with the link it sits in. Attach it to that link with a `fixed` joint. Then it moves when the link moves. `examples/robot_arm.py` does this twice (the pocket comes from `.cutout(0.2)`).

Example `JOINTS` entry (spec 005 format: a dict keyed by joint name; a `fixed` joint has only `type`, `parent` and
`child`):

```python
JOINTS = {
    "servo2_mount": {"type": "fixed", "parent": "forearm", "child": "servo2"},
}
```

The servo is returned from `build` as its own part, for example `"servo2": servo("SG90").moved(loc).shape`. Its pocket is `plate - servo("SG90").moved(loc).cutout(0.2)`. Use the same `loc` for both.

## Mass (spec 012)

| Part | Mass (g) | Source | Status |
|---|---|---|---|
| SG90 | 9 | S1 ("Weight: 9 g"), S2 ("Weight- 9g") | Sourced |
| MG996R | 55 | S3 ("Weight: 55 g"), S11 ("Weight: 55g") | Sourced |
| NEMA17, length 34 | 181.9 | S12 Lin 4118S-04P (1.340 in, 0.401 lb) | Sourced. MOONS' MS17HD4P4100 (34.3 mm): 210 |
| NEMA17, length 40 | 273.1 | S12 Lin 4118M-06P (1.580 in, 0.602 lb) | Sourced. MOONS' MS17HD2P4100 (39.8 mm): 280 |
| NEMA17, length 48 | 318.0 | S12 Lin 4118L-07P (1.890 in, 0.701 lb) | Sourced. MOONS' MS17HD6P4100 (48.3 mm): 360 |

- The TowerPro pages also give 19 g (SG90) and 80 g (MG996R) under "Additional information". That is probably the
  shipping weight. It is not used.
- NEMA17 makers differ by 3 to 13 % at the same length (MOONS' is heavier). Lin is used because its body lengths
  match 34, 40 and 48 mm. Another length has no catalog mass: the part's mass is unknown until the agent sets
  `mass_g` in `PART_INFO`.
- MOONS' source: "Hybrid Stepper Motors" catalog p. 38, distributor copy
  https://shop.mev-elektronik.com/wp-content/uploads/MOONS_Hybrid_Stepper_Motors.pdf

## Sources

- S1: "SG90 9 g Micro Servo" (Hamburg TAMS copy). https://tams.informatik.uni-hamburg.de/lehre/2023ss/vorlesung/es/doc/sg90.pdf
- S2: "Tower Pro SG90 Mini Servo, 37-1330" (Rapid Electronics, v1 Oct 2013). https://static.rapidonline.com/pdf/37-1330t.pdf
- S3: "MG996R High Torque Metal Gear Dual Ball Bearing Servo" (Cornell course copy of the TowerPro sheet). https://courses.ece.cornell.edu/ece5990/ECE5725_Spring2020_Projects/May_15_Demo/Smart%20Lock/W_pp445_yl656/datasheet/MG996R_Tower-Pro.pdf
- S4: "Nema17HS4401.pdf" (EPFL make, seller sheet), drawing 42HD4027-01-A "Motor Specification". https://make.epfl.ch/storage/media/1461/Nema17HS4401.pdf
- S5: "17HS4401 datasheet" (text only). https://www.datasheetcafe.com/17hs4401-datasheet-stepper-motor/
- Newegg listing, 17HS4401-S (22 x 5 D-shaft, text only). https://www.newegg.com/p/298-00D4-00346
- S6: MCAD (Eero af Heurlin and others), `servos.scad` module `towerprosg90`, and `motors.scad` NEMA17 data. LGPL 2.1. https://github.com/openscad/MCAD/blob/master/servos.scad
- S7: NopSCADlib, `vitamins/stepper_motors.scad`, line `NEMA17_40`. GPL 3+. https://github.com/nophead/NopSCADlib
- S8: kartchnb/openscad-servo-library, `servos/sg90_clone.scad` and `servos/s3003_clone.scad` (header: "Actual measurements from clones that I have"). No license stated. https://github.com/kartchnb/openscad-servo-library
- S9: christophevg/3d-servo-model, `model.scad` (Kuman MG90S, "equivalent to SG90"; the author marks the wings "to check"). License not found. https://github.com/christophevg/3d-servo-model
- S10: ASPINA copy of the NEMA ICS 16-2001 table. https://us.aspina-group.com/en/learning-zone/columns/what-is/034/
- S11: TowerPro MG996R product page (size table with unlabeled letters A to F; not used for any size; "Weight: 55g" is used for the mass). https://towerpro.com.tw/product/mg996r/
- S12: Lin Engineering 4118 series hybrid stepper motors (length and weight table). https://www.linengineering.com/products/stepper-motors/hybrid-stepper-motors/4118-series

S6 to S10 are cited for numbers only. The numbers are facts; no code was copied from these sources.

- NEMA ICS 16 itself (not obtained). ISO 273 (no longer used).
