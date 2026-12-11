# 015: Small robot example

**Status:** Implemented; visual verification blocked by the session tool policy · **Gates needed:** none

## Why

Provide a compact, friendly robot model that demonstrates a multi-part parametric assembly and movable joints in
InstaCAD.

## Requirements

| ID | Requirement | Label | Verify at |
|---|---|---|---|
| R1 | Add `examples/small_robot.py` with all user-editable dimensions in a literal `PARAMS` dict and useful ranges in `PARAMS_META`. | [Code] | harness |
| R2 | The model has a rounded wheeled base, torso, head, face visor with two eyes, antenna, and two arms. | [Code] | harness |
| R3 | The head turns and both arms pivot at their shoulders using `JOINTS`; decorative parts follow the head through fixed joints. | [Code] | harness |
| R4 | Every returned part is valid and closed, the overall model is no more than 100 mm tall at the default pose, and the printed parts pass `check_printable` on the default bed. | [Test] | harness |

## Acceptance

- Build `examples/small_robot.py` with `run_model` and confirm every part is valid and closed.
- Inspect or measure the assembled bounding box; its default height is at most 100 mm.
- Render the isometric and front views and visually check that the robot reads clearly and no part is misplaced.
- Run `check_printable` with the default printer profile.

## Evidence

- [Test] `run_model`, revision `2c3b14e1714bbb53`: all nine parts valid and closed.
- [Test] `inspect`: assembled bounding box 79.15 × 38.91 × 89.0 mm.
- The final `render_image`, `measure`, `open_viewer`, export, and repeated print check were blocked because this
  session's MCP approval policy is `never`; visual acceptance therefore remains open.

## Boundaries

- No bought parts, electronics, fasteners, wiring, or claims of mechanical function.
- This is a printable character model and joint/viewer example, not a production robot chassis.

