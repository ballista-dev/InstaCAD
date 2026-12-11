"""Dogfood 1: a three-gear spur train on a printable plate with axle pins.

Gears come from bd_warehouse (SpurGear). Centre distance = module * (z1 + z2) / 2 + backlash allowance.
"""

from build123d import *
from bd_warehouse.gear import SpurGear

PARAMS = {
    "module": 1.5,
    "teeth_a": 12,        # drive gear
    "teeth_b": 30,        # idler
    "teeth_c": 20,        # output
    "thickness": 6.0,
    "axle_d": 5.0,
    "bore_clearance": 0.3,   # bore diameter = axle_d + this
    "centre_extra": 0.4,    # added to each centre distance for backlash
    "plate_t": 3.0,
    "turn": 0.0,             # degrees, angle of the drive gear (the others follow in code)
}

PARAMS_META = {
    "module": {"min": 0.8, "max": 3.0, "step": 0.1, "unit": "mm", "label": "Module"},
    "teeth_a": {"min": 8, "max": 60, "step": 1, "label": "Teeth A (drive)"},
    "teeth_b": {"min": 8, "max": 60, "step": 1, "label": "Teeth B (idler)"},
    "teeth_c": {"min": 8, "max": 60, "step": 1, "label": "Teeth C (output)"},
    "turn": {"min": 0, "max": 360, "step": 1, "unit": "deg", "label": "Turn drive gear"},
    "bore_clearance": {"min": 0.0, "max": 0.6, "step": 0.05, "unit": "mm", "label": "Bore clearance"},
}

FLOOR = (Align.CENTER, Align.CENTER, Align.MIN)


def gear(p, teeth):
    g = SpurGear(module=p["module"], tooth_count=teeth, pressure_angle=20, thickness=p["thickness"])
    g = Pos(0, 0, p["thickness"] / 2) * g      # SpurGear is centred in Z; put its bottom at Z = 0
    return g - Cylinder((p["axle_d"] + p["bore_clearance"]) / 2, p["thickness"] * 3)


def build(p):
    m, t = p["module"], p["thickness"]
    d_ab = m * (p["teeth_a"] + p["teeth_b"]) / 2 + p["centre_extra"]
    d_bc = m * (p["teeth_b"] + p["teeth_c"]) / 2 + p["centre_extra"]
    xa, xb, xc = 0.0, d_ab, d_ab + d_bc
    z0 = p["plate_t"] + 1.0          # gears ride on 1 mm bosses

    length = xc + m * (p["teeth_a"] + p["teeth_c"]) / 2 + 16
    width = m * p["teeth_b"] + 16
    plate = Pos((xa + xc) / 2 + m * (p["teeth_c"] - p["teeth_a"]) / 4, 0, 0) * Box(length, width, p["plate_t"], align=FLOOR)
    for x in (xa, xb, xc):
        plate += Pos(x, 0, 0) * Cylinder(p["axle_d"] / 2 + 2.5, z0, align=FLOOR)
        plate += Pos(x, 0, 0) * Cylinder(p["axle_d"] / 2, z0 + t + 1.0, align=FLOOR)

    # Mesh phase. A SpurGear has a tooth on +X. The gears sit in a row on X, so the driven gear needs a gap on -X:
    # an even tooth count needs half a pitch of turn, an odd one none. JOINTS cannot couple gears, so the
    # "turn" parameter drives all three angles here.
    za, zb, zc = p["teeth_a"], p["teeth_b"], p["teeth_c"]
    ang_a = p["turn"]
    pitch_a, pitch_b, pitch_c = 360.0 / za, 360.0 / zb, 360.0 / zc
    # Tooth offsets at the contact point, in pitches, must differ by one half:
    #   driver angle / driver pitch  ==  -(driven angle - 180) / driven pitch + 0.5   (mod 1)
    ang_b = 180.0 - pitch_b * (ang_a / pitch_a - 0.5)
    ang_c = 180.0 - pitch_c * (ang_b / pitch_b - 0.5)
    ga = Pos(xa, 0, z0) * Rot(0, 0, ang_a) * gear(p, za)
    gb = Pos(xb, 0, z0) * Rot(0, 0, ang_b) * gear(p, zb)
    gc = Pos(xc, 0, z0) * Rot(0, 0, ang_c) * gear(p, zc)
    print(f"centre distances: a-b {d_ab:.3f}, b-c {d_bc:.3f}; ratio a:c = {p['teeth_c'] / p['teeth_a']:.3f}")
    return {"plate": plate, "gear_a": ga, "gear_b": gb, "gear_c": gc}
