"""Joint pose math (spec 005). numpy only, so the worker and tests use it without build123d.

Pose rule, column vectors: a part that is no joint's child has F = I. For a joint P -> C,
F_C = F_P @ J, with hinge J = T(o) R(a, value deg) T(-o), slider J = T(a * value), fixed J = I.
origin and axis are zero-pose model coordinates. instacad/viewer/joints.js is the browser twin.
"""
from __future__ import annotations

import numpy as np


def translation(v) -> np.ndarray:
    m = np.eye(4)
    m[:3, 3] = np.asarray(v, dtype=float)
    return m


def rotation_about_axis(a, deg: float) -> np.ndarray:
    """4x4 rotation by deg degrees about unit axis a through the origin (right-hand rule)."""
    a = np.asarray(a, dtype=float)
    a = a / np.linalg.norm(a)
    t = np.radians(deg)
    k = np.array([[0.0, -a[2], a[1]], [a[2], 0.0, -a[0]], [-a[1], a[0], 0.0]])
    m = np.eye(4)
    m[:3, :3] = np.eye(3) + np.sin(t) * k + (1.0 - np.cos(t)) * (k @ k)
    return m


def joint_matrix(joint: dict, value: float) -> np.ndarray:
    kind = joint["type"]
    if kind == "fixed":
        return np.eye(4)
    if kind == "hinge":
        o = np.asarray(joint["origin"], dtype=float)
        return translation(o) @ rotation_about_axis(joint["axis"], value) @ translation(-o)
    if kind == "slider":
        a = np.asarray(joint["axis"], dtype=float)
        return translation(a / np.linalg.norm(a) * value)
    raise ValueError(f"unknown joint type {kind!r}")


def pose_matrices(parts: list[str], joints: dict, values: dict | None = None) -> dict[str, np.ndarray]:
    """F (4x4) for every part in parts and every part a joint names."""
    values = values or {}
    by_child = {j["child"]: (name, j) for name, j in joints.items()}
    out: dict[str, np.ndarray] = {}

    def resolve(part: str, visiting: set) -> np.ndarray:
        if part in out:
            return out[part]
        if part not in by_child:
            out[part] = np.eye(4)
            return out[part]
        if part in visiting:
            raise ValueError(f"joint cycle through part {part!r}")
        visiting.add(part)
        name, j = by_child[part]
        value = values.get(name, j.get("value", 0.0))
        out[part] = resolve(j["parent"], visiting) @ joint_matrix(j, value)  # parents first
        return out[part]

    for p in list(parts) + [j[k] for j in joints.values() for k in ("parent", "child")]:
        resolve(p, set())
    return out


def moved_parts(joints: dict) -> dict[str, list[str]]:
    """Per joint: its child and every part below it, in depth-first order."""
    children: dict[str, list[str]] = {}
    for j in joints.values():
        children.setdefault(j["parent"], []).append(j["child"])

    def below(part: str, seen: set) -> list[str]:
        if part in seen:
            raise ValueError(f"joint cycle through part {part!r}")
        seen.add(part)
        res = [part]
        for c in children.get(part, []):
            res += below(c, seen)
        return res

    return {name: below(j["child"], set()) for name, j in joints.items()}
