# 006: Import STEP and STL

**Status:** Verified (e2e) · **Owner approval:** delegated to Fable (2026-10-23), owner reviews in the morning · **Gates needed:** none
**Related:** spec 001 (model format, worker, revision), 002 (viewer, scene, selection), 003 (history), 004
(`PLACEMENTS` format and rewrite, `history.write`, Part tab placement fields), 005 (revision with joints), the
approved mock `docs/mockups/v1/project/Main.dc.html` (References section in the left sidebar),
`docs/OWNER_QUESTIONS.md` row "Import existing files?" (STEP as editable solids, STL as a mesh reference: view, place,
boolean). Critique: `docs/review/006-spec-codex.md`.

## Why

The owner has parts from vendors and from earlier projects, as STEP and STL files. The agent must be able to use a
STEP file as real solids (cut it, fillet it, add to it), and show an STL as a reference: see it, place it next to the
model, and subtract it (for example, a pocket for a motor).

## Assumptions

1. build123d 0.13 `import_step(path)` returns a Compound of editable solids, and `Mesher().read(path)` reads a
   closed STL as a Solid that booleans accept. — The research probe of 2026-10-23 read back a box both ways (volume
   6000). T1 checks a boolean with a mesh solid of a few thousand triangles.
2. A boolean with a mesh solid of more than about 50,000 triangles is too slow for an interactive tool. — T1 measures
   it. The limit is a setting.
3. Files in `<model dir>/imports/` are never changed or deleted by InstaCAD (each import gets a new name). So a 003
   snapshot of the model file stays valid: the files it points to are still there.

## Model format addition

```python
from instacad.model import step, mesh, ref

REFERENCES = {                       # optional; shown in the viewer, never exported, printed or checked
    "motor": {"file": "imports/motor.stl", "move": [0.0, 0.0, 12.0], "rotate": [0.0, 0.0, 0.0],
              "scale": [1.0, 1.0, 1.0]},
}

def build(p):
    bracket = step("imports/bracket.step")          # editable solids
    return {"body": Box(40, 40, 20) - ref("motor")}  # the placed reference as a solid
```

- `instacad.model` is a small module that model files may import. It runs in the worker only.
  - `step(rel)` returns the solids of a STEP file: a Solid when there is one, else a Compound.
  - `mesh(rel)` returns a closed STL as a Solid.
  - `ref(name)` returns the reference `name` with its placement applied: a Solid when there is one, else a
    Compound.
  - `rel` is relative to the model's folder and must resolve inside `<model dir>/imports/`. An absolute path, or a
    path that resolves outside `imports/`, is an error with the code `path`. So the R3 revision covers every file a
    build can read.
- `REFERENCES` schema: an optional top-level assignment, at most one, a literal dict read with `ast`. Names match
  `[A-Za-z0-9_-]+`. Fields: `file` (required; a relative path inside `imports/` to `.stl`, `.step` or `.stp`), `move`, `rotate`,
  `scale` (optional, the 004 `PLACEMENTS` meaning and checks, default identity). Unknown fields give `params`. A name
  equal to a part name gives `part` (checked by the worker after `build`).
- Rewrite: like `PLACEMENTS` (004 R3): InstaCAD rewrites the whole `REFERENCES` assignment in one fixed format. If
  there is none, it goes after the `PLACEMENTS` statement, or after `PARAMS` when there is no `PLACEMENTS`, with the
  004 `;` rule. All other bytes stay the same.

## Mock regions

| Mock region | This spec |
|---|---|
| Left: References section, "References · N", collapsed by default, one row per reference with the name, the file type and an eye button | Built |

## Requirements

| ID | Requirement | Label | Verify at | Gate |
|---|---|---|---|---|
| R1 | MCP tool `import_file(path, file, name?, mode?, timeout?)`. `file`: a regular file on a local disk (a UNC path `\\server\…`, a device path or a folder gives `path`), ≤ 200 MB (else `too_large`), `.step`, `.stp` or `.stl` (else `params`). `name`: `[A-Za-z0-9_-]+`, default from the file name with other characters replaced by `_`. `mode`: `auto` (default: STEP → `solid`, STL → `reference`), `solid` or `reference` (STL only for `solid` when it is closed). Returns `{imported, kind, solids or triangles, closed, bbox, snippet}` plus the 001 fields. | [Prop] | unit | — |
| R2 | Import steps, under the model lock: (1) copy to a temporary name in `<model dir>/imports/`; (2) the worker reads and checks it (all OCP work in the worker, with the 001 deadline and result cap); (3) create the final name exclusively (a number is added when the name exists; never an overwrite); (4) for `reference`, add the `REFERENCES` entry with `history.write` (004, author `agent`, label `Imported <name>`), rebuild and publish. A failure in steps 1–3 deletes the temporary file and leaves nothing. A failure in step 4 keeps the imported file and says so. `<model dir>/imports/` must resolve (real path, junctions followed) inside the model folder, else `path`. | [Prop] | unit | — |
| R3 | Revision: the 001 revision also hashes the name, size and modification time of every file in `<model dir>/imports/`. So a changed import gives a new revision, and `expect_revision` catches it. | [Prop] | unit | — |
| R4 | `step`, `mesh` and `ref` work in `build`. A missing or unreadable file gives `build` with the file name. `mesh` and `ref` on an open (not closed) mesh give `build` with "the mesh is not closed". More than the triangle limit (default 50,000), counted before the conversion, gives `build` with the count and the limit. | [Prop] | unit | — |
| R5 | The worker reads `REFERENCES` and returns, per reference, a display mesh with the placement applied (STL: the triangles as they are, up to 2,000,000, else the code `too_large` for that reference only; STEP: tessellated like 002 R7). References are not parts: they are not in `run_model` parts, `export`, the print checks (008) or the part legend. `measure(part=<reference>)` gives the bbox, and the volume only when the mesh is closed (else `null`). `other_part` may be a reference. `render_image` draws references in light gray at 50 % opacity, behind nothing (depth-tested like parts). | [Prop] | unit | — |
| R6 | Viewer: references draw in light gray at 50 % opacity. In Pick Part mode a click on a reference selects it (`kind: "reference"`, `name`; no faces or edges). The References section lists the references; each row is a button that selects it, and each has an eye button (`aria-pressed`, label "Show <name>" or "Hide <name>"). A hidden reference cannot be picked. Visibility stays for the page session across rebuilds. | [Prop] | e2e | — |
| R7 | Placing references: the 004 gizmo and the Part tab placement fields work on a selected reference. MCP tool `set_reference(path, name, move?, rotate?, scale?, note?)` and `POST /api/reference {name, move, rotate, scale, generation}` (002 access control, generation checked inside the model lock, 409 when old) write only that reference's entry with `history.write` (label `Moved <name> +10 Z`), rebuild and publish. | [Prop] | unit, e2e | — |
| R8 | `examples/motor_mount.py`: imports `examples/imports/nema17_ref.stl` as a reference, subtracts it with `ref()`, and builds a valid closed plate. The STL is made by `scripts/make_fixtures.py` from a build123d solid, so its shape is known. | [Prop] | unit | — |

