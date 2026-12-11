"""Spec 020 R5.a: a model with joints and an import, for the old-revision fixture."""

from build123d import *

PARAMS = {"s": 10.0}

JOINTS = {
    "lift": {"type": "slider", "parent": "base", "child": "top",
             "origin": [0.0, 0.0, 0.0], "axis": [0.0, 0.0, 1.0], "min": 0.0, "max": 20.0, "value": 5.0},
}


def build(p):
    return {"base": Box(p["s"], p["s"], p["s"]), "top": Pos(0, 0, 20) * Box(5, 5, 5)}
