"""Read `PARAMS`, `PARAMS_META`, `PLACEMENTS` and `JOINTS` from a model file with `ast` (no code runs),
apply overrides, and rewrite those blocks in the file bytes."""

import ast
import json
import math
import re


class ModelError(Exception):
    """An error that becomes the tool result `error = {code, message, line?}`."""

    def __init__(self, code: str, message: str, line: int | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.line = line

    def to_dict(self) -> dict:
        d = {"code": self.code, "message": self.message}
        if self.line is not None:
            d["line"] = self.line
        return d


def _targets(node: ast.expr, name: str) -> bool:
    if isinstance(node, ast.Name):
        return node.id == name
    if isinstance(node, (ast.Subscript, ast.Attribute)):
        return _targets(node.value, name)
    if isinstance(node, (ast.Tuple, ast.List)):
        return any(_targets(e, name) for e in node.elts)
    if isinstance(node, ast.Starred):
        return _targets(node.value, name)
    return False


def _parse(source, filename: str = "<model>") -> ast.Module:
    try:
        return ast.parse(source, filename=filename)
    except SyntaxError as e:
        raise ModelError("syntax", f"{e.msg}", e.lineno) from None


def _find_dict_assign(tree: ast.Module, name: str, required: bool):
    """The single top-level `name = {...}` statement, or None when absent and not required."""
    assigns = []
    for stmt in tree.body:
        if isinstance(stmt, ast.Assign):
            targets = stmt.targets
        elif isinstance(stmt, (ast.AnnAssign, ast.AugAssign)):
            targets = [stmt.target]
        else:
            continue
        if any(_targets(t, name) for t in targets):
            assigns.append(stmt)

    if not assigns:
        if required:
            raise ModelError("params", f"the model has no top-level {name} = {{...}} assignment")
        return None
    if len(assigns) > 1:
        lines = ", ".join(str(a.lineno) for a in assigns)
        raise ModelError("params", f"{name} is assigned more than once (lines {lines})", assigns[1].lineno)

    stmt = assigns[0]
    simple = (isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name)) or (
        isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name) and stmt.value is not None
    )
    if not simple:
        raise ModelError("params", f"{name} must be assigned as `{name} = {{...}}`", stmt.lineno)
    if not isinstance(stmt.value, ast.Dict):
        raise ModelError("params", f"{name} must be a literal dict", stmt.lineno)
    return stmt


def _dict_items(stmt, name: str):
    """Yield (key, key_node, value_node) of a literal dict with unique literal str keys."""
    seen = set()
    for key, value in zip(stmt.value.keys, stmt.value.values):
        kline = key.lineno if key is not None else stmt.lineno
        if not (isinstance(key, ast.Constant) and type(key.value) is str):
            raise ModelError("params", f"{name} keys must be literal strings", kline)
        if key.value in seen:
            raise ModelError("params", f"{name} key {key.value!r} appears twice", kline)
        seen.add(key.value)
        yield key.value, key, value


def _literal_value(node: ast.expr, line: int):
    # Negative numbers parse as UnaryOp(USub, Constant).
    negate = False
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        negate = isinstance(node.op, ast.USub)
        node = node.operand
        if not (isinstance(node, ast.Constant) and type(node.value) in (int, float)):
            raise ModelError("params", "PARAMS values must be literal int, float, bool or str", line)
    if not isinstance(node, ast.Constant) or type(node.value) not in (int, float, bool, str):
        raise ModelError("params", "PARAMS values must be literal int, float, bool or str", line)
    value = node.value
    if type(value) is float and not math.isfinite(value):
        raise ModelError("params", "PARAMS values must be finite (no NaN or inf)", line)
    return -value if negate else value


def _literal(node: ast.expr, name: str):
    try:
        return ast.literal_eval(node)
    except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
        raise ModelError("params", f"{name} must contain only literal values", node.lineno) from None


def _is_number(v) -> bool:
    return type(v) in (int, float) and math.isfinite(v)


def _of_type(v, want: type) -> bool:
    if want is float:
        return _is_number(v)
    return type(v) is want


