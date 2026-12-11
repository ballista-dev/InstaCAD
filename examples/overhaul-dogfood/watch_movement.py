"""Dogfood 3: a simplified mechanical watch movement, as an assembly (about 2x watch size, for printing as a
teaching model). Generic layout of a basic movement, not a copy of any product:

    mainspring barrel -> centre wheel -> third wheel -> fourth wheel -> escape wheel -> pallet fork -> balance

Reference for the layout and the names: Wikipedia, "Wheel train" (https://en.wikipedia.org/wiki/Wheel_train) and
"Lever escapement" (https://en.wikipedia.org/wiki/Lever_escapement). The idea of a large printable teaching movement
comes from Christoph Laimer's open-source printed tourbillon watch (described at
https://makezine.com/article/digital-fabrication/3d-printing-workshop/3d-print-a-working-watch/); no file or
dimension of it was used. The tooth counts here are my own choice. The
escape wheel, pallet fork and balance are schematic shapes, not working escapement geometry. Tooth mesh phase is not
solved: the teeth of two wheels may overlap in the picture.
"""

import math

from build123d import *
from bd_warehouse.gear import SpurGear

PARAMS = {
    "module": 0.6,
    "plate_d": 92.0,
    "plate_t": 2.0,
    "wheel_t": 1.6,         # thickness of every wheel and pinion level
    "level_gap": 0.4,       # air between levels
    "arbor_d": 2.0,
    "show_bridge": False,   # top plate; off to see the train
}

PARAMS_META = {
    "module": {"min": 0.4, "max": 1.0, "step": 0.05, "unit": "mm", "label": "Gear module"},
    "plate_d": {"min": 60, "max": 120, "step": 1, "unit": "mm", "label": "Main plate diameter"},
}

# name, wheel teeth, pinion teeth (0 = none), angle (deg) from the previous arbor to this one
TRAIN = [
    ("barrel", 60, 0, 0.0),
    ("centre_wheel", 48, 12, 0.0),
    ("third_wheel", 45, 10, 70.0),
    ("fourth_wheel", 40, 10, -20.0),
    ("escape_wheel", 15, 8, -80.0),
]

JOINTS = {
    "barrel_turn": {"type": "hinge", "parent": "main_plate", "child": "barrel", "origin": [-21.6, 0.0, 0.0],
                    "axis": [0.0, 0.0, 1.0], "min": -180.0, "max": 180.0, "value": 0.0},
    "minute_turn": {"type": "hinge", "parent": "main_plate", "child": "minute_hand", "origin": [0.0, 0.0, 0.0],
                    "axis": [0.0, 0.0, 1.0], "min": -180.0, "max": 180.0, "value": 60.0},
    "hour_turn": {"type": "hinge", "parent": "main_plate", "child": "hour_hand", "origin": [0.0, 0.0, 0.0],
                  "axis": [0.0, 0.0, 1.0], "min": -180.0, "max": 180.0, "value": -60.0},
}

PART_INFO = {
    "main_plate": {"label": "Main plate"},
    "barrel": {"label": "Mainspring barrel", "note": "spring not modelled"},
    "balance": {"label": "Balance wheel", "note": "schematic"},
    "pallet_fork": {"label": "Pallet fork", "note": "schematic"},
}

FLOOR = (Align.CENTER, Align.CENTER, Align.MIN)


def spur(m, teeth, t):
    return Pos(0, 0, t / 2) * SpurGear(module=m, tooth_count=teeth, pressure_angle=20, thickness=t)


def escape_wheel(r, t):
    """A schematic 15-tooth escape wheel: a disc with slanted saw teeth."""
    pts = []
    for i in range(15):
        a0, a1 = math.radians(i * 24), math.radians(i * 24 + 16)
        pts += [(r * math.cos(a0), r * math.sin(a0)), (0.72 * r * math.cos(a1), 0.72 * r * math.sin(a1))]
    return extrude(make_face(Polyline(*pts, close=True)), t)


