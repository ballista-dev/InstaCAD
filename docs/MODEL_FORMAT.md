# InstaCAD model format and tool contract

A model is one Python file that uses [build123d](https://build123d.readthedocs.io/) 0.13. The InstaCAD MCP server
runs it in a separate worker process and gives the agent tools to build, look at, measure, query and export it.

## Model file

```python
from build123d import *

PARAMS = {"width": 40.0, "depth": 30.0, "wall": 2.0}

def build(p):
    return {"body": Box(p["width"], p["depth"], 20)}
```

- **Units:** millimetres. **Axes:** Z is up, X is right. The `front` view looks along +Y.
- **`PARAMS`:**
  - Exactly one top-level assignment, `PARAMS = {...}`. It must be a literal dict: string keys, and values that are
    int, float, bool or str. NaN and inf are not allowed. Do not change it later in the file (`PARAMS["x"] = ...`).
  - InstaCAD reads it with `ast` and does not run the file to do so. Keep it a plain literal: a later version edits
    these values in place.
  - An override key that is not in `PARAMS` is an error. A value of the wrong type is an error, except that an int
    is accepted for a float (it becomes a float).
- **`build(p)`:**
  - Gets the effective parameters: `PARAMS` with the overrides applied.
  - Returns one shape (it becomes the part `main`) or a non-empty dict of parts, `{name: shape}`.
  - Part names match `[A-Za-z0-9_-]+`.
  - Each part is one or more solids with a total volume > 0.
- Model code is **trusted**: it runs with your permissions. The worker process stops crashes and hangs from
  reaching the server; it is not a security sandbox.
- `print` output from the model comes back in `log`.

### `PARAMS_META` and `PLACEMENTS` (optional)

```python
PARAMS_META = {"width": {"min": 10, "max": 200, "step": 0.5, "unit": "mm", "label": "Width"},
               "servo": {"choices": ["SG90", "MG996R"]}}
PLACEMENTS = {"lid": {"move": [0.0, 0.0, 25.0], "rotate": [0.0, 0.0, 90.0], "scale": [1.0, 1.0, 1.0]}}
```

- Each is at most one top-level literal dict, read with `ast`. A break is a `params` error with the line.
- `PARAMS_META` keys are `PARAMS` keys. `min`, `max` and `step` (> 0) are for int and float parameters only;
  `choices` is a non-empty list of values of the parameter's type. An override or a write outside `min`/`max` or
  not in `choices` is a `params` error. A file value outside them is only a warning (`warnings: [{key, message}]`).
- `PLACEMENTS` is written by InstaCAD (`set_placement` and the viewer's gizmo). Comments inside it are not kept.
  Keys are part names (a wrong name is a `part` error). Fields, each optional: `move` (mm), `rotate` (degrees),
  `scale` (factors > 0). With `c` the part's bounding-box center from `build`, InstaCAD applies
  `T(c + move) · Rz · Ry · Rx · S · T(−c)`: scale, then rotate about the fixed X, then Y, then Z axes through `c`,
  then move. Every tool sees the placed parts.
- A per-axis scale (not the same factor on all three axes) turns curved faces into B-spline surfaces. The part is
  then reported with `valid` as OCCT finds it; it is not changed silently.

### `JOINTS` (optional)

```python
JOINTS = {
    "shoulder": {"type": "hinge", "parent": "turret", "child": "upper_arm",
                 "origin": [0.0, 0.0, 40.0], "axis": [0.0, 1.0, 0.0], "min": -90.0, "max": 90.0, "value": 30.0},
    "lift": {"type": "slider", "parent": "base", "child": "carriage",
             "origin": [0.0, 0.0, 0.0], "axis": [0.0, 0.0, 1.0], "min": 0.0, "max": 50.0, "value": 10.0},
    "servo_mount": {"type": "fixed", "parent": "upper_arm", "child": "servo"},
}
```

- At most one top-level literal dict, read with `ast`. A break is a `params` error with the line; a part name that
  `build` does not return is a `part` error.
- A hinge or slider needs every field: `parent`, `child`, `origin` (mm), `axis` (not all 0; it is normalized),
  `min`, `max` and `value` (`min <= value <= max`; degrees for a hinge, mm for a slider). A `fixed` joint has only
  `type`, `parent` and `child`: the child moves with its parent.
- `origin` and `axis` are model coordinates in the zero pose (after `PLACEMENTS`, every joint at 0).
- Joint names match `[A-Za-z0-9_-]+`. A part is the child of at most one joint; no cycles.
- Pose rule (column vectors): a part that is no joint's child has `F = I`; for a joint, `F_child = F_parent · J`
  with hinge `J = T(o) · R(axis, value) · T(−o)`, slider `J = T(axis · value)`, fixed `J = I`. InstaCAD applies `F`
  after `PLACEMENTS`, so every tool sees the posed parts.
- The `joints` argument (`{"shoulder": 45}`) tries other values for one call. It is checked as a whole before the
  model runs. The revision includes the effective joint values, and results return them in `joints`.

### Standard parts

- `from instacad.parts import servo` gives bought parts; `.shape` has the label `std:<name>` (a stepper: `std:<name>:<length>`). `run_model` reports
  such a part with `standard: "<name>"` when its volume and area are still those of the catalog part (a stepper: of the declared length) (a boolean on it makes it a
  printed part). Mark a bd_warehouse part with `instacad.parts.standard(shape, name)`.
- A bad argument to `servo` or `stepper` is a `params` error. `export` with no `part` writes the standard parts too.

### Imported files: `REFERENCES` and `instacad.model` (spec 006)

```python
from instacad.model import step, mesh, ref

REFERENCES = {
    "motor": {"file": "imports/nema17_ref.stl", "move": [0.0, 0.0, 4.0], "rotate": [0.0, 0.0, 0.0], "scale": [1.0, 1.0, 1.0]},
}

def build(p):
    bracket = step("imports/bracket.step")                       # editable solids
    return {"plate": Box(60, 60, 8) - ref("motor")}              # the placed reference as a solid
```

- `import_file` copies a STEP or STL file into `<model dir>/imports/`. InstaCAD never changes or deletes a file
  there; a second import of the same name gets `_2`, `_3`, ...
- `step(rel)`: the solids of a STEP file (a Solid when there is one, else a Compound). `mesh(rel)`: a closed STL as a
  Solid. `ref(name)`: the reference with its placement applied. `rel` is relative to the model folder and must
  resolve inside `imports/`, else `path`. A missing or unreadable file, an open mesh ("the mesh is not closed") or
  more than 50,000 triangles (counted before the conversion) is a `build` error.
- `REFERENCES`: at most one top-level literal dict. Names match `[A-Za-z0-9_-]+` and must not be part names
  (`part`). `file` (required) is `imports/...` with `.stl`, `.step` or `.stp`; `move`, `rotate`, `scale` have the
  `PLACEMENTS` meaning (c is the reference's bbox center in the file). Unknown fields are a `params` error.
  InstaCAD rewrites the whole block (after `PLACEMENTS`, else after `PARAMS`).
- References are shown in the viewer (light gray, 50 %) and in `render_image`, but they are not parts: they are not in
  `parts`, `export`, the print checks or the legend. `run_model` lists them in `references` (`name`, `file`,
  `kind`, `triangles`, `closed`, `bbox`, `placement`, or `error` for that reference only, for example `too_large`
  for an STL over 2,000,000 triangles). `measure(part=<reference>)` gives the bbox, and the volume only when the mesh
  is closed (else `null`); `other_part` may be a reference.
- The revision also hashes the name, size and modification time of every file in `imports/`.

### `PART_INFO` and the weight estimate (spec 012)

```python
PART_INFO = {
    "chassis": {"material": "PA12", "label": "Chassis"},
    "battery": {"kind": "bought", "label": "3S 850 mAh LiPo", "mass_g": 52, "note": "fit envelope"},
}
```

- At most one top-level literal dict, read with `ast`. Keys are part names (a wrong name is a `part` error). Fields,
  each optional: `kind` (`"printed"` or `"bought"`), `label` (1 to 80 characters, the name in a parts list),
  `material` (a name from the table below, case-sensitive), `mass_g` (a finite number > 0), `note` (at most 200
  characters). An unknown field or a bad value is a `params` error with the line.
- Kind: `kind` when set; else a standard part is `bought` and any other part is `printed`.
- Mass, by the first rule that applies: `mass_g` (`mass_source: "override"`); `material` (volume × density,
  `"volume"`); the catalog mass of a standard part (`"catalog"`, see `docs/STANDARD_PARTS.md`); a printed part with
  the default material (`"volume"`); else unknown (`null`, with a `mass_note`).
- A printed part's mass is for a solid part (100 % infill): an upper bound. The slicer gives the real number.
- `run_model` and `measure` return per part `kind`, `label`, `note`, `material`, `mass_g` (rounded to 0.1 g),
  `mass_source` and `mass_note`, and at the top level `mass_total_g` and `mass_unknown` (the parts with no mass).
  References get none of these fields. `measure(part=...)` totals only that part.
- The default material is `default_material` in `.instacad/printer.json`, else PLA. A name that is not in the table
  gives PLA and a warning. A change of it changes the revision.

### Printed mass, center of mass and inertia (spec 020)

- `infill_percent` (0 to 100) and `wall_mm` (more than 0, at most 10) in `.instacad/printer.json` turn on the
  printed mass estimate. Both keys must be valid, else there is no estimate: a bad value gives one warning (key
  `print_settings`), and one key without the other gives one more. No default is guessed. Valid settings go into the
  revision (`20` and `20.0` are the same).
- Per printed part with a volume mass (`mass_source: "volume"`, `kind: "printed"`): with V the volume, A the
  surface area, f = infill / 100 and w = `wall_mm`, shell = min(V, A × w) and the printed volume is
  shell + f × (V − shell). `printed_mass_g` = printed volume (mm³) / 1000 × density (g/cm³), rounded to 0.1 g. `printed_mass_note` is
  "estimate: 20 % infill, 1 mm walls", or "set infill_percent and wall_mm in .instacad/printer.json" when the
  settings are not set. Other parts have `null` in both.
- Limits: A × w counts the walls twice where they meet (a 20 mm cube with 1 mm walls: 2400 mm³, the true shell is
  2168 mm³), and a slicer adds top and bottom layers by its own rules. Compare one part with your slicer.
- `run_model` and `measure` also return `printed_mass_g`, `printed_mass_note` and `center_of_mass` per part.
  `mass_g`, `mass_total_g`, `mass_unknown` and the BOM stay solid (100 % infill).
- `mass_properties` uses a uniform density per part (its mass used / its volume). This is an estimate: a printed
  part has its mass nearer to the outside, so its true inertia is larger (a thin cube shell has about 67 % more than
  a solid cube of the same mass), and the center of a part that is not symmetric can move. A bought part uses its
  modelled shape, often a box envelope.

| Material | Density (g/cm³) | Source |
|---|---|---|
| `PLA` | 1.24 | Prusament PLA TDS (ISO 1183) |
| `PETG` | 1.27 | Prusament PETG TDS (ISO 1183) |
| `ABS` | 1.04 | Polymaker PolyLite ABS TDS V5.6 (ISO 1183) |
| `ASA` | 1.07 | Prusament ASA TDS 2024 (ISO 1183) |
| `TPU` | 1.25 | Prusament TPU 95A TDS (ISO 1183) |
| `PA12` | 1.01 | Arkema Rilsamid AMNO MED TDS, PA12 resin (ISO 1183-1) |
| `PC` | 1.19 | Polymaker PolyLite PC TDS (ISO 1183) |
| `aluminium` | 2.70 | Protolabs 6061-T651/T6 data sheet (secondary source) |
| `steel` | 7.85 | eurocodeapplied.com, EN 1993-1-1 §3.2.6 (secondary source) |

Filament makers differ (TPU from 1.22 to 1.26, ABS 1.04 or 1.12 in older sheets). Use `mass_g` for a known part.

### Printer settings (spec 008)

- `<model dir>/.instacad/printer.json` (optional): `{"bed": [256, 256, 256], "slicer": "<path>",
  "default_material": "PLA"}` (`default_material`: spec 012). `bed`: three
  numbers from 10 to 2000 mm. A bad file gives a warning, and the defaults are used (bed 256 × 256 × 256 mm, slicer
  auto-detect). The viewer scene carries the print checks of the same build.

### Interference check (spec 021)

- `check_interference` tests the part pairs in the built pose (placements, then joints; `joints` tries a pose for
  one call). A pair is tested when the bounding boxes meet (0.001 mm tolerance). The shared volume is the volume of
  `a.intersect(b)`: all shared solids, fused, so overlapping solids count once.
- A pair is an interference when it shares more than `MIN_SHARED_MM3` = 0.001 mm³. Parts that only touch (a face,
  an edge or a corner) and gaps are not reported. This is not a clearance check.
- Standard and bought parts are checked. References are not (an STL reference is a mesh, not a solid).
- A pair whose boolean fails is in `failed` with the reason; the other pairs are still checked. A part that is not a
  valid closed solid gives a line in `part_warnings`, because its shared volumes may be wrong.
- The viewer scene carries the same check for the shown build, with a mesh of each shared volume (Checks tab, a
  click shows only that pair). Scene limits: more than 200 pairs to test gives no check (`skipped`); no new
  boolean starts after 5 s (the pairs left are in `failed`, "not checked: time limit"); the meshes get at most
  5 MB, and none when the reply is over the result cap. The tool has none of these limits (its `timeout` applies).

### Limits

- `log` is cut to 20 kB. A model that writes more than 50 MB of output is stopped with `too_large`.
- Part names must differ by more than case (`body` and `BODY` would be the same export file).
- Worker start-up time is not counted in `timeout`.
- Child processes that model code starts are not cleaned up when the worker is stopped.

Examples: `examples/box_lid.py`, `examples/bracket.py` (two parts), `examples/filleted_plate.py`, `examples/robot_arm.py` (joints), `examples/motor_mount.py` (an STL reference subtracted with `ref`).

## Tools

All tools are async. The model tools accept `timeout` (seconds, default 60, max 600) and an optional
`expect_revision`. The timeout starts when the worker gets the request; worker start-up is not counted.

Every model tool returns:

- `revision`: a hash of the source bytes and the effective parameters. Pass it back as `expect_revision` to make
  sure that nothing changed in between.
- `params`: the effective parameters.
- `log`: the model's stdout and stderr, cut to 20 kB. Python logging starts as in a fresh interpreter, so library
  INFO records (build123d's) are not in it (spec 031).
- on failure, `error` = `{code, message, line?}`, and the MCP result is marked as an error.

| Tool | Arguments | Returns |
|---|---|---|
| `run_model` | `path, params?, joints?, detail?=compact` | Compact (spec 031): per part `name`, `size` (mm, 0.01), `volume` (mm³, 0.1), `mass_g`, `printed_mass_g` when known, and `kind`, `solids`, `valid`, `closed`, `standard` only when not the usual case; `references` as names; `problems` (plain sentences from the print and overlap checks of this build) and `checks` (`print`: `ok`, the count of print messages, or `nothing to print`; `overlaps`: a count, `{pairs, incomplete}` or `{skipped}`). Every other field as in the full result. The same `detail` is on `open_viewer`, `set_params`, `set_placement`, `set_joints`, `set_reference`, `import_file`, `undo`, `redo`, `restore`. `detail="full"`: `parts`: per part `name`, `bbox` (`min`, `max`, `size` in mm), `volume` (mm³), `solids`, `valid`, `closed`, and the 012 fields `kind`, `label`, `note`, `material`, `mass_g`, `mass_source`, `mass_note`, and `not_closed` (`open_edges`, `shared_edges`, `near` {`min`, `max`}) for a part that is not closed; `mass_total_g`, `mass_unknown` |
| `render_image` | `path, params?, joints?, view?=iso, size?=800x600, parts?, explode?=0, views?, transparent?, highlight?, style?=shaded` | A PNG (orthographic, one color per part, legend, mm scale bar), plus `view`, `size`, `parts`, `mm_per_px`, `scale_bar`, `legend_box`, `camera`, `explode` and `explode_offsets`. `explode` (0 to 100) moves each part by explode/100 × 1.5 × (its bbox center − the center of all parts' bbox), 0 within 0.5 mm; `parts` does not change that center (spec 014). Spec 019: `view` may be a direction `[x, y, z]` from the model toward the eye. `views` (1 to 6, not with `view`, at most 12 MP in all and 20 MB of PNG) gives one PNG per view from one build, with `size`, `parts`, `explode`, `explode_offsets` once and `views` (`view`, `mm_per_px`, `scale_bar`, `legend_box`, `camera` per image). `transparent`: parts at 35 %. `highlight`: part names or `{"part", "face"}` (the `shape.faces()` index) in magenta. `style`: `shaded`, `hidden` (hidden edges dashed) or `wireframe`; `transparent` and `highlight` need `shaded` |
| `measure` | `path, params?, joints?, part?, other_part?` | `parts`: per part `bbox`, `volume`, `area`, `center_of_mass` and the 012 mass fields (all parts when `part` is left out; `mass_total_g` is over the returned parts). With `other_part`: also `distance`, the minimum distance in mm, where 0 means touching or overlapping |
| `inspect` | `path, params?, joints?, expr` | `value`: the JSON result of the Python expression `expr`, evaluated in the worker with `parts` (name → shape) and all of build123d in scope. If the result is not JSON, `value` is its `repr` text and `repr` is true |
| `export` | `path, format, params?, joints?, part?, out_dir?, pose?=file` | `paths`: absolute file paths, one file per part, named `<model>_<part>.<ext>`, in the joint pose (`pose="zero"`: every joint at 0). `format="bom_csv"`: one file `<model>_bom.csv` (the `bom` lines; RFC 4180, UTF-8, an empty cell for null, `parts` joined with `;`); `part` is then a `params` error |
| `mass_properties` | `path, params?, parts?, joints?, expect_revision?` | Builds and poses the whole model, then per part (in `parts` order, duplicates removed; default all): `name`, `kind`, `valid`, `closed`, `mass_g`, `mass_note`, `printed_mass_g`, `printed_mass_note`, `mass_used_g` (`printed_mass_g` when set, else `mass_g`), `mass_used_source` (`printed`, `volume`, `catalog`, `override` or `null`), `center_of_mass` (mm, 0.01), `inertia_g_mm2` (3 × 3 about the part's own center, model axes, 0.1 g·mm²; `null` with an unknown mass). Totals over the parts with a known mass and a computed center and inertia: `mass_used_total_g`, `mass_total_g` (solid), `center_of_mass`, `inertia_g_mm2` (Σ I + m (d·d E − d dᵀ) about that center), `left_out` (`[{name, reason}]`). Also `print_settings`, `joints`, `revision`, `params`, `warnings`, `log`. An unknown name or a reference is `part`; `parts=[]` is `params`. 1 g·mm² = 1e-9 kg·m² (spec 020) |
| `check_interference` | `path, params?, parts?, joints?, expect_revision?` | In the built pose: `pairs`, the part pairs that share more than 0.001 mm³, largest first, each `parts` ([a, b] in model order), `volume_mm3` (to 0.001) and `bbox` (`min`, `max`, `size` of the shared volume, mm). Also `pairs_total` (pairs in scope), `pairs_tested` (bounding boxes meet), `failed` (`parts`, `message`: not checked), `part_warnings` and `joints`. `parts`: only pairs with at least one of these parts. A reference name gives error `part`. See "Interference check" |
| `bom` | `path, params?, joints?` | `lines`: per line `item`, `name` (`PART_INFO` label, else the standard part name, else the part name), `kind`, `qty`, `material`, `parts`, `mass_each_g`, `mass_g`, `note`; printed lines first, then bought, by name. Also `mass_total_g`, `mass_unknown` (spec 013) |
| `set_params` | `path, values, note?, expect_revision?` | Writes the values into `PARAMS` in the file (only those value bytes change), records a history step, rebuilds with no overrides and shows it. Returns the `run_model` result |
| `set_placement` | `path, part, move?, rotate?, scale?, note?, expect_revision?` | Merges the fields into `PLACEMENTS[part]` (an identity entry is removed), records a history step, rebuilds and shows it. Returns the `run_model` result |
| `set_joints` | `path, values, note?` | Writes the values into `JOINTS` (only the `value` bytes change), records a history step (`shoulder 30° → 45°`), rebuilds with no overrides and shows it. The whole request is checked first. Returns the `run_model` result |
| `list_standard_parts` | none | The standard bought parts (`servo("SG90")`, `servo("MG996R")`, `stepper("NEMA17")` in `instacad.parts`) with sizes, sources, frame and holes, and the bd_warehouse modules. Works when build123d does not import. See `docs/STANDARD_PARTS.md` |
| `import_file` | `path, file, name?, mode?=auto, timeout?` | Copies a local `.step`, `.stp` or `.stl` file (max 200 MB; not a UNC, device or network path) into `imports/` after the worker reads it. `mode`: `auto` (STEP: `solid`, STL: `reference`), `solid` (an STL only when closed) or `reference` (adds a `REFERENCES` entry, history label `Imported <name>`, rebuilds and shows it). Returns `imported`, `kind`, `solids` or `triangles`, `closed`, `bbox`, `snippet` |
| `set_reference` | `path, name, move?, rotate?, scale?, note?` | Like `set_placement` for a reference: writes only that `REFERENCES` entry (label `Moved motor +10 Z`), rebuilds and shows it |
| `check` | `path, params?, joints?, parts?, bed?, expect_revision?, timeout?, detail?=compact` | Spec 031: the print checks (zero pose) and the overlap check (built pose) from one build. Compact: `problems`, `print` {`ok`, `bed`, `not_printed`, `nothing_to_print`?}, `overlaps` {`pairs` [{`parts`, `volume_mm3`}], `pairs_tested`, `failed`, `part_warnings`}, and `revision`, `params`, `joints`, `warnings`, `log`. `detail="full"`: `print` is the `checks` of `check_printable`, `overlaps` the result of `check_interference` without the shared fields. `parts` limits the overlap pairs only |
| `check_printable` | `path, params?, part?, bed?` | Print checks in the zero pose (placements apply, joints do not): `checks` = `bed`, `ok`, `messages`, and per part `printed` (false for bought parts: `PART_INFO` `kind`, else a standard part is bought; spec 030), plus `standard` for a standard part, `valid`, `closed`, `solids`, `size`, `volume`, `fits_bed` (`yes`, `rotated` when an axis-aligned turn fits, or `no`). `ok` is true when every printed part is valid, closed and fits (`yes` or `rotated`); with no printed part, `message` is "nothing to print" |
| `send_to_slicer` | `path, params?, parts?, expect_revision?` | One worker call builds, checks and writes `<model dir>/exports/<model>.3mf` (one object per printed part, zero pose, lowest point at Z = 0, XY placement kept: use the slicer's arrange), through a temp name and a rename. Then it starts the slicer: `INSTACAD_SLICER`, `.instacad/printer.json` `slicer`, a known install (Bambu Studio, OrcaSlicer, PrusaSlicer, Cura), else the default app. A `.cmd` or `.bat` slicer is skipped with a warning; only `INSTACAD_SLICER`, which is for tests, may name one. Returns `path`, `slicer`, `checks`, `warnings`, `message`. A bought part in `parts` is `params`; no printed part is `params` ("nothing to print: every part is bought"); a launch failure is `export` |
| `doctor` | `timeout?` | `status` and `checks` (each `ok`, `warn` or `fail`, with a `fix`), and `versions` |

- `view`: `iso`, `front`, `back`, `left`, `right`, `top` or `bottom`.
- `inspect` example: `[e.radius for e in parts["body"].edges().filter_by(GeomType.CIRCLE)]`.
- `format`: `stl`, `3mf` or `step`. All files are first written to `<name>.instacad-tmp` and then renamed, so a
  failed export publishes none of them.

### Paths

- `path` is absolute or relative to the server's working directory.
- `out_dir` defaults to `<model folder>/exports/`. A relative `out_dir` resolves against the model folder and must
  stay inside it. An absolute `out_dir` is used as given.
- Paths with spaces and non-ASCII characters work.

## Error codes

| Code | Meaning |
|---|---|
| `syntax` | The file does not parse (with `line`), or it is not UTF-8 |
| `params` | `PARAMS` is not one plain literal dict (with `line`), a bad override, a bad tool argument, or an image size too small for the drawing |
| `build` | `build(p)` raised an exception (with `line` in the model when known), or there is no `build` |
| `bad_result` | `build` returned something that is not a shape or a dict of valid parts (including names that differ only by case); the message says what |
| `timeout` | The call took longer than `timeout` |
| `worker_died` | The worker process exited without a result (`sys.exit`, `os._exit`, a crash) |
| `too_large` | The result is over the size limit (200 MB), or the model wrote more than 50 MB of output |
| `stale_revision` | The file or the params changed since `expect_revision` |
| `path` | The model file cannot be read, a relative `out_dir` leaves the model folder, an import file is not a local regular file, or a helper path or `imports/` resolves outside the model folder |
| `export` | Writing the export file failed |
| `part` | An unknown part name in `measure`, `render_image` `parts` or `export` `part`; the message lists the valid names |
| `inspect` | The expression `expr` raised an exception |
