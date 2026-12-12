"""InstaCAD MCP server (stdio). Thin async tools over runner.Runner; all CAD work runs in worker processes."""

import base64
import inspect as pyinspect  # the module; `inspect` is also a tool below
import json
import math
import os
import re
import secrets
import shutil
import sys
from contextlib import asynccontextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import Annotated, Any

import anyio
from mcp.server.mcpserver import Context, MCPServer
from mcp.types import CallToolResult, ImageContent, TextContent, ToolAnnotations
from pydantic import Field

from instacad import bom as bom_mod
from instacad import doctor as doctor_mod
from instacad import history as hist
from instacad import joints as joints_mod
from instacad import printing
from instacad import viewer_server as viewer
from instacad.render import STYLES, VIEWS
from instacad.params import (ModelError, parse_model, rewrite_joint_values, rewrite_params, rewrite_placements,
                             rewrite_references)
from instacad.worker import closed_text  # no CAD import at module level
from instacad.runner import (DEFAULT_MAX_RESULT_BYTES, DEFAULT_TIMEOUT, IMPORT_TMP_PREFIX, Runner, check_timeout,
                             file_revision)

# Tests set a small cap to reach `too_large` without building 200 MB.
runner = Runner(int(os.environ.get("INSTACAD_MAX_RESULT_BYTES", DEFAULT_MAX_RESULT_BYTES)))

@asynccontextmanager
async def lifespan(_server):
    # Start the spare only once stdio_server() has pointed fd 0 at NUL. A child started earlier inherits the
    # stdin pipe, and on Windows its start-up blocks while the server has a read pending on that pipe.
    runner.start_spare()
    try:
        yield None
    finally:
        runner.close()


mcp = MCPServer(
    "instacad",
    lifespan=lifespan,
    instructions=(
        "InstaCAD builds CAD models from build123d Python files. A model file has PARAMS = {...} (a literal dict) "
        "and def build(p) that returns a shape or a dict of named parts. Units are mm, Z is up. "
        "Use run_model to build and check, render_image to look, measure/inspect to verify, export to write "
        "STL/3MF/STEP. Each call records the file in a per-model history when it changed; history, undo, redo "
        "and restore go back. set_params writes PARAMS values and set_placement moves, rotates or scales a part "
        "(PLACEMENTS) in the file. JOINTS (hinge, slider, fixed) pose the parts; the joints argument tries other "
        "values for one call and set_joints writes them. import_file copies a STEP or STL into imports/ (solid: step()/mesh() "
        "from instacad.model; reference: REFERENCES, shown gray, ref() to subtract; set_reference places it). "
        "check runs the print and overlap checks (check_printable, check_interference: one half each); export writes "
        "files and send_to_slicer writes one 3MF and opens the slicer. open_viewer gives a localhost URL where the user "
        "sees the model live and picks a part, "
        "face or edge; get_selection returns that pick. See docs/MODEL_FORMAT.md in the InstaCAD repo."
    ),
)

# ---- 051 R5: title and MCP annotations per tool (read_only, destructive, idempotent, open_world) ----
# Hints describe InstaCAD's own effects. Every tool that takes a model path may first record an outside edit as a
# history step, so none of those is read-only. A build publishes a new viewer scene (a pick goes stale): not
# idempotent. destructive false for setters and history moves: earlier files stay in history (owner, 2026-12-12).
TOOL_META = {
    "run_model": ("Build model", False, False, False, False),
    "set_params": ("Set parameters", False, False, False, False),
    "set_placement": ("Place part", False, False, False, False),
    "set_joints": ("Set joint values", False, False, False, False),
    "set_reference": ("Place reference", False, False, False, False),
    "history": ("Show history", False, False, True, False),
    "undo": ("Undo step", False, False, False, False),
    "redo": ("Redo step", False, False, False, False),
    "restore": ("Restore step", False, False, False, False),
    "open_viewer": ("Open viewer", False, False, False, False),
    "get_selection": ("Get viewer pick", True, False, True, False),
    "render_image": ("Render image", False, False, True, False),
    "measure": ("Measure parts", False, False, True, False),
    "mass_properties": ("Mass properties", False, False, True, False),
    "check_interference": ("Check overlaps", False, False, True, False),
    "bom": ("Bill of materials", False, False, True, False),
    "inspect": ("Evaluate expression", False, True, False, True),  # the expression is the caller's own Python
    "export": ("Export files", False, True, True, False),
    "list_standard_parts": ("List standard parts", True, False, True, False),
    "doctor": ("Check environment", False, False, True, False),
    "import_file": ("Import file", False, False, False, False),
    "check_printable": ("Check printability", False, False, True, False),
    "check": ("Check model", False, False, True, False),
    "send_to_slicer": ("Send to slicer", False, True, False, True),
}


def tool(fn):
    """051: register a tool with its title, annotations and its docstring (without indentation) as description."""
    return mcp.tool(description=pyinspect.cleandoc(fn.__doc__), **tool_meta(fn.__name__))(fn)


def tool_meta(name: str) -> dict:
    title, ro, destructive, idempotent, open_world = TOOL_META[name]
    return {"title": title, "annotations": ToolAnnotations(title=title, read_only_hint=ro, destructive_hint=destructive,
                                                            idempotent_hint=idempotent, open_world_hint=open_world)}


ModelPath = Annotated[str, Field(description="Model file (.py), absolute or relative to the server's working directory")]
Params = Annotated[dict[str, Any] | None, Field(description="Overrides for PARAMS values, e.g. {\"width\": 50}")]
Timeout = Annotated[float, Field(description="Seconds for the model call (max 600); worker start-up is not counted")]
# Any, not float: pydantic would turn "45" and true into numbers; check_joint_values refuses them (005 review 2).
Joints = Annotated[dict[str, Any] | None, Field(description="Overrides for JOINTS values, this call only, "
                                                               "e.g. {\"shoulder\": 45} (degrees or mm)")]
Revision = Annotated[str | None, Field(description="Fail with stale_revision if the file or params changed since "
                                                    "the call that returned this revision")]


def _reply(out: dict, image: bytes | list[bytes] | None = None) -> CallToolResult:
    content = [TextContent(type="text", text=json.dumps(out, separators=(",", ":")))]  # 031 R4
    for png in [image] if isinstance(image, bytes) else image or []:
        content.append(ImageContent(type="image", data=base64.b64encode(png).decode(), mime_type="image/png"))
    return CallToolResult(content=content, structured_content=out, is_error="error" in out)


def _error(code: str, message: str) -> CallToolResult:
    return _reply({"log": "", "error": {"code": code, "message": message}})


# 010 R3: one short line, because it is in every result of the tools below.
VIEWER_HINT = "Codex app: show viewer.url once per task in the in-app browser and reuse that tab; else give the URL."


def _with_viewer(out: dict) -> CallToolResult:
    """010 R1: the viewer URL and whether a page is connected, on success and error results alike."""
    st = viewer.state
    out["viewer"] = {"url": st.url, "connected": st.running and st.connected, "hint": VIEWER_HINT}
    return _reply(out)


# ---- 031: compact build results ----

# Any, not str: the server answers a bad value with its own `params` error (R1); the schema still says the two values.
Detail = Annotated[Any, Field(description='"compact" (default: sizes, masses, problems) or "full" (every field: '
                                          'bbox, centers of mass, mass notes, labels)',
                              json_schema_extra={"type": "string", "enum": ["compact", "full"]})]
DETAILS = ("compact", "full")
# Set by a build tool for its own call; _result fills it. Viewer HTTP calls never set it, so nothing reaches them.
_SCENE_CHECKS: ContextVar[dict | None] = ContextVar("instacad_scene_checks", default=None)


def _round(x, d: int):
    return None if x is None else round(float(x), d) + 0.0  # + 0.0 turns -0.0 into 0.0


def _compact_part(p: dict) -> dict:
    row = {"name": p["name"], "size": [_round(x, 2) for x in p["bbox"]["size"]], "volume": _round(p["volume"], 1)}
    for key in ("mass_g", "printed_mass_g"):
        if p.get(key) is not None:
            row[key] = p[key]
    if p.get("kind", "printed") != "printed":
        row["kind"] = p["kind"]
    if p.get("solids", 1) != 1:
        row["solids"] = p["solids"]
    for key in ("valid", "closed"):
        if p.get(key) is False:
            row[key] = False
    if p.get("standard"):
        row["standard"] = p["standard"]
    return row


def bed_warnings(warnings: list) -> list:
    """The printer.json warnings that changed this call's print checks: a bad bed and the default used instead."""
    return [w for w in warnings if "bad bed" in w]


