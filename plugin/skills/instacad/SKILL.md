---
name: instacad
description: Build, check, view and print CAD models with the InstaCAD MCP tools (build123d, millimetres). Use when the user asks to model, change, measure, render, export, import or print a part, a small robot or an assembly, or points at "this face" in the InstaCAD viewer.
---

# InstaCAD

InstaCAD runs build123d model files for you and shows them live in a viewer in the user's browser. You
write the model file with your own file tools. InstaCAD builds it, measures it, draws it, exports it, and keeps a
history of every change.

## Rules

1. **Use absolute paths** for every model file in every tool call. The server's working directory is not the
   user's folder. Put the model in the user's project folder, for example `C:\Users\me\parts\bracket.py`.
2. **Never claim a size without measuring it.** After each change, check the numbers with `measure` or `inspect`.
3. **Look at the result.** Call `render_image` after a real shape change, and check the picture.
4. Units are millimetres. Z is up, X is right. The `front` view looks along +Y.
5. One model file is the source of truth. Do not keep sizes in your head; put them in `PARAMS`.
6. Model code is trusted Python and runs with the user's permissions. Do not download or run anything else from it.
7. **If the InstaCAD tools are blocked or fail to start, stop and tell the user.** Never build, measure or export the
   model another way (your own Python, a hand-written STL) and never report such files as InstaCAD results.

## The loop

1. Write or edit the model file.
2. `run_model(path)` builds it. No `error` means it built and the viewer shows it. Read `problems`: plain sentences
   from the print and overlap checks of that build (a part that is not closed, with where; overlapping parts; a bed
   that is too small); empty means none. `parts` has each part's `size`, `volume` and `mass_g`. Pass
   `detail="full"` when you need bboxes, centers of mass or mass notes. After a `set_…` call, use `measure` for those
   instead of repeating the write.
3. `render_image(path, view="iso")` (also `front`, `back`, `left`, `right`, `top`, `bottom`, or a direction
   `[x, y, z]` from the model toward the eye). For an assembly, `render_image(path, explode=100)` moves the parts
   apart to show the inner ones.
   - `views=["iso", "front", [1, -1, 0.5]]`: up to 6 images from one build. Use it instead of several calls.
   - `transparent=["housing"]` draws parts at 35 %, so you see the parts inside them.
   - `highlight=["arm", {"part": "base", "face": 3}]` draws parts or faces in magenta.
   - `style="hidden"` (hidden edges dashed) or `"wireframe"`. `transparent` and `highlight` need the default
     `style="shaded"`.
4. `measure(path, part=…)` for the sizes, gaps and part masses the user asked for; `inspect(path, expr=…)` for a
   value no tool returns (hole radii, face normals).
5. Fix and repeat until the numbers are right. Then tell the user what you checked.
6. `export(path, format="stl" | "3mf" | "step")` writes one file per part to `<model folder>/exports/`.
7. For an assembly, `bom(path)` gives the parts list (printed and bought, quantity, mass) and `mass_total_g`. Give
   bought envelopes a `kind`, `label` and `mass_g` in `PART_INFO` first. `export(path, format="bom_csv")` writes it.
8. For balance or motor torque, `mass_properties(path, joints=…)` gives the center of mass and the inertia in that
   pose (an estimate, uniform density per part). Set `infill_percent` and `wall_mm` in `.instacad/printer.json`
   for a printed mass; without them the printed parts count as solid.
9. Before you say it is ready, `check(path)` (with `joints=…` for another pose) runs the print checks and the
   overlap check in one call and lists the `problems`. Overlaps are part pairs that go into each other by more than
   0.001 mm³ (`overlaps.pairs`, each with `volume_mm3`), also an intended press fit. Parts that only touch, and gaps, are not reported (no clearance check).
   Tell the user which overlaps are intended.

Every successful build also updates the viewer. Show it as in "Show the viewer" below.

## Show the viewer

`run_model`, `set_params`, `set_placement`, `set_joints`, `set_reference`, `import_file`, `undo`, `redo`, `restore`
and `open_viewer` return `viewer: {url, connected, hint}`. After the first successful build in a task, show the
viewer once. The user wants to watch the model, so showing the viewer IS the request: make the browser visible on
purpose, even though the browser plugin keeps pages hidden by default.

**In the Codex desktop app, with a browser tool:** run these calls with the Codex browser plugin's own tool, as its
instructions say. `base` is `viewer.url` up to and including the `/` after the port (`http://127.0.0.1:<port>/`).

