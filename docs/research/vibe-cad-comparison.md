# Vibe CAD comparison and feature plan

Date: 2026-10-25. Status: plan accepted by the owner on 2026-10-26 (`OWNER_QUESTIONS.md`): specs 018–027 in this
order, interference and motion checks now, sheet metal and 2D drawings in (028, 029). Nothing on this page is built
yet unless the row says "Have".

## Sources

- Showcase page: <https://monicagraham.dev/codex-cad> (read 2026-10-25 in Chrome; the page is client-rendered).
- Source: <https://github.com/grahamonica/vibe-cad>, commit `646da27` (2026-10-06). Read: `README.md`,
  `docs/VIBE_CAD.md`, `docs/STANDALONE_PLUGIN.md`, `docs/VERIFICATION.md`, `docs/product-brief.md`,
  `plugin/skills/vibe-cad/SKILL.md`.

**CAUTION:** Do not copy code, text or images from Vibe CAD. Its license is PolyForm Noncommercial 1.0.0 with an
added permission for own use (`LICENSE`, `NOTICE.md`). InstaCAD is MIT (owner, 2026-10-26). Noncommercial code must not go into an MIT project. Use the feature
descriptions as ideas only, and write each InstaCAD feature from its own spec.

## The main difference

The two tools solve the same problem in two ways.

| Topic | Vibe CAD | InstaCAD |
|---|---|---|
| Source of truth | A saved document of typed objects (sketches, features, mates, drawings) in `~/.vibe-cad/documents` | One build123d Python file per model, with literal blocks (`PARAMS`, `PLACEMENTS`, `JOINTS`, ...) |
| How the agent edits | 136 typed tools, 21 shown to the model; `run_steps` runs a batch of them | The agent writes Python. About 21 tools build, check and change values in the file |
| How the human edits | A full React CAD editor (SolidWorks-style command manager, feature tree, sketcher) inside the Codex chat (MCP Apps) | A Three.js viewer on localhost: pick, move, edit sizes, joints, history |
| Kernel | OpenCascade in WebAssembly, Node worker threads | OpenCascade through build123d, Python worker processes |
| Face identity | Persistent topology names from feature history | Hints (center, normal, area) that the agent turns into a build123d selector; a stale pick is marked `stale` |
| Shared-state guards | Revisions, atomic saves, rebuild-and-validate before commit, rollback of a failed batch | Revision hash + `expect_revision`, snapshot before every write, one lock per model, failed build keeps the old scene |

So a large part of the Vibe CAD feature list is "a GUI command for a modelling operation". In InstaCAD the agent
already does these operations in code (extrude, revolve, sweep, loft, holes, fillets, chamfers, shell, patterns,
booleans, bd_warehouse threads and fasteners). The real gaps are: checks and analysis, viewer display tools, more
picture options for the agent, and 2D outputs.

## Feature inventory

Status: **Have**, **Partial**, **Code** (the agent can do it in build123d code, no GUI or tool), **Gap**.
Recommendation: **Bring** (spec it soon), **Later**, **Skip** (does not fit the owner's answers or the audience in
`docs/OWNER_QUESTIONS.md`: printable parts, small robots, rough concepts).

### Agent interface

| Vibe CAD feature | InstaCAD | Rec. | Why |
|---|---|---|---|
| Plugin for Codex, local stdio, no network | Have (Claude Code and Codex, spec 009) | — | — |
| Skill that teaches the model the interface | Have (`plugin/skills/instacad/SKILL.md`) | — | — |
| Revision check on every edit, failed edit changes nothing | Have (`expect_revision`, `stale_revision`) | — | — |
| `run_steps` batch with `@name` references and `$face` selectors | Code | Skip | The agent writes one Python file. build123d selectors do the same job |
| `capture_view`: any direction, up to 6 views, focus, only, transparent, style, highlight parts/faces, legend | Partial (`render_image`: 7 named views, legend, scale bar, explode; one view per call) | **Bring** | Better pictures give the agent a better check loop |
| Definition status in every result | Skip | Skip | No sketch solver or mates in InstaCAD |
| `get_tool_schema` for specialist tools | Skip | Skip | 21 tools fit in the list |
| Embedded editor inside the chat (MCP Apps) | Gap | Later | Owner, 2026-10-23: "MCP Apps stays a later idea" |
| `import_vendor_part` from an HTTPS URL | Gap | Later | New network call (gate G-net). Owner: online catalog "later" |

