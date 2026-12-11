"""A small robot arm: base, turret (hinge Z), upper arm and forearm (hinges Y), a gripper (slider) and two SG90
servos, each in a pocket of the link it sits in and attached to that link with a fixed joint."""

from build123d import *

from instacad.parts import servo

PARAMS = {
    "base_radius": 40.0,
    "link_width": 20.0,
    "forearm_length": 60.0,  # elbow to the gripper slot
    "clearance": 0.2,        # servo pocket clearance, mm
}

# The hinges sit at Z 40 (shoulder) and 110 (elbow) in the zero pose, where the arm stands straight up.
# Origins and axes are in model mm, in the zero pose (every joint value 0). See docs/MODEL_FORMAT.md.
JOINTS = {
    "turn": {"type": "hinge", "parent": "base", "child": "turret",
             "origin": [0.0, 0.0, 10.0], "axis": [0.0, 0.0, 1.0], "min": -180.0, "max": 180.0, "value": 0.0},
    "shoulder": {"type": "hinge", "parent": "turret", "child": "upper_arm",
                 "origin": [0.0, 0.0, 40.0], "axis": [0.0, 1.0, 0.0], "min": -90.0, "max": 90.0, "value": 30.0},
    "elbow": {"type": "hinge", "parent": "upper_arm", "child": "forearm",
              "origin": [0.0, 0.0, 110.0], "axis": [0.0, 1.0, 0.0], "min": 0.0, "max": 135.0, "value": 90.0},
    "grip": {"type": "slider", "parent": "forearm", "child": "gripper",
             "origin": [0.0, 0.0, 170.0], "axis": [0.0, 0.0, 1.0], "min": 0.0, "max": 20.0, "value": 10.0},
    # A servo moves with the link it sits in (spec 007 R8).
    "shoulder_mount": {"type": "fixed", "parent": "turret", "child": "shoulder_servo"},
    "elbow_mount": {"type": "fixed", "parent": "upper_arm", "child": "elbow_servo"},
}

FLOOR = (Align.CENTER, Align.CENTER, Align.MIN)


def mount(z, face_y):
    """A servo with its shaft on the hinge axis (+Y) at height z, its tabs on the face Y = face_y and its body
    hanging down along the link (servo +X to world -Z)."""
    return servo("SG90").moved(Location(Plane(origin=(0, face_y, z), x_dir=(0, 0, -1), z_dir=(0, 1, 0))))


def build(p):
    w, c = p["link_width"], p["clearance"]
    base = Cylinder(p["base_radius"], 10, align=FLOOR)
    turret = Pos(0, 0, 10) * Cylinder(25, 20, align=FLOOR) + Pos(0, 0, 30) * Box(w + 10, w + 10, 20, align=FLOOR)
    upper_arm = Pos(0, 0, 40 - w / 2) * Box(w, w, 70 + w, align=FLOOR)
    forearm = Pos(0, 0, 110 - w / 2) * Box(w * 0.8, w * 0.8, 60 + w / 2, align=FLOOR)
    # The gripper slides out of the forearm's end; forearm_length only moves it along the slot.
    gripper = Pos(0, 0, 50 + p["forearm_length"]) * Box(w * 0.6, w, 20, align=FLOOR)

    shoulder_servo = mount(40, (w + 10) / 2)
    elbow_servo = mount(110, w / 2)
    turret -= shoulder_servo.cutout(c)
    upper_arm -= elbow_servo.cutout(c)
    return {"base": base, "turret": turret, "shoulder_servo": shoulder_servo.shape, "upper_arm": upper_arm,
            "elbow_servo": elbow_servo.shape, "forearm": forearm, "gripper": gripper}
