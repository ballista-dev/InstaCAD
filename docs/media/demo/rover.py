"""Compact ten-part rover assembly for InstaCAD (millimetres)."""

from build123d import Align, Box, Cylinder, Pos, Rot


PARAMS = {
    "chassis_length": 100.0,
    "chassis_width": 60.0,
    "chassis_thickness": 6.0,
    "chassis_bottom": 18.0,
    "axle_spacing": 68.0,
    "axle_height": 12.0,
    "axle_radius": 2.0,
    "axle_length": 84.0,
    "wheel_radius": 15.0,
    "wheel_width": 8.0,
    "wheel_offset": 38.0,
    "bumper_depth": 6.0,
}

PART_INFO = {
    "battery": {"kind": "bought", "label": "Battery envelope"},
    "motor": {"kind": "bought", "label": "Motor envelope"},
}


def build(p):
    plate = Pos(0, 0, p["chassis_bottom"]) * Box(
        p["chassis_length"], p["chassis_width"], p["chassis_thickness"],
        align=(Align.CENTER, Align.CENTER, Align.MIN),
    )

    # Four bearing lugs are integral with the one-piece chassis.
    for x in (-p["axle_spacing"] / 2, p["axle_spacing"] / 2):
        for y in (-24.0, 24.0):
            lug = Pos(x, y, 14.0) * Box(9.0, 8.0, 8.0)
            bore = Pos(x, y, p["axle_height"]) * Rot(90, 0, 0) * Cylinder(2.2, 10.0)
            plate = plate + lug - bore

    parts = {"chassis": plate}
    for name, x in (("rear", -p["axle_spacing"] / 2), ("front", p["axle_spacing"] / 2)):
        parts[f"{name}_axle"] = (
            Pos(x, 0, p["axle_height"]) * Rot(90, 0, 0)
            * Cylinder(p["axle_radius"], p["axle_length"])
        )
        for side, y in (("left", -p["wheel_offset"]), ("right", p["wheel_offset"])):
            wheel_blank = Pos(x, y, p["axle_height"]) * Rot(90, 0, 0) * Cylinder(
                p["wheel_radius"], p["wheel_width"]
            )
            hub_bore = Pos(x, y, p["axle_height"]) * Rot(90, 0, 0) * Cylinder(
                p["axle_radius"], p["wheel_width"] + 2.0
            )
            parts[f"{name}_{side}_wheel"] = wheel_blank - hub_bore

    parts["bumper"] = Pos(p["chassis_length"] / 2 + p["bumper_depth"] / 2, 0, 21.0) * Box(
        p["bumper_depth"], p["chassis_width"] + 4.0, 6.0
    )
    parts["battery"] = Pos(-17.0, 0, 29.0) * Box(34.0, 22.0, 10.0)
    motor_body = Pos(20.0, 0, 33.0) * Box(24.0, 20.0, 18.0)
    motor_shaft = Pos(34.0, 0, 33.0) * Rot(0, 90, 0) * Cylinder(2.0, 8.0)
    parts["motor"] = motor_body + motor_shaft
    return parts
