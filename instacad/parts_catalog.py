"""Standard parts catalog: plain data only (spec 007 R5).

Imports neither build123d nor bd_warehouse, so the server can list parts when the CAD import fails.
Every number is copied from docs/STANDARD_PARTS.md. Each size is (value_mm, status, source_id);
status is "Sourced" or "Unverified".
"""

SOURCED = "Sourced"
UNVERIFIED = "Unverified"

SOURCES = {
    "S1": "SG90 9 g Micro Servo (Hamburg TAMS copy) "
          "https://tams.informatik.uni-hamburg.de/lehre/2023ss/vorlesung/es/doc/sg90.pdf",
    "S2": "Tower Pro SG90 Mini Servo, 37-1330 (Rapid Electronics, v1 Oct 2013) "
          "https://static.rapidonline.com/pdf/37-1330t.pdf",
    "S3": "MG996R High Torque Metal Gear Dual Ball Bearing Servo (Cornell course copy of the TowerPro sheet) "
          "https://courses.ece.cornell.edu/ece5990/ECE5725_Spring2020_Projects/May_15_Demo/Smart%20Lock/"
          "W_pp445_yl656/datasheet/MG996R_Tower-Pro.pdf",
    "S4": "Nema17HS4401.pdf (EPFL make, seller sheet), drawing 42HD4027-01-A "
          "https://make.epfl.ch/storage/media/1461/Nema17HS4401.pdf",
    "S5": "17HS4401 datasheet (text only) https://www.datasheetcafe.com/17hs4401-datasheet-stepper-motor/",
    "S6": "MCAD servos.scad (towerprosg90) and motors.scad (NEMA17), numbers only "
          "https://github.com/openscad/MCAD/blob/master/servos.scad",
    "S8": "kartchnb/openscad-servo-library servos/sg90_clone.scad (measured clones), numbers only "
          "https://github.com/kartchnb/openscad-servo-library",
    "S9": "christophevg/3d-servo-model model.scad (Kuman MG90S, equivalent to SG90), numbers only "
          "https://github.com/christophevg/3d-servo-model",
    "S11": "TowerPro MG996R product page https://towerpro.com.tw/product/mg996r/",
    "S12": "Lin Engineering 4118 series (4118S-04P 1.340 in 0.401 lb; 4118M-06P 1.580 in 0.602 lb; 4118L-07P "
           "1.890 in 0.701 lb) https://www.linengineering.com/products/stepper-motors/hybrid-stepper-motors/4118-series",
    "derived": "computed from other sizes of the same part (see docs/STANDARD_PARTS.md)",
    "none": "no source: nominal, not from a datasheet; measure before relying on it",
}

_SERVO_FRAME = ("+Z is the output shaft. Origin on the shaft axis, in the plane of the tab underside. Body below "
                "Z = 0, tabs from Z = 0 to the tab thickness, shaft above. Length along X (body spans "
                "X = -shaft_offset to body_length - shaft_offset), width along Y. mm.")
_STEPPER_FRAME = ("+Z is the output shaft. Origin at the center of the flange front face. Body from Z = -length "
                  "to 0, pilot boss and shaft at Z > 0. Square face centered on the Z axis. mm.")

PARTS = {
    "SG90": {
        "kind": "servo",
        "sizes": {
            "body_length": (22.2, SOURCED, "S1"),
            "body_width": (11.8, SOURCED, "S1"),
            "tab_span": (32.2, SOURCED, "S1"),
            "height_total": (31.0, SOURCED, "S1"),
            "body_height": (16.0, UNVERIFIED, "S1"),  # bottom to tab; the tab-underside datum is not on the sheet
            "tab_thickness": (2.5, SOURCED, "S6"),  # S8 clones 2.46
            "hole_diameter": (2.0, SOURCED, "S6"),  # a screw size, not a fit; S9 2.0, S8 clones 2.6
            "hole_spacing_x": (27.9, SOURCED, "S8"),  # clones vary by about 0.7 (S6 27.1, S9 28.6)
            "shaft_offset": (6.0, SOURCED, "S6"),  # sources span 5.9 (S6) to 6.35 (S9)
            "shaft_diameter": (4.8, SOURCED, "S9"),  # sources span 4.0 (S8) to 4.8 (S9)
            "shaft_top": (14.0, SOURCED, "S6"),
            "pilot_hole_diameter": (1.6, UNVERIFIED, "none"),
        },
        "frame": _SERVO_FRAME,
        "example": 'from instacad.parts import servo; s = servo("SG90").moved(Location((0, 0, 10)))',
    },
    "MG996R": {
        "kind": "servo",
        "sizes": {
            "body_length": (40.3, SOURCED, "S3"),
            "body_width": (20.0, SOURCED, "S3"),
            "tab_span": (53.6, SOURCED, "S3"),
            "height_total": (47.6, SOURCED, "S3"),
            "housing_top": (36.6, SOURCED, "S3"),  # bottom to top of gear housing
            "body_height": (26.6, UNVERIFIED, "S3"),  # bottom to tab; the tab-underside datum is not on the sheet
            "tab_thickness": (3.0, UNVERIFIED, "none"),
            "hole_diameter": (4.5, UNVERIFIED, "none"),
            "hole_spacing_x": (49.5, UNVERIFIED, "none"),
            "hole_spacing_y": (10.0, UNVERIFIED, "none"),
            "shaft_offset": (10.0, UNVERIFIED, "none"),
            "shaft_diameter": (5.8, UNVERIFIED, "none"),
            "shaft_top": (21.0, UNVERIFIED, "derived"),
            "pilot_hole_diameter": (3.0, UNVERIFIED, "none"),
        },
        "frame": _SERVO_FRAME,
        "example": 'from instacad.parts import servo; pocket = plate - servo("MG996R").cutout(0.2)',
    },
    "NEMA17": {
        "kind": "stepper",
        "sizes": {
            "face_size": (42.3, SOURCED, "S4"),
            "length": (40.0, SOURCED, "S5"),  # default body length; the `length` argument changes it
            "hole_pattern": (31.0, SOURCED, "S4"),
            "pilot_diameter": (22.0, SOURCED, "S4"),
            "pilot_height": (2.0, SOURCED, "S4"),
            "shaft_diameter": (5.0, SOURCED, "S4"),
            "shaft_length": (23.0, UNVERIFIED, "S4"),  # from the flange face: the datum is not on the drawing
            "d_flat_length": (20.0, SOURCED, "S4"),
            "d_flat_height": (4.5, SOURCED, "S4"),
            "flange_thickness": (8.0, UNVERIFIED, "none"),
            "hole_diameter": (3.5, SOURCED, "S6"),  # M3 clearance; NEMA ICS 16 free hole 3.56 to 4.06 (S10)
        },
        "frame": _STEPPER_FRAME,
        "length_range": (20.0, 80.0),
        "example": 'from instacad.parts import stepper; m = stepper("NEMA17", length=48.0)',
    },
}