def _vector(v, what: str, line: int | None, positive: bool = False) -> list:
    if not (isinstance(v, (list, tuple)) and len(v) == 3 and all(_is_number(x) for x in v)):
        raise ModelError("params", f"{what} must be a list of three finite numbers", line)
    if positive and not all(x > 0 for x in v):
        raise ModelError("params", f"{what} values must be > 0", line)
    return [float(x) for x in v]


_META_FIELDS = {"min", "max", "step", "unit", "label", "choices"}
_PLACEMENT_FIELDS = ("move", "rotate", "scale")
_IDENTITY = {"move": [0.0, 0.0, 0.0], "rotate": [0.0, 0.0, 0.0], "scale": [1.0, 1.0, 1.0]}


def _parse_meta(stmt, params: dict) -> dict:
    meta = {}
    for key, knode, vnode in _dict_items(stmt, "PARAMS_META"):
        line = knode.lineno
        where = f"PARAMS_META[{key!r}]"
        if key not in params:
            raise ModelError("params", f"PARAMS_META key {key!r} is not in PARAMS", line)
        entry = _literal(vnode, "PARAMS_META")
        if not isinstance(entry, dict):
            raise ModelError("params", f"{where} must be a dict", line)
        unknown = set(entry) - _META_FIELDS
        if unknown:
            raise ModelError("params", f"{where} has unknown fields: {', '.join(sorted(map(str, unknown)))}", line)
        want = type(params[key])
        for f in ("min", "max", "step"):
            if f in entry:
                if want not in (int, float):
                    raise ModelError("params", f"{where}.{f} is allowed only on int and float parameters", line)
                if not _is_number(entry[f]):
                    raise ModelError("params", f"{where}.{f} must be a finite number", line)
        if "step" in entry and not entry["step"] > 0:
            raise ModelError("params", f"{where}.step must be > 0", line)
        if "min" in entry and "max" in entry and entry["min"] > entry["max"]:
            raise ModelError("params", f"{where}: min must be <= max", line)
        for f in ("unit", "label"):
            if f in entry and type(entry[f]) is not str:
                raise ModelError("params", f"{where}.{f} must be a string", line)
        if "choices" in entry:
            ch = entry["choices"]
            if not (isinstance(ch, list) and ch and all(_of_type(c, want) for c in ch)):
                raise ModelError("params", f"{where}.choices must be a non-empty list of {want.__name__}", line)
            if want is float:
                entry["choices"] = [float(c) for c in ch]
        meta[key] = entry
    return meta


def _parse_placements(stmt) -> dict:
    placements = {}
    for part, knode, vnode in _dict_items(stmt, "PLACEMENTS"):
        line = knode.lineno
        where = f"PLACEMENTS[{part!r}]"
        entry = _literal(vnode, "PLACEMENTS")
        if not isinstance(entry, dict):
            raise ModelError("params", f"{where} must be a dict", line)
        unknown = set(entry) - set(_PLACEMENT_FIELDS)
        if unknown:
            raise ModelError("params", f"{where} has unknown fields: {', '.join(sorted(map(str, unknown)))}", line)
        placements[part] = {f: _vector(entry[f], f"{where}.{f}", line, positive=f == "scale") for f in entry}
    return placements


_PART_INFO_KINDS = ("printed", "bought")


