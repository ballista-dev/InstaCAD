"""Dogfood 2: a simple RC car chassis. Printed: chassis, 4 wheels, motor clamp. Bought: MG996R steering servo
(standard part), 608 bearings (bd_warehouse), a 540-size DC motor and a 2S LiPo (modelled as envelopes, because
InstaCAD has no DC motor, battery, wheel or axle parts), two 8 mm steel axles."""

from build123d import *
from bd_warehouse.bearing import SingleRowDeepGrooveBallBearing

from instacad.parts import servo, standard

PARAMS = {
    "wheelbase": 160.0,
    "track": 120.0,          # wheel centre to wheel centre
    "chassis_w": 80.0,
    "chassis_t": 4.0,
    "wheel_d": 60.0,
    "wheel_w": 22.0,
    "axle_d": 8.0,
    "battery_l": 105.0,      # 2S 2200 mAh LiPo envelope
    "battery_w": 35.0,
    "battery_h": 18.0,
    "motor_d": 36.0,         # 540-size can
    "motor_l": 50.0,
    "clearance": 0.3,
}

PARAMS_META = {
    "wheelbase": {"min": 120, "max": 260, "step": 5, "unit": "mm", "label": "Wheelbase"},
    "track": {"min": 90, "max": 200, "step": 5, "unit": "mm", "label": "Track"},
    "wheel_d": {"min": 40, "max": 100, "step": 1, "unit": "mm", "label": "Wheel diameter"},
    "clearance": {"min": 0.1, "max": 0.6, "step": 0.05, "unit": "mm", "label": "Fit clearance"},
}

PART_INFO = {
    "battery": {"kind": "bought", "label": "2S 2200 mAh LiPo", "mass_g": 120, "note": "fit envelope"},
    "motor": {"kind": "bought", "label": "540 brushed motor", "mass_g": 160, "note": "fit envelope"},
    "axle_front": {"kind": "bought", "label": "8 mm steel rod", "material": "steel"},
    "axle_rear": {"kind": "bought", "label": "8 mm steel rod", "material": "steel"},
    "chassis": {"label": "Chassis"},
}

JOINTS = {
    "spin_fl": {"type": "hinge", "parent": "chassis", "child": "wheel_fl", "origin": [80.0, 60.0, 30.0],
                "axis": [0.0, 1.0, 0.0], "min": -180.0, "max": 180.0, "value": 0.0},
    "servo_mount": {"type": "fixed", "parent": "chassis", "child": "steer_servo"},
}

FLOOR = (Align.CENTER, Align.CENTER, Align.MIN)


def wheel(p):
    r, w = p["wheel_d"] / 2, p["wheel_w"]
    body = Cylinder(r, w) - Cylinder(r - 6, w - 4).move(Location((0, 0, 4)))      # open-faced rim
    body += Cylinder(8, w)                                                          # hub
    for i in range(5):
        body += Rot(0, 0, i * 72) * Pos(r / 2, 0, 0) * Box(r - 8, 4, w)             # spokes
    body -= Cylinder(p["axle_d"] / 2 + p["clearance"] / 2, w * 2)
    return Rot(90, 0, 0) * body                                                     # axis along Y


def build(p):
    wb, tr, cw, ct = p["wheelbase"], p["track"], p["chassis_w"], p["chassis_t"]
    c = p["clearance"]
    axle_z = p["wheel_d"] / 2
    deck_z = axle_z + 8                      # the chassis deck sits above the axles
    xf, xr = wb / 2, -wb / 2

    chassis = Pos(0, 0, deck_z) * Box(wb + 50, cw, ct, align=FLOOR)
    chassis = fillet(chassis.edges().filter_by(Axis.Z), 8)

    # axle blocks under the deck, each with a 608 bearing pocket
    bearing = SingleRowDeepGrooveBallBearing("M8-22-7")
    parts = {}
    n = 0
    for x in (xf, xr):
        for side in (-1, 1):
            y = side * (cw / 2 - 6)
            block = Pos(x, y, axle_z - 14) * Box(30, 12, deck_z - axle_z + 14, align=FLOOR)
            chassis += block
            chassis -= Pos(x, y, axle_z) * Rot(90, 0, 0) * Cylinder(11 + c / 2, 7.2)     # bearing pocket
            chassis -= Pos(x, y, axle_z) * Rot(90, 0, 0) * Cylinder(6, 30)                # axle pass-through
            n += 1
            parts[f"bearing_{n}"] = standard(Pos(x, y + 3.5, axle_z) * Rot(90, 0, 0) * bearing, "608 bearing")   # the bearing spans 0..7 mm from its origin

    # battery bay: a tray wall around the battery on the deck
    bl, bw, bh = p["battery_l"], p["battery_w"], p["battery_h"]
    top = deck_z + ct
    tray = Pos(-10, 0, top) * Box(bl + 2 * c + 4, bw + 2 * c + 4, 8, align=FLOOR)
    tray -= Pos(-10, 0, top) * Box(bl + 2 * c, bw + 2 * c, 8, align=FLOOR)
    chassis += tray
    parts["battery"] = Pos(-10, 0, top) * Box(bl, bw, bh, align=FLOOR)

    # steering servo at the front, shaft up, in a cut-out of the deck
    s = servo("MG996R").moved(Location((xf + 18, -10, top)))   # clear of the front axle
    chassis -= s.cutout(c)
    parts["steer_servo"] = s.shape

    # motor: a cradle at the rear, motor axis along Y
    md, ml = p["motor_d"], p["motor_l"]
    mz = top + md / 2 + 2
    mx = xr - 5
    cradle = Pos(mx, 0, top) * Box(md + 8, 20, md / 2 + 2, align=FLOOR)
    cradle -= Pos(mx, 0, mz) * Rot(90, 0, 0) * Cylinder(md / 2 + c / 2, 40)
    chassis += cradle
    parts["motor"] = Pos(mx, 0, mz) * Rot(90, 0, 0) * Cylinder(md / 2, ml)

    for name, x in (("axle_front", xf), ("axle_rear", xr)):
        parts[name] = Pos(x, 0, axle_z) * Rot(90, 0, 0) * Cylinder(p["axle_d"] / 2, tr + p["wheel_w"])
    for name, x, side in (("wheel_fl", xf, 1), ("wheel_fr", xf, -1), ("wheel_rl", xr, 1), ("wheel_rr", xr, -1)):
        parts[name] = Pos(x, side * tr / 2, axle_z) * wheel(p)

    parts["chassis"] = chassis
    return parts