# Checked against the bd_warehouse v0.4.0 tag source on GitHub (src/bd_warehouse/*.py), 2026-10-23.
WAREHOUSE = {
    "gears": {
        "module": "bd_warehouse.gear",
        "classes": ["SpurGear", "SpurGearPlan", "HelicalGear", "RackGear", "Worm", "WormWheel"],
        "example": "from bd_warehouse.gear import SpurGear; g = SpurGear(module=1, tooth_count=20, "
                   "pressure_angle=20, thickness=5)",
        "status": "Sourced",
    },
    "threads": {
        "module": "bd_warehouse.thread",
        "classes": ["IsoThread", "AcmeThread", "MetricTrapezoidalThread", "PlasticBottleThread", "Thread"],
        "example": "from bd_warehouse.thread import IsoThread; t = IsoThread(major_diameter=6, pitch=1, length=20)",
        "status": "Sourced",
    },
    "fasteners": {
        "module": "bd_warehouse.fastener",
        "classes": ["SocketHeadCapScrew", "ButtonHeadScrew", "CounterSunkScrew", "HexHeadScrew", "SetScrew",
                    "HexNut", "SquareNut", "HeatSetNut", "PlainWasher", "ClearanceHole"],
        "example": 'from bd_warehouse.fastener import SocketHeadCapScrew, HexNut; '
                   's = SocketHeadCapScrew("M3-0.5", 10); n = HexNut("M3-0.5")',
        "status": "Sourced",
    },
    "bearings": {
        "module": "bd_warehouse.bearing",
        "classes": ["SingleRowDeepGrooveBallBearing", "SingleRowCappedDeepGrooveBallBearing",
                    "SingleRowAngularContactBallBearing", "SingleRowCylindricalRollerBearing",
                    "SingleRowTaperedRollerBearing", "PressFitHole"],
        "example": 'from bd_warehouse.bearing import SingleRowDeepGrooveBallBearing; '
                   'b = SingleRowDeepGrooveBallBearing("M8-22-7")',
        "status": "Sourced",
    },
}


def _holes(part: dict) -> list:
    """Mounting holes as [{center: [x, y, z], diameter}] in the part frame, from the sizes (the same formulas as
    instacad/parts.py, without CAD). 007 review 5."""
    s = {k: v[0] for k, v in part["sizes"].items()}
    if part["kind"] == "stepper":
        h = s["hole_pattern"] / 2
        pts = [(x, y) for x in (-h, h) for y in (-h, h)]
        d = s["hole_diameter"]
    else:
        xc = s["body_length"] / 2 - s["shaft_offset"]  # body center from X = -shaft_offset to length - offset
        ys = [-s["hole_spacing_y"] / 2, s["hole_spacing_y"] / 2] if "hole_spacing_y" in s else [0.0]
        pts = [(x, y) for x in (xc - s["hole_spacing_x"] / 2, xc + s["hole_spacing_x"] / 2) for y in ys]
        d = s["hole_diameter"]
    return [{"center": [round(x, 6) + 0.0, round(y, 6) + 0.0, 0.0], "diameter": d} for x, y in pts]


for _p in PARTS.values():
    _p["holes"] = _holes(_p)


def size(part: str, key: str) -> float:
    return PARTS[part]["sizes"][key][0]


# 012 R6: mass in grams as (value, status, source_id), only with a source. NEMA17 depends on the body length:
# {length_mm: triple}, exact match only. A part with no sourced mass is left out (catalog_mass gives None).
MASSES = {
    "SG90": (9.0, SOURCED, "S1"),  # S1 "Weight: 9 g", S2 "Weight- 9g"
    "MG996R": (55.0, SOURCED, "S3"),  # S3 "Weight: 55 g", S11 "Weight: 55g"
    # S12 (Lin 4118S/M/L, lb x 453.592). MOONS' MS17HD at 34.3 / 39.8 / 48.3 mm gives 210 / 280 / 360 g: makers
    # differ by 3 to 13 %, see docs/STANDARD_PARTS.md.
    "NEMA17": {34.0: (181.9, SOURCED, "S12"), 40.0: (273.1, SOURCED, "S12"), 48.0: (318.0, SOURCED, "S12")},
}


def catalog_mass(part: str, length: float | None = None) -> float | None:
    m = MASSES.get(part)
    if isinstance(m, dict):
        m = m.get(length)
    return m[0] if m and m[1] == SOURCED else None
