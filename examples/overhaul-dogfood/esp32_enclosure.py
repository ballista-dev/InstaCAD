"""Dogfood 4 (my choice): an enclosure for an ESP32 DevKit board (college IoT project): a base with standoffs and a
USB opening, a lid with a lip, four M3 screws. The board is a bought fit envelope (sizes typed in by the user, since
InstaCAD has no dev board parts)."""

from build123d import *
from bd_warehouse.fastener import SocketHeadCapScrew

from instacad.parts import standard

PARAMS = {
    "board_l": 55.0,       # ESP32 DevKitC, nominal; measure your board
    "board_w": 28.0,
    "board_t": 1.6,
    "wall": 2.0,
    "gap": 1.5,            # air around the board
    "inner_h": 16.0,
    "standoff_h": 4.0,
    "usb_w": 10.0,
    "usb_h": 5.0,
    "fit": 0.25,           # lid lip clearance per side
    "screw_len": 10.0,
}

PARAMS_META = {
    "wall": {"min": 1.2, "max": 4.0, "step": 0.2, "unit": "mm", "label": "Wall thickness"},
    "fit": {"min": 0.1, "max": 0.5, "step": 0.05, "unit": "mm", "label": "Lid fit clearance"},
    "inner_h": {"min": 10, "max": 40, "step": 1, "unit": "mm", "label": "Inside height"},
}

PART_INFO = {
    "board": {"kind": "bought", "label": "ESP32 DevKitC", "mass_g": 10, "note": "fit envelope"},
    "base": {"label": "Enclosure base", "material": "PETG"},
    "lid": {"label": "Enclosure lid", "material": "PETG"},
}

FLOOR = (Align.CENTER, Align.CENTER, Align.MIN)


def build(p):
    w, g = p["wall"], p["gap"]
    il, iw, ih = p["board_l"] + 2 * g, p["board_w"] + 2 * g + 12, p["inner_h"]     # 12 mm extra width for screw posts
    ol, ow = il + 2 * w, iw + 2 * w

    base = Box(ol, ow, ih + w, align=FLOOR)
    base = fillet(base.edges().filter_by(Axis.Z), 3)
    base -= Pos(0, 0, w) * Box(il, iw, ih, align=FLOOR)

    # screw posts in the four corners (M3 thread-forming pilot 2.5 mm). They overlap the walls by 0.5 mm: a post
    # that only touches the wall along a line makes a solid that is not closed.
    posts = [(sx * (il / 2 - 2.5), sy * (iw / 2 - 2.5)) for sx in (-1, 1) for sy in (-1, 1)]
    for x, y in posts:
        base += Pos(x, y, w) * Cylinder(3, ih, align=FLOOR)
        base -= Pos(x, y, w + ih - 8) * Cylinder(1.25, 8, align=FLOOR)

    # board standoffs and the USB opening on the -X wall
    for sx in (-1, 1):
        for sy in (-1, 1):
            base += Pos(sx * (p["board_l"] / 2 - 3), sy * (p["board_w"] / 2 - 3), w) * Cylinder(2.5, p["standoff_h"], align=FLOOR)
    board_z = w + p["standoff_h"]
    base -= Pos(-ol / 2, 0, board_z + p["board_t"]) * Box(3 * w, p["usb_w"], p["usb_h"], align=FLOOR)

    board = Pos(0, 0, board_z) * Box(p["board_l"], p["board_w"], p["board_t"], align=FLOOR)

    lid = Pos(0, 0, ih + w) * fillet(Box(ol, ow, w, align=FLOOR).edges().filter_by(Axis.Z), 3)
    lip = Pos(0, 0, ih + w - 2) * (Box(il - 2 * p["fit"], iw - 2 * p["fit"], 2, align=FLOOR)
                                   - Box(il - 2 * p["fit"] - 2.4, iw - 2 * p["fit"] - 2.4, 2, align=FLOOR))
    for x, y in posts:                         # keep the lip clear of the posts
        lip -= Pos(x, y, ih + w - 2) * Cylinder(3 + p["fit"], 2, align=FLOOR)
    lid += lip
    parts = {"base": base, "lid": lid, "board": board}
    for i, (x, y) in enumerate(posts, 1):
        lid -= Pos(x, y, ih + w) * Cylinder(1.7, w, align=FLOOR)
        screw = SocketHeadCapScrew("M3-0.5", p["screw_len"], simple=True)
        parts[f"screw_{i}"] = standard(Pos(x, y, ih + 2 * w) * screw, "M3x10 socket head screw")
    parts["lid"] = lid
    return parts
