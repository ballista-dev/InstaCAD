"""An open box and a lid with a lip that fits inside it. The lid sits on the box (assembled)."""

from build123d import *

PARAMS = {
    "width": 60.0,      # outside X
    "depth": 40.0,      # outside Y
    "height": 20.0,     # outside Z of the box, without the lid
    "wall": 2.0,
    "floor": 2.0,
    "lid": 2.0,         # lid plate thickness
    "lip": 3.0,         # how far the lid's lip goes into the box
    "clearance": 0.2,   # gap between the lip and the walls, per side
}


def build(p):
    w, d, h, t = p["width"], p["depth"], p["height"], p["wall"]
    bottom = (Align.CENTER, Align.CENTER, Align.MIN)

    box = Box(w, d, h, align=bottom)
    box -= Pos(0, 0, p["floor"]) * Box(w - 2 * t, d - 2 * t, h, align=bottom)

    gap = 2 * (t + p["clearance"])
    lid = Pos(0, 0, h) * Box(w, d, p["lid"], align=bottom)
    lid += Pos(0, 0, h - p["lip"]) * Box(w - gap, d - gap, p["lip"], align=bottom)
    return {"box": box, "lid": lid}
