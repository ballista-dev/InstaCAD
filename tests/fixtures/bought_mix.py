"""030 R1: printed, bought (PART_INFO) and catalog parts, plus a reference. The battery is larger than a 256 mm bed."""
from build123d import *

from instacad.parts import servo

PARAMS = {}

PART_INFO = {
    "battery": {"kind": "bought", "label": "Big battery"},
    "motor": {"kind": "bought"},
    "servo_a": {"kind": "printed"},
}

REFERENCES = {
    "shell": {"file": "imports/open_box.stl", "move": [0.0, 0.0, 0.0], "rotate": [0.0, 0.0, 0.0], "scale": [1.0, 1.0, 1.0]},
}


def build(p):
    return {
        "body": Box(40, 30, 10),
        "battery": Pos(0, 200, 0) * Box(300, 20, 20),
        "motor": Pos(0, -60, 0) * Cylinder(10, 25),
        "servo_a": servo("SG90").moved(Location((80, 0, 0))).shape,
        "servo_b": servo("SG90").moved(Location((-80, 0, 0))).shape,
    }