def problems_of(checks: dict | None, overlaps: dict | None, parts: list | None = None) -> tuple[list, dict]:
    """031 R3a: plain sentences for the part rows (valid, closed, with where: R5), the print checks and the overlap
    check, and their one-line summary. A part's topology is said once, from its own row."""
    problems, summary, topo = [], {}, set()
    for p in parts or []:
        if p.get("valid") is False:
            problems.append(f"{p['name']} is not a valid solid")
            topo.add(p["name"])
        if p.get("closed") is False:
            problems.append(closed_text(p["name"], p.get("not_closed")))
            topo.add(p["name"])

    def own(sentence: str) -> bool:  # about a part already said above
        return any(sentence.startswith(f"{n} is not ") for n in topo)

    if checks is not None:
        messages = checks.get("messages", [])
        problems += [m for m in messages if not own(m)]
        problems += bed_warnings(checks.get("warnings", []))  # a bad printer.json bed and the default used
        if checks.get("message") == "nothing to print":
            problems.append("nothing to print: every part is bought")
            summary["print"] = "nothing to print"
        else:
            summary["print"] = len(messages) or "ok"
    if overlaps is not None:
        if "skipped" in overlaps:
            # code review 051 r2: one next step (the worker's reason also names check_interference)
            problems.append(f"overlap check skipped ({overlaps['skipped'].split(';')[0]}): call check")
            summary["overlaps"] = {"skipped": overlaps["skipped"]}
        else:
            for pair in overlaps.get("pairs", []):
                a, b = pair["parts"]
                problems.append(f"{a} and {b} overlap by {pair['volume_mm3']:g} mm³")
            for f in overlaps.get("failed", []):
                a, b = f["parts"]
                problems.append(f"{a} and {b} not checked for overlap: {f['message']}")
            for w in overlaps.get("part_warnings", []):  # the topology is said above; keep the warning itself
                name = next((n for n in topo if w.startswith(f"{n} is not ")), None)
                problems.append(f"{name}: its overlap volumes may be wrong" if name else w)
            n, failed = len(overlaps.get("pairs", [])), len(overlaps.get("failed", []))
            summary["overlaps"] = {"pairs": n, "incomplete": failed} if failed else n
    return problems, summary


def compact(out: dict, scene: dict) -> dict:
    """031 R2: shorten the parts, name the references, add problems and checks; every other field as it is."""
    if "error" in out or "parts" not in out:
        return out
    out = dict(out)
    problems, summary = problems_of(scene.get("checks"), scene.get("interference"), out["parts"])
    out["parts"] = [_compact_part(p) for p in out["parts"]]
    if "references" in out:
        out["references"] = [r["name"] for r in out["references"]]
    out["problems"] = problems
    out["checks"] = summary
    return out


def _detail_error(detail) -> dict | None:
    if not isinstance(detail, str) or detail not in DETAILS:
        return {"log": "", "error": {"code": "params",
                                     "message": f'detail must be "compact" or "full", got {detail!r}'}}
    return None


async def _build_reply(detail, make) -> CallToolResult:
    """031 R1: check detail before anything runs, run the build tool, shape its reply."""
    bad = _detail_error(detail)
    if bad:
        return _with_viewer(bad)
    scene: dict = {}
    token = _SCENE_CHECKS.set(scene)
    try:
        out = await make()
    finally:
        _SCENE_CHECKS.reset(token)
    return _with_viewer(compact(out, scene) if detail == "compact" else out)


Note = Annotated[str | None, Field(max_length=hist.LABEL_MAX,
                                   description="Short label for the history step this call records if the file "
                                               "changed, e.g. \"Added lid\"")]


async def _history_event(model: Path) -> None:
    """Tell the page about a history change, only for the shown model (its list is the shown model's history)."""
    scene = viewer.state.scene
    if scene is None or scene["model_path"] != str(model):
        return
    try:
        version = (await anyio.to_thread.run_sync(hist.tree, model))["version"]
    except ModelError:
        return
    viewer.state.notify_history(version)


async def _capture(model: Path, note: str | None) -> bytes | None:
    """003 R3: record the file as it is now (author agent). Call under the model lock. None: let the runner report
    a missing file with its usual `path` error."""
    if not model.is_file():
        return None
    source, _, _ = await anyio.to_thread.run_sync(hist.capture, model, "agent", note)
    return source


async def _run(path, params, timeout, expect_revision, op, args=None, note=None, publish=False,
               joints=None) -> dict:
    """Capture, then build exactly the captured bytes, all under the model lock (003 R3)."""
    model = Path(path).resolve()
    async with hist.model_lock(model):
        try:
            source = await _capture(model, note)
        except ModelError as e:
            return {"log": "", "error": e.to_dict()}
        out = await runner.run(model, op=op, params=params, timeout=timeout, expect_revision=expect_revision,
                               args=args, source=source, joints=joints)
        info = _result(out)
        if publish:
            await _publish(model, out, info)
        await _history_event(model)
    return out


def _scene_args(path) -> dict:
    """A scene build: the meshes and the 008 print checks with the model's bed, in the same worker call (R5)."""
    settings, warnings = printing.read_printer_settings(Path(path).resolve().parent)
    return {"mesh": True, "bed": settings["bed"], "printer_warnings": warnings}


def _result(out: dict) -> dict | None:
    """Flatten the runner's result into the tool reply; return the scene-only data (004 R7) taken out of it."""
    out.update(out.pop("result", {}))
    info = out.pop("model_info", None)
    centers = out.pop("centers", None)
    if info is not None:
        info["centers"] = centers
        info["warnings"] = out.get("warnings", [])
        info["mass_total_g"] = out.get("mass_total_g")  # 012 R5: the scene carries the totals of its build
        info["mass_unknown"] = out.get("mass_unknown")
        if "model_center_of_mass" in out:  # 020 R3: a build; these go to the scene, not into the tool reply
            info["mass_used"] = out.pop("_mass_used")
            info["mass_used_total_g"] = out.pop("mass_used_total_g")
            info["center_of_mass"] = out.pop("model_center_of_mass")
            info["print_settings"] = out.pop("print_settings")
        defs = info.get("joint_defs") or {}
        if "meshes" in out:  # a scene build
            info["checks"] = out.pop("checks", None)
            info["interference"] = out.pop("interference", None)  # 021 R4: the scene only, not the tool reply
            info["bom"] = out.pop("bom", None)  # 013 R4: the BOM of this same build
            sink = _SCENE_CHECKS.get()  # 031 R3a: the tool reply summarises the checks of this same build
            if sink is not None:
                sink.update(checks=info["checks"], interference=info["interference"])
            # 005 R6: per part its pose F (row-major 4x4), per joint the parts it moves.
            names = [p["name"] for p in out["parts"]]
            poses = joints_mod.pose_matrices(names, defs, info.get("joints") or {}) if defs else {}
            info["poses"] = {n: poses[n].tolist() for n in names if n in poses}
            moves = joints_mod.moved_parts(defs)
            info["joint_defs"] = {n: {**j, "moves": moves[n]} for n, j in defs.items()}
    return info


def _note_client(ctx: Context | None) -> None:
    """Remember the harness name for the viewer's "Agent connected · <name>"."""
    try:
        info = ctx.session.client_params.client_info
        viewer.state.client_name = info.title or info.name
    except AttributeError:
        pass  # no context (direct call) or no client info


async def _publish(model: Path, out: dict, info: dict | None, source: str = "agent") -> None:
    """Publish a build to the viewer (002 R4). The meshes never go into the tool reply."""
    meshes = out.pop("meshes", None)
    refs = out.pop("references", None)
    if refs is not None:  # 006 R5: the tool reply lists the references without their meshes
        out["references"] = [{k: v for k, v in r.items() if k != "mesh"} for r in refs]
    if "error" in out:
        viewer.state.set_error(str(model), out["error"])
    else:
        used = (info or {}).pop("mass_used", None) or {}  # 020 R3: per part, full precision, for the viewer
        parts = [{**p, "mass_used_g": used.get(p["name"])} for p in out["parts"]]
        out["generation"] = await viewer.state.publish(str(model), out["params"], out["revision"], parts,
                                                       meshes, source, info, references=refs or [])


async def _build_and_publish(path, params, timeout, expect_revision, note=None, joints=None) -> dict:
    return await _run(path, params, timeout, expect_revision, "build", _scene_args(path), note, publish=True,
                      joints=joints)


@tool
async def run_model(path: ModelPath, params: Params = None, timeout: Timeout = DEFAULT_TIMEOUT,
                    expect_revision: Revision = None, note: Note = None, joints: Joints = None,
                    detail: Detail = "compact", ctx: Context | None = None) -> CallToolResult:
    """Build the model file and return its parts and the problems of this build.
    Use after each edit of the model file (you write the file with your own file tools; there is no create or
    delete tool). Not for saving a value (use set_params) or checks with another bed or joint pose (use check);
    if problems says the overlap check was skipped or incomplete, call check.
    Does not change the file: params and joints are one-call trials. Publishes the build to the viewer, so an
    older pick turns stale. Runs the model's Python with your permissions (timeout default 60 s); first records
    an outside edit as a step.
    Compact result: per part name, size (mm), volume (mm³), mass_g; problems (plain sentences, empty when none),
    checks, revision, params, log, viewer. detail="full": every field. No error field means it built; errors:
    {code, message, line?}, e.g. syntax, stale_revision."""
    _note_client(ctx)
    return await _build_reply(detail, lambda: _build_and_publish(path, params, timeout, expect_revision, note, joints))


