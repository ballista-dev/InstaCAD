"""A mounting plate with a pocket for a NEMA 17 stepper (spec 006).

The motor is an STL reference (imports/nema17_ref.stl, made by scripts/make_fixtures.py). It is shown gray in the
viewer and never exported; ref("motor") gives it as a placed solid, so the plate subtracts it.
"""

from build123d import Box, Cylinder, Pos

from instacad.model import ref

PARAMS = {"size": 60.0, "thickness": 8.0, "hole_d": 3.4}

REFERENCES = {
    "motor": {"file": "imports/nema17_ref.stl", "move": [0.0, 0.0, 4.0], "rotate": [0.0, 0.0, 0.0], "scale": [1.0, 1.0, 1.0]},
}


def build(p):
    t = p["thickness"]
    plate = Pos(0, 0, t / 2) * Box(p["size"], p["size"], t)
    plate -= ref("motor")  # the motor face sits 4 mm into the plate
    for x in (-15.5, 15.5):  # NEMA 17 screw pattern, 31 mm
        for y in (-15.5, 15.5):
            plate -= Pos(x, y, t / 2) * Cylinder(p["hole_d"] / 2, t)
    return {"plate": plate}