```js
const tabs = await browser.tabs.list();
const found = tabs.find(t => (t.url || "").startsWith(base));
const tab = found ? await browser.tabs.get(found.id) : await browser.tabs.new();
if (!found || !viewer.connected) await tab.goto(viewer.url);
await (await browser.capabilities.get("visibility")).set(true);
```

- **Reuse:** at most one viewer tab per task. Later builds update it by themselves; do not open another one.
- **Stale tab:** if you find a viewer tab and `viewer.connected` is false, also `goto(viewer.url)` on that tab. The
  server may have restarted with a new port or token, and the page removes `t` from its address.
- **No tab found:** open one even when `viewer.connected` is true. Another browser also counts as connected.
- **Closed by the user:** do not open it again unless the user asks.
- "Once per task" depends on your memory of the task. After a long task you may open it again; that is accepted
  in this version.
- **Fallback:** if the browser tool is missing, blocked or fails, give the user `viewer.url` in one line.

**In Claude Code and the Codex CLI:** give the user `viewer.url` in one line.

Do not call `open_viewer` only to get the URL when a build result already has `viewer.url`: `open_viewer(path)` builds again.

## Model file

```python
from build123d import *

PARAMS = {"width": 60.0, "depth": 40.0, "height": 20.0, "wall": 2.0}

def build(p):
    outer = Box(p["width"], p["depth"], p["height"], align=(Align.CENTER, Align.CENTER, Align.MIN))
    inner = Pos(0, 0, p["wall"]) * Box(p["width"] - 2 * p["wall"], p["depth"] - 2 * p["wall"], p["height"],
                                       align=(Align.CENTER, Align.CENTER, Align.MIN))
    return {"box": outer - inner}
```

- `PARAMS` is exactly one top-level literal dict (str keys; int, float, bool or str values). InstaCAD reads it
  without running the file and rewrites its values when the user edits them in the viewer. Never compute it.
- `build(p)` returns one shape or a dict `{part_name: shape}`. Names match `[A-Za-z0-9_-]+` and must differ by more
  than case. Each part is one or more solids with volume > 0.
- `print` output comes back in `log`.

Optional literal blocks (all read with `ast`, never computed):