def build(p):
    m, t, gap = p["module"], p["wheel_t"], p["level_gap"]
    step = t + gap
    z_base = p["plate_t"] + gap
    parts = {}
    plate = Cylinder(p["plate_d"] / 2, p["plate_t"], align=FLOOR)

    # arbor positions: the centre wheel is at the origin, the barrel to its left
    pos = {}
    x, y = -m * (60 + 12) / 2, 0.0
    prev_teeth = None
    for i, (name, teeth, pinion, ang) in enumerate(TRAIN):
        if i > 0:
            d = m * (prev_teeth + pinion) / 2
            x, y = x + d * math.cos(math.radians(ang)), y + d * math.sin(math.radians(ang))
        pos[name] = (x, y)
        prev_teeth = teeth
        z_wheel = z_base + i * step                    # each wheel is one level above the wheel that drives it
        if name == "escape_wheel":
            body = Pos(0, 0, z_wheel) * escape_wheel(m * teeth * 0.9, t)
        else:
            body = Pos(0, 0, z_wheel) * spur(m, teeth, t)
        if pinion:
            body += Pos(0, 0, z_wheel - step) * spur(m, pinion, t + gap)     # the pinion meshes one level down
        top = z_wheel + t + 1.0
        body += Cylinder(p["arbor_d"] / 2, top, align=FLOOR)                   # the arbor, down to Z = 0
        parts[name] = Pos(x, y, 0) * body
        plate -= Pos(x, y, 0) * Cylinder(p["arbor_d"] / 2 + 0.1, 10)          # pivot hole
    print("arbors:", {k: (round(v[0], 2), round(v[1], 2)) for k, v in pos.items()})

    # pallet fork and balance, next to the escape wheel (schematic)
    ex, ey = pos["escape_wheel"]
    z_esc = z_base + 4 * step
    fx, fy = ex + 3.0, ey - 12.0
    fork = Pos(fx, fy, z_esc) * (Pos(0, -3, 0) * Box(2, 10, t, align=FLOOR) + Pos(0, 3, 0) * Box(9, 2, t, align=FLOOR)
                                 + Cylinder(1.6, t, align=FLOOR))
    parts["pallet_fork"] = fork + Pos(fx, fy, 0) * Cylinder(p["arbor_d"] / 2, z_esc + t, align=FLOOR)
    bx, by = fx - 8.0, fy - 11.0
    ring = Cylinder(11, t, align=FLOOR) - Cylinder(9, t, align=FLOOR)
    ring += Box(20, 1.6, t, align=FLOOR) + Cylinder(2, t, align=FLOOR)
    parts["balance"] = Pos(bx, by, z_esc + step) * ring + Pos(bx, by, 0) * Cylinder(p["arbor_d"] / 2, z_esc + step + t,
                                                                                    align=FLOOR)

    # hands on the centre arbor, above everything
    z_hand = z_base + 6 * step + 2
    parts["minute_hand"] = Pos(0, 0, z_hand + 1.2) * (Pos(0, 12, 0) * Box(2, 30, 0.8, align=FLOOR)
                                                      + Cylinder(2.5, 0.8, align=FLOOR))
    parts["hour_hand"] = Pos(0, 0, z_hand) * (Pos(0, 8, 0) * Box(3, 20, 0.8, align=FLOOR) + Cylinder(3, 0.8, align=FLOOR))
    # the centre arbor is long: it carries the hands (each hand has a hole with a 0.1 mm gap)
    parts["centre_wheel"] += Cylinder(p["arbor_d"] / 2, z_hand + 2.0, align=FLOOR)
    for h in ("minute_hand", "hour_hand"):
        parts[h] -= Cylinder(p["arbor_d"] / 2 + 0.05, 60)

    for hx, hy in ((fx, fy), (bx, by)):
        plate -= Pos(hx, hy, 0) * Cylinder(p["arbor_d"] / 2 + 0.1, 10)

    if p["show_bridge"]:
        bridge = Pos(0, 0, z_base + 6 * step) * Cylinder(p["plate_d"] / 2 - 4, 1.6, align=FLOOR)
        parts["bridge"] = bridge - Pos(0, 0, 0) * Cylinder(3, 60)
    parts["main_plate"] = plate
    return parts