def _parse_part_info(stmt) -> dict:
    """012 R1: {part: {kind?, label?, material?, mass_g?, note?}}. Part names are checked in the worker."""
    from instacad.materials import DENSITY

    info = {}
    for part, knode, vnode in _dict_items(stmt, "PART_INFO"):
        line = knode.lineno
        where = f"PART_INFO[{part!r}]"
        entry = _literal(vnode, "PART_INFO")
        if not isinstance(entry, dict):
            raise ModelError("params", f"{where} must be a dict", line)
        unknown = set(entry) - {"kind", "label", "material", "mass_g", "note"}
        if unknown:
            raise ModelError("params", f"{where} has unknown fields: {', '.join(sorted(map(str, unknown)))}", line)
        if "kind" in entry and entry["kind"] not in _PART_INFO_KINDS:
            raise ModelError("params", f"{where}.kind must be \"printed\" or \"bought\"", line)
        if "label" in entry and not (type(entry["label"]) is str and 1 <= len(entry["label"]) <= 80):
            raise ModelError("params", f"{where}.label must be a string of 1 to 80 characters", line)
        if "note" in entry and not (type(entry["note"]) is str and len(entry["note"]) <= 200):
            raise ModelError("params", f"{where}.note must be a string of at most 200 characters", line)
        if "material" in entry and not (type(entry["material"]) is str and entry["material"] in DENSITY):
            raise ModelError("params", f"{where}.material must be one of {', '.join(DENSITY)}", line)
        if "mass_g" in entry and not (_is_number(entry["mass_g"]) and entry["mass_g"] > 0):
            raise ModelError("params", f"{where}.mass_g must be a finite number > 0", line)
        info[part] = entry
    return info


def _range_problem(key: str, value, meta: dict) -> str | None:
    m = meta.get(key) or {}
    if "min" in m and value < m["min"]:
        return f"{key} = {value!r} is below min {m['min']!r}"
    if "max" in m and value > m["max"]:
        return f"{key} = {value!r} is above max {m['max']!r}"
    if "choices" in m and value not in m["choices"]:
        return f"{key} = {value!r} is not one of {m['choices']!r}"
    return None


def _parse_all(tree: ast.Module) -> dict:
    stmt = _find_dict_assign(tree, "PARAMS", required=True)
    params = {
        key: _literal_value(value, getattr(value, "lineno", knode.lineno))
        for key, knode, value in _dict_items(stmt, "PARAMS")
    }
    meta_stmt = _find_dict_assign(tree, "PARAMS_META", required=False)
    meta = _parse_meta(meta_stmt, params) if meta_stmt else {}
    pl_stmt = _find_dict_assign(tree, "PLACEMENTS", required=False)
    placements = _parse_placements(pl_stmt) if pl_stmt else {}
    j_stmt = _find_dict_assign(tree, "JOINTS", required=False)
    joints = _parse_joints(j_stmt) if j_stmt else {}
    r_stmt = _find_dict_assign(tree, "REFERENCES", required=False)
    references = _parse_references(r_stmt) if r_stmt else {}
    i_stmt = _find_dict_assign(tree, "PART_INFO", required=False)
    part_info = _parse_part_info(i_stmt) if i_stmt else {}
    # A file value out of range is only a warning, so an agent's file still builds.
    warnings = []
    for key, value in params.items():
        problem = _range_problem(key, value, meta)
        if problem:
            warnings.append({"key": key, "message": problem})
    return {"params": params, "params_meta": meta, "placements": placements, "joints": joints,
            "references": references, "part_info": part_info, "warnings": warnings}


def parse_model(source, filename: str = "<model>") -> dict:
    """Return {params, params_meta, placements, joints, references, part_info, warnings}; `params` keeps file order.
    `source` is str or bytes. Raises ModelError with code `syntax` or `params`."""
    return _parse_all(_parse(source, filename))


def parse_params(source, filename: str = "<model>") -> dict:
    """Return the `PARAMS` dict. Raises ModelError with code `syntax` or `params`."""
    return parse_model(source, filename)["params"]


def _check_value(key: str, value, params: dict, meta: dict | None):
    if key not in params:
        valid = ", ".join(params) or "(none)"
        raise ModelError("params", f"unknown parameter {key!r}; valid names: {valid}")
    want = type(params[key])
    got = type(value)
    if want is float and got is int:
        value = float(value)
    elif got is not want:
        raise ModelError("params", f"parameter {key!r} must be {want.__name__}, got {got.__name__} {value!r}")
    if type(value) is float and not math.isfinite(value):
        raise ModelError("params", f"parameter {key!r} must be finite, got {value!r}")
    problem = _range_problem(key, value, meta or {})
    if problem:
        raise ModelError("params", problem)
    return value