| Block | What it is | Who writes it |
|---|---|---|
| `PARAMS_META` | `{"width": {"min": 10, "max": 200, "step": 0.5, "unit": "mm", "label": "Width"}, "servo": {"choices": ["SG90", "MG996R"]}}` | you |
| `PLACEMENTS` | `{"lid": {"move": [0, 0, 25], "rotate": [0, 0, 90], "scale": [1, 1, 1]}}` (rotate in degrees, about the part's bbox center) | the viewer gizmo or `set_placement` |
| `JOINTS` | robot joints, see below | you; values by the viewer or `set_joints` |
| `REFERENCES` | placed STL or STEP references, see Import | `import_file`, `set_reference`, the viewer |
| `PART_INFO` | `{"battery": {"kind": "bought", "label": "3S 850 mAh LiPo", "mass_g": 52}, "chassis": {"material": "PA12"}}`: kind, parts-list name, material, mass, note. Set it for every bought part you model as an envelope, so the weight (`mass_total_g`) is right | you |

## Selection from the viewer

When the user says "this face", "this edge" or "this part", call `get_selection()`. It returns `kind` (`part`,
`face`, `edge`, `reference` or null), `part`, `index` and `hints` (type, center, normal, radius, area, size, length)
in model millimetres. Face and edge indices do not survive a rebuild; if `stale` is true, ask the user to pick
again. To show the user the picked face, call `render_image(path, highlight=[{"part": part, "face": index}],
expect_revision=<the selection's revision>)` with no `params` or `joints` trial: a changed model then fails with
`stale_revision` instead of marking another face. Turn the hints into a build123d selector, for example the planar face of `upright` with normal −Y:
`parts["upright"].faces().filter_by(Axis.Y).sort_by(Axis.Y)[0]`. Check it with `inspect` before you change it.

## Changing values

- `set_params(path, values={"width": 70})` changes `PARAMS` values in the file (only those bytes), rebuilds and
  updates the viewer. Use it for size changes the user asks for.
- `set_placement(path, part="lid", move=[0, 0, 25])` moves, rotates (degrees) or scales a part.
- A `params` argument on `run_model`, `render_image`, `measure`, `inspect` or `export` is a one-call trial. It does
  not change the file.

## History

Every change is a snapshot, whether you or the user made it. `history(path)` lists the tree. `undo(path)`,
`redo(path)` and `restore(path, id)` move through it and rebuild. Pass `note="Added lid"` to `run_model` to give
your change a clear name in the user's History list.

## Joints (robots)

```python
JOINTS = {
    "shoulder": {"type": "hinge", "parent": "turret", "child": "upper_arm",
                 "origin": [0, 0, 40], "axis": [0, 1, 0], "min": -90, "max": 90, "value": 30},
    "lift": {"type": "slider", "parent": "base", "child": "carriage",
             "origin": [0, 0, 0], "axis": [0, 0, 1], "min": 0, "max": 50, "value": 10},
    "servo_mount": {"type": "fixed", "parent": "upper_arm", "child": "shoulder_servo"},
}
```

- `origin` and `axis` are in model coordinates with every joint at 0. A child moves with its parent.
- Hinge values are degrees, slider values are mm. A `fixed` joint attaches a bought part to the link it sits in.
- `set_joints(path, values={"shoulder": 45})` saves a pose. A `joints={...}` argument on `run_model`, `measure`,
  `inspect`, `render_image` or `export` tries a pose for one call. `export(..., pose="zero")` writes the zero pose.
- No physics, no collision checks and no URDF in this version.

## Standard parts

`list_standard_parts()` lists the parts and their sizes, with a source or "Unverified" for each size.

```python
from instacad.parts import servo, stepper
s = servo("SG90").moved(Location((30, 0, 40)))
body = plate - s.cutout(0.2)          # a pocket with 0.2 mm clearance
return {"plate": body, "servo": s.shape}
```

`servo("SG90")`, `servo("MG996R")` and `stepper("NEMA17", length=40)` return a part with `.shape`, `.holes`,
`.cutout(clearance)` and `.moved(location)`. Return `.shape` as its own part: it is marked as a bought part and is
not printed. For gears, threads, fasteners and bearings, use bd_warehouse directly. Tell the user when a size they
depend on is marked Unverified.

## Import

`import_file(path, file)` copies a STEP or STL file into `<model folder>/imports/`. STEP comes in as editable solids:
use `step("imports/name.step")` from `instacad.model` in `build`. STL comes in as a gray reference that is shown but
not exported or printed; `ref("name")` gives it as a solid for a boolean (for example a motor pocket).
`set_reference(path, name="motor", move=[0, 0, 12])` places a reference (rotate and scale work as for parts).

## Printing

- `check(path)` checks each printed part: valid, closed, size, and whether it fits the bed (as placed, or rotated).
  Bought parts are skipped (`print.not_printed`). A part that is not closed gets a sentence that says where: open
  edges are a hole in the surface; edges shared by more than two faces are shapes that meet only along a line or at
  a point (make them overlap into one volume, or leave a gap).
- `check_printable(path)` and `check_interference(path)` give the two halves of `check` alone, with every field.
- `send_to_slicer(path)` exports the printed parts (zero pose) to one 3MF and opens it in the user's slicer. Use it
  only when the user asks to print; for files, use `export`.

## When something fails

- `error.code` tells you what happened: `syntax` (with `line`), `params`, `build`, `bad_result`, `part`, `inspect`,
  `timeout`, `worker_died`, `too_large`, `stale_revision`, `path`, `export`, `history`, `viewer`.
- `doctor()` checks the environment and the viewer and gives a fix for each problem.
- A failed build keeps the last good model in the viewer, and the history keeps the broken step, so `undo` works.

## Worked example

User: "Make a 60 × 40 × 20 mm box with 2 mm walls and a lid, in C:\Users\me\parts."

1. Write `C:\Users\me\parts\box_lid.py` with `PARAMS` for the sizes and `build` returning `{"box": …, "lid": …}`.
2. `run_model(path="C:\\Users\\me\\parts\\box_lid.py", note="Box with lid")`. No error, `problems` is empty.
3. This is the first good build: show the viewer from that result's `viewer` field (see "Show the viewer"). In the
   Codex app it opens in the in-app browser; later builds reuse that tab.
4. `inspect(path=…, expr="[round(v, 2) for v in parts['box'].bounding_box().size]")` gives `[60.0, 40.0, 20.0]`.
5. Check the wall: the bbox of the box's outer bbox minus the box gives the cavity 56 × 36 × 18 from Z = 2.
6. `render_image(path=…, view="iso")` and look at the picture.
7. `export(path=…, format="stl")`, then tell the user the checked sizes.