### Viewer display

| Vibe CAD feature | InstaCAD | Rec. | Why |
|---|---|---|---|
| View cube that follows the camera | Have (spec 016) | — | — |
| Section view: cut on Front/Top/Right plane at an offset, capped faces | Gap | **Bring** | See inside parts and assemblies. Viewer only |
| Display styles: shaded with edges, shaded, hidden lines removed, hidden lines visible, wireframe | Partial (Shaded, Wireframe, X-ray) | **Bring** (hidden lines) | Small viewer change |
| Hide tangent edges toggle | Gap | Later | Low value |
| Silhouette lines on curved faces | Gap | Later | Low value |
| Hide/show, isolate a part | Gap | **Bring** | Needed for assemblies of more than a few parts |
| Suppress a part (out of mass, BOM, checks) | Gap | Later | Can be done in code |
| Appearance: color, transparency, texture per part | Gap | **Bring** (color, transparency) | Small; textures Skip |
| Units shown in mm or inch | Gap | Later | Owner said millimetres |
| Exploded view with editable offsets and trails | Partial (spec 014: one factor, no trails) | Later | 014 is enough for now |
| Context menu on a face or edge with matching operations | Gap | Later | Needs the v2 sketch work first |

### Modelling

| Vibe CAD feature | InstaCAD | Rec. | Why |
|---|---|---|---|
| Extrude, cut, revolve, sweep, loft, draft | Code | — | build123d |
| Hole wizard (ISO M1.6–M24, counterbore, countersink, tapped) | Code (bd_warehouse fasteners) | Later | A tool-side helper may help the agent |
| Fillet, chamfer, shell, mirror, patterns, booleans, split, scale | Code | — | build123d |
| Rib | Code | — | — |
| Datum planes | Code | — | — |
| Move Face / press-pull on any body (also imported) | Gap | Later | A direct edit in the viewer. Needs a design for code models |
| Threads: cosmetic by default, real ISO helix on request | Code (bd_warehouse threads) | Later | Cosmetic threads matter only for drawings |
| Spur gears, timing pulleys (GT2, HTD) | Partial (bd_warehouse has gears; no pulleys) | **Bring** (as standard parts) | Small robots use them. Fits spec 007 |
| Sheet metal: flanges, hems, bends, flat pattern DXF | Gap | **Bring** (028) | Owner, 2026-10-26 |
| Weldments and cut list | Gap | Skip | Not the audience |
| Global variables and equations (`width = 2 * height + wall`) | Partial (`PARAMS` literals; formulas live in the code) | Later | Python already gives formulas. A viewer can show derived values later |
| Persistent face names across rebuilds | Gap | Skip | Different design; picks give hints and a `stale` flag |
| Constrained 2D sketcher with solver, trim, offset, convert | Gap | Later | Owner, 2026-10-23: "v2: sketch + extrude" |
| STEP and STL import | Have (spec 006: STEP as solids, STL as reference) | — | Vibe CAD sews STL into a solid; InstaCAD keeps STL as a mesh reference by owner choice |

### Assemblies and motion

| Vibe CAD feature | InstaCAD | Rec. | Why |
|---|---|---|---|
| Insert other documents as components, sub-assemblies | Partial (parts in one file; STEP import) | Later | One file per model is the owner's choice |
| Mates (coincident, concentric, ...) with a solver, conflict report | Gap (joints: hinge, slider, fixed) | Later | Owner, 2026-10-23: simple joints in v1 |
| Gear mates, belts between pulleys | Gap | Later | After gears and pulleys |
| Component patterns | Code | — | — |
| Hole series through a stack of parts | Gap | Later | — |
| **Interference detection**: overlapping pairs with shared volume | Gap | **Bring** | High value for robots and print fits. Owner approved 2026-10-26 |
| **Motion check**: sweep a joint, report hits as angle ranges and the smallest clearance | Gap | **Bring** | Uses the 005 joints. Directly useful for small robots |
| Linkages (closed loops of mates) | Gap | Skip | Needs a mate solver |