def apply_overrides(params: dict, overrides: dict | None, meta: dict | None = None) -> dict:
    """Return PARAMS with overrides applied, checked against `meta` ranges and choices.
    Raises ModelError(`params`)."""
    effective = dict(params)
    for key, value in (overrides or {}).items():
        effective[key] = _check_value(key, value, params, meta)
    return effective


# ---- byte-level rewrites -------------------------------------------------------------------

_BOM = b"\xef\xbb\xbf"


class _Source:
    """File bytes plus a map from ast (line, col) to byte offsets. ast columns are UTF-8 byte
    offsets in the line, and the tokenizer skips a BOM, so line 1 is shifted by it."""

    def __init__(self, data: bytes):
        self.data = data
        self.tree = _parse(data)
        self.lines = data.splitlines(keepends=True)  # same breaks as the tokenizer: \r\n, \n, \r
        self.starts = []
        pos = 0
        for ln in self.lines:
            self.starts.append(pos)
            pos += len(ln)
        self.starts.append(pos)
        self.bom = len(_BOM) if data.startswith(_BOM) else 0

    def offset(self, line: int, col: int) -> int:
        return self.starts[line - 1] + col + (self.bom if line == 1 else 0)

    def span(self, node) -> tuple[int, int]:
        return self.offset(node.lineno, node.col_offset), self.offset(node.end_lineno, node.end_col_offset)

    def eol(self, line: int) -> bytes:
        """The line ending of `line`, else the first one in the file, else LF."""
        for ln in [self.lines[line - 1]] + self.lines:
            for e in (b"\r\n", b"\n", b"\r"):
                if ln.endswith(e):
                    return e
        return b"\n"


def _replace_spans(data: bytes, spans: list[tuple[int, int, bytes]]) -> bytes:
    out = data
    for start, end, text in sorted(spans, reverse=True):
        out = out[:start] + text + out[end:]
    return out


def _py_str(s: str) -> str:
    # json.dumps gives a double-quoted literal; check it reads back the same in Python.
    text = json.dumps(s, ensure_ascii=False)
    try:
        text.encode("utf-8")
        ok = ast.literal_eval(text) == s
    except (ValueError, SyntaxError, UnicodeEncodeError):
        ok = False
    if not ok:
        raise ModelError("params", f"cannot write the string {s!r} as a Python literal")
    return text


def _py(value) -> str:
    if type(value) is bool:
        return "True" if value else "False"
    if type(value) is int:
        return str(value)
    if type(value) is float:
        return repr(value)
    if type(value) is str:
        return _py_str(value)
    if isinstance(value, list):
        return "[" + ", ".join(_py(v) for v in value) + "]"
    if isinstance(value, dict):
        return "{" + ", ".join(f"{_py(k)}: {_py(v)}" for k, v in sorted(value.items())) + "}"
    raise ModelError("params", f"cannot write {value!r}")


def _rewrite_dict_values(src: _Source, name: str, changes: dict, field: str | None = None) -> bytes:
    """Replace the value spans of `name = {...}` for the keys in `changes`. With `field`, replace
    `name[key][field]` instead (for 005 JOINTS values). Every other byte stays the same."""
    stmt = _find_dict_assign(src.tree, name, required=True)
    spans = []
    for key, knode, vnode in _dict_items(stmt, name):
        if key not in changes:
            continue
        if field is not None:
            if not isinstance(vnode, ast.Dict):
                raise ModelError("params", f"{name}[{key!r}] must be a literal dict", knode.lineno)
            inner = {k.value: v for k, v in zip(vnode.keys, vnode.values) if isinstance(k, ast.Constant)}
            if field not in inner:
                raise ModelError("params", f"{name}[{key!r}] has no {field!r}", knode.lineno)
            vnode = inner[field]
        start, end = src.span(vnode)  # a UnaryOp span includes the sign
        spans.append((start, end, _py(changes[key]).encode("utf-8")))
    return _replace_spans(src.data, spans)


