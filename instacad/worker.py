"""Worker process: runs model code and all OCP work. Started by runner.py, one process per call.

Top-level imports stay stdlib-only: the server imports this module to name the spawn target and must
never load build123d or OCP.

Protocol on the duplex pipe: the worker sends "ready" after its imports, receives one request dict,
sends one pickled reply ({"result": ...} or {"error": {...}}) and exits.
"""

import io
import json
import os
import pickle
import re
import sys
import traceback
from pathlib import Path

PART_NAME = re.compile(r"[A-Za-z0-9_-]+")
FAIL_IMPORT_ENV = "INSTACAD_TEST_FAIL_IMPORT"  # test fixture for doctor (R7.a)
EXPORT_EXT = {"stl": "stl", "3mf": "3mf", "step": "step"}
TMP_SUFFIX = ".instacad-tmp"
PARTS_FILE = Path(__file__).with_name("parts.py")  # not imported here: it loads build123d


def _redirect_output(log_path: str) -> None:
    """Send fds 1 and 2 (and the Win32 std handles) to the log file, so native output is caught too."""
    fd = os.open(log_path, os.O_WRONLY | os.O_APPEND | getattr(os, "O_BINARY", 0))
    os.dup2(fd, 1)
    os.dup2(fd, 2)
    os.close(fd)
    if sys.platform == "win32":
        # DLLs with their own CRT write through the Win32 handle, not the CRT fd table.
        import ctypes
        import msvcrt

        k32 = ctypes.windll.kernel32
        k32.SetStdHandle(-11, msvcrt.get_osfhandle(1))
        k32.SetStdHandle(-12, msvcrt.get_osfhandle(2))
    sys.stdout = open(1, "w", encoding="utf-8", errors="replace", buffering=1, closefd=False)
    sys.stderr = open(2, "w", encoding="utf-8", errors="replace", buffering=1, closefd=False)


def _fresh_logging() -> None:
    """031 R3: Python logging as in a fresh interpreter. The spawn child imports the server's main module again, and
    the MCP SDK configures the root logger at INFO there, so build123d's INFO records would fill `log`."""
    import logging

    root = logging.getLogger()
    for h in root.handlers[:]:
        root.removeHandler(h)
    root.setLevel(logging.WARNING)


class _Fail(Exception):
    def __init__(self, code: str, message: str, line: int | None = None):
        self.error = {"code": code, "message": message}
        if line is not None:
            self.error["line"] = line


def _model_line(exc: BaseException, filename: str) -> int | None:
    line = None
    for frame in traceback.extract_tb(exc.__traceback__):
        if frame.filename == filename:
            line = frame.lineno
    return line


def _describe(value) -> str:
    return "None" if value is None else type(value).__name__


def _load_parts(path: str, source: str, params: dict) -> dict:
    """Run the model file and return {name: shape}, validated against the format."""
    from build123d import Shape

    namespace = {"__name__": "__instacad_model__", "__file__": path}
    try:
        exec(compile(source, path, "exec"), namespace)
        build = namespace.get("build")
        if not callable(build):
            raise _Fail("build", "the model has no build(p) function")
        result = build(dict(params))
    except _Fail:
        raise
    except SyntaxError as e:
        raise _Fail("syntax", e.msg, e.lineno) from None
    except Exception as e:
        # A bad argument to a standard part (007) is a params error, not a model bug.
        frames = traceback.extract_tb(e.__traceback__)
        code = "params" if isinstance(e, ValueError) and frames and Path(frames[-1].filename) == PARTS_FILE else "build"
        code = getattr(e, "instacad_code", None) or code  # an instacad.model helper error (006 R4)
        message = str(e) if hasattr(e, "instacad_code") else f"{type(e).__name__}: {e}"
        raise _Fail(code, message, _model_line(e, path)) from None

    if isinstance(result, dict):
        if not result:
            raise _Fail("bad_result", "build returned an empty dict; return a shape or a dict of parts")
        parts = result
    elif isinstance(result, Shape):
        parts = {"main": result}
    else:
        raise _Fail("bad_result", f"build returned {_describe(result)}; return a shape or a dict of parts")

    seen = {}
    for name, shape in parts.items():
        if not isinstance(name, str) or not PART_NAME.fullmatch(name):
            raise _Fail("bad_result", f"part name {name!r} must match [A-Za-z0-9_-]+")
        if name.lower() in seen:  # they would be the same export file on Windows and macOS
            raise _Fail("bad_result", f"part names {seen[name.lower()]!r} and {name!r} differ only by case")
        seen[name.lower()] = name
        if not isinstance(shape, Shape):
            raise _Fail("bad_result", f"part {name!r} is {_describe(shape)}, not a build123d shape")
        solids = shape.solids()
        if not solids:
            raise _Fail("bad_result", f"part {name!r} is a {type(shape).__name__} with no solids")
        if not sum(s.volume for s in solids) > 0:
            raise _Fail("bad_result", f"part {name!r} ({type(shape).__name__}) has zero volume")
    return parts


def _center(shape) -> list:
    bb = shape.bounding_box()
    return [(a + b) / 2 for a, b in zip(bb.min, bb.max)]


def _place(parts: dict, placements: dict) -> tuple[dict, dict]:
    """Apply PLACEMENTS (004): T(c + move) · Rz · Ry · Rx · S · T(−c), with c the part's bbox center from build.
    Returns (placed parts, {name: c}). A per-axis scale goes through a general transform, so a cylinder becomes a
    B-spline surface; an invalid result is reported as valid: false by op_build, not hidden."""
    unknown = [n for n in placements if n not in parts]
    if unknown:
        raise _Fail("part", f"PLACEMENTS has unknown part {unknown[0]!r}; valid names: {', '.join(parts)}")
    from instacad.model import place_shape

    centers = {n: _center(s) for n, s in parts.items()}
    placed = dict(parts)
    for name, entry in placements.items():
        try:
            placed[name] = place_shape(parts[name], centers[name], entry)
        except Exception as e:
            raise _Fail("build", f"cannot apply PLACEMENTS[{name!r}]: {type(e).__name__}: {e}") from None
    return placed, centers


def _pose(parts: dict, joints: dict, values: dict) -> dict:
    """Apply the 005 pose rule F to each placed part (F_C = F_P · J, instacad/joints.py)."""
    import numpy as np
    from build123d import Location
    from OCP.gp import gp_Trsf

    from instacad.joints import pose_matrices

    for name, j in joints.items():
        for f in ("parent", "child"):
            if j[f] not in parts:
                raise _Fail("part", f"JOINTS[{name!r}].{f} is unknown part {j[f]!r}; valid names: {', '.join(parts)}")
    posed = dict(parts)
    for name, F in pose_matrices(list(parts), joints, values).items():
        if np.allclose(F, np.eye(4), rtol=0, atol=1e-12):
            continue
        t = gp_Trsf()
        t.SetValues(*F[0], *F[1], *F[2])
        posed[name] = parts[name].moved(Location(t))  # a location change: the geometry stays exact
    return posed


