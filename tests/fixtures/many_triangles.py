"""About 200k triangles in four parts: the viewer timing fixture (spec 002 R6)."""

from build123d import *

PARAMS = {"radius": 250.0}


def build(p):
    r = p["radius"]
    return {f"ball{i}": Pos(i * 2.2 * r, 0, r) * Sphere(r) for i in range(4)}
