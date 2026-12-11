"""Measures a standard part in the worker. Tests call report(...) through `inspect` (runpy), so the
test process never imports build123d. Numbers to compare against are typed in tests/test_parts.py."""
import math

from build123d import *

from instacad.parts import servo, standard, stepper

PARAMS = {}


def make(name, **kw):
    return stepper(name, **kw) if name == "NEMA17" else servo(name)


def _box(b):
    x0, x1, y0, y1, z0, z1 = b
    return Pos((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2) * Box(x1 - x0, y1 - y0, z1 - z0)


def _vol(s):
    return sum(x.volume for x in s.solids()) if s is not None else 0.0


def _bb(s):
    if not s.solids():
        return None
    bb = s.bounding_box()
    return {"min": list(bb.min), "max": list(bb.max), "size": list(bb.size)}


def _err(f):
    try:
        f()
    except ValueError as e:
        return str(e)
    return None


def report(name, probes, plate, loc=None):
    """probes: {key: (x0, x1, y0, y1, z0, z1)} -> bbox of shape & probe. plate: a box for R1.b."""
    part = make(name)
    if loc is not None:
        part = part.moved(Location(*loc))
    shape = part.shape
    plate_cut = _box(plate) - part.cutout(0.2)
    grown = offset(shape, 0.1, kind=Kind.INTERSECTION)
    return {
        "label": shape.label,
        "valid": shape.is_valid,
        "bbox": _bb(shape),
        "holes": [[list(p), d] for p, d in part.holes],
        "hole_to_shape": [shape.distance_to(Vector(*p)) for p, _ in part.holes],
        "probes": {k: _bb(shape & _box(b)) for k, b in probes.items()},
        "overlap_02": _vol(shape & plate_cut),
        "overlap_0_grown": _vol(grown & (_box(plate) - part.cutout(0))),
        "cutout_bbox": _bb(part.cutout(0.2)),
        "errors": [_err(lambda: part.cutout(-1)), _err(lambda: part.cutout(math.nan)),
                   _err(lambda: part.cutout(2.5))],
    }


def labels():
    s = servo("SG90")
    fused = s.shape + Box(5, 5, 5)
    cut = s.shape - Box(5, 5, 5)
    screw = standard(Cylinder(1.5, 10), "M3x10")
    return {"shape": s.shape.label,
            "moved": s.moved(Location((10, 0, 0), (0, 0, 90))).shape.label,
            "fused": fused.label, "cut": cut.label, "standard": screw.label,
            "bad_length": [_err(lambda: stepper("NEMA17", length=10)), _err(lambda: stepper("NEMA17", length=80.5))],
            "nema_48": _bb(stepper("NEMA17", length=48).shape),
            "unknown": _err(lambda: servo("XYZ"))}


def build(p):
    s = servo("SG90")
    return {"s": s.moved(Location((10, 0, 0))).shape, "p": s.shape + Box(5, 5, 5)}