### Tiers

- **Tier 1:** R1–R6, R8, and the `set_reference` MCP tool of R7. Verified needs Tier 1 only.
- **Tier 2 (build last):** the GUI part of R7 (gizmo, Part tab fields, `POST /api/reference`).

### Acceptance

- **R1.a** Through a real MCP session: given a STEP file of two boxes, when `import_file` runs, then the copy exists
  in `imports/`, the result says 2 solids and the bbox, and the model file is unchanged. Given the same file again,
  then the copy has a new name. Given `\\server\share\x.stl`, then `path`. Given a `.obj`, then `params`.
- **R2.a** Given an STL, when `import_file` runs with `mode="reference"`, then `REFERENCES` has the entry, the history
  has `Imported <name>`, and the rest of the file is unchanged. Given a corrupt STEP file, then the error is `build`,
  and `imports/` has no new file. Given `imports` is a junction to a folder outside the model folder, then `path`.
- **R3.a** Given a shown scene, when an imported STL is replaced on disk and the viewer exports, then the export
  fails with `stale_revision`.
- **R4.a** Given `build` uses `step("imports/two_boxes.step")` and fillets one edge, then `run_model` gives a valid
  part. Given `Box(...) - ref("motor")` with a known motor solid, then the pocket's bbox equals the overlap of the box
  and the placed motor within 0.1 mm, and the volume equals the box minus the overlap within 1 %. Given an open STL,
  then `build` with "not closed". Given `step("../../x.step")`, then `path`.
- **R5.a** Given a model with one reference, then `run_model` lists only the parts, `/api/model` has `references`
  with the mesh and placement, `export` writes no reference file, and `measure(part="body", other_part="motor")`
  returns a distance.
- **R6.a** Given the viewer, keyboard only, the test selects the reference in the References list, hides it with the
  eye button (then it is not drawn and not pickable) and shows it again.
- **R7.a** Given a selected reference, when the test types a move Z in the Part tab, then only that `REFERENCES`
  entry changes. Given a POST with an old generation, then 409, and the file is the same.
- **R8.a** `motor_mount.py` builds, all parts are valid and closed, and the plate has the pocket where the motor is
  (the pocket bbox check of R4.a).

## Approach

- `instacad/model.py` (worker side): `step`, `mesh`, `ref`, and the path check. The worker sets the model folder and
  the parsed `REFERENCES` before it runs `build`.
- `instacad/params.py`: read and rewrite `REFERENCES` (shares the `PLACEMENTS` code).
- `instacad/runner.py`: the revision includes the import file list.
- `instacad/server.py`: `import_file`, `set_reference`. `instacad/worker.py`: a `probe` operation for import checks,
  and the reference meshes in the result.
- Viewer: the References section, reference meshes and selection, placement for references.
- **Rejected:** STL as an editable B-rep by default (an STL is only triangles); a link to the original file instead of
  a copy (the model folder must stand alone); 3MF import (the owner named STEP and STL; 3MF stays an export format).

## Boundaries

- **Always:** copy into the model folder; never overwrite or delete an import; all CAD file reading in the worker.
- **Ask first:** formats other than STEP and STL (for example 3MF, IGES, OBJ).
- **Never:** write outside the model folder; read a model helper path outside the model folder; read from a network
  path.

## Out of scope

- Mesh repair and simplification. Online catalog search (owner: later). Assembly names and colors from STEP. 3MF
  import.

## Open questions

- None.

## Approval record

**2026-10-23 — Approved (delegated: Fable, 2026-10-23).** Verdict: APPROVE WITH CHANGES. Fable agreed with dropping
3MF import (the owner named STEP and STL). Required changes, all applied:

1. Model helper paths and `REFERENCES.file` must resolve inside `imports/`, so the revision covers every file a build
   can read.
2. Tiers: the GUI part of R7 is Tier 2.
3. `step` and `ref` return a Solid when there is one, else a Compound.

Non-binding notes for the worker: the 2,000,000-triangle display limit is a setting and must fit the 001 result cap;
draw references after parts in `render_image`, blended and depth-tested.
