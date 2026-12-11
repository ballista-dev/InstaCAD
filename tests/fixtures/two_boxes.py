"""Spec 019 R4.a: a big box in front (y = -20) hides a small box behind it (y = +20) in the front view."""

from build123d import *

PARAMS = {}


def build(p):
    return {"front": Pos(0, -20, 0) * Box(40, 10, 40), "back": Pos(0, 20, 0) * Box(20, 10, 20)}
