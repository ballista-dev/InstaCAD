"""The built-in standard parts side by side along X, 20 mm apart: SG90 and MG996R servos and a NEMA 17 stepper."""

from build123d import *

from instacad.parts import servo, stepper

PARAMS = {
    "gap": 20.0,  # between the bounding boxes, along X
}


def build(p):
    parts = {"sg90": servo("SG90"), "mg996r": servo("MG996R"), "nema17": stepper("NEMA17")}
    out, x = {}, 0.0
    for name, part in parts.items():
        bb = part.shape.bounding_box()
        out[name] = part.moved(Location((x - bb.min.X, 0, 0))).shape
        x += bb.size.X + p["gap"]
    return out
