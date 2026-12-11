"""Standard bought parts for model files (spec 007): servo("SG90"), servo("MG996R"), stepper("NEMA17").

Worker side: imports build123d. All sizes come from instacad.parts_catalog (docs/STANDARD_PARTS.md).
Frame (R2): +Z is the output shaft, origin on the shaft axis in the mounting face plane, body below Z = 0.

Bad arguments raise ValueError with a clear message; the worker integration maps that to the `params` code.
"""

import math

from build123d import Align, Box, Cylinder, Location, Pos, Shape

from instacad.parts_catalog import PARTS

LABEL_PREFIX = "std:"
INSERT_DEPTH = 50.0  # spec R1: the cutout runs 50 mm past the part so it can be inserted
_MIN = (Align.CENTER, Align.CENTER, Align.MIN)


def _box(x0, x1, y0, y1, z0, z1):
    return Pos((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2) * Box(x1 - x0, y1 - y0, z1 - z0)


def _cyl(x, y, d, z0, z1):
    return Pos(x, y, z0) * Cylinder(d / 2, z1 - z0, align=_MIN)


def _check(value, name, lo, hi):
    # Bounds first: math.isfinite(10**1000) raises OverflowError, which must stay a ValueError (007 review 8).
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not lo <= value <= hi \
            or not math.isfinite(value):
        shown = value if not isinstance(value, int) or abs(value) < 10**20 else f"an integer of {len(str(value))} digits"
        raise ValueError(f"{name} must be a finite number from {lo:g} to {hi:g} mm, got {shown!r}")
    return float(value)


def standard(shape: Shape, name: str) -> Shape:
    """Mark a shape as a bought (not printed) part, for example a bd_warehouse screw. Returns the shape."""
    if not isinstance(name, str) or not name:
        raise ValueError(f"standard part name must be a non-empty string, got {name!r}")
    shape.label = LABEL_PREFIX + name
    return shape


class StdPart:
    """A standard part: `.shape` (labelled std:<name>), `.holes`, `.cutout(clearance)`, `.moved(location)`."""

    def __init__(self, name, shape, holes, make_cutout, location=None, label=None):
        self.name = name
        self.label = label or name  # a stepper also carries its length, std:NEMA17:40 (007 review 1)
        self.location = location if location is not None else Location()
        self._shape, self._holes, self._make_cutout = shape, holes, make_cutout
        self.shape = standard(shape.moved(self.location), self.label)
        # ((x, y, z), diameter): hole centers on the mounting face, in the moved frame.
        self.holes = [(tuple((self.location * Pos(*p)).position), d) for p, d in holes]

    def cutout(self, clearance: float) -> Shape:
        c = _check(clearance, "clearance", 0.0, 2.0)
        return self._make_cutout(c).moved(self.location)

    def moved(self, location: Location) -> "StdPart":
        return StdPart(self.name, self._shape, self._holes, self._make_cutout, location * self.location, self.label)

    def __repr__(self):
        return f"StdPart({self.name!r}, holes={len(self.holes)})"


def servo(name: str) -> StdPart:
    if name not in PARTS or PARTS[name]["kind"] != "servo":
        names = [n for n, p in PARTS.items() if p["kind"] == "servo"]
        raise ValueError(f"unknown servo {name!r}; known: {', '.join(names)}")
    s = {k: v[0] for k, v in PARTS[name]["sizes"].items()}
    length, w, h, t = s["body_length"], s["body_width"], s["body_height"], s["tab_thickness"]
    x0, x1 = -s["shaft_offset"], length - s["shaft_offset"]
    xc, hw = (x0 + x1) / 2, w / 2
    tx0, tx1 = xc - s["tab_span"] / 2, xc + s["tab_span"] / 2

    shape = _box(x0, x1, -hw, hw, -h, 0) + _box(tx0, tx1, -hw, hw, 0, t)
    top = t
    if "housing_top" in s:  # gear housing above the tabs, only where the drawing gives its height
        top = s["housing_top"] - h
        shape += _box(x0, x1, -hw, hw, t, top)
    shape += _cyl(0, 0, s["shaft_diameter"], top, s["shaft_top"])

    ys = [-s["hole_spacing_y"] / 2, s["hole_spacing_y"] / 2] if "hole_spacing_y" in s else [0.0]
    holes = [((x, y, 0.0), s["hole_diameter"])
             for x in (xc - s["hole_spacing_x"] / 2, xc + s["hole_spacing_x"] / 2) for y in ys]

    def make_cutout(c):
        cut = _box(x0 - c, x1 + c, -hw - c, hw + c, -h - c - INSERT_DEPTH, c)
        cut += _box(tx0 - c, tx1 + c, -hw - c, hw + c, -c, t + c)  # tab slots
        for (x, y, _), _d in holes:
            # Pilot holes run down through the plate under the tab, as deep as the body.
            cut += _cyl(x, y, s["pilot_hole_diameter"], -h, t + c)
        return cut

    return StdPart(name, shape, holes, make_cutout)


def stepper(name: str, length: float = 40.0) -> StdPart:
    if name not in PARTS or PARTS[name]["kind"] != "stepper":
        names = [n for n, p in PARTS.items() if p["kind"] == "stepper"]
        raise ValueError(f"unknown stepper {name!r}; known: {', '.join(names)}")
    part = PARTS[name]
    length = _check(length, "length", *part["length_range"])
    s = {k: v[0] for k, v in part["sizes"].items()}
    f, sd, sl = s["face_size"] / 2, s["shaft_diameter"], s["shaft_length"]

    shape = _box(-f, f, -f, f, -length, 0) + _cyl(0, 0, s["pilot_diameter"], 0, s["pilot_height"])
    shaft = _cyl(0, 0, sd, 0, sl)
    flat_y = s["d_flat_height"] - sd / 2  # the flat sits this far from the axis, on the +Y side
    shaft -= _box(-sd, sd, flat_y, sd, sl - s["d_flat_length"], sl + 1)
    shape += shaft

    p = s["hole_pattern"] / 2
    holes = [((x, y, 0.0), s["hole_diameter"]) for x in (-p, p) for y in (-p, p)]

    def make_cutout(c):
        cut = _cyl(0, 0, s["pilot_diameter"] + 2 * c, 0, INSERT_DEPTH)
        for (x, y, _), d in holes:
            cut += _cyl(x, y, d, 0, INSERT_DEPTH)
        return cut

    return StdPart(name, shape, holes, make_cutout, label=f"{name}:{length:g}")
