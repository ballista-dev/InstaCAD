"""Make the import fixtures (spec 006) from build123d solids, so their shapes are known.

    uv run python scripts/make_fixtures.py

Writes examples/imports/nema17_ref.stl (stepper("NEMA17", 40) from instacad.parts) and, in tests/fixtures/imports/,
two_boxes.step (two separate boxes) and open_box.stl (a box with its top face missing).
"""

from pathlib import Path

from build123d import Box, Pos, Shell, export_step, export_stl

from instacad.parts import stepper

ROOT = Path(__file__).resolve().parent.parent
NEMA17_LENGTH = 40.0
TWO_BOXES = (Box(10, 20, 30), Pos(30, 0, 0) * Box(5, 5, 5))  # box centers (0,0,0) and (30,0,0)


def main() -> None:
    examples = ROOT / "examples" / "imports"
    tests = ROOT / "tests" / "fixtures" / "imports"
    examples.mkdir(parents=True, exist_ok=True)
    tests.mkdir(parents=True, exist_ok=True)
    export_stl(stepper("NEMA17", NEMA17_LENGTH).shape, str(examples / "nema17_ref.stl"),
               tolerance=0.05, angular_tolerance=0.2)
    export_step(TWO_BOXES[0] + TWO_BOXES[1], str(tests / "two_boxes.step"))
    box = Box(10, 10, 10)
    export_stl(Shell(box.faces().sort_by()[:-1]), str(tests / "open_box.stl"))
    for p in (examples / "nema17_ref.stl", tests / "two_boxes.step", tests / "open_box.stl"):
        print(p.relative_to(ROOT), p.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