def _rewrite_dict_block(src: _Source, name: str, value: dict, after: str = "PARAMS") -> bytes:
    """Write the whole `name = {...}` statement in one fixed format (one key per line, keys
    sorted, the file's line ending). If there is none, insert it on a new line right after the
    line where `after` ends (for 004 PLACEMENTS and 006 REFERENCES)."""
    stmt = _find_dict_assign(src.tree, name, required=False)
    anchor = stmt or _find_dict_assign(src.tree, after, required=True)
    eol = src.eol(anchor.end_lineno)
    if value:
        rows = [f"    {_py(k)}: {_py(value[k])},".encode("utf-8") for k in sorted(value)]
        block = eol.join([f"{name} = {{".encode()] + rows + [b"}"])
    else:
        block = f"{name} = {{}}".encode()
    if stmt is not None:
        start, end = src.span(stmt)
        return _replace_spans(src.data, [(start, end, block)])
    end = src.offset(anchor.end_lineno, anchor.end_col_offset)
    line_end = src.starts[anchor.end_lineno]
    rest = src.data[end:line_end].strip()
    if rest and not rest.startswith(b"#"):
        raise ModelError(
            "params", f"cannot add {name}: the line where {after} ends has another statement after it", anchor.end_lineno
        )
    if src.lines[anchor.end_lineno - 1].endswith((b"\n", b"\r")):
        return src.data[:line_end] + block + eol + src.data[line_end:]
    return src.data + eol + block + eol


def rewrite_params(source_bytes: bytes, values: dict) -> bytes:
    """Return the file bytes with the given PARAMS values written in place. Only the byte span
    of each changed value changes. Raises ModelError(`params`) on a bad value; nothing changes."""
    src = _Source(source_bytes)
    model = _parse_all(src.tree)
    params, meta = model["params"], model["params_meta"]
    checked = {k: _check_value(k, v, params, meta) for k, v in values.items()}
    # An equal value keeps its bytes (no `40.` → `40.0` churn).
    changes = {k: v for k, v in checked.items() if not (v == params[k] and type(v) is type(params[k]))}
    out = _rewrite_dict_values(src, "PARAMS", changes)
    if parse_params(out) != {**params, **checked}:
        raise ModelError("params", "the PARAMS rewrite did not read back the same values")
    return out


def rewrite_placements(source_bytes: bytes, part: str, move=None, rotate=None, scale=None) -> bytes:
    """Merge the given fields into PLACEMENTS[part] and rewrite the PLACEMENTS block. An entry
    equal to the identity is removed. Part names are not checked here (the worker does it).
    Raises ModelError(`params`)."""
    if type(part) is not str or not part:
        raise ModelError("params", "part must be a non-empty string")
    src = _Source(source_bytes)
    placements = _parse_all(src.tree)["placements"]
    entry = dict(placements.get(part, {}))
    for f, v in (("move", move), ("rotate", rotate), ("scale", scale)):
        if v is not None:
            entry[f] = _vector(v, f, None, positive=f == "scale")
    if all(entry.get(f, _IDENTITY[f]) == _IDENTITY[f] for f in _PLACEMENT_FIELDS):
        placements.pop(part, None)
    else:
        placements[part] = entry
    return _rewrite_dict_block(src, "PLACEMENTS", placements)


# ---- 005: JOINTS ---------------------------------------------------------------------------

_NAME = re.compile(r"[A-Za-z0-9_-]+")
_JOINT_FIELDS = {"hinge": {"type", "parent", "child", "origin", "axis", "min", "max", "value"},
                 "slider": {"type", "parent", "child", "origin", "axis", "min", "max", "value"},
                 "fixed": {"type", "parent", "child"}}