async def move_history(path, op: str, node_id: str | None = None, guard=None,
                       timeout: float = DEFAULT_TIMEOUT, source: str = "agent") -> dict:
    """Undo, redo or restore, then rebuild with no overrides and publish if the build succeeds (003 R6).

    `guard` (async, no arguments) runs under the model lock before the capture; the viewer uses it for its
    generation and head check (R10) and lets its exception propagate.
    """
    if op == "restore":
        return await _change_and_build(path, lambda m: hist.restore(m, node_id), guard, timeout, source)
    return await _change_and_build(path, getattr(hist, op), guard, timeout, source)


async def _change_and_build(path, change, guard, timeout: float, source: str) -> dict:
    """Under the model lock: run the guard, `change(model) -> (bytes, head)` (a history move or write), then
    rebuild exactly those bytes with no overrides and publish if the build succeeds."""
    model = Path(path).resolve()
    async with hist.model_lock(model):
        if guard is not None:
            await guard()
        try:
            content, head = await anyio.to_thread.run_sync(change, model)
        except ModelError as e:
            out = {"log": "", "error": e.to_dict()}
        else:
            out = await runner.run(model, op="build", timeout=timeout, args=_scene_args(model), source=content)
            info = _result(out)
            # A failed build keeps head and the file at the new node and keeps the scene (003 R6, 004 R12).
            await _publish(model, out, info, source)
            out["head"] = head
        await _history_event(model)
    return out


# ---- 004: writes of PARAMS and PLACEMENTS ----

_IDENTITY = {"move": [0.0, 0.0, 0.0], "rotate": [0.0, 0.0, 0.0], "scale": [1.0, 1.0, 1.0]}


def _num(x: float) -> str:
    return f"{round(x, 3):g}"


def placement_label(part: str, old: dict, new: dict) -> str | None:
    """`Moved lid +10 Z`, `Rotated lid 90° Z` or `Scaled lid ×1.5 X`, for the field and axis that changed most."""
    best = None
    for field, verb in (("move", "Moved"), ("rotate", "Rotated"), ("scale", "Scaled")):
        a, b = old.get(field, _IDENTITY[field]), new.get(field, _IDENTITY[field])
        for i, axis in enumerate("XYZ"):
            if field == "scale":
                ratio = b[i] / a[i]
                score, text = abs(math.log(ratio)) * 100, f"×{_num(ratio)}"
            else:
                d = b[i] - a[i]
                score = abs(d)
                text = f"{'+' if d >= 0 else '-'}{_num(abs(d))}" if field == "move" else f"{_num(d)}°"
            if score > 1e-9 and (best is None or score > best[0]):
                best = (score, f"{verb} {part} {text} {axis}")
    return best[1] if best else None


def _check_revision(base: bytes, expect_revision: str | None, model=None) -> None:
    if expect_revision is not None:
        now = file_revision(base, model)
        if now != expect_revision:
            raise ModelError("stale_revision", f"expected revision {expect_revision}, the file is now {now}")


def _placement_rewrite(model: Path, part, move, rotate, scale, expect_revision=None, timeout=DEFAULT_TIMEOUT):
    def rewrite(base: bytes) -> bytes:
        # Runs again on the new bytes after an outside change (hist.write retry), so every check repeats.
        _check_revision(base, expect_revision, model)
        new = rewrite_placements(base, part, move, rotate, scale)
        # The part name is checked against a build of these same bytes, before anything is written: the shown
        # scene when it has this file's revision, else a worker build (we are in a thread, so it may block).
        scene = viewer.state.scene
        if scene and scene["model_path"] == str(model) and scene["revision"] == file_revision(base, model):
            names = [p["name"] for p in scene["parts"]]
        else:
            names = runner.part_names(model, base, timeout)
        if part not in names:
            raise ModelError("part", f"unknown part {part!r}; valid names: {', '.join(names)}")
        return new

    def label(base: bytes, new: bytes) -> str | None:
        old_p, new_p = parse_model(base)["placements"], parse_model(new)["placements"]
        return placement_label(part, old_p.get(part, {}), new_p.get(part, {}))

    return rewrite, label


async def write_params(path, values, author: str = "agent", note: str | None = None, guard=None,
                       timeout: float = DEFAULT_TIMEOUT, source: str = "agent", expect_revision=None) -> dict:
    """004 R4, R5: rewrite PARAMS values in the file, rebuild with no overrides and publish."""
    if not isinstance(values, dict) or not values:
        return {"log": "", "error": {"code": "params", "message": "values must be a non-empty object"}}

    def rewrite(base: bytes) -> bytes:
        _check_revision(base, expect_revision, Path(path).resolve())
        return rewrite_params(base, values)

    return await _change_and_build(
        path, lambda m: hist.write(m, rewrite, author, note, retry=True), guard, timeout, source)


async def write_placement(path, part, move=None, rotate=None, scale=None, author: str = "agent",
                          note: str | None = None, guard=None, timeout: float = DEFAULT_TIMEOUT,
                          source: str = "agent", expect_revision=None) -> dict:
    """004 R3-R5: merge into PLACEMENTS[part], rebuild with no overrides and publish."""
    model = Path(path).resolve()
    rewrite, label = _placement_rewrite(model, part, move, rotate, scale, expect_revision, timeout)
    return await _change_and_build(
        model, lambda m: hist.write(m, rewrite, author, note or label, retry=True), guard, timeout, source)


def _deg_or_mm(joint: dict, v: float) -> str:
    return f"{_num(v)}°" if joint["type"] == "hinge" else f"{_num(v)} mm"


def joints_label(old: dict, new: dict) -> str | None:
    """`shoulder 30° → 45°`, `lift 10 mm → 20 mm`; the first two changed joints, then `+N more` (005 R5)."""
    changed = [n for n, j in new.items() if j["type"] != "fixed" and n in old and old[n].get("value") != j["value"]]
    if not changed:
        return None
    bits = [f"{n} {_deg_or_mm(new[n], old[n]['value'])} → {_deg_or_mm(new[n], new[n]['value'])}" for n in changed[:2]]
    more = f" +{len(changed) - 2} more" if len(changed) > 2 else ""
    return ", ".join(bits) + more


async def write_joints(path, values, author: str = "agent", note: str | None = None, guard=None,
                       timeout: float = DEFAULT_TIMEOUT, source: str = "agent") -> dict:
    """005 R5, R9: rewrite JOINTS values in the file, rebuild with no overrides and publish. The whole request is
    checked before any write (rewrite_joint_values raises first)."""
    if not isinstance(values, dict) or not values:
        return {"log": "", "error": {"code": "params", "message": "values must be a non-empty object"}}

    def label(base: bytes, new: bytes) -> str | None:
        return joints_label(parse_model(base)["joints"], parse_model(new)["joints"])

    return await _change_and_build(
        path, lambda m: hist.write(m, lambda b: rewrite_joint_values(b, values), author, note or label, retry=True),
        guard, timeout, source)


Vec3 = Annotated[list[float] | None, Field(description="Three numbers [x, y, z]; left out keeps the current value")]


@tool
async def set_params(path: ModelPath,
                     values: Annotated[dict[str, Any], Field(description='New PARAMS values, e.g. {"width": 70}')],
                     note: Note = None, timeout: Timeout = DEFAULT_TIMEOUT,
                     expect_revision: Revision = None, detail: Detail = "compact") -> CallToolResult:
    """Write new PARAMS values into the model file, record a history step, rebuild and show it.
    Use to save a size the user wants to keep. Not for a one-call trial (use params on run_model) or moving a
    part (use set_placement).
    Only those value bytes change; values are checked against the PARAMS types and PARAMS_META ranges first, and
    a bad value writes nothing. The earlier file stays in history (undo brings it back); a failed rebuild keeps
    the new file and step. Each call rebuilds and publishes, so an older pick turns stale.
    Returns the run_model result plus head; errors: {code, message}, e.g. params, stale_revision."""
    return await _build_reply(detail, lambda: write_params(path, values, "agent", note, timeout=timeout,
                                                           expect_revision=expect_revision))


@tool
async def set_placement(path: ModelPath, part: Annotated[str, Field(description="Part name")],
                        move: Vec3 = None, rotate: Vec3 = None, scale: Vec3 = None, note: Note = None,
                        timeout: Timeout = DEFAULT_TIMEOUT, expect_revision: Revision = None,
                        detail: Detail = "compact") -> CallToolResult:
    """Move, rotate or scale one part in the model file (PLACEMENTS), record a history step, rebuild and show it.
    Use to place a part that build() returns. Not for an imported reference (use set_reference) or a joint pose
    (use set_joints).
    move in mm; rotate in degrees about the fixed X, then Y, then Z axes through the part's bbox center; scale
    (factors > 0) about that center. Omitted fields keep their value; the identity removes the entry. The
    earlier file stays in history (undo). Each call rebuilds and publishes (an older pick turns stale).
    Returns the run_model result plus head; errors: {code, message}, e.g. part (unknown name), stale_revision."""
    return await _build_reply(detail, lambda: write_placement(path, part, move, rotate, scale, "agent", note,
                                                              timeout=timeout, expect_revision=expect_revision))


