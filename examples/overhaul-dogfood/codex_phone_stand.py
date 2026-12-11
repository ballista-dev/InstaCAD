"""One-piece, support-free desk stand for a 75 x 9 mm phone.

Place the broad, flat base on the print bed.  The 65-degree backrest rises
gradually with each layer, and the front lip retains the phone's lower edge.
All dimensions are millimetres.
"""

from math import radians, sin, cos

from build123d import Align, Box, Pos, Rot


PARAMS = {
    "phone_width": 75.0,
    "phone_thickness": 9.0,
    "lean_angle_deg": 65.0,
    "side_margin": 10.0,
    "base_depth": 70.0,
    "base_thickness": 5.0,
    "backrest_width": 82.0,
    "backrest_length": 55.0,
    "backrest_thickness": 6.0,
    "lip_width": 82.0,
    "lip_thickness": 4.0,
    "lip_height": 8.0,
    "phone_clearance": 1.0,
}


def build(p):
    base_width = p["phone_width"] + 2 * p["side_margin"]
    base = Box(
        base_width, p["base_depth"], p["base_thickness"],
        align=(Align.CENTER, Align.CENTER, Align.MIN),
    )

    # The plate leans toward +Y. Its lower edge overlaps the base so that
    # the printed part is one continuous solid.
    lean_from_vertical = 90.0 - p["lean_angle_deg"]
    backrest_y = -8.0
    backrest = (
        Pos(0, backrest_y, p["base_thickness"])
        * Rot(X=-lean_from_vertical)
        * Box(
            p["backrest_width"],
            p["backrest_thickness"],
            p["backrest_length"],
            align=(Align.CENTER, Align.CENTER, Align.MIN),
        )
    )

    # Allow the phone thickness plus clearance normal to the tilted plate.
    # The lip's inner face sits that distance in front of the backrest at
    # the base; a small extra gap allows for ordinary print tolerances.
    tilt = radians(lean_from_vertical)
    front_face_y_at_base = backrest_y - p["backrest_thickness"] / (2 * cos(tilt))
    horizontal_gap = (p["phone_thickness"] + p["phone_clearance"]) / cos(tilt)
    lip_inner_y = front_face_y_at_base - horizontal_gap - 0.5
    lip = (
        Pos(0, lip_inner_y - p["lip_thickness"] / 2, p["base_thickness"] - 0.5)
        * Box(
            p["lip_width"], p["lip_thickness"], p["lip_height"] + 0.5,
            align=(Align.CENTER, Align.CENTER, Align.MIN),
        )
    )

    return {"stand": base + backrest + lip}