### Analysis and outputs

| Vibe CAD feature | InstaCAD | Rec. | Why |
|---|---|---|---|
| Material library with density | Have (`instacad/materials.py`, spec 012) | — | — |
| Printed mass from infill and wall thickness | Partial (solid upper bound) | **Bring** | Better weight numbers for printed robots |
| Center of gravity, inertia tensor, weight limit | Gap | **Bring** | Robot balance. Small worker change |
| Spinning weapon energy | Gap | Skip | Too narrow |
| BOM | Have (spec 013) | — | — |
| STEP and STL export | Have (plus 3MF) | — | — |
| Plate DXF of a flat face, 1:1 (laser, waterjet, router) | Gap | **Bring** | Small; build123d writes DXF |
| 2D engineering drawings (views, sections, dimensions, title block; PDF, DXF, SVG) | Gap | **Bring** (029) | Owner, 2026-10-26 |
| Print checks and send to slicer | Have (spec 008) | — | Vibe CAD has none |

### History and files

| Vibe CAD feature | InstaCAD | Rec. | Why |
|---|---|---|---|
| Undo, redo, history | Have (spec 003: a tree, undone branches kept) | — | — |
| Git: canonical JSON per object, commit, branch, merge in the editor | Partial (model files are plain Python, so git works; no git UI) | Skip | git on the command line is enough |
| Data outside the plugin folder (`~/.vibe-cad`) | Have (models live where the user puts them) | — | — |

### Packaging and testing

| Vibe CAD feature | InstaCAD | Rec. | Why |
|---|---|---|---|
| `verify:plugin`: start the packed plugin from a clean folder and run a real build | Partial (`plugins.py update` checks the loaded skill text) | **Bring** | Proves the installed plugin works, not only the source |
| Native editor evidence kept apart from tool results | Have (evidence labels [Test] and [Live]) | — | — |

## Proposed specs

Each item is one spec under `docs/specs/`. Each one goes through the normal `spec-driven` flow (critique, owner
approval). IDs are a suggestion. Order: the most value for the least change first.

| ID | Title | Covers | Size | Gates |
|---|---|---|---|---|
| 018 | Docs screenshots | A script that starts the viewer with the examples and saves the shots in `docs/media/` (see `docs/media/README.md`) | S | — |
| 019 | Better `render_image` | Any direction; up to 6 views in one call; `only`, `transparent`, `highlight` (parts, faces); hidden-line style | M | — |
| 020 | Mass properties | Center of gravity, inertia, printed mass from infill and walls (`.instacad/printer.json`); a `mass_properties` tool and the Part tab | M | — |
| 021 | Interference check | A `check_interference` tool (pairs, shared volume, largest first) and a Checks tab list; a click isolates the pair | M | — |
| 022 | Motion check | A `check_motion` tool: sweep one joint over its range, report hits as ranges and the smallest clearance | M | — (needs 021) |
| 023 | Section view | A cut plane in the viewer (Front, Top, Right, offset slider) with capped faces | M | — |
| 024 | Hide, isolate, appearance | Hide/show, isolate, color and transparency per part (viewer, saved in a new literal block) | M | — (file format change) |
| 025 | Flat-face DXF | `export(format="dxf", face=...)`: the outline of one flat face at 1:1 | S | — |
| 026 | Gears and pulleys | Spur gear and GT2/HTD pulley standard parts with sources | M | — |
| 027 | Package check | `plugins.py verify`: start the installed plugin in a clean session and build an example | S | — |
| 028 | Sheet metal | Helpers in `instacad` for the model code: base flange (thickness, bend radius, K-factor), edge flange, hem, sketched bend; a flat pattern with bend lines; DXF with CUT and BEND layers | L | — |
| 029 | 2D drawings | A `drawing` tool: projected views with hidden lines, section and detail views, dimensions, title block; export PDF, SVG and DXF | L | — (may split in two) |

Later: the sketcher (v2), mates, vendor URL import (G-net), MCP Apps.

## Owner answers (2026-10-26)

1. Bring list and order 018–027: yes.
2. Interference and motion checks now: yes.
3. Sheet metal and 2D drawings: both go in (028, 029).
4. License: MIT.
