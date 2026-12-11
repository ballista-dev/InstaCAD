"""Spec 021: two 10 mm cubes; b is `offset` mm from a along x, and the slider `slide` moves b further along x."""

from build123d import *

PARAMS = {"offset": 5.0}

JOINTS = {
    "slide": {"type": "slider", "parent": "a", "child": "b",
              "origin": [0.0, 0.0, 0.0], "axis": [1.0, 0.0, 0.0], "min": 0.0, "max": 20.0, "value": 0.0},
}


def build(p):
    return {"a": Box(10, 10, 10), "b": Pos(p["offset"], 0, 0) * Box(10, 10, 10)}
