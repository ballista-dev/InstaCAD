"""R3.a fixture: a 60 x 10 x 10 bar along X and a 10 x 10 x 40 post standing on it at +X."""

from build123d import *

PARAMS = {}


def build(p):
    corner = (Align.MIN, Align.MIN, Align.MIN)
    return {
        "bar": Box(60, 10, 10, align=corner),
        "post": Pos(50, 0, 10) * Box(10, 10, 40, align=corner),
    }
