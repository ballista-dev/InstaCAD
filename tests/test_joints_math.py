"""Spec 005 pose math: instacad/joints.py against an independent computation, and joints.js against Python."""
import json
import math
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from instacad.joints import moved_parts, pose_matrices

JS = Path(__file__).resolve().parents[1] / "instacad" / "viewer" / "joints.js"

# base -hinge Z@offset-> turret -hinge (1,1,0.3)@offset-> arm -slider-> carriage -fixed-> servo
JOINTS = {
    "yaw": {"type": "hinge", "parent": "base", "child": "turret",
            "origin": [5.0, -3.0, 10.0], "axis": [0.0, 0.0, 2.0], "min": -180, "max": 180, "value": 35.0},
    "pitch": {"type": "hinge", "parent": "turret", "child": "arm",
              "origin": [12.0, 4.0, 40.0], "axis": [1.0, 1.0, 0.3], "min": -90, "max": 90, "value": -50.0},
    "lift": {"type": "slider", "parent": "arm", "child": "carriage",
             "origin": [0.0, 0.0, 0.0], "axis": [0.0, 3.0, 4.0], "min": 0, "max": 50, "value": 12.5},
    "mount": {"type": "fixed", "parent": "carriage", "child": "servo"},
}
PARTS = ["base", "turret", "arm", "carriage", "servo", "loose"]
POINTS = np.array([[10.0, 20.0, 30.0], [-7.0, 0.5, 60.0], [0.0, 0.0, 0.0]])


# Independent reference: quaternion rotation of points, applied joint by joint from the leaf up.
def _quat_rotate(p, axis, deg):
    u = np.asarray(axis, float) / math.sqrt(sum(c * c for c in axis))
    h = math.radians(deg) / 2
    w, q = math.cos(h), u * math.sin(h)
    p = np.asarray(p, float)
    t = 2 * np.cross(q, p)
    return p + w * t + np.cross(q, t)


def _apply_joint(p, j, value):
    if j["type"] == "hinge":
        o = np.asarray(j["origin"], float)
        return _quat_rotate(p - o, j["axis"], value) + o
    if j["type"] == "slider":
        a = np.asarray(j["axis"], float)
        return p + a / math.sqrt(a @ a) * value
    return p


def _reference(part, p, values):
    chain = []
    by_child = {j["child"]: (n, j) for n, j in JOINTS.items()}
    while part in by_child:
        n, j = by_child[part]
        chain.append((n, j))
        part = j["parent"]
    for n, j in chain:  # leaf joint first: F = J_root ... J_leaf
        p = _apply_joint(p, j, values.get(n, j.get("value")))
    return p


def _apply(F, p):
    return (F @ np.append(p, 1.0))[:3]


@pytest.mark.parametrize("values", [None, {"yaw": -120.0, "lift": 3.0}])
def test_chain_matches_independent_computation(values):
    F = pose_matrices(PARTS, JOINTS, values)
    for part in PARTS:
        for p in POINTS:
            np.testing.assert_allclose(_apply(F[part], p), _reference(part, p, values or {}), atol=1e-9)
    # edge direction on the last part: rotation part only
    d = np.array([1.0, -2.0, 0.5])
    ref = _reference("servo", d, values or {}) - _reference("servo", np.zeros(3), values or {})
    np.testing.assert_allclose(F["servo"][:3, :3] @ d, ref, atol=1e-9)
    assert np.allclose(F["base"], np.eye(4)) and np.allclose(F["loose"], np.eye(4))


def test_known_rotation_right_hand_rule():
    j = {"h": {"type": "hinge", "parent": "a", "child": "b", "origin": [1, 0, 0], "axis": [0, 0, 1], "value": 90}}
    F = pose_matrices(["a", "b"], j)
    np.testing.assert_allclose(_apply(F["b"], [2.0, 0.0, 0.0]), [1.0, 1.0, 0.0], atol=1e-12)


def test_fixed_child_equals_parent():
    F = pose_matrices(PARTS, JOINTS)
    np.testing.assert_array_equal(F["servo"], F["carriage"])


def test_values_override_only_named_joint():
    a = pose_matrices(PARTS, JOINTS)
    b = pose_matrices(PARTS, JOINTS, {"lift": 0.0})
    np.testing.assert_array_equal(a["arm"], b["arm"])
    np.testing.assert_allclose(b["carriage"], a["arm"], atol=1e-12)


def test_zero_values_give_identity():
    F = pose_matrices(PARTS, JOINTS, {"yaw": 0, "pitch": 0, "lift": 0})
    for m in F.values():
        np.testing.assert_allclose(m, np.eye(4), atol=1e-12)


def test_cycle_raises():
    cyc = {"a": {"type": "fixed", "parent": "x", "child": "y"}, "b": {"type": "fixed", "parent": "y", "child": "x"}}
    with pytest.raises(ValueError):
        pose_matrices(["x", "y"], cyc)
    with pytest.raises(ValueError):
        moved_parts(cyc)


def test_moved_parts():
    m = moved_parts(JOINTS)
    assert m == {"yaw": ["turret", "arm", "carriage", "servo"], "pitch": ["arm", "carriage", "servo"],
                 "lift": ["carriage", "servo"], "mount": ["servo"]}


@pytest.mark.skipif(shutil.which("node") is None, reason="node not on PATH")
@pytest.mark.parametrize("values", [None, {"yaw": -120.0, "lift": 3.0}])
def test_js_matches_python(tmp_path, values):
    script = tmp_path / "check.mjs"
    script.write_text(
        f"import {{ poseMatrices, movedParts }} from {json.dumps(JS.as_uri())};\n"
        f"const F = poseMatrices({json.dumps(PARTS)}, {json.dumps(JOINTS)}, {json.dumps(values or {})});\n"
        "const out = {}; for (const k in F) out[k] = Array.from(F[k]);\n"
        f"console.log(JSON.stringify({{F: out, moved: movedParts({json.dumps(JOINTS)})}}));\n",
        encoding="utf-8")
    res = subprocess.run(["node", str(script)], capture_output=True, text=True, timeout=60, check=True)
    got = json.loads(res.stdout)
    F = pose_matrices(PARTS, JOINTS, values)
    assert set(got["F"]) == set(F)
    for part, m in F.items():
        # JS is column-major: reshape as rows of columns, then transpose
        np.testing.assert_allclose(np.array(got["F"][part]).reshape(4, 4).T, m, atol=1e-9)
    assert got["moved"] == moved_parts(JOINTS)
