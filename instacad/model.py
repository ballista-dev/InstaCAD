"""Helpers that model files may import (spec 006): step(rel), mesh(rel), ref(name). Worker side: imports build123d.

Every helper path is relative to the model's folder and must resolve inside `<model dir>/imports/`, so the revision
(which hashes the imports/ file list) covers every file a build can read. The worker calls configure() before build.
"""

import math
import re
from pathlib import Path, PureWindowsPath

import numpy as np

MAX_TRIANGLES = 50_000  # mesh()/ref() on an STL: more is a build error, counted before the conversion (R4)
STL_EXT = {".stl"}
STEP_EXT = {".step", ".stp"}
IMPORT_TMP_PREFIX = ".instacad-import-"  # runner.IMPORT_TMP_PREFIX (runner is not imported in the worker helpers)
IDENTITY = {"move": [0.0, 0.0, 0.0], "rotate": [0.0, 0.0, 0.0], "scale": [1.0, 1.0, 1.0]}

_ctx = {"dir": None, "references": {}, "max_triangles": MAX_TRIANGLES}
_cache: dict = {}


class HelperError(Exception):
    """Mapped by the worker to the error code `instacad_code`, not to `build`."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.instacad_code = code


def configure(model_dir, references: dict, max_triangles: int = MAX_TRIANGLES) -> None:
    _ctx.update(dir=Path(model_dir), references=dict(references or {}), max_triangles=max_triangles)
    _cache.clear()


def references() -> dict:
    return _ctx["references"]


def resolve(rel) -> Path:
    """The real path of `rel`, which must be inside <model dir>/imports/ (junctions followed)."""
    base = _ctx["dir"]
    if base is None:
        raise HelperError("build", "instacad.model helpers work only inside build(p) run by InstaCAD")
    if not isinstance(rel, (str, Path)):
        raise HelperError("path", f"a helper path must be a string, got {type(rel).__name__}")
    # 033 R2: read the path the Windows way on every system (both slashes separate), so a model opens the same on
    # Windows, macOS and Linux: a drive, a root or a UNC path is refused everywhere.
    text = str(rel)
    w = PureWindowsPath(text)
    if w.drive or w.root:
        raise HelperError("path", f"{text!r} must be relative to the model folder, inside imports/")
    p = Path(text.replace("\\", "/"))  # one string: on Windows the same path as before (code review 1)
    if any(part.startswith(IMPORT_TMP_PREFIX) for part in p.parts):
        # An import in progress is not in the revision, so a build must not read it (006 review 4).
        raise HelperError("path", f"{str(rel)!r} is a temporary import file")
    folder = base.resolve()
    imports = (folder / "imports").resolve()
    full = (folder / p).resolve()
    if not imports.is_relative_to(folder) or not full.is_relative_to(imports) or full == imports:
        raise HelperError("path", f"{str(rel)!r} must resolve inside {str(folder / 'imports')!r}")
    return full


# ---- STL as numpy triangles ----

def read_stl(path) -> np.ndarray:
    """(T, 3, 3) float64 triangle corners of a binary or ASCII STL."""
    data = Path(path).read_bytes()
    if len(data) >= 84:
        n = int(np.frombuffer(data, "<u4", 1, 80)[0])
        if 84 + 50 * n == len(data):
            rec = np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
            return np.frombuffer(data, rec, n, 84)["v"].astype(np.float64)
    text = data.decode("ascii", errors="replace")
    if not text.lstrip().lower().startswith("solid"):
        raise ValueError("not an STL file")
    nums = re.findall(r"vertex\s+(\S+)\s+(\S+)\s+(\S+)", text)
    v = np.array(nums, dtype=np.float64).reshape(-1, 3, 3)
    if not len(v):
        raise ValueError("the STL has no triangles")
    return v


def stl_triangle_count(path) -> int:
    data = Path(path).read_bytes()
    if len(data) >= 84:
        n = int(np.frombuffer(data, "<u4", 1, 80)[0])
        if 84 + 50 * n == len(data):
            return n
    return len(re.findall(rb"\bendfacet\b", data))


def is_closed(tris: np.ndarray) -> bool:
    """Every edge is shared by exactly two triangles (exact vertex match)."""
    if not len(tris):
        return False
    _, idx = np.unique(tris.reshape(-1, 3), axis=0, return_inverse=True)
    idx = idx.reshape(-1, 3)
    e = np.concatenate([idx[:, [0, 1]], idx[:, [1, 2]], idx[:, [2, 0]]])
    e.sort(axis=1)
    _, counts = np.unique(e, axis=0, return_counts=True)
    return bool(np.all(counts == 2))


def mesh_volume(tris: np.ndarray) -> float:
    return float(abs(np.einsum("ij,ij->i", tris[:, 0], np.cross(tris[:, 1], tris[:, 2])).sum()) / 6)


# ---- placement (the 004 PLACEMENTS meaning) ----

def placement(entry: dict) -> dict:
    return {f: list(entry.get(f, IDENTITY[f])) for f in IDENTITY}


def matrix(c, entry: dict) -> np.ndarray:
    """4x4 of T(c + move) · Rz · Ry · Rx · S · T(−c)."""
    pl = placement(entry)
    rx, ry, rz = (math.radians(a) for a in pl["rotate"])

    def rot(axis, a):
        m = np.eye(4)
        i, j = [(1, 2), (2, 0), (0, 1)][axis]
        m[i, i] = m[j, j] = math.cos(a)
        m[i, j], m[j, i] = -math.sin(a), math.sin(a)
        return m

    t1, t0, s = np.eye(4), np.eye(4), np.diag([*pl["scale"], 1.0])
    t1[:3, 3] = np.asarray(c) + np.asarray(pl["move"])
    t0[:3, 3] = -np.asarray(c)
    return t1 @ rot(2, rz) @ rot(1, ry) @ rot(0, rx) @ s @ t0


def place_shape(shape, c, entry: dict):
    """The same transform on a build123d shape (worker._place uses it for parts)."""
    from build123d import Axis, Vector

    pl = placement(entry)
    cv = Vector(*c)
    s = shape.translate(-cv)
    scale = pl["scale"]
    if scale != [1.0, 1.0, 1.0]:
        # `about` is needed: build123d scales about the shape's location by default, not the origin.
        s = s.scale(scale[0] if len(set(scale)) == 1 else tuple(scale), about=(0, 0, 0))
    for axis, angle in zip((Axis.X, Axis.Y, Axis.Z), pl["rotate"]):
        if angle:
            s = s.rotate(axis, angle)
    return s.translate(cv + Vector(*pl["move"]))


def transform_points(points: np.ndarray, m: np.ndarray) -> np.ndarray:
    return points @ m[:3, :3].T + m[:3, 3]


# ---- helpers for model files ----

def _one(shapes):
    from build123d import Compound

    return shapes[0] if len(shapes) == 1 else Compound(list(shapes))


def _check_ext(path: Path, allowed: set, what: str) -> None:
    if path.suffix.lower() not in allowed:
        raise HelperError("build", f"{path.name}: {what} needs a {' or '.join(sorted(allowed))} file")


def _read_step(path: Path):
    from build123d import import_step

    key = ("step", path)
    if key not in _cache:
        if not path.is_file():
            raise HelperError("build", f"cannot read {path.name}: the file does not exist")
        try:
            solids = import_step(str(path)).solids()
        except Exception as e:
            raise HelperError("build", f"cannot read {path.name}: {type(e).__name__}: {e}") from None
        if not solids:
            raise HelperError("build", f"cannot read {path.name}: no solids in the STEP file")
        _cache[key] = _one(solids)
    return _cache[key]


def _stl_triangles(path: Path) -> np.ndarray:
    key = ("tris", path)
    if key not in _cache:
        if not path.is_file():
            raise HelperError("build", f"cannot read {path.name}: the file does not exist")
        try:
            _cache[key] = read_stl(path)
        except Exception as e:
            raise HelperError("build", f"cannot read {path.name}: {type(e).__name__}: {e}") from None
    return _cache[key]


def _read_mesh(path: Path):
    from build123d import Mesher

    key = ("mesh", path)
    if key not in _cache:
        if not path.is_file():
            raise HelperError("build", f"cannot read {path.name}: the file does not exist")
        n, limit = stl_triangle_count(path), _ctx["max_triangles"]
        if n > limit:
            raise HelperError("build", f"{path.name} has {n} triangles; the limit for a mesh solid is {limit}")
        if not is_closed(_stl_triangles(path)):
            raise HelperError("build", f"{path.name}: the mesh is not closed")
        try:
            shapes = Mesher().read(str(path))
        except Exception as e:
            raise HelperError("build", f"cannot read {path.name}: {type(e).__name__}: {e}") from None
        _cache[key] = _one(shapes)
    return _cache[key]


def step(rel):
    """The solids of a STEP file in imports/: a Solid when there is one, else a Compound."""
    path = resolve(rel)
    _check_ext(path, STEP_EXT, "step()")
    return _read_step(path)


def mesh(rel):
    """A closed STL in imports/ as a Solid."""
    path = resolve(rel)
    _check_ext(path, STL_EXT, "mesh()")
    return _read_mesh(path)


def center(path: Path) -> list:
    """The reference's bbox center before placement: the c of the placement."""
    if path.suffix.lower() in STL_EXT:
        v = _stl_triangles(path).reshape(-1, 3)
        return ((v.min(0) + v.max(0)) / 2).tolist()
    bb = _read_step(path).bounding_box()
    return [(a + b) / 2 for a, b in zip(bb.min, bb.max)]


def entry(name: str) -> dict:
    refs = _ctx["references"]
    if name not in refs:
        raise HelperError("build", f"unknown reference {name!r}; REFERENCES has: {', '.join(refs) or '(none)'}")
    return refs[name]


def ref(name: str):
    """The reference `name` with its placement applied: a Solid when there is one, else a Compound."""
    e = entry(name)
    path = resolve(e["file"])
    shape = _read_mesh(path) if path.suffix.lower() in STL_EXT else _read_step(path)
    return place_shape(shape, center(path), e)


def ref_any(name: str):
    """ref(), but an open STL gives its shell (for measure distances)."""
    from build123d import Mesher

    e = entry(name)
    path = resolve(e["file"])
    if path.suffix.lower() in STL_EXT and not is_closed(_stl_triangles(path)):
        n, limit = stl_triangle_count(path), _ctx["max_triangles"]
        if n > limit:
            raise HelperError("build", f"{path.name} has {n} triangles; the limit for a mesh shape is {limit}")
        return place_shape(_one(Mesher().read(str(path))), center(path), e)
    return ref(name)