@tool
async def set_joints(path: ModelPath,
                     values: Annotated[dict[str, Any], Field(description='New JOINTS values, e.g. {"shoulder": 45} '
                                                                           '(hinge degrees, slider mm)')],
                     note: Note = None, timeout: Timeout = DEFAULT_TIMEOUT,
                     detail: Detail = "compact") -> CallToolResult:
    """Write new JOINTS values (hinge degrees, slider mm) into the model file, record a history step, rebuild and
    show the pose.
    Use to save a pose. Not for a one-call trial (use joints on run_model or check).
    The whole request is checked first (unknown or fixed joint, not a number, outside min..max); any break
    writes nothing. Only those value bytes change; the earlier file stays in history (undo). Each call rebuilds
    and publishes (an older pick turns stale).
    Returns the run_model result plus head; errors: {code, message}, e.g. params."""
    return await _build_reply(detail, lambda: write_joints(path, values, "agent", note, timeout=timeout))


@tool
async def history(path: ModelPath) -> CallToolResult:
    """List the model's snapshot history: {version, head, nodes: [{id, parent, sha, author (agent|you), label,
    time, redo_child}]}.
    Use to find a step id or see what changed. Not for going back (use undo, redo, or restore with an id from
    here).
    Does not build or change the model file; if the file was edited outside InstaCAD, it first records that as a
    step. A step is recorded whenever an InstaCAD call finds the file changed.
    Errors: {code, message}, e.g. path (no model file), history."""
    model = Path(path).resolve()
    async with hist.model_lock(model):
        try:
            if not model.is_file():
                raise ModelError("path", f"cannot read model file {str(model)!r}")
            await _capture(model, None)  # like every model tool: an edit on disk becomes a step first (R3)
            tree = await anyio.to_thread.run_sync(hist.tree, model)
        except ModelError as e:
            return _error(e.code, e.message)
        await _history_event(model)
    return _reply(tree)


@tool
async def undo(path: ModelPath, timeout: Timeout = DEFAULT_TIMEOUT, detail: Detail = "compact") -> CallToolResult:
    """Go back one step: write the previous history step to the model file, rebuild it with no overrides and show
    it.
    Use to drop the last change. Not for several steps or another branch (use restore with an id from history).
    An unrecorded change on disk is recorded first and no step is deleted, so redo comes back to it. A second
    call goes back again. A failed build keeps the file and head at the new step.
    Returns the run_model result plus head; at the first step: error history."""
    return await _build_reply(detail, lambda: move_history(path, "undo", timeout=timeout))


@tool
async def redo(path: ModelPath, timeout: Timeout = DEFAULT_TIMEOUT, detail: Detail = "compact") -> CallToolResult:
    """Go forward one step: write the step that undo came from (else the newest later step) to the model file,
    rebuild and show it.
    Use to take back an undo. Not for a step by id (use restore).
    No step is deleted; a second call goes forward again. A failed build keeps the file and head at the new
    step.
    Returns the run_model result plus head; error history when there is no later step."""
    return await _build_reply(detail, lambda: move_history(path, "redo", timeout=timeout))


@tool
async def restore(path: ModelPath, id: Annotated[str, Field(description="Node id from history")],
                  timeout: Timeout = DEFAULT_TIMEOUT, detail: Detail = "compact") -> CallToolResult:
    """Jump to any history step by its id (from history), also one on an undone branch: write it to the model file,
    rebuild and show it.
    Use when you have a step id, even for the next step. Not for one step back or forward (use undo, redo).
    An unrecorded change on disk is recorded first; no step is deleted. Each call rewrites the file and moves
    the history version. A failed build keeps the file at that step.
    Returns the run_model result plus head; errors: history (unknown id)."""
    return await _build_reply(detail, lambda: move_history(path, "restore", id, timeout=timeout))


def _viewer_down_error() -> dict:
    why = viewer.state.http_error or "the viewer HTTP server is not running"
    return {"log": "", "error": {"code": "viewer", "message": f"{why}. Free a port in 47800-47819 and restart the "
                                                              "MCP server; run doctor for details"}}


def _viewer_down() -> CallToolResult:
    return _reply(_viewer_down_error())


@tool
async def open_viewer(path: Annotated[str | None, Field(description="Model file to build and show (optional)")] = None,
                      params: Params = None, timeout: Timeout = DEFAULT_TIMEOUT, joints: Joints = None,
                      detail: Detail = "compact", ctx: Context | None = None) -> CallToolResult:
    """Return the localhost URL of the 3D viewer, where the user watches the model and picks a part, face or edge.
    After the first successful build in a task, show its viewer.url: in the Codex app in the in-app browser
    once per task, and reuse that tab after; elsewhere give the user the URL (see viewer.hint). Use this tool
    only when no build result has given a URL yet. Not for a rebuild (use run_model); to read the pick, use
    get_selection.
    With path: builds that model first, like run_model (runs its Python), and returns that result too; without
    path it changes nothing. The server never opens a browser itself.
    Returns {url, port, model_path, revision, generation, viewer}; error viewer when it is not running."""
    _note_client(ctx)

    async def make() -> dict:
        if not viewer.state.running:
            return _viewer_down_error()
        out: dict = {}
        if path is not None:
            out = await _build_and_publish(path, params, timeout, None, joints=joints)
            if "error" in out:
                return out
        scene = viewer.state.scene
        return {**out, "url": viewer.state.url, "port": viewer.state.port,
                "model_path": scene["model_path"] if scene else None,
                "revision": scene["revision"] if scene else None, "generation": viewer.state.generation}

    return await _build_reply(detail, make)


@tool
async def get_selection(ctx: Context | None = None) -> CallToolResult:
    """Read what the user picked in the viewer: {kind: part|face|edge|reference, part or name, index, hints,
    revision, generation, stale}, or {kind: null}.
    Use when the user says "this face" or "that part". Not for listing parts (use run_model).
    If stale is true, the pick is from an older build: ask the user to pick again. For more about a picked face
    or edge, use inspect on parts[part].faces()[index] or .edges()[index], with the same params and joints as
    the picked build and the pick's revision as expect_revision.
    Builds nothing and writes nothing."""
    _note_client(ctx)
    if not viewer.state.running:
        return _viewer_down()
    return _reply(viewer.state.get_selection())


MAX_VIEWS = 6
MAX_VIEWS_PIXELS = 12_000_000  # 019 R8: the sum over `views`; one view keeps the 4096 x 4096 limit
MAX_IMAGES_BYTES = 20_000_000  # 019 R9: the sum of the PNGs of one `views` call


