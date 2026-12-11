# InstaCAD features

This page lists every built feature, for users and for a project website. Each row gives the spec, how to use it,
the test that shows it, and the screenshot ID from [`media/README.md`](media/README.md). The image is
`docs/media/<ID>.png`.

Units are millimetres. Z is up. Tool details: [`MODEL_FORMAT.md`](MODEL_FORMAT.md). How the parts fit together:
[`HOW_IT_WORKS.md`](HOW_IT_WORKS.md).

## Build with the agent

| Feature | How to use it | Spec | Evidence | Shot |
|---|---|---|---|---|
| Build a model from a prompt | Ask the agent. It writes a build123d file and calls `run_model` | 001 | [Test] `tests/test_tools.py`; [Live] spec 001 | `agent-build` (by hand, not made yet) |
| Build result with checks | `run_model` returns each part's size, volume and mass, and `problems`: plain sentences from the print and overlap checks of that build, with where a part is not closed. `detail="full"` gives every field | 001, 012, 031 | [Test] `tests/test_tools.py`, `tests/test_weight.py`, `tests/test_compact.py` | — |
| One check call | `check`: print checks and overlaps in one call, with `problems` | 031 | [Test] `tests/test_check.py` | — |
| Pictures for the agent | `render_image`: a PNG in 7 views or any direction, up to 6 views per call, with a legend and a scale bar; explode, see-through parts, highlighted parts or faces, hidden-line and wireframe styles | 001, 014, 019 | [Test] `tests/test_render.py`, `tests/test_render_views.py` | `render-image` |
| Measure and inspect | `measure` (sizes, volume, area, distance), `inspect` (any build123d expression) | 001 | [Test] `tests/test_tools.py` | — |
| Standard parts | `list_standard_parts`: SG90, MG996R, NEMA17 with sourced sizes, and bd_warehouse parts | 007 | [Test] `tests/test_standard.py`; doc `STANDARD_PARTS.md` | `standard-parts` |
| Environment check | `doctor` checks Python, packages, the worker and the viewer | 001 | [Test] `tests/test_tools.py` | — |

## See and edit in the viewer

| Feature | How to use it | Spec | Evidence | Shot |
|---|---|---|---|---|
| Live viewer | Open the URL from `open_viewer`. It updates after each build. In the Codex app it opens by itself | 002, 010 | [Test] `e2e/scene.spec.ts`; [Live] spec 010 | `viewer-overview` |
| Pick part, face or edge, then ask the agent about "this face" | Toolbar: Pick Part / Face / Edge. The agent calls `get_selection`. A build of another model file clears the pick | 002, 030 | [Test] `e2e/select.spec.ts`; [Live] Codex app 2026-12-11 | `pick-face` |
| Edit sizes | Params tab. Writes `PARAMS` and rebuilds | 004 | [Test] `e2e/params.spec.ts` | `params-panel` |
| Move, rotate, scale parts | Toolbar gizmo. Writes `PLACEMENTS` | 004 | [Test] `e2e/gizmo.spec.ts` | `gizmo` |
| Joints and motion preview | Joints tab sliders (hinge, slider, fixed). Save pose writes `JOINTS` | 005 | [Test] `e2e/joints.spec.ts` | `joints` |
| History tree | Left panel. Undo, redo, restore any step, also undone branches. Ctrl+Z, Ctrl+Shift+Z | 003 | [Test] `e2e/history.spec.ts` | `history-tree` |
| Display modes | Bottom bar: Shaded, Wireframe, X-ray, Grid, Snap, zoom, Fit, view presets | 002 | [Test] `e2e/view.spec.ts` | `display-modes` |
| View cube | Top right. Click a face. Shift+1 to Shift+7 | 016 | [Test] `e2e/viewcube.spec.ts` | `view-cube` |
| Fullscreen | Bottom bar. Esc leaves | 017 | [Test] `e2e/fullscreen.spec.ts` | — |
| Exploded view | Bottom bar slider | 014 | [Test] `e2e/explode.spec.ts` | `explode` |
| Resizable panels | Drag the panel edges | 011 | [Test] `e2e/panels.spec.ts` | — |
| Part info and weight | Part tab: kind, material, mass | 012 | [Test] `e2e/weight.spec.ts` | `part-weight` |
| Center of mass and printed mass | Part tab (a part, or the Model list with no selection; follows the joint preview), or `mass_properties` for the inertia. Set `infill_percent` and `wall_mm` in `.instacad/printer.json` | 020 | [Test] `e2e/weight.spec.ts`, `tests/test_mass_properties.py` | `part-weight` |
| Bill of materials | BOM tab, or `bom`; CSV with `export` | 013 | [Test] `e2e/bom.spec.ts`, `tests/test_bom.py` | `bom` |

## Files and printing

| Feature | How to use it | Spec | Evidence | Shot |
|---|---|---|---|---|
| Import STEP as solids, STL as a placed reference | `import_file`, `set_reference`, or the References section | 006 | [Test] `tests/test_import.py`, `e2e/references.spec.ts` | `import-reference` |
| Export STL, 3MF, STEP (one file per part) | `export`, or Export ▾ in the viewer | 001, 008 | [Test] `e2e/tier2.spec.ts` | — |
| Print checks | `check_printable`, or the Checks tab: valid closed solid, fits the bed, sizes. Bought parts (`PART_INFO` `kind: "bought"`, or a catalog part) are listed as not printed and are not checked | 008, 030 | [Test] `tests/test_print.py`, `e2e/print.spec.ts`; [Live] Codex app 2026-12-11 | `print-checks` |
| Interference check | `check_interference`, or the Checks tab: part pairs that share volume, largest first. A click on a pair shows only that pair, see-through, with the shared volume in magenta | 021 | [Test] `tests/test_interference.py`, `e2e/interference.spec.ts` | `print-checks` |
| Send to slicer | `send_to_slicer`, or the button. Opens a 3MF of the printed parts in your slicer; bought parts stay out | 008, 030 | [Test] `tests/test_print.py`, `e2e/print.spec.ts` | — |

## Install and safety

| Feature | How to use it | Spec | Evidence |
|---|---|---|---|
| Plugin for Claude Code and Codex | `scripts/plugins.py build`, `install`, `update`, `uninstall`, `restore` | 009, 010 | [Test] `tests/test_plugins.py`; [Live] spec 009 |
| Backups of every config change | `install` and `update` back up each file and print the undo commands | 009 | [Test] `tests/test_plugins.py` |
| Local only | The viewer listens on 127.0.0.1 with a random token. No request leaves the machine | 002 | [Test] `tests/test_viewer_server.py::test_r2a_access_control` |
| Worker isolation | Model code runs in a separate process. Not a security sandbox: open only model files you trust | 001 | [Test] `tests/test_runner.py` |

## Examples

| File | What it shows |
|---|---|
| `examples/bracket.py` | An L bracket in two parts, with mounting holes and parameters |
| `examples/filleted_plate.py` | A plate with rounded corners and four through holes |
| `examples/box_lid.py` | An open box and a lid with a lip, assembled |
| `examples/motor_mount.py` | A plate with a pocket cut from an STL reference of a NEMA 17 motor |
| `examples/robot_arm.py` | A small robot arm: hinge and slider joints, two SG90 servos |

## Planned

Proposed features from the Vibe CAD comparison: [`research/vibe-cad-comparison.md`](research/vibe-cad-comparison.md).
None of them is built yet.