def _standard_names(parts: dict, lengths: dict | None = None) -> dict:
    """007 R4: {part: catalog name} for parts labelled `std:<name>` (a stepper: `std:<name>:<length>`). Called before
    placements and joints. build123d keeps the label through a cut, so a catalog part must also have the volume and
    area of the catalog part it was made as (within 0.1 %): the servo, or the stepper of the declared length (007
    review 1). A name that is not in the catalog (a bd_warehouse part marked with parts.standard) is label-only.
    lengths: filled with {part: declared stepper length} for the 012 catalog mass."""
    from instacad.parts import LABEL_PREFIX, servo, stepper
    from instacad.parts_catalog import PARTS

    def close(a, b):
        return abs(a - b) <= 1e-3 * abs(b)

    out = {}
    for n, s in parts.items():
        label = getattr(s, "label", "") or ""
        if not label.startswith(LABEL_PREFIX):
            continue
        name, _, length = label[len(LABEL_PREFIX):].partition(":")
        entry = PARTS.get(name)
        if entry is None:
            ok = True
        else:
            try:
                ref = servo(name).shape if entry["kind"] == "servo" else stepper(name, float(length)).shape
            except ValueError:
                ok = False  # a stepper label without a valid declared length
            else:
                ok = close(_volume(s), ref.volume) and close(s.area, ref.area)
        if ok:
            out[n] = name if entry is not None else label[len(LABEL_PREFIX):]
            if lengths is not None and entry is not None and entry["kind"] == "stepper":
                lengths[n] = float(length)
    return out


MASS_NOTES = {
    "upper": "solid, 100 % infill: an upper bound",
    "bought": "bought part without mass_g or material",
    "catalog": "no source for this catalog part",
    "invalid": "the part is not a closed valid solid",
}


def printed_mass(shape, density: float, ps: dict) -> float:
    """020 Assumption 2: shell = min(V, A × w); Vp = shell + f × (V − shell); grams = Vp / 1000 × density."""
    import math

    v, a = _volume(shape), shape.area
    if not math.isfinite(a):
        raise ValueError("area is not finite")
    shell = min(v, a * ps["wall_mm"])
    return (shell + ps["infill_percent"] / 100.0 * (v - shell)) / 1000.0 * density


def part_kind(name: str, standard: dict, info: dict) -> str:
    """012 R3, 030 R1: the PART_INFO kind if given, else bought for a standard part, else printed."""
    return (info.get(name) or {}).get("kind") or ("bought" if name in standard else "printed")


def part_masses(parts: dict, names, standard: dict, lengths: dict, info: dict, default_material: str,
                print_settings: dict | None = None) -> dict:
    """012 R3–R5: per part {kind, label, note, material, mass_g, mass_source, mass_note}, plus mass_total_g and
    mass_unknown over `names`. Masses are computed in full precision; each part's mass_g is rounded to 0.1 g.
    020 R2: also printed_mass_g and printed_mass_note per part, and `used` {part: full-precision mass used}."""
    from instacad.materials import DENSITY
    from instacad.parts_catalog import PARTS, catalog_mass

    rows, raw, used, total, unknown = {}, {}, {}, 0.0, []
    for n in names:
        s, i = parts[n], info.get(n, {})
        kind = part_kind(n, standard, info)
        material = note = None
        grams = catalog_mass(standard[n], lengths.get(n)) if n in standard else None
        if "mass_g" in i:
            mass, source = float(i["mass_g"]), "override"
        elif "material" in i or (grams is None and kind == "printed"):
            material = i.get("material", default_material)
            mass, source = _volume(s) / 1000.0 * DENSITY[material][0], "volume"
            note = MASS_NOTES["upper"] if kind == "printed" else None
        elif grams is not None:
            mass, source = grams, "catalog"
        else:
            mass = source = None
            note = MASS_NOTES["catalog" if standard.get(n) in PARTS else "bought"]
        invalid = not (s.is_valid and s.is_manifold)
        if invalid:
            note = f"{note} ({MASS_NOTES['invalid']})" if note else MASS_NOTES["invalid"]
        printed = printed_note = None
        if source == "volume" and kind == "printed":
            if print_settings is None:
                printed_note = PRINTED_NOTES["unset"]
            else:
                try:
                    printed = printed_mass(s, DENSITY[material][0], print_settings)
                    printed_note = (f"estimate: {print_settings['infill_percent']:g} % infill, "
                                    f"{print_settings['wall_mm']:g} mm walls")
                except Exception:
                    printed_note = PRINTED_NOTES["area"]
                if invalid:
                    printed_note += f" ({MASS_NOTES['invalid']})"
        if mass is None:
            unknown.append(n)
        else:
            total += mass
            raw[n] = mass
            used[n] = mass if printed is None else printed
        rows[n] = {"kind": kind, "label": i.get("label"), "note": i.get("note"), "material": material,
                   "mass_g": None if mass is None else round(mass, 1), "mass_source": source, "mass_note": note,
                   "printed_mass_g": None if printed is None else round(printed, 1), "printed_mass_note": printed_note}
    return {"rows": rows, "raw": raw, "used": used, "mass_total_g": round(total, 1), "mass_unknown": unknown}


PRINTED_NOTES = {"unset": "set infill_percent and wall_mm in .instacad/printer.json",
                 "area": "cannot compute the surface area"}


def mass_center(shape) -> list | None:
    """020 R3: the part's center of mass (uniform density), or None when OCC cannot compute it."""
    import math

    from build123d import CenterOf

    try:
        c = [float(x) for x in shape.center(CenterOf.MASS)]
    except Exception:
        return None
    return c if all(math.isfinite(x) for x in c) else None


def part_inertia(shape, mass: float) -> list:
    """020 R4: the inertia tensor (g·mm²) about the part's own center of mass, in model axes, for this mass spread
    uniformly over the part's volume (matrix_of_inertia is for density 1)."""
    import math

    k = mass / _volume(shape)
    out = [[float(x) * k for x in row] for row in shape.matrix_of_inertia]
    if len(out) != 3 or any(len(row) != 3 or not all(math.isfinite(x) for x in row) for row in out):
        raise ValueError("the inertia tensor is not a finite 3 x 3 matrix")
    return out