def _number(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _view_error(v) -> str | None:
    """019 R1: a VIEWS name, or a direction [x, y, z] from the model toward the eye."""
    if isinstance(v, str):
        return None if v in VIEWS else f"view must be one of {', '.join(VIEWS)} or [x, y, z], got {v!r}"
    if isinstance(v, list) and len(v) == 3 and all(_number(c) for c in v) and any(c != 0 for c in v):
        return None
    return f"a direction must be [x, y, z]: 3 finite numbers, not all 0, got {v!r}"


def _modifier_error(transparent, highlight, style) -> str | None:
    """019 R8: the shape of transparent, highlight and style (names and faces are checked in the worker)."""
    if style not in STYLES:
        return f"style must be one of {', '.join(STYLES)}, got {style!r}"
    if transparent is not None and not (isinstance(transparent, list) and all(isinstance(n, str) for n in transparent)):
        return f"transparent must be a list of part names, got {transparent!r}"
    if highlight is not None:
        if not isinstance(highlight, list):
            return f"highlight must be a list, got {highlight!r}"
        for item in highlight:
            face = item.get("face") if isinstance(item, dict) else None
            if not (isinstance(item, str) or (isinstance(item, dict) and set(item) == {"part", "face"}
                                              and isinstance(item["part"], str) and isinstance(face, int)
                                              and not isinstance(face, bool))):
                return f'a highlight item is a part name or {{"part": name, "face": index}}, got {item!r}'
    if style != "shaded" and (transparent or highlight):
        return f"transparent and highlight need style shaded, got {style!r}"
    names = [i if isinstance(i, str) else i["part"] for i in highlight or []]
    both = sorted(set(transparent or []) & set(names))
    if both:
        return f"part {both[0]!r} is both transparent and highlighted"
    return None


@tool
async def render_image(path: ModelPath, params: Params = None,
                       view: Annotated[Any, Field(description="iso (default), front, back, left, right, top, bottom, "
                                                              "or a direction [x, y, z] from the model toward the "
                                                              "eye")] = None,
                       size: Annotated[str, Field(description="WIDTHxHEIGHT in pixels")] = "800x600",
                       parts: Annotated[list[str] | None, Field(description="Only these parts (default all)")] = None,
                       timeout: Timeout = DEFAULT_TIMEOUT, expect_revision: Revision = None,
                       joints: Joints = None,
                       # Any, not float: pydantic would turn "50" and true into numbers (as Joints above).
                       explode: Annotated[Any, Field(description="Exploded view, a number from 0 to 100 (percent): "
                                                                 "each part moves away from the center of all parts")] = 0,
                       views: Annotated[Any, Field(description="1 to 6 views (names or directions): one image each, "
                                                               "one build. Not with view")] = None,
                       transparent: Annotated[Any, Field(description="Part names drawn see-through (35 %)")] = None,
                       highlight: Annotated[Any, Field(description='Part names or {"part": name, "face": index} '
                                                                   "(the get_selection index), drawn magenta")] = None,
                       style: Annotated[Any, Field(description="shaded (default), hidden (hidden lines dashed) or "
                                                               "wireframe")] = "shaded"
                       ) -> CallToolResult:
    """Render a fresh PNG of the model: orthographic, each part in its own color, with a legend and a mm scale bar;
    the front view looks along +Y, Z is up.
    Use to look at the shape after a change. Not for numbers (use measure) or the user's live view
    (open_viewer).
    views gives up to 6 images from one build; explode moves parts apart. Does not change the model file or the
    viewer. Runs the model's Python with your permissions (timeout default 60 s); first records an outside edit
    as a step.
    Errors: {code, message, line?}."""
    if isinstance(explode, bool) or not isinstance(explode, (int, float)) or not (
            math.isfinite(explode) and 0 <= explode <= 100):
        return _error("params", f"explode must be a number from 0 to 100, got {explode!r}")
    if view is not None and views is not None:
        return _error("params", "give view or views, not both")  # checked before view gets its default
    if views is not None and not (isinstance(views, list) and 1 <= len(views) <= MAX_VIEWS):
        return _error("params", f"views must be a list of 1 to {MAX_VIEWS} views, got {views!r}")
    view = "iso" if view is None else view
    for v in views or [view]:
        if (bad := _view_error(v)) is not None:
            return _error("params", bad)
    if (bad := _modifier_error(transparent, highlight, style)) is not None:
        return _error("params", bad)
    try:
        w, h = (int(x) for x in size.lower().split("x"))
        if not (64 <= w <= 4096 and 64 <= h <= 4096):
            raise ValueError
    except ValueError:
        return _error("params", f"size must be WIDTHxHEIGHT with each side 64..4096, got {size!r}")
    if views is not None and w * h * len(views) > MAX_VIEWS_PIXELS:
        return _error("params", f"{len(views)} views of {w}x{h} are {w * h * len(views)} pixels; the limit is "
                                f"{MAX_VIEWS_PIXELS}: use fewer views or a smaller size")
    args = {"view": view, "size": (w, h), "parts": parts, "explode": float(explode)}
    if views is not None or transparent or highlight or style != "shaded":
        args.update(views=views, transparent=transparent, highlight=highlight, style=style)
    out = await _run(path, params, timeout, expect_revision, "render", args, joints=joints)
    if "pngs" in out:
        pngs = out.pop("pngs")
        if sum(len(p) for p in pngs) > MAX_IMAGES_BYTES:
            return _reply({"log": out.get("log", ""), "error": {
                "code": "too_large", "message": f"the {len(pngs)} images are {sum(len(p) for p in pngs)} bytes; "
                                                f"the limit is {MAX_IMAGES_BYTES}: use fewer views or a smaller size"}})
        return _reply(out, pngs)
    png = out.pop("png", None)
    return _reply(out, png)


@tool
async def measure(path: ModelPath, params: Params = None,
                  part: Annotated[str | None, Field(description="Part to measure (default all)")] = None,
                  other_part: Annotated[str | None, Field(description="Also return the minimum distance from "
                                                                      "part to this part (0 = touching)")] = None,
                  timeout: Timeout = DEFAULT_TIMEOUT, expect_revision: Revision = None,
                  joints: Joints = None) -> CallToolResult:
    """Build the model and measure each part (or one: part): bbox {min, max, size} (mm), volume (mm³), area (mm²),
    center_of_mass (mm) and its mass fields (mass_g, printed_mass_g when known). With part and other_part (a
    part or a reference): also distance, the smallest gap in mm (0 = touching or overlapping).
    Use to confirm a size, a gap or one part's mass. Not for the assembly's mass, balance or inertia (use
    mass_properties), overlaps (use check), or a value no tool returns (use inspect).
    Does not change the file; params and joints are one-call trials. Runs the model's Python with your
    permissions (timeout default 60 s); first records an outside edit as a step.
    Errors: {code, message, line?}, e.g. part (unknown name), params (other_part without part)."""
    if other_part and not part:
        return _error("params", "other_part needs part")
    return _reply(await _run(path, params, timeout, expect_revision, "measure",
                             {"part": part, "other_part": other_part}, joints=joints))


@tool
async def mass_properties(path: ModelPath, params: Params = None,
                          parts: Annotated[Any, Field(description="Part names (default all parts)")] = None,
                          joints: Joints = None, expect_revision: Revision = None,
                          timeout: Timeout = DEFAULT_TIMEOUT) -> CallToolResult:
    """Estimate mass, center of mass and inertia per part and for the whole model in a pose (uniform density per
    part).
    Use for balance, motor torque or the total weight. Not for sizes or a gap (use measure) or a parts list (use
    bom).
    Per part: mass_g (PART_INFO, catalog, else solid volume), printed_mass_g (needs infill_percent and wall_mm
    in printer.json), mass_used_g and its source, center_of_mass (mm), inertia_g_mm2 (3x3, about its own
    center). Totals over parts with a known mass: mass_used_total_g, mass_total_g, center_of_mass,
    inertia_g_mm2, left_out. joints tries a pose for this call.
    Does not change the file. Runs the model's Python with your permissions (timeout default 60 s); first
    records an outside edit as a step."""
    if parts is not None:
        if not isinstance(parts, list) or not all(isinstance(n, str) for n in parts):
            return _error("params", f"parts must be a list of part names, got {parts!r}")
        if not parts:
            return _error("params", "parts is empty: give part names or leave it out")
        parts = list(dict.fromkeys(parts))
    out = await _run(path, params, timeout, expect_revision, "mass_properties", {"parts": parts}, joints=joints)
    if "error" not in out:
        out.setdefault("joints", {})  # R4: the effective joint values, also for a model with no joints
    return _reply(out)


def _pair_parts(parts):
    """The `parts` argument of the overlap check (021): a non-empty list of names, duplicates dropped."""
    if parts is None:
        return None
    if not isinstance(parts, list) or not all(isinstance(n, str) for n in parts):
        raise ModelError("params", f"parts must be a list of part names, got {parts!r}")
    if not parts:
        raise ModelError("params", "parts is empty: give part names or leave it out")
    return list(dict.fromkeys(parts))


@tool
async def check_interference(path: ModelPath, params: Params = None,
                             parts: Annotated[Any, Field(description="Only pairs with at least one of these parts "
                                                                     "(default all pairs)")] = None,
                             joints: Joints = None, expect_revision: Revision = None,
                             timeout: Timeout = DEFAULT_TIMEOUT) -> CallToolResult:
    """Find the part pairs that share volume in the built pose (placements, then joints; joints tries another pose
    for this call), with every field.
    Use for overlaps alone or the shared-volume bbox of a pair. Not for the usual ready check (use check: print
    and overlaps in one call) or a gap between two parts (use measure).
    pairs: pairs sharing more than 0.001 mm³, largest first, each {parts, volume_mm3, bbox}; also pairs_total,
    pairs_tested, failed ({parts, message}: not checked), part_warnings. Parts that only touch are not reported;
    references are not checked.
    Does not change the file. Runs the model's Python with your permissions (timeout default 60 s); first
    records an outside edit as a step."""
    try:
        parts = _pair_parts(parts)
    except ModelError as e:
        return _error(e.code, e.message)
    out = await _run(path, params, timeout, expect_revision, "check_interference", {"parts": parts}, joints=joints)
    if "error" not in out:
        out.setdefault("joints", {})  # R1: the effective joint values, also for a model with no joints
    return _reply(out)


@tool
async def bom(path: ModelPath, params: Params = None, timeout: Timeout = DEFAULT_TIMEOUT,
              expect_revision: Revision = None, joints: Joints = None) -> CallToolResult:
    """Build the model and list its bill of materials: parts grouped into lines by kind, name and material.
    Use to tell the user what to print and what to buy. Not for center of mass or inertia (use mass_properties),
    a CSV file (use export with format bom_csv) or the catalog (use list_standard_parts).
    Each line: item, name, kind (printed or bought), qty, material, parts, mass_each_g, mass_g, note; also
    mass_total_g and mass_unknown. mass_g comes from PART_INFO or the catalog, else the solid volume (100 %
    infill).
    Does not change the file. Runs the model's Python with your permissions (timeout default 60 s); first
    records an outside edit as a step."""
    out = await _run(path, params, timeout, expect_revision, "build", {}, joints=joints)
    if "error" not in out:
        out = {"lines": out.pop("bom"), **{k: out[k] for k in ("mass_total_g", "mass_unknown", "revision", "params",
                                                                 "warnings", "log") if k in out}}
    return _reply(out)


@tool
async def inspect(path: ModelPath,
                  expr: Annotated[str, Field(description="Python expression; `parts` (name -> shape) and all of "
                                                         "build123d are in scope")],
                  params: Params = None, timeout: Timeout = DEFAULT_TIMEOUT,
                  expect_revision: Revision = None, joints: Joints = None) -> CallToolResult:
    """Build the model and evaluate one Python expression with parts (name -> shape) and all of build123d in scope;
    return its JSON value (repr text if it is not JSON).
    Use to read a value no other tool returns, e.g. hole radii: [e.radius for e in
    parts["body"].edges().filter_by(GeomType.CIRCLE)]. Not for bbox, volume or a gap (use measure), or to change
    the model (edit the file or use set_params).
    The expression is your own Python: it runs with your permissions and can write. Runs the model's Python with
    your permissions (timeout default 60 s); first records an outside edit as a step.
    Errors: {code, message, line?}, e.g. inspect (the expression failed), too_large."""
    return _reply(await _run(path, params, timeout, expect_revision, "inspect", {"expr": expr}, joints=joints))


def _out_dir(model: Path, out_dir: str | None) -> Path:
    folder = model.parent
    if out_dir is None:
        return folder / "exports"
    p = Path(out_dir)
    if p.is_absolute():
        return p  # used as given: model code is trusted anyway
    p = (folder / p).resolve()
    if not p.is_relative_to(folder):
        raise ValueError(f"a relative out_dir must stay inside the model folder {str(folder)!r}; got {out_dir!r}")
    return p


@tool
async def export(path: ModelPath, format: Annotated[str, Field(description="stl, 3mf or step")],
                 params: Params = None,
                 part: Annotated[str | None, Field(description="Only this part (default: one file per part)")] = None,
                 out_dir: Annotated[str | None, Field(description="Default <model dir>/exports. Relative paths "
                                                                  "resolve against the model folder")] = None,
                 timeout: Timeout = DEFAULT_TIMEOUT, expect_revision: Revision = None, joints: Joints = None,
                 pose: Annotated[str, Field(description='"file": the effective joint values (default); '
                                                        '"zero": every joint at 0')] = "file") -> CallToolResult:
    """Write parts to STL, 3MF or STEP (mm) for the user: one file per part, <model>_<part>.<ext>, in the joint
    pose (pose="zero": every joint at 0), in <model dir>/exports/ or out_dir. format "bom_csv" writes the bill
    of materials as <model>_bom.csv.
    Use when the user wants files. Not for printing now (use send_to_slicer: one 3MF of the printed parts, opens
    the slicer).
    Replaces earlier files of the same name; does not change the model file and starts no slicer. Runs the
    model's Python with your permissions (timeout default 60 s); first records an outside edit as a step.
    Returns paths (absolute); errors: {code, message}, e.g. export, part."""
    fmt = format.lower()
    if fmt not in ("stl", "3mf", "step", "bom_csv"):
        return _error("params", f"format must be stl, 3mf, step or bom_csv, got {format!r}")
    if pose not in ("file", "zero"):
        return _error("params", f"pose must be file or zero, got {pose!r}")
    model = Path(path).resolve()
    try:
        target = _out_dir(model, out_dir)
    except ValueError as e:
        return _error("path", str(e))
    if fmt == "bom_csv":
        return await _export_bom(model, target, params, part, timeout, expect_revision, joints)
    args = {"format": fmt, "part": part, "out_dir": str(target), "stem": model.stem, "pose": pose}
    return _reply(await _run(model, params, timeout, expect_revision, "export", args, joints=joints))


async def _export_bom(model: Path, target: Path, params, part, timeout, expect_revision, joints) -> CallToolResult:
    """013 R5: one CSV of the BOM of this build; the stale-revision rule is the build's expect_revision."""
    if part is not None:
        return _error("params", "part does not apply to format bom_csv (the BOM lists every part)")
    out = await _run(model, params, timeout, expect_revision, "build", {}, joints=joints)
    if "error" in out:
        return _reply(out)
    path = target / f"{model.stem}_bom.csv"
    try:
        target.mkdir(parents=True, exist_ok=True)
        await anyio.to_thread.run_sync(bom_mod.write_csv, out["bom"], path)
    except OSError as e:
        return _error("export", f"cannot write {str(path)!r}: {e.strerror or e}")
    return _reply({"paths": [str(path)], **{k: out[k] for k in ("revision", "params", "log") if k in out}})


@tool
async def list_standard_parts() -> CallToolResult:
    """List the bought parts InstaCAD can model. Returns per part (servo("SG90"), servo("MG996R"),
    stepper("NEMA17", length=40)): kind, key sizes (mm, with source or Unverified), frame, holes and an example;
    and the bd_warehouse modules (gears, threads, fasteners, bearings) with one example each.
    Use before you model a servo, motor, screw or bearing. Not for the parts of this model (use bom).
    Mark a bd_warehouse part as bought with instacad.parts.standard(shape, name). Reads bundled data only: no
    model, no build, changes nothing."""
    from instacad import parts_catalog as cat  # plain data: no build123d import

    parts = []
    for name, p in cat.PARTS.items():
        sizes = {k: {"value": v, "status": st, "source": src} for k, (v, st, src) in p["sizes"].items()}
        extra = {"length_range": list(p["length_range"])} if "length_range" in p else {}
        m = cat.MASSES.get(name)  # 012 R6
        if isinstance(m, dict):
            extra["mass_g"] = {str(k): {"value": v, "status": st, "source": src} for k, (v, st, src) in m.items()}
        else:
            extra["mass_g"] = {"value": m[0], "status": m[1], "source": m[2]} if m else None
        parts.append({"name": name, "kind": p["kind"], "sizes": sizes, "frame": p["frame"], "holes": p["holes"],
                      "example": p["example"], **extra})
    warehouse = [{"kind": k, **v} for k, v in cat.WAREHOUSE.items()]
    out = {"parts": parts, "bd_warehouse": warehouse, "sources": cat.SOURCES, "label": "std:<name>"}
    return CallToolResult(content=[TextContent(type="text", text=json.dumps(out, indent=1))],
                          structured_content=out, is_error=False)


@tool
async def doctor(timeout: Timeout = DEFAULT_TIMEOUT) -> CallToolResult:
    """Check the InstaCAD environment: Python and package versions, the CAD import in a fresh worker, the viewer
    and the server's isolation. Returns {status, checks [{name, status (ok, warn or fail), detail, fix?}],
    versions}.
    Use when a tool fails with worker_died, viewer or an import error, or after a new install. Not for checking
    a model (use check).
    Starts one worker process for the check (timeout default 60 s); changes no project file."""
    try:
        check_timeout(timeout)
    except ModelError as e:
        return _error(e.code, e.message)
    out = await doctor_mod.doctor(runner, timeout, viewer.state)
    return CallToolResult(content=[TextContent(type="text", text=json.dumps(out, indent=1))],
                          structured_content=out, is_error=False)


# ---- 006: import STEP and STL ----

MAX_IMPORT_BYTES = 200 * 1024 * 1024
IMPORT_EXT = {".step": "step", ".stp": "step", ".stl": "stl"}
_NAME_CHARS = re.compile(r"[^A-Za-z0-9_-]")


def _check_import_file(file) -> Path:
    """R1: a regular file on a local disk, at most 200 MB, .step/.stp/.stl. Raises ModelError."""
    if not isinstance(file, str) or not file:
        raise ModelError("params", "file must be a non-empty path")
    if file.startswith(("\\\\", "//")):  # UNC (\\server\share) and device paths (\\?\, \\.\)
        raise ModelError("path", f"{file!r} is a network or device path; copy the file to a local disk first")
    p = Path(file).resolve()
    if str(p).startswith(("\\\\", "//")):
        raise ModelError("path", f"{file!r} resolves to a network or device path {str(p)!r}")
    if sys.platform == "win32" and p.drive:
        import ctypes

        if ctypes.windll.kernel32.GetDriveTypeW(p.drive + "\\") == 4:  # DRIVE_REMOTE: a mapped network drive
            raise ModelError("path", f"{file!r} is on a network drive; copy the file to a local disk first")
    if not p.is_file():
        raise ModelError("path", f"{file!r} is not a regular file" if p.exists() else f"{file!r} does not exist")
    if p.suffix.lower() not in IMPORT_EXT:
        raise ModelError("params", f"file must be .step, .stp or .stl, got {p.suffix or 'no extension'!r}")
    size = p.stat().st_size
    if size > MAX_IMPORT_BYTES:
        raise ModelError("too_large", f"{p.name} is {size} bytes; the limit is {MAX_IMPORT_BYTES}")
    return p


def _imports_dir(model: Path) -> Path:
    """R2: <model dir>/imports/, created if needed; its real path (junctions followed) must stay in the folder."""
    folder = model.parent
    imports = folder / "imports"
    imports.mkdir(exist_ok=True)
    real, base = Path(os.path.realpath(imports)), Path(os.path.realpath(folder))
    if not real.is_relative_to(base) or real == base:
        raise ModelError("path", f"{str(imports)!r} resolves to {str(real)!r}, outside the model folder")
    return imports


def _final_name(imports: Path, stem: str, ext: str, tmp: Path, taken=()) -> Path:
    """R2 step 3: create the final name exclusively (stem, stem_2, ...), never over an existing file. `taken`: names
    already in REFERENCES, also skipped, so an import never merges into an existing entry (006 review 2)."""
    for i in range(1, 10_000):
        name = stem if i == 1 else f"{stem}_{i}"
        if name in taken:
            continue
        final = imports / f"{name}{ext}"
        try:
            os.close(os.open(final, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
        except FileExistsError:
            continue
        try:
            os.replace(tmp, final)  # over the empty placeholder this call just created
        except BaseException:
            final.unlink(missing_ok=True)  # only our own placeholder (006 review 3)
            raise
        return final
    raise ModelError("path", f"no free name for {stem}{ext} in {str(imports)!r}")


async def import_into(path, file, name=None, mode="auto", timeout=DEFAULT_TIMEOUT) -> dict:
    model = Path(path).resolve()
    try:
        check_timeout(timeout)
        src = _check_import_file(file)
        if mode not in ("auto", "solid", "reference"):
            raise ModelError("params", f"mode must be auto, solid or reference, got {mode!r}")
        if name is None:
            name = _NAME_CHARS.sub("_", src.stem) or "import"
        elif not (isinstance(name, str) and re.fullmatch(r"[A-Za-z0-9_-]+", name)):
            raise ModelError("params", f"name {name!r} must match [A-Za-z0-9_-]+")
        fmt = IMPORT_EXT[src.suffix.lower()]
        kind = ("solid" if fmt == "step" else "reference") if mode == "auto" else mode
        if not model.is_file():
            raise ModelError("path", f"cannot read model file {str(model)!r}")
    except ModelError as e:
        return {"log": "", "error": e.to_dict()}

    async with hist.model_lock(model):
        tmp = None
        try:
            imports = await anyio.to_thread.run_sync(_imports_dir, model)
            tmp = imports / f"{IMPORT_TMP_PREFIX}{secrets.token_hex(6)}{src.suffix.lower()}"
            await anyio.to_thread.run_sync(shutil.copyfile, src, tmp)  # step 1
            reply, log = await runner.probe(tmp, timeout)  # step 2: all OCP work in the worker
            if "error" in reply:
                return {"log": log, "error": reply["error"]}
            info = reply["result"]
            if kind == "solid" and fmt == "stl" and not info["closed"]:
                raise ModelError("params", f"{src.name}: the mesh is not closed, so it can only be a reference")
            try:
                taken = set(parse_model(model.read_bytes())["references"]) if kind == "reference" else set()
            except ModelError:
                taken = set()  # step 4 reports the broken file
            final = await anyio.to_thread.run_sync(_final_name, imports, name, src.suffix.lower(), tmp, taken)  # step 3
            tmp = None
        except ModelError as e:
            return {"log": "", "error": e.to_dict()}
        except OSError as e:
            return {"log": "", "error": {"code": "path", "message": f"import failed: {e}"}}
        finally:
            if tmp is not None and tmp.exists():
                tmp.unlink()

        rel = final.relative_to(model.parent).as_posix()
        ref_name = final.stem
        out = {"imported": rel, "kind": kind, "closed": info["closed"], "bbox": info["bbox"]}
        key = "solids" if fmt == "step" else "triangles"
        out[key] = info[key]
        helper = "step" if fmt == "step" else "mesh"
        out["snippet"] = (f'from instacad.model import ref\nbody = Box(40, 40, 20) - ref("{ref_name}")'
                          if kind == "reference" else
                          f'from instacad.model import {helper}\nshape = {helper}("{rel}")')
        if kind == "solid":
            try:
                source = await _capture(model, None)
                parsed = parse_model(source)
                out.update(revision=file_revision(source, model), params=parsed["params"], log=log)
            except ModelError as e:
                out.update(log=log, error=e.to_dict())
            return out

        # Step 4: the REFERENCES entry, rebuild and publish. A failure here keeps the imported file and says so.
        def add_entry(b: bytes) -> bytes:
            if ref_name in parse_model(b)["references"]:  # never merge into an existing entry (006 review 2)
                raise ModelError("params", f"REFERENCES already has {ref_name!r}")
            return rewrite_references(b, ref_name, file=rel)

        try:
            content, head = await anyio.to_thread.run_sync(
                lambda: hist.write(model, add_entry, "agent", f"Imported {ref_name}", retry=True))
        except ModelError as e:
            e.message = f"{rel} was imported, but REFERENCES was not written: {e.message}"
            out.update(log=log, error=e.to_dict())
            return out
        built = await runner.run(model, op="build", timeout=timeout, args=_scene_args(model), source=content)
        binfo = _result(built)
        await _publish(model, built, binfo)
        if "error" in built:
            built["error"]["message"] = (f"{rel} was imported and REFERENCES written, but the build failed: "
                                         f"{built['error']['message']}")
        out.update(built, head=head)
        await _history_event(model)
    return out


@tool
async def import_file(path: ModelPath,
                      file: Annotated[str, Field(description="A .step, .stp or .stl file on a local disk (max 200 MB)")],
                      name: Annotated[str | None, Field(description="Name in imports/ and REFERENCES "
                                                                "([A-Za-z0-9_-]+; default from the file name)")] = None,
                      mode: Annotated[str, Field(description='"auto" (STEP: solid, STL: reference), "solid" or '
                                                             '"reference"')] = "auto",
                      timeout: Timeout = DEFAULT_TIMEOUT, detail: Detail = "compact") -> CallToolResult:
    """Copy a STEP or STL file into <model dir>/imports/ after the worker reads it (never over an existing file; a
    second import gets a new name).
    Use to bring a supplier's part in. Not for placing a reference (use set_reference) or a catalog part (use
    list_standard_parts).
    solid (STEP by default): only the copy (and a step for an outside edit); use step("imports/x.step") or
    mesh("imports/x.stl") from instacad.model in build(). reference (STL by default): also adds a REFERENCES
    entry (shown gray, never exported or printed), records a history step and rebuilds; ref("x") (closed meshes
    only) gives it as a placed solid, e.g. to subtract. A failed rebuild keeps the copy and the entry.
    Returns {imported, kind, solids or triangles, closed, bbox, snippet}; errors: {code, message}, e.g. path."""
    return await _build_reply(detail, lambda: import_into(path, file, name, mode, timeout))


async def write_reference(path, name, move=None, rotate=None, scale=None, author: str = "agent",
                          note: str | None = None, guard=None, timeout: float = DEFAULT_TIMEOUT,
                          source: str = "agent") -> dict:
    """006 R7: merge into REFERENCES[name], rebuild with no overrides and publish."""
    def label(base: bytes, new: bytes) -> str | None:
        old_r, new_r = parse_model(base)["references"], parse_model(new)["references"]
        return placement_label(name, old_r.get(name, {}), new_r.get(name, {}))

    return await _change_and_build(
        path, lambda m: hist.write(m, lambda b: rewrite_references(b, name, None, move, rotate, scale), author,
                                   note or label, retry=True), guard, timeout, source)


@tool
async def set_reference(path: ModelPath, name: Annotated[str, Field(description="Reference name in REFERENCES")],
                        move: Vec3 = None, rotate: Vec3 = None, scale: Vec3 = None, note: Note = None,
                        timeout: Timeout = DEFAULT_TIMEOUT, detail: Detail = "compact") -> CallToolResult:
    """Move, rotate or scale an imported reference (REFERENCES) as set_placement does for a part, record a history
    step, rebuild and show it.
    Use to line up a reference (a motor, a board) with the parts. Not for a part (use set_placement); to bring a
    file in, use import_file.
    move in mm, rotate in degrees X then Y then Z about its bbox center, scale about that center. Writes only
    that entry; the earlier file stays in history (undo). Each call rebuilds and publishes.
    Returns the run_model result plus head; errors: {code, message}."""
    return await _build_reply(detail, lambda: write_reference(path, name, move, rotate, scale, "agent", note,
                                                              timeout=timeout))


# ---- 008: print checks and send to slicer ----

Bed = Annotated[list[float] | None, Field(description="Bed size [x, y, z] in mm for this call (default: "
                                                      ".instacad/printer.json, else 256 x 256 x 256)")]


def _bed(model: Path, bed) -> tuple[list, list]:
    settings, warnings = printing.read_printer_settings(model.parent)
    if bed is None:
        return settings["bed"], warnings
    try:
        return printing._check_bed(bed), warnings
    except ValueError as e:
        raise ModelError("params", str(e)) from None


@tool
async def check_printable(path: ModelPath, params: Params = None,
                          part: Annotated[str | None, Field(description="Only this part (default all)")] = None,
                          bed: Bed = None, timeout: Timeout = DEFAULT_TIMEOUT) -> CallToolResult:
    """Run only the print checks, in the zero pose (placements apply, joints do not), with every field: per part
    printed (false for bought parts), valid, closed, solids, size, volume, fits_bed (yes, rotated or no); ok and
    plain messages.
    Use for one part (part) or the print half alone. Not for the usual ready check (use check: print and
    overlaps in one call).
    bed overrides .instacad/printer.json for this call. Does not change the file. Runs the model's Python with
    your permissions (timeout default 60 s); first records an outside edit as a step."""
    model = Path(path).resolve()
    try:
        b, warnings = _bed(model, bed)
    except ModelError as e:
        return _error(e.code, e.message)
    out = await _run(model, params, timeout, None, "check", {"bed": b, "part": part, "pose": "zero"})
    out.pop("joints", None)
    out["warnings"] = out.get("warnings", []) + warnings
    return _reply(out)


@tool
async def check(path: ModelPath, params: Params = None, joints: Joints = None,
                parts: Annotated[Any, Field(description="Overlaps: only pairs with at least one of these parts "
                                                        "(default all pairs)")] = None,
                bed: Bed = None, expect_revision: Revision = None, timeout: Timeout = DEFAULT_TIMEOUT,
                detail: Detail = "compact") -> CallToolResult:
    """Run the print checks and the overlap check in one call.
    Use before you tell the user it is ready, fits or prints, and when a build's problems say the overlap check
    was skipped or incomplete. Not for sizes (use measure); for one half with every field, use check_printable
    or check_interference, or detail="full" here.
    Print: zero pose (placements apply, joints do not), bought parts skipped, bed from .instacad/printer.json or
    bed. Overlaps: the built pose; joints tries another pose for this call; parts limits the overlap pairs only.
    Compact: problems (plain sentences, empty when none), print {ok, bed, not_printed}, overlaps {pairs,
    pairs_tested, failed, part_warnings}. Does not change the file. Runs the model's Python with your
    permissions (timeout default 60 s); first records an outside edit as a step."""
    bad = _detail_error(detail)
    if bad:
        return _reply(bad)
    model = Path(path).resolve()
    try:
        names = _pair_parts(parts)
        b, warnings = _bed(model, bed)
    except ModelError as e:
        return _error(e.code, e.message)
    if bed is not None:  # this call's bed: a bad saved bed was not used
        warnings = [w for w in warnings if "bad bed" not in w]
    out = await _run(model, params, timeout, expect_revision, "check_all", {"bed": b, "parts": names}, joints=joints)
    if "error" in out:
        return _reply(out)
    out.setdefault("joints", {})
    out["warnings"] = out.get("warnings", []) + warnings
    if detail == "full":
        return _reply(out)
    pr, ov = out["print"], out["overlaps"]
    out["problems"] = problems_of({**pr, "warnings": warnings}, ov, pr["parts"])[0]
    out["print"] = {"ok": pr["ok"], "bed": pr["bed"],
                    "not_printed": [r["name"] for r in pr["parts"] if not r["printed"]]}
    if pr.get("message") == "nothing to print":
        out["print"]["nothing_to_print"] = True
    out["overlaps"] = {"pairs": [{"parts": p["parts"], "volume_mm3": p["volume_mm3"]} for p in ov["pairs"]],
                       "pairs_tested": ov["pairs_tested"], "failed": ov["failed"],
                       "part_warnings": ov["part_warnings"]}
    return _reply(out)


SLICER_HINT = "The parts keep their XY placement; use the slicer's arrange before printing."


async def send_to_slicer_run(path, params=None, parts=None, expect_revision=None, timeout=DEFAULT_TIMEOUT) -> dict:
    model = Path(path).resolve()
    try:
        b, warnings = _bed(model, None)
        if parts is not None and not (isinstance(parts, list) and all(isinstance(n, str) for n in parts)):
            raise ModelError("params", "parts must be a list of part names")
        if parts and len(set(parts)) != len(parts):
            dup = next(n for n in parts if parts.count(n) > 1)
            raise ModelError("params", f"part {dup!r} is in parts more than once")
    except ModelError as e:
        return {"log": "", "error": e.to_dict()}
    args = {"bed": b, "parts": parts or None, "pose": "zero", "out_dir": str(model.parent / "exports"),
            "stem": model.stem}
    out = await _run(model, params, timeout, expect_revision, "slicer", args)
    out.pop("joints", None)
    if "error" in out:
        return out
    checks = out.pop("checks")
    out["checks"] = checks
    kind, slicer, slicer_warnings = await anyio.to_thread.run_sync(printing.resolve_slicer, model.parent)
    out["warnings"] = out.get("warnings", []) + warnings + checks["messages"] + slicer_warnings
    out["slicer"] = slicer if kind != "default" else "default app"
    try:
        # Only now: the worker returned after the rename, so the file is complete.
        await anyio.to_thread.run_sync(printing.launch, kind, slicer, out["path"])
    except OSError as e:
        out["error"] = {"code": "export", "message": f"{out['path']} was written, but the slicer did not start: {e}"}
        return out
    out["message"] = f"Opened {Path(out['path']).name} in {out['slicer']}. {SLICER_HINT}"
    return out


@tool
async def send_to_slicer(path: ModelPath, params: Params = None,
                         parts: Annotated[list[str] | None, Field(description="Printed parts to send (default all "
                                                                              "printed parts)")] = None,
                         expect_revision: Revision = None, timeout: Timeout = DEFAULT_TIMEOUT) -> CallToolResult:
    """Write the printed parts (bought parts left out) in the zero pose to one 3MF, <model dir>/exports/<model>.3mf
    (one object per part, lowest point at Z = 0), then open it in the slicer (printer.json, a known install,
    else the default app).
    Use only when the user asks to print. Not for files only (use export) or the check alone (use check).
    Replaces that 3MF, then starts another program; print-check warnings do not stop it, and a failed launch
    keeps the file. Runs the model's Python with your permissions (timeout default 60 s); first records an
    outside edit as a step.
    Returns path, slicer, checks, warnings, message; errors: {code, message}, e.g. params (nothing to print)."""
    return _reply(await send_to_slicer_run(path, params, parts, expect_revision, timeout))


async def write_printer_bed(path, bed, guard=None, timeout: float = DEFAULT_TIMEOUT, source: str = "viewer") -> dict:
    """008 R4/R5: set `bed` in printer.json (other keys kept), then rebuild and publish, so every page gets the new
    checks. The model file is not changed; its current bytes are captured and built like run_model does."""
    def change(model: Path):
        try:
            printing.write_bed(model.parent, bed)
        except (ValueError, OSError) as e:
            raise ModelError("params", f"printer settings not saved: {e}") from None
        content, head, _ = hist.capture(model, "agent", None)
        return content, head

    return await _change_and_build(path, change, guard, timeout, source)


async def _export_for_viewer(fmt: str, model_path: str, params: dict, revision: str) -> dict:
    """Export ▾ in the viewer: the shown scene's file and params, and its revision as expect_revision (R12)."""
    scene = viewer.state.scene or {}
    r = await export(model_path, fmt, params=params, expect_revision=revision, joints=scene.get("joints") or None)
    return r.structured_content

viewer.export_fn = _export_for_viewer
viewer.history_fn = move_history
viewer.params_fn = write_params
viewer.placement_fn = write_placement
viewer.joints_fn = write_joints
viewer.reference_fn = write_reference
viewer.printer_fn = write_printer_bed
viewer.slicer_fn = send_to_slicer_run


async def _serve() -> None:
    http = viewer.ViewerServer()
    async with anyio.create_task_group() as tg:
        tg.start_soon(http.serve)
        try:
            await mcp.run_stdio_async()  # returns when the client closes stdin
        finally:
            http.stop()


def main() -> None:
    if sys.argv[1:] == ["--version"]:  # 032 R1: `instacad --version` (also the warm-up command in the README)
        from importlib.metadata import version

        print(f"instacad {version('instacad')}")
        return
    try:
        # stdout belongs to MCP; the viewer logs to stderr only.
        anyio.run(_serve)
    finally:
        runner.close()


if __name__ == "__main__":
    main()