def _parse_joints(stmt) -> dict:
    joints, parent_of, lines = {}, {}, {}
    for name, knode, vnode in _dict_items(stmt, "JOINTS"):
        line = knode.lineno
        where = f"JOINTS[{name!r}]"
        if not _NAME.fullmatch(name):
            raise ModelError("params", f"joint name {name!r} must match [A-Za-z0-9_-]+", line)
        entry = _literal(vnode, "JOINTS")
        if not isinstance(entry, dict):
            raise ModelError("params", f"{where} must be a dict", line)
        kind = entry.get("type")
        if type(kind) is not str or kind not in _JOINT_FIELDS:
            raise ModelError("params", f"{where}.type must be hinge, slider or fixed", line)
        want = _JOINT_FIELDS[kind]
        if set(entry) != want:
            missing, extra = want - set(entry), set(entry) - want
            what = f"needs {', '.join(sorted(missing))}" if missing else f"has unknown fields: {', '.join(sorted(map(str, extra)))}"
            raise ModelError("params", f"{where} ({kind}) {what}", line)
        for f in ("parent", "child"):
            if not (type(entry[f]) is str and _NAME.fullmatch(entry[f])):
                raise ModelError("params", f"{where}.{f} must be a part name", line)
        if entry["parent"] == entry["child"]:
            raise ModelError("params", f"{where}: parent and child must be different parts", line)
        if entry["child"] in parent_of:
            raise ModelError("params", f"{where}: part {entry['child']!r} is already the child of joint "
                             f"{parent_of[entry['child']]!r}", line)
        parent_of[entry["child"]] = name
        j = {"type": kind, "parent": entry["parent"], "child": entry["child"]}
        if kind != "fixed":
            j["origin"] = _vector(entry["origin"], f"{where}.origin", line)
            axis = _vector(entry["axis"], f"{where}.axis", line)
            big = max(abs(x) for x in axis)
            if big == 0:
                raise ModelError("params", f"{where}.axis must not be all 0", line)
            axis = [x / big for x in axis]  # first to [-1, 1], so the squares neither overflow nor underflow
            norm = math.sqrt(sum(x * x for x in axis))
            j["axis"] = [x / norm for x in axis]
            for f in ("min", "max", "value"):
                if not _is_number(entry[f]):
                    raise ModelError("params", f"{where}.{f} must be a finite number", line)
                j[f] = float(entry[f])
            if not j["min"] <= j["value"] <= j["max"]:
                raise ModelError("params", f"{where}: needs min <= value <= max", line)
        joints[name] = j
        lines[name] = line
    # Cycles: walk up from each joint's child through the parents.
    joint_of = {j["child"]: n for n, j in joints.items()}
    for name, j in joints.items():
        seen, part = set(), j["child"]
        while part in joint_of:
            if part in seen:
                raise ModelError("params", f"JOINTS has a cycle through part {part!r}", lines[name])
            seen.add(part)
            part = joints[joint_of[part]]["parent"]
    return joints


def joint_values(joints: dict) -> dict:
    """{name: value} of the joints that have a value (hinge and slider)."""
    return {n: j["value"] for n, j in joints.items() if j["type"] != "fixed"}


def check_joint_values(joints: dict, values, what: str = "joints") -> dict:
    """Check a whole {name: number} request against JOINTS. Returns the values as floats.
    Raises ModelError(`params`) on any break."""
    if not isinstance(values, dict):
        raise ModelError("params", f"{what} must be an object of joint name -> number")
    out = {}
    for name, v in values.items():
        j = joints.get(name)
        if j is None or j["type"] == "fixed":
            valid = ", ".join(joint_values(joints)) or "(none)"
            kind = "is fixed (no value)" if j else "is unknown"
            raise ModelError("params", f"joint {name!r} {kind}; joints with a value: {valid}")
        if not _is_number(v):
            raise ModelError("params", f"joint {name!r} must be a finite number, got {v!r}")
        if not j["min"] <= v <= j["max"]:
            raise ModelError("params", f"joint {name!r} = {v!r} is outside [{j['min']:g}, {j['max']:g}]")
        out[name] = float(v)
    return out


def rewrite_joint_values(source_bytes: bytes, values: dict) -> bytes:
    """Return the file bytes with the given JOINTS values written in place (only those value spans change).
    Raises ModelError(`params`) on a bad request; nothing changes."""
    src = _Source(source_bytes)
    joints = _parse_all(src.tree)["joints"]
    if not isinstance(values, dict) or not values:
        raise ModelError("params", "values must be a non-empty object of joint name -> number")
    checked = check_joint_values(joints, values, "values")
    changes = {k: v for k, v in checked.items() if v != joints[k]["value"]}
    out = _rewrite_dict_values(src, "JOINTS", changes, field="value") if changes else source_bytes
    got = joint_values(_parse_all(_Source(out).tree)["joints"])
    if got != {**joint_values(joints), **checked}:
        raise ModelError("params", "the JOINTS rewrite did not read back the same values")
    return out