def model_totals(names, used: dict, centers: dict, inertias: dict | None = None) -> dict:
    """020 R4: the total mass used, the model center and (with inertias) the tensor about that center, over the
    parts with a known mass used and a center (and an inertia). Full precision in, full precision out."""
    import numpy as np

    names = [n for n in names if n in used and centers.get(n) is not None
             and (inertias is None or inertias.get(n) is not None)]
    m = sum(used[n] for n in names)
    if not names or m <= 0:
        return {"mass": m, "center": None, "inertia": None, "names": names}
    c = sum(used[n] * np.array(centers[n]) for n in names) / m
    out = {"mass": m, "center": c.tolist(), "inertia": None, "names": names}
    if inertias is not None:
        total = np.zeros((3, 3))
        for n in names:
            d = np.array(centers[n]) - c
            total += np.array(inertias[n]) + used[n] * (d @ d * np.eye(3) - np.outer(d, d))
        out["inertia"] = total.tolist()
    return out


def _select(parts: dict, names) -> dict:
    unknown = [n for n in names if n not in parts]
    if unknown:
        raise _Fail("part", f"unknown part {unknown[0]!r}; valid names: {', '.join(parts)}")
    return {n: parts[n] for n in names}


def _bbox(shape) -> dict:
    bb = shape.bounding_box()
    return {"min": list(bb.min), "max": list(bb.max), "size": list(bb.size)}


def _volume(shape) -> float:
    return sum(s.volume for s in shape.solids())


LINEAR_TOL = 0.05  # mm, spec 002 R7
ANGULAR_TOL = 0.2  # rad
FACE_TYPES = {"PLANE": "planar", "CYLINDER": "cylinder", "CONE": "cone", "SPHERE": "sphere", "TORUS": "torus",
              "BSPLINE": "bspline"}
EDGE_TYPES = {"LINE": "line", "CIRCLE": "circle"}


def _r(v) -> list:
    return [round(float(x), 6) + 0.0 for x in v]  # + 0.0 turns -0.0 into 0.0


def _face_hint(face) -> dict:
    from build123d import CenterOf

    kind = FACE_TYPES.get(face.geom_type.name, "other")
    bb = face.bounding_box()
    return {
        "type": kind,
        "center": _r(face.center(CenterOf.MASS)),
        "normal": _r(face.normal_at()) if kind == "planar" else None,
        # build123d gives None for some cylinder faces (a bd_warehouse gear or nut): no radius hint then.
        "radius": float(face.radius) if kind in ("cylinder", "sphere") and face.radius is not None else None,
        "area": float(face.area),
        "size": _r(bb.size),
        "min": _r(bb.min),
    }


def _edge_hint(edge, seam: bool) -> dict:
    from build123d import CenterOf

    kind = EDGE_TYPES.get(edge.geom_type.name, "other")
    return {
        "type": kind,
        "length": float(edge.length),
        "center": _r(edge.center(CenterOf.MASS)),
        "radius": float(edge.radius) if kind == "circle" and edge.radius is not None else None,
        "seam": seam,  # the line where a closed surface meets itself; the viewer does not draw or pick it
    }


def mesh_part(shape, hints: bool = False) -> dict:
    """Per-face tessellation of one part, used by render.py and the viewer (spec 002 R7).

    Each face is triangulated on its own, so every triangle belongs to exactly one face: face_index[t] is the
    index of shape.faces(), and edges[i] is the polyline of shape.edges()[i]. All coordinates are model mm.
    """
    import numpy as np
    from OCP.BRep import BRep_Tool
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    from OCP.GCPnts import GCPnts_TangentialDeflection
    from OCP.TopAbs import TopAbs_Orientation
    from OCP.TopLoc import TopLoc_Location

    tol, ang = LINEAR_TOL, ANGULAR_TOL
    # Absolute deflection in mm. (build123d's Shape.mesh makes the tolerance relative to each edge's size.)
    BRepMesh_IncrementalMesh(shape.wrapped, tol, False, ang, True)

    faces = shape.faces()
    verts, tris, face_index = [], [], []
    offset = 0
    for fi, face in enumerate(faces):
        loc = TopLoc_Location()
        poly = BRep_Tool.Triangulation_s(face.wrapped, loc)
        if poly is None:
            continue
        trsf = loc.Transformation()
        n = poly.NbNodes()
        for i in range(1, n + 1):
            p = poly.Node(i).Transformed(trsf)
            verts.append((p.X(), p.Y(), p.Z()))
        reverse = face.wrapped.Orientation() == TopAbs_Orientation.TopAbs_REVERSED
        for t in poly.Triangles():
            a, b, c = t.Value(1) + offset - 1, t.Value(2) + offset - 1, t.Value(3) + offset - 1
            tris.append((a, c, b) if reverse else (a, b, c))
            face_index.append(fi)
        offset += n

    edge_list = shape.edges()
    edges = []
    for edge in edge_list:
        d = GCPnts_TangentialDeflection(BRepAdaptor_Curve(edge.wrapped), ang, tol)
        pts = [d.Value(i) for i in range(1, d.NbPoints() + 1)]
        edges.append(np.array([(p.X(), p.Y(), p.Z()) for p in pts], dtype=np.float32).reshape(-1, 3))

    out = {
        "tolerance": tol,
        "angular_tolerance": ang,
        "vertices": np.array(verts, dtype=np.float32).reshape(-1, 3),
        "triangles": np.array(tris, dtype=np.uint32).reshape(-1, 3),
        "face_index": np.array(face_index, dtype=np.uint32),
        "edges": edges,
    }
    if hints:
        seams = [e.wrapped for f in faces for e in f.edges() if BRep_Tool.IsClosed_s(e.wrapped, f.wrapped)]
        out["face_hints"] = [_face_hint(f) for f in faces]
        out["edge_hints"] = [_edge_hint(e, any(e.wrapped.IsSame(s) for s in seams)) for e in edge_list]
    return out


REF_DISPLAY_MAX = 2_000_000  # triangles of one STL reference shown in the viewer (006 R5)
_cap = {"bytes": 200 * 1024 * 1024}  # the request's result cap, set in main


def _mesh_bytes(m: dict) -> int:
    return sum(a.nbytes for a in (m["vertices"], m["triangles"])) + sum(e.nbytes for e in m.get("edges", []))


def _bbox_of(v) -> dict:
    lo, hi = v.min(0), v.max(0)
    return {"min": lo.tolist(), "max": hi.tolist(), "size": (hi - lo).tolist()}


