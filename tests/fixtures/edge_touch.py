"""031 R5: a post that touches a wall along a line (the F12 case): one solid that is not closed."""
from build123d import Align, Box, BuildPart, Cylinder, Locations

PARAMS = {}
MIN = (Align.CENTER, Align.CENTER, Align.MIN)


def build(p):
    with BuildPart() as base:
        Box(40, 40, 2, align=MIN)
        with Locations((0, 0, 2)):
            Box(40, 4, 20, align=MIN)  # wall face at y = 2
        with Locations((0, 5, 2)):
            Cylinder(3, 10, align=MIN)  # touches the wall face along the line x = 0, y = 2
    return {"base": base.part}
