"""An L bracket in two parts: a base plate with two mounting holes and an upright with one hole."""

from build123d import *

PARAMS = {
    "length": 60.0,     # along X
    "base_depth": 40.0,
    "upright_height": 40.0,
    "thickness": 5.0,
    "hole_d": 6.0,
}


def build(p):
    L, t, r = p["length"], p["thickness"], p["hole_d"] / 2
    # The base reaches toward the viewer (-Y); its back edge is at Y = 0.
    back = (Align.CENTER, Align.MAX, Align.MIN)
    on_floor = (Align.CENTER, Align.CENTER, Align.MIN)

    base = Box(L, p["base_depth"], t, align=back)
    for x in (-L / 4, L / 4):
        base -= Pos(x, -p["base_depth"] / 2, 0) * Cylinder(r, t, align=on_floor)
    base = fillet(base.edges().filter_by(Axis.Z).group_by(Axis.Y)[0], radius=min(t, 4))

    # The upright stands on the base at its back edge, so the two parts touch.
    upright = Pos(0, 0, t) * Box(L, t, p["upright_height"], align=back)
    hole_z = t + p["upright_height"] / 2
    upright -= Pos(0, 0, hole_z) * Rot(90, 0, 0) * Cylinder(r, t, align=on_floor)
    return {"base": base, "upright": upright}