def reference_meshes(used: int = 0) -> list:
    """006 R5: per reference its display mesh with the placement applied, or an error for that reference only.
    STL: the triangles as they are (up to REF_DISPLAY_MAX and within the result cap); STEP: tessellated (002 R7)."""
    import numpy as np

    from instacad import model

    out = []
    budget = _cap["bytes"] * 0.9 - used
    for name, e in model.references().items():
        r = {"name": name, "file": e["file"], "placement": model.placement(e)}
        try:
            path = model.resolve(e["file"])
            r["center"] = model.center(path)  # the c of the placement: the viewer's gizmo pivots there (R7)
            if path.suffix.lower() in model.STL_EXT:
                tris = model._stl_triangles(path)
                n = len(tris)
                cost = n * 48  # float32 corners + uint32 indices
                if n > REF_DISPLAY_MAX or cost > budget:
                    limit = min(REF_DISPLAY_MAX, int(max(budget, 0) // 48))
                    raise _Fail("too_large", f"{path.name} has {n} triangles; the viewer limit is {limit}")
                pts = model.transform_points(tris.reshape(-1, 3), model.matrix(model.center(path), e))
                mesh = {"vertices": pts.astype(np.float32), "triangles": np.arange(3 * n, dtype=np.uint32).reshape(-1, 3)}
                r.update(kind="stl", triangles=n, closed=model.is_closed(tris))
            else:
                shape = model.ref(name)
                m = mesh_part(shape)
                cost = _mesh_bytes(m)
                if cost > budget:
                    raise _Fail("too_large", f"{path.name}: the tessellation is {cost} bytes, over the result cap")
                mesh = {"vertices": m["vertices"], "triangles": m["triangles"]}
                r.update(kind="step", triangles=len(m["triangles"]),
                         closed=all(sd.is_manifold for sd in shape.solids()))
            budget -= cost
            r["bbox"] = _bbox_of(mesh["vertices"])
            r["mesh"] = mesh
        except _Fail as f:
            r["error"] = f.error
        except Exception as ex:
            r["error"] = {"code": getattr(ex, "instacad_code", "build"), "message": str(ex)}
        out.append(r)
    return out


def closed_hint(shape) -> dict | None:
    """031 R5: where a part is not closed. Counts the edges with one face (open) and with more than two (shared), as
    build123d's is_manifold sees them, and the box around those edges. None if none is found or the scan fails."""
    if getattr(shape, "wrapped", None) is None:  # no OCC topology to scan (and no CAD import for it)
        return None
    try:
        from build123d import Edge
        from build123d.topology import shape_core as sc

        open_edges = shared = 0
        lo, hi = [float("inf")] * 3, [float("-inf")] * 3
        for top in sc.get_top_level_topods_shapes(shape.wrapped):
            m = sc.IndexedDataMap_TopoDS_Shape_List_TopoDS_Shape_TopTools_ShapeMapHasher()
            sc.TopExp.MapShapesAndAncestors_s(top, sc.ta.TopAbs_EDGE, sc.ta.TopAbs_FACE, m)
            for i in range(1, m.Extent() + 1):
                faces = m.FindFromIndex(i).Extent()
                if faces == 2:
                    continue
                edge = sc.TopoDS.Edge(m.FindKey(i))
                v0, v1 = sc.TopoDS_Vertex(), sc.TopoDS_Vertex()
                sc.TopExp.Vertices_s(edge, v0, v1)
                if v0.IsNull() and v1.IsNull() and v0.IsSame(v1):
                    continue  # degenerate, as is_manifold skips it
                if faces == 1:
                    open_edges += 1
                elif faces > 2:
                    shared += 1
                else:
                    continue  # an edge with no face (a loose wire) is not a hole in a surface
                bb = Edge(edge).bounding_box()
                lo = [min(a, b) for a, b in zip(lo, bb.min)]
                hi = [max(a, b) for a, b in zip(hi, bb.max)]
        if not open_edges + shared:
            return None
        return {"open_edges": open_edges, "shared_edges": shared,
                "near": {"min": _round_vec(lo, 2), "max": _round_vec(hi, 2)}}
    except Exception:
        return None  # R5.c: the check goes on with today's sentence


def _xyz(v) -> str:
    return "(" + ", ".join(f"{x:g}" for x in v) + ")"


def closed_text(name: str, hint: dict | None) -> str:
    """031 R5: one sentence for a part that is not closed; today's sentence when there is no hint."""
    if not hint:
        return f"{name} is not closed (it has holes in its surface)"
    what = []
    if hint["open_edges"]:
        what.append(f"{hint['open_edges']} open edge(s): the surface has a hole there")
    if hint["shared_edges"]:
        what.append(f"{hint['shared_edges']} edge(s) shared by more than two faces: shapes meet only along a line or "
                    "at a point there; make them overlap into one volume, or leave a gap")
    near = hint["near"]
    return f"{name} is not closed, near {_xyz(near['min'])} to {_xyz(near['max'])} mm: {'; '.join(what)}"


def op_build(parts: dict, args: dict) -> dict:
    out = {"parts": []}
    for n, s in parts.items():
        row = {"name": n, "bbox": _bbox(s), "volume": _volume(s), "solids": len(s.solids()),
               "valid": s.is_valid, "closed": s.is_manifold}
        if not row["closed"]:
            hint = closed_hint(s)
            if hint:
                row["not_closed"] = hint
        out["parts"].append(row)
    if args.get("mesh"):
        # For the viewer: the meshes of this same build, so the server never builds twice (001 review, 9).
        out["meshes"] = [mesh_part(s, hints=True) for s in parts.values()]
        used = sum(_mesh_bytes(m) for m in out["meshes"])
        out["references"] = reference_meshes(used)
        used += sum(_mesh_bytes(r["mesh"]) for r in out["references"] if r.get("mesh"))
        out["interference"] = scene_interference(parts, used)  # 021 R4: scene builds only
    return out


def _measure_reference(name: str) -> dict:
    """006 R5: bbox, and the volume only when the mesh is closed."""
    from instacad import model

    e = model.entry(name)
    path = model.resolve(e["file"])
    if path.suffix.lower() in model.STL_EXT:
        tris = model._stl_triangles(path)
        v = model.transform_points(tris.reshape(-1, 3), model.matrix(model.center(path), e))
        closed = model.is_closed(tris)
        bbox = _bbox_of(v)
        volume = model.mesh_volume(v.reshape(-1, 3, 3)) if closed else None
    else:
        shape = model.ref(name)
        closed = all(sd.is_manifold for sd in shape.solids())
        bbox, volume = _bbox(shape), (_volume(shape) if closed else None)
    return {"name": name, "reference": True, "bbox": bbox, "volume": volume, "closed": closed}


def op_measure(parts: dict, args: dict) -> dict:
    from instacad import model

    refs = model.references()
    names = [args["part"]] if args.get("part") else list(parts)
    if args.get("other_part"):
        names.append(args["other_part"])
    unknown = [n for n in names if n not in parts and n not in refs]
    if unknown:
        valid = ", ".join([*parts, *(f"{r} (reference)" for r in refs)])
        raise _Fail("part", f"unknown part {unknown[0]!r}; valid names: {valid}")
    out = {"parts": [
        _measure_reference(n) if n not in parts else
        {"name": n, "bbox": _bbox(parts[n]), "volume": _volume(parts[n]), "area": parts[n].area,
         "center_of_mass": mass_center(parts[n])}
        for n in dict.fromkeys(names)
    ]}
    if args.get("other_part"):
        def shape(n):
            return parts[n] if n in parts else model.ref_any(n)
        out["distance"] = shape(args["part"]).distance_to(shape(args["other_part"]))
    return out


def op_inspect(parts: dict, args: dict) -> dict:
    import build123d

    scope = {k: v for k, v in vars(build123d).items() if not k.startswith("_")}
    scope["parts"] = parts
    try:
        value = eval(args["expr"], scope)
    except Exception as e:
        raise _Fail("inspect", f"{type(e).__name__}: {e}") from None
    try:
        return {"value": json.loads(json.dumps(value, allow_nan=False)), "repr": False}
    except (TypeError, ValueError):
        return {"value": repr(value), "repr": True}


def write_all(writes: list) -> None:
    """writes: [(final path, write(tmp_path))]. Write every file to `<final>.instacad-tmp`, then rename them all,
    so a failure in any file publishes none. The runner deletes leftover temp files if the worker dies."""
    temps = []
    try:
        for final, write in writes:
            tmp = final + TMP_SUFFIX
            temps.append(tmp)
            if write(tmp) is False:
                raise RuntimeError(f"the exporter reported failure for {final!r}")
        for (final, _), tmp in zip(writes, temps):
            os.replace(tmp, final)
    finally:
        for tmp in temps:
            if os.path.isfile(tmp):
                os.unlink(tmp)


def op_export(parts: dict, args: dict) -> dict:
    from build123d import Mesher, Unit, export_step, export_stl

    fmt = args["format"]
    selected = _select(parts, [args["part"]]) if args.get("part") else parts
    os.makedirs(args["out_dir"], exist_ok=True)

    def writer(shape):
        def write(tmp):
            if fmt == "stl":
                return export_stl(shape, tmp)
            if fmt == "step":
                return export_step(shape, tmp)
            mesher = Mesher(unit=Unit.MM)  # Mesher.write insists on a .3mf name, so write the bytes ourselves
            mesher.add_shape(shape)
            buf = io.BytesIO()
            mesher.write_stream(buf, "3mf")
            with open(tmp, "wb") as f:
                f.write(buf.getvalue())
        return write

    writes = [(os.path.abspath(os.path.join(args["out_dir"], f"{args['stem']}_{name}.{EXPORT_EXT[fmt]}")),
               writer(shape)) for name, shape in selected.items()]
    try:
        write_all(writes)
    except Exception as e:
        raise _Fail("export", f"export to {args['out_dir']!r} failed: {type(e).__name__}: {e}") from None
    return {"paths": [final for final, _ in writes]}


EXPLODE_K = 1.5  # 014 R2, as in the viewer


def explode_offsets(parts: dict, t: float) -> dict:
    """014 R2/R7: {part: [dx, dy, dz]} = t * 1.5 * (part bbox center - center of all parts' bbox); 0 within 0.5 mm."""
    boxes = {n: (list(bb.min), list(bb.max)) for n, bb in ((n, s.bounding_box()) for n, s in parts.items())}
    lo = [min(b[0][i] for b in boxes.values()) for i in range(3)]
    hi = [max(b[1][i] for b in boxes.values()) for i in range(3)]
    c = [(a + b) / 2 for a, b in zip(lo, hi)]
    out = {}
    for n, b in boxes.items():
        d = [(b[0][i] + b[1][i]) / 2 - c[i] for i in range(3)]
        far = t > 0 and sum(x * x for x in d) >= 0.25
        out[n] = [x * t * EXPLODE_K if far else 0.0 for x in d]
    return out


def op_render(parts: dict, args: dict) -> dict:
    from build123d import Location

    from instacad import render

    # 014 R7: the offsets come from all parts, before the `parts` filter, so the filter does not move the center.
    explode = args.get("explode") or 0
    offsets = explode_offsets(parts, explode / 100.0)
    if explode:
        parts = {n: s.moved(Location(tuple(offsets[n]))) if any(offsets[n]) else s for n, s in parts.items()}
    names = list(parts)
    selected = _select(parts, args.get("parts") or names)
    transparent, highlight = _render_modifiers(parts, selected, args)
    meshes = [(n, names.index(n), mesh_part(s)) for n, s in selected.items()]
    refs = [r["mesh"] for r in reference_meshes(sum(_mesh_bytes(m) for _, _, m in meshes)) if "mesh" in r]
    size = tuple(args.get("size", (800, 600)))
    style = args.get("style") or "shaded"
    views = args.get("views")
    try:
        shots = [render.render(meshes, view=v, size=size, references=refs, transparent=transparent,
                               highlight=highlight, style=style) for v in (views or [args.get("view", "iso")])]
    except render.RenderError as e:
        raise _Fail("params", str(e)) from None
    if views is None:
        png, info = shots[0]
        return {"png": png, **info, "explode": explode, "explode_offsets": offsets}
    # 019 R3: common fields once, then one object per image.
    per_view = ("view", "mm_per_px", "scale_bar", "legend_box", "camera")
    return {"pngs": [png for png, _ in shots], "size": list(size), "parts": shots[0][1]["parts"],
            "explode": explode, "explode_offsets": offsets,
            "views": [{k: info[k] for k in per_view} for _, info in shots]}


def _render_modifiers(parts: dict, selected: dict, args: dict):
    """019 R7: names must be built parts (`part`) that the image shows (`params`); faces index shape.faces()."""
    transparent = list(args.get("transparent") or [])
    items = args.get("highlight") or []
    highlight = {}
    for item in items:
        name = item if isinstance(item, str) else item["part"]
        if name not in parts:
            raise _Fail("part", f"unknown part {name!r} in highlight; valid names: {', '.join(parts)}")
        if not isinstance(item, str):
            count = len(parts[name].faces())
            if not 0 <= item["face"] < count:
                raise _Fail("params", f"part {name!r} has faces 0 to {count - 1}, got face {item['face']}")
    for item in items:  # a whole part wins over its faces, in any order
        name = item if isinstance(item, str) else item["part"]
        if isinstance(item, str):
            highlight[name] = None
        elif highlight.get(name, set()) is not None:
            highlight.setdefault(name, set()).add(item["face"])
    for name in transparent:
        if name not in parts:
            raise _Fail("part", f"unknown part {name!r} in transparent; valid names: {', '.join(parts)}")
    for name in [*transparent, *highlight]:
        if name not in selected:
            raise _Fail("params", f"part {name!r} is not shown: add it to parts")
    both = set(transparent) & set(highlight)
    if both:
        raise _Fail("params", f"part {sorted(both)[0]!r} is both transparent and highlighted")
    return transparent, highlight


def op_doctor(_parts, args: dict) -> dict:
    from importlib.metadata import version

    from build123d import Box

    return {
        "build123d": version("build123d"),
        "ocp": version("cadquery-ocp-novtk"),
        "lib3mf": version("lib3mf"),
        "box_volume": Box(10, 10, 10).volume,
    }


def op_probe(_parts, args: dict) -> dict:
    """006 R2 step 2: read and check an import file."""
    from instacad import model

    path = Path(args["file"])
    ext = path.suffix.lower()
    try:
        if ext in model.STL_EXT:
            tris = model.read_stl(path)
            return {"format": "stl", "triangles": len(tris), "closed": model.is_closed(tris),
                    "bbox": _bbox_of(tris.reshape(-1, 3))}
        from build123d import import_step

        solids = import_step(str(path)).solids()
    except Exception as e:
        raise _Fail("build", f"cannot read the {ext[1:].upper()} file: {type(e).__name__}: {e}") from None
    if not solids:
        raise _Fail("build", "cannot read the STEP file: it has no solids")
    return {"format": "step", "solids": len(solids), "closed": all(sd.is_manifold for sd in solids),
            "bbox": _bbox(model._one(solids))}


# ---- 008: print checks and the slicer 3MF ----

def _bed_text(bed) -> str:
    return " × ".join(f"{b:g}" for b in bed) + " mm"


def check_parts(parts: dict, standard: dict, bed, info: dict | None = None) -> dict:
    """008 R1: per part printed, valid, closed, solids, size, volume, fits_bed; overall ok and messages. `parts` are in
    the zero pose (placements, no joints). Bought parts (030 R1: part_kind) are listed and skipped; a standard part
    also carries its catalog name."""
    from instacad.printing import fits_bed

    rows, messages = [], []
    for n, s in parts.items():
        printed = part_kind(n, standard, info or {}) == "printed"
        size = list(s.bounding_box().size)
        row = {"name": n, "printed": printed, "valid": bool(s.is_valid), "closed": bool(s.is_manifold),
               "solids": len(s.solids()), "size": size, "volume": _volume(s), "fits_bed": fits_bed(size, bed)}
        if printed:
            if not row["valid"]:
                messages.append(f"{n} is not a valid solid")
            if not row["closed"]:
                hint = closed_hint(s)
                if hint:
                    row["not_closed"] = hint
                messages.append(closed_text(n, hint))
            if row["fits_bed"] == "no":
                messages.append(f"{n} ({_bed_text(size)}) does not fit the {_bed_text(bed)} bed in any orientation")
            elif row["fits_bed"] == "rotated":
                messages.append(f"{n} fits the bed only when rotated")
        elif n in standard:
            row["standard"] = standard[n]
        rows.append(row)
    printed = [r for r in rows if r["printed"]]
    ok = all(r["valid"] and r["closed"] and r["fits_bed"] in ("yes", "rotated") for r in printed)
    out = {"bed": list(bed), "parts": rows, "ok": ok, "messages": messages}
    if not printed:
        out["message"] = "nothing to print"
    return out


def op_check(parts: dict, args: dict) -> dict:
    zero = args["_zero"]
    if args.get("part"):
        _select(zero, [args["part"]])
        zero = {args["part"]: zero[args["part"]]}
    return {"checks": check_parts(zero, args["_standard"], args["bed"], args["_part_info"])}


def op_slicer(parts: dict, args: dict) -> dict:
    """008 R2: check, then one 3MF with one object per printed part in the zero pose, lowest point at Z = 0."""
    from build123d import Compound, Mesher, Unit

    standard, zero, info = args["_standard"], args["_zero"], args["_part_info"]
    names = args.get("parts")
    if names:
        _select(zero, names)
        bought = [n for n in names if part_kind(n, standard, info) == "bought"]
        if bought:
            n = bought[0]
            what = f"a standard part ({standard[n]})" if n in standard else "marked bought in PART_INFO"
            raise _Fail("params", f"{n!r} is {what}; it is bought, not printed")
    else:
        names = [n for n in zero if part_kind(n, standard, info) == "printed"]
    if not names:
        raise _Fail("params", "nothing to print: every part is bought")
    checks = check_parts({n: zero[n] for n in names}, standard, args["bed"], info)

    def write(tmp):
        mesher = Mesher(unit=Unit.MM)
        for n in names:
            s = zero[n]
            s = s.translate((0, 0, -s.bounding_box().min.Z))
            # One object per part: a labelled Compound without children is meshed as one object.
            obj = Compound(s.wrapped) if isinstance(s, Compound) else s
            obj.label = n
            mesher.add_shape(obj)
        buf = io.BytesIO()
        mesher.write_stream(buf, "3mf")
        with open(tmp, "wb") as f:
            f.write(buf.getvalue())

    final = os.path.abspath(os.path.join(args["out_dir"], f"{args['stem']}.3mf"))
    try:
        os.makedirs(args["out_dir"], exist_ok=True)  # a file named exports is an export error (008 review 7)
        write_all([(final, write)])
    except Exception as e:
        raise _Fail("export", f"export to {final!r} failed: {type(e).__name__}: {e}") from None
    return {"path": final, "objects": names, "checks": checks}


def _round_vec(v, d: int):
    return None if v is None else [round(x, d) + 0.0 for x in v]  # + 0.0 turns -0.0 into 0.0


def op_mass_properties(parts: dict, args: dict) -> dict:
    """020 R4: per selected part its masses, center and inertia (g·mm², about its own center, model axes); the
    totals over the parts with a known mass used and a computed center and inertia."""
    from instacad import model

    refs = model.references()
    names = args.get("parts") or list(parts)
    for n in names:
        if n in refs and n not in parts:
            raise _Fail("part", f"{n!r} is a reference; references have no mass")
    _select(parts, names)
    masses = part_masses(parts, names, args["_standard"], args["_lengths"], args["_part_info"],
                         args["_default_material"], args["_print_settings"])
    rows, centers, inertias, left_out = [], {}, {}, []
    for n in names:
        s, r, used = parts[n], masses["rows"][n], masses["used"].get(n)
        center = inertia = error = None
        try:
            center = mass_center(s)
            if center is None:
                raise ValueError("no finite center of mass")
            if used is not None:
                inertia = part_inertia(s, used)
        except Exception as e:
            error, inertia = f"{type(e).__name__}: {e}", None
        centers[n], inertias[n] = center, inertia
        if used is None:
            left_out.append({"name": n, "reason": "unknown mass"})
        elif error is not None:
            left_out.append({"name": n, "reason": f"cannot compute center or inertia: {error}"})
        source = None if used is None else "printed" if r["printed_mass_g"] is not None else r["mass_source"]
        rows.append({"name": n, "kind": r["kind"], "valid": bool(s.is_valid), "closed": bool(s.is_manifold),
                     "mass_g": r["mass_g"], "mass_note": r["mass_note"], "printed_mass_g": r["printed_mass_g"],
                     "printed_mass_note": r["printed_mass_note"],
                     "mass_used_g": None if used is None else round(used, 1), "mass_used_source": source,
                     "center_of_mass": _round_vec(center, 2),
                     "inertia_g_mm2": None if inertia is None else [_round_vec(row, 1) for row in inertia]})
    t = model_totals(names, masses["used"], centers, inertias)
    return {"parts": rows, "mass_used_total_g": round(t["mass"], 1),
            "mass_total_g": round(sum(masses["raw"][n] for n in t["names"]), 1),
            "center_of_mass": _round_vec(t["center"], 2),
            "inertia_g_mm2": None if t["inertia"] is None else [_round_vec(row, 1) for row in t["inertia"]],
            "left_out": left_out, "print_settings": args["_print_settings"]}


MIN_SHARED_MM3 = 0.001  # spec 021 R2: more shared volume than this is an interference
BOX_TOL = 0.001  # mm: bounding boxes this close are a candidate pair (touching boxes count)
MAX_SCENE_PAIRS = 200  # 021 R5: more candidate pairs and the scene check does not run
SCENE_SECONDS = 5.0  # 021 R5: no new boolean starts this long after the first one (scene only)
SCENE_MESH_BYTES = 5_000_000  # 021 R5: the most bytes of shared-volume meshes in one scene


def _boxes_meet(a, b) -> bool:
    return all(lo_a - BOX_TOL <= hi_b and lo_b - BOX_TOL <= hi_a
               for lo_a, hi_a, lo_b, hi_b in zip(a.min, a.max, b.min, b.max))


def shared_shape(a, b):
    """021 R2: (the shape a and b share, its volume, its box), or (None, 0.0, None). Every solid of every item of
    a.intersect(b); more than one solid is fused first, so overlapping solids are not counted twice. The box is
    {min, max, size} in mm, rounded to 0.001. Raises on any failure, also a value that is not finite."""
    import math

    common = a.intersect(b)
    items = [] if common is None else common if isinstance(common, (list, tuple)) else [common]
    solids = [s for item in items for s in item.solids()]
    if not solids:
        return None, 0.0, None
    shape = solids[0] if len(solids) == 1 else solids[0].fuse(*solids[1:])
    volume = sum(s.volume for s in shape.solids())
    if not math.isfinite(volume):
        raise ValueError(f"the shared volume is {volume}")
    bb = shape.bounding_box()
    box = {k: [float(v) for v in getattr(bb, k)] for k in ("min", "max", "size")}
    if not all(math.isfinite(v) for vs in box.values() for v in vs):
        raise ValueError("the shared bounding box is not finite")
    return shape, volume, {k: _round_vec(vs, 3) for k, vs in box.items()}


def _by_volume(found: list, index: dict) -> list:
    """021 R2: largest first; volumes that differ by less than 1e-6 mm³ (to the first of their group) keep the model
    order of a, then of b (code review 5: not a rounding, which splits two close volumes at a rounding edge)."""
    ranked = sorted(found, key=lambda f: -f[0])
    out, group = [], []
    for f in ranked:
        if group and group[0][0] - f[0] >= 1e-6:
            out += sorted(group, key=lambda g: (index[g[1]], index[g[2]]))
            group = []
        group.append(f)
    return out + sorted(group, key=lambda g: (index[g[1]], index[g[2]]))


def interference(parts: dict, names=None, scene: bool = False) -> tuple[dict, list]:
    """021 R2, R3, R5: the interferences among `parts` (posed), largest first, and their shared shapes (same order).
    names: only pairs with at least one of these parts. scene: apply the R5 pair and time limits."""
    import time

    order = list(parts)
    index = {n: i for i, n in enumerate(order)}
    boxes = {}

    def box(n):
        if n not in boxes:
            boxes[n] = parts[n].bounding_box()
        return boxes[n]

    # Count the pairs in scope and keep only the candidates (code review 7: no list of every pair).
    total, candidates = 0, []
    for i, a in enumerate(order):
        for b in order[i + 1:]:
            if names is not None and a not in names and b not in names:
                continue
            total += 1
            if _boxes_meet(box(a), box(b)):
                candidates.append((a, b))
    if scene and len(candidates) > MAX_SCENE_PAIRS:
        return {"skipped": f"{len(candidates)} part pairs to test; ask the agent to run check_interference"}, []
    found, failed, start = [], [], None
    for a, b in candidates:
        if scene:
            if start is None:
                start = time.monotonic()
            elif time.monotonic() - start > SCENE_SECONDS:
                failed.append({"parts": [a, b], "message": "not checked: time limit"})
                continue
        try:
            shape, volume, bbox = shared_shape(parts[a], parts[b])
        except Exception as e:
            failed.append({"parts": [a, b], "message": f"{type(e).__name__}: {e}"})
            continue
        if volume > MIN_SHARED_MM3:
            found.append((volume, a, b, shape, bbox))
    found = _by_volume(found, index)
    pairs = [{"parts": [a, b], "volume_mm3": round(volume, 3), "bbox": bbox} for volume, a, b, _, bbox in found]
    in_pairs = {n for pair in candidates for n in pair}
    warnings = []
    for n in order:
        if n in in_pairs and not (parts[n].is_valid and parts[n].is_manifold):
            w = f"{n} is not a valid closed solid: its shared volumes may be wrong"
            hint = None if parts[n].is_manifold else closed_hint(parts[n])
            warnings.append(w + (f". {closed_text(n, hint)}" if hint else ""))
    return {"pairs": pairs, "pairs_total": total, "pairs_tested": len(candidates), "failed": failed,
            "part_warnings": warnings}, [f[3] for f in found]


def scene_interference(parts: dict, used: int) -> dict:
    """021 R4, R5: the check for the scene, each pair with a display mesh of its shared shape or a mesh_note."""
    out, shapes = interference(parts, scene=True)
    budget = min(SCENE_MESH_BYTES, _cap["bytes"] * 0.9 - used)
    over = False
    for pair, shape in zip(out.get("pairs", []), shapes):
        pair["mesh"], pair["mesh_note"] = None, None
        if over:
            pair["mesh_note"] = "mesh over the size limit"
            continue
        try:
            m = mesh_part(shape)
            mesh = {"vertices": m["vertices"], "triangles": m["triangles"]}
        except Exception as e:
            pair["mesh_note"] = f"{type(e).__name__}: {e}"
            continue
        cost = _mesh_bytes(mesh)
        if cost > budget:
            over = True
            pair["mesh_note"] = "mesh over the size limit"
            continue
        budget -= cost
        pair["mesh"] = mesh
    return out


def _drop_overlap_meshes(reply: dict) -> bool:
    """021 R5: a scene reply over the result cap loses its shared-volume meshes first. True if one was dropped."""
    pairs = ((reply.get("result") or {}).get("interference") or {}).get("pairs") or []
    dropped = False
    for pair in pairs:
        if pair.get("mesh") is not None:
            pair["mesh"], pair["mesh_note"], dropped = None, "mesh over the size limit", True
    return dropped


def op_check_interference(parts: dict, args: dict) -> dict:
    """021 R1: the interference check of the posed parts; `parts` arg: only pairs with at least one of them."""
    from instacad import model

    names = args.get("parts")
    if names is not None:
        refs = model.references()
        for n in names:
            if n in refs and n not in parts:
                raise _Fail("part", f"{n!r} is a reference; references are not checked")
        _select(parts, names)
    return interference(parts, names)[0]


def op_check_all(parts: dict, args: dict) -> dict:
    """031 R6: the print checks (zero pose) and the overlap check (posed parts) from one model load."""
    overlaps = op_check_interference(parts, args)
    return {"print": check_parts(args["_zero"], args["_standard"], args["bed"], args["_part_info"]),
            "overlaps": overlaps}


NO_MODEL = {"doctor", "probe"}
OPERATIONS = {"probe": op_probe, "check": op_check, "slicer": op_slicer, "build": op_build, "measure": op_measure, "inspect": op_inspect, "export": op_export,
              "render": op_render, "doctor": op_doctor, "mass_properties": op_mass_properties,
              "check_interference": op_check_interference, "check_all": op_check_all}


def main(conn, log_path: str) -> None:
    """Spawn target: import, say "ready", serve one request."""
    _redirect_output(log_path)
    _fresh_logging()
    import_error = None
    try:
        if os.environ.get(FAIL_IMPORT_ENV):
            raise ImportError(f"forced by {FAIL_IMPORT_ENV}")
        import build123d  # noqa: F401  (the slow part, done before the request arrives)
    except Exception as e:
        import_error = f"{type(e).__name__}: {e}"
    conn.send("ready")
    try:
        request = conn.recv()
    except EOFError:  # the server went away or closed the spare
        return

    try:
        op = OPERATIONS.get(request["op"])
        if op is None:
            raise _Fail("build", f"unknown operation {request['op']!r}")
        if import_error:
            if request["op"] != "doctor":
                raise _Fail("build", f"cannot import build123d ({import_error}); run doctor")
            reply = {"result": {"import_error": import_error}}
        else:
            parts = centers = None
            standard = {}
            _cap["bytes"] = request["max_result_bytes"]
            if request["op"] not in NO_MODEL:
                from instacad import model

                model.configure(Path(request["path"]).parent, request.get("references") or {})
                parts = _load_parts(request["path"], request["source"], request["params"])
                clash = [n for n in model.references() if n in parts]
                if clash:
                    raise _Fail("part", f"reference {clash[0]!r} has the name of a part; rename one of them")
                bad = [n for n in request.get("part_info") or {} if n not in parts]
                if bad:
                    raise _Fail("part", f"PART_INFO names unknown part {bad[0]!r}; valid names: {', '.join(parts)}")
                lengths = {}
                standard = _standard_names(parts, lengths)  # before placements and joints make new shapes
                # Every operation sees the placed parts (004 R6).
                parts, centers = _place(parts, request.get("placements") or {})
                zero = parts  # 008: the print checks use the zero pose (placements, no joints)
                # Then the joint pose (005 R2): every operation sees the posed parts.
                if request.get("joints"):
                    parts = _pose(parts, request["joints"], request.get("joint_values") or {})
            args = dict(request.get("args") or {})
            if request["op"] not in NO_MODEL:
                args.update(_zero=zero, _standard=standard, _lengths=lengths,
                            _part_info=request.get("part_info") or {},
                            _default_material=request.get("default_material") or "PLA",
                            _print_settings=request.get("print_settings"))
            result = op(parts, args)
            if request["op"] == "build" and args.get("bed"):
                # 008 R5: the checks of this same build travel with the scene.
                result["checks"] = check_parts(zero, standard, args["bed"], args["_part_info"])
                result["checks"]["warnings"] = args.get("printer_warnings") or []
            if request["op"] == "build":
                result["centers"] = centers
                for p in result["parts"]:
                    if p["name"] in standard:
                        p["standard"] = standard[p["name"]]
            if request["op"] in ("build", "measure"):
                # 012 R5: kind, label, note, material and mass per part (not per reference), and the totals.
                names = [p["name"] for p in result["parts"] if p["name"] in parts]
                masses = part_masses(parts, names, standard, lengths, request.get("part_info") or {},
                                     request.get("default_material") or "PLA", request.get("print_settings"))
                for p in result["parts"]:
                    p.update(masses["rows"].get(p["name"], {}))
                result["mass_total_g"] = masses["mass_total_g"]
                result["mass_unknown"] = masses["mass_unknown"]
                if request["op"] == "build":  # 013 R1, R4: the BOM of this build, from full-precision masses
                    from instacad import bom

                    result["bom"] = bom.lines(result["parts"], masses["raw"])
                    # 020 R3: per part its center; for the scene the full-precision mass used and the totals.
                    centers = {n: mass_center(parts[n]) for n in names}
                    for p in result["parts"]:
                        if p["name"] in centers:
                            p["center_of_mass"] = centers[p["name"]]
                    t = model_totals(names, masses["used"], centers)
                    result["_mass_used"] = masses["used"]
                    result["mass_used_total_g"] = round(t["mass"], 1)
                    result["model_center_of_mass"] = t["center"]
                    result["print_settings"] = request.get("print_settings")
            reply = {"result": result}
    except _Fail as f:
        reply = {"error": f.error}
    except Exception as e:  # a bug in the operation itself, not the model
        reply = {"error": {"code": "build", "message": f"{type(e).__name__}: {e}"}}
    sys.stdout.flush()
    sys.stderr.flush()

    data = pickle.dumps(reply, protocol=pickle.HIGHEST_PROTOCOL)
    if len(data) > request["max_result_bytes"] and _drop_overlap_meshes(reply):
        data = pickle.dumps(reply, protocol=pickle.HIGHEST_PROTOCOL)  # 021 R5: the build is kept, not the meshes
    if len(data) > request["max_result_bytes"]:
        data = pickle.dumps({"error": {"code": "too_large", "message":
                                       f"result is {len(data)} bytes; the limit is {request['max_result_bytes']}"}})
    conn.send_bytes(data)
    conn.close()