# ---- 006: REFERENCES -----------------------------------------------------------------------

REFERENCE_EXT = (".stl", ".step", ".stp")


def reference_file(file, where: str, line: int | None = None) -> str:
    """A relative path inside imports/ to an STL or STEP file, as `imports/...` with forward slashes."""
    from pathlib import PurePosixPath, PureWindowsPath

    if type(file) is not str or not file:
        raise ModelError("params", f"{where}.file must be a non-empty string", line)
    if PureWindowsPath(file).is_absolute() or PureWindowsPath(file).drive or file.startswith(("/", "\\")):
        raise ModelError("params", f"{where}.file must be relative to the model folder, inside imports/", line)
    p = PurePosixPath(file.replace("\\", "/"))
    if len(p.parts) < 2 or p.parts[0] != "imports" or ".." in p.parts:
        raise ModelError("params", f"{where}.file must be inside imports/, got {file!r}", line)
    if p.suffix.lower() not in REFERENCE_EXT:
        raise ModelError("params", f"{where}.file must be a .stl, .step or .stp file, got {file!r}", line)
    if any(part.startswith(".instacad-import-") for part in p.parts):  # not in the revision (006 review 4)
        raise ModelError("path", f"{where}.file is a temporary import file: {file!r}", line)
    return str(p)


def _parse_references(stmt) -> dict:
    refs = {}
    for name, knode, vnode in _dict_items(stmt, "REFERENCES"):
        line = knode.lineno
        where = f"REFERENCES[{name!r}]"
        if not _NAME.fullmatch(name):
            raise ModelError("params", f"reference name {name!r} must match [A-Za-z0-9_-]+", line)
        entry = _literal(vnode, "REFERENCES")
        if not isinstance(entry, dict):
            raise ModelError("params", f"{where} must be a dict", line)
        unknown = set(entry) - {"file", *_PLACEMENT_FIELDS}
        if unknown:
            raise ModelError("params", f"{where} has unknown fields: {', '.join(sorted(map(str, unknown)))}", line)
        if "file" not in entry:
            raise ModelError("params", f"{where} needs file", line)
        r = {"file": reference_file(entry["file"], where, line)}
        for f in _PLACEMENT_FIELDS:
            r[f] = _vector(entry[f], f"{where}.{f}", line, positive=f == "scale") if f in entry else list(_IDENTITY[f])
        refs[name] = r
    return refs


def rewrite_references(source_bytes: bytes, name: str, file: str | None = None, move=None, rotate=None,
                       scale=None) -> bytes:
    """Add or change REFERENCES[name] (file and placement fields merged) and rewrite the whole REFERENCES block.
    A new block goes after PLACEMENTS, else after PARAMS. A new entry needs `file`. Raises ModelError."""
    if type(name) is not str or not _NAME.fullmatch(name):
        raise ModelError("params", f"reference name {name!r} must match [A-Za-z0-9_-]+")
    src = _Source(source_bytes)
    refs = _parse_all(src.tree)["references"]
    if name not in refs and file is None:
        raise ModelError("part", f"unknown reference {name!r}; valid names: {', '.join(refs) or '(none)'}")
    entry = dict(refs.get(name, {f: list(_IDENTITY[f]) for f in _PLACEMENT_FIELDS}))
    if file is not None:
        entry["file"] = reference_file(file, f"REFERENCES[{name!r}]")
    for f, v in (("move", move), ("rotate", rotate), ("scale", scale)):
        if v is not None:
            entry[f] = _vector(v, f, None, positive=f == "scale")
    refs[name] = entry
    after = "PLACEMENTS" if _find_dict_assign(src.tree, "PLACEMENTS", required=False) else "PARAMS"
    out = _rewrite_dict_block(src, "REFERENCES", refs, after=after)
    if parse_model(out)["references"] != refs:
        raise ModelError("params", "the REFERENCES rewrite did not read back the same values")
    return out
