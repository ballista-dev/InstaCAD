# Screenshots and media

This folder holds the images for the docs and for a project website. Spec 018 makes them with one command, the same
way each time ([`../specs/018-docs-screenshots/spec.md`](../specs/018-docs-screenshots/spec.md)).

## Make and check the shots

```sh
npx playwright test -c playwright.shots.config.ts --update-snapshots   # make: writes only the shots that changed
npx playwright test -c playwright.shots.config.ts                      # check: fails and names each shot that differs
```

- The check compares pixel by pixel, with no tolerance. Two check runs on 2026-10-26 gave the same files.
- A missing shot fails the check. The check never writes a file.
- Run the make command after a UI change, look at each changed image, then commit them.
- The tests are in `shots/shots.spec.ts`, one table row per shot. The normal `npx playwright test` does not run them.

**Capture environment:** Windows 11, Chromium 156.0.8078.4 (Playwright 1.64.1), vendored Inter and JetBrains Mono,
timezone UTC, 1600 × 1000 at device scale 1. Another machine or browser version can give other pixels: make the
shots again there before you check.

## Rules

- File name: `<shot id>.png`, for example `view-cube.png`. Use the IDs in the table below and in
  [`../FEATURES.md`](../FEATURES.md).
- Size: 1600 × 1000 px, device scale 1, light theme. Crops of one panel: the panel size, same scale.
- Use only the models in `examples/`. Do not show personal paths.
- **WARNING:** Never show the viewer token. Crop the address bar, or show `?t=<token>`. The token rule is in
  `ARCHITECTURE.md` (spec 010 R6).
- For each new shot, add one row to the table and one entry in `shots/shots.spec.ts`.

## Shot list

Target: **window** = the full 1600 × 1000 page; **#id** = that element only; **buffer** = the PNG from the tool.

| ID | Model and state | Target | Shows | Status |
|---|---|---|---|---|
| `viewer-overview` | `examples/robot_arm.py`, Iso, all panels open, Params tab | window | The whole viewer: parts tree, history, params, toolbar, view cube | Made 2026-10-26 |
| `render-image` | `render_image(robot_arm.py, view="iso", size="1600x1000")` | buffer | What the agent sees | Made 2026-10-26 |
| `pick-face` | `examples/bracket.py`, Pick Face, the top face (normal +Z) of the base plate picked | window | Face highlight and the selection card | Made 2026-10-26 |
| `params-panel` | `examples/box_lid.py`, Params tab | `#props` | Size inputs | Made 2026-10-26 |
| `gizmo` | `examples/box_lid.py`, part `lid` selected, Move tool | window | Move gizmo | Made 2026-10-26 |
| `joints` | `examples/robot_arm.py`, Params tab, Joint preview: elbow slider at 60° (not saved) | window | Joint sliders and a posed arm | Made 2026-10-26 |
| `history-tree` | `examples/bracket.py`: build, 3 `set_params` changes, undo, 1 other change. Times fixed to 10:00, 10:01, ... (spec 018 R8) | `#sec-history` | History tree with an undone branch | Made 2026-10-26 |
| `display-modes` | `examples/robot_arm.py`, Display: X-ray | window | X-ray display mode | Made 2026-10-26 |
| `view-cube` | `examples/robot_arm.py`, Front view | `#axis-widget` | View cube with the four triangles | Made 2026-10-26 |
| `explode` | `examples/robot_arm.py`, Explode 100 % | window | Exploded view | Made 2026-10-26 |
| `part-weight` | `examples/robot_arm.py`, part `shoulder_servo` selected, Part tab | `#props` | Kind, material, mass | Made 2026-10-26 |
| `bom` | `examples/robot_arm.py`, BOM tab | `#props` | Bill of materials | Made 2026-10-26 |
| `import-reference` | `examples/motor_mount.py`, Iso | window | STL reference in gray and the cut pocket | Made 2026-10-26 |
| `print-checks` | `examples/filleted_plate.py`, Checks tab | `#props` | Print checks | Made 2026-10-26 |
| `standard-parts` | `examples/standard_parts.py` (new in spec 018), Iso | window | SG90, MG996R and NEMA17 | Made 2026-10-26 |
| `agent-build` | Harness chat beside the viewer, after one `run_model` | — | The prompt, the tool call and the model | By hand (harness) |
| `round-trip.gif` | Pick a face, ask the agent, see the rebuild | — | The shared editing loop | By hand (harness) |
