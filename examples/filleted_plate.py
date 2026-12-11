"""A plate with rounded corners and four through holes."""

from build123d import *

PARAMS = {
    "width": 80.0,
    "depth": 60.0,
    "thickness": 6.0,
    "corner_radius": 8.0,
    "hole_d": 5.0,
    "hole_inset": 10.0,  # hole center distance from each side
}


def build(p):
    w, d = p["width"], p["depth"]
    plate = Box(w, d, p["thickness"])
    plate = fillet(plate.edges().filter_by(Axis.Z), radius=p["corner_radius"])
    dx, dy = w / 2 - p["hole_inset"], d / 2 - p["hole_inset"]
    for x in (-dx, dx):
        for y in (-dy, dy):
            plate -= Pos(x, y, 0) * Cylinder(p["hole_d"] / 2, p["thickness"])
    return {"plate": plate}
