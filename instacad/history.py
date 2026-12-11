"""Snapshot history per model file (spec 003): blobs by sha256 and a `tree.json` of nodes.

Store: `<dir>/.instacad/history/<name>/` holds `<sha256>` blob files and `tree.json`
`{version, head, nodes: [{id, parent, sha, author, label, time, redo_child}]}`.

Write order is always blob -> tree.json -> model file, each through a temp file and `os.replace`, so a crash
between steps leaves a state that the next `capture` repairs (003 R2, R3).

The functions here are synchronous (small file I/O). Callers hold `model_lock(path)` around each call and around
the build that uses the captured bytes; this module does not take the lock itself.
"""

import ast
import contextlib
import datetime
import difflib
import hashlib
import json
import os
import tempfile
from collections.abc import Callable
from pathlib import Path

import anyio

from instacad.params import ModelError, parse_params

LABEL_MAX = 80

_locks: dict[str, anyio.Lock] = {}


def _key(path) -> str:
    return os.path.normcase(str(Path(path).resolve()))


@contextlib.asynccontextmanager
async def model_lock(path):
    """Serialize all history operations (and the build after a capture) on one model file."""
    lock = _locks.setdefault(_key(path), anyio.Lock())
    async with lock:
        yield


# --- store -------------------------------------------------------------------------------------------------------


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _hist_dir(path: Path) -> Path:
    return path.parent / ".instacad" / "history" / path.stem


def _write_temp(target: Path, data: bytes) -> str:
    """Write and close a temp file next to `target`; return its path (the caller renames or removes it)."""
    fd, tmp = tempfile.mkstemp(dir=target.parent, prefix=target.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise
    return tmp


def _atomic_write(target: Path, data: bytes, before_rename: Callable[[], None] | None = None) -> None:
    tmp = _write_temp(target, data)
    try:
        if before_rename:
            before_rename()
        os.replace(tmp, target)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


def _history_error(path: Path, what: str) -> ModelError:
    hd = _hist_dir(path)
    return ModelError(
        "history",
        f"{what}. Fix: move the folder {hd} aside (InstaCAD then starts a new history for {path.name}).",
    )


def _load(path: Path) -> dict:
    tf = _hist_dir(path) / "tree.json"
    try:
        raw = tf.read_bytes()
    except FileNotFoundError:
        return {"version": 0, "head": None, "nodes": []}
    except OSError as e:
        raise _history_error(path, f"cannot read {tf}: {e}") from None
    try:
        data = json.loads(raw.decode("utf-8"))
        ok = _valid_tree(data)
    except (ValueError, UnicodeDecodeError):
        ok = False
    if not ok:
        raise _history_error(path, f"{tf} is not a valid history file")
    return data


def _valid_tree(data) -> bool:
    """The whole graph, not only the JSON: a cycle or a bad reference would make undo loop or pick wrong nodes."""
    if not (isinstance(data, dict) and type(data.get("version")) is int and isinstance(data.get("nodes"), list)):
        return False
    nodes = data["nodes"]
    if not all(isinstance(n, dict) and isinstance(n.get("id"), str) for n in nodes):
        return False
    by_id = {n["id"]: n for n in nodes}
    if len(by_id) != len(nodes):
        return False
    for n in nodes:
        sha, parent, redo = n.get("sha"), n.get("parent"), n.get("redo_child")
        if not (isinstance(sha, str) and len(sha) == 64 and all(c in "0123456789abcdef" for c in sha)):
            return False
        if parent is not None and (not isinstance(parent, str) or parent not in by_id):
            return False
        if redo is not None and (not isinstance(redo, str) or by_id.get(redo, {}).get("parent") != n["id"]):
            return False
    if nodes and sum(n["parent"] is None for n in nodes) != 1:
        return False
    # Every node must reach the root without a cycle. `reaches` keeps the walk linear in the number of nodes.
    reaches: set = set()
    for n in nodes:
        walk: set = set()
        while n["id"] not in reaches and n["parent"] is not None:
            if n["id"] in walk:
                return False
            walk.add(n["id"])
            n = by_id[n["parent"]]
        reaches |= walk | {n["id"]}
    head = data.get("head")
    return head in by_id if nodes else head is None


def _save(path: Path, data: dict) -> None:
    data["version"] += 1
    _atomic_write(_hist_dir(path) / "tree.json", json.dumps(data, ensure_ascii=False, indent=1).encode("utf-8"))


def _put_blob(path: Path, content: bytes) -> str:
    sha = _sha(content)
    hd = _hist_dir(path)
    hd.mkdir(parents=True, exist_ok=True)
    blob = hd / sha
    if not blob.exists():
        _atomic_write(blob, content)
    return sha


def _get_blob(path: Path, sha: str) -> bytes:
    blob = _hist_dir(path) / sha
    try:
        content = blob.read_bytes()
    except OSError:
        content = None
    if content is None or _sha(content) != sha:
        raise ModelError("history", f"history snapshot {blob} is missing or damaged; nothing was changed")
    return content


def _node(data: dict, node_id: str | None) -> dict | None:
    for n in data["nodes"]:
        if n["id"] == node_id:
            return n
    return None


def _now() -> str:
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def _add_node(data: dict, sha: str, author: str, label: str) -> str:
    # Ids are never reused because nodes are never deleted (R7).
    node_id = f"n{len(data['nodes']) + 1}"
    parent = data["head"]
    data["nodes"].append(
        {"id": node_id, "parent": parent, "sha": sha, "author": author, "label": label, "time": _now(), "redo_child": None}
    )
    if parent is not None:
        _node(data, parent)["redo_child"] = node_id
    data["head"] = node_id
    return node_id


# --- labels (R5) -------------------------------------------------------------------------------------------------


def _clip(label: str) -> str:
    label = " ".join(label.split())
    return label if len(label) <= LABEL_MAX else label[: LABEL_MAX - 1] + "…"


def _params_spans(content: bytes):
    """Return (masked bytes, [(key, value source text)]) for the PARAMS dict, or None if it does not parse."""
    try:
        text = content.decode("utf-8")
        parse_params(text)
        tree = ast.parse(text)
    except (UnicodeDecodeError, ModelError, SyntaxError, ValueError):
        return None
    stmt = next(
        s
        for s in tree.body
        if isinstance(s, (ast.Assign, ast.AnnAssign)) and isinstance(s.value, ast.Dict)
        and isinstance(s.targets[0] if isinstance(s, ast.Assign) else s.target, ast.Name)
        and (s.targets[0] if isinstance(s, ast.Assign) else s.target).id == "PARAMS"
    )
    # ast columns are UTF-8 byte offsets within a line; lines split the way the tokenizer does.
    starts, pos = [], 0
    for line in content.splitlines(keepends=True):
        starts.append(pos)
        pos += len(line)
    spans = []
    for k, v in zip(stmt.value.keys, stmt.value.values):
        a = starts[v.lineno - 1] + v.col_offset
        b = starts[v.end_lineno - 1] + v.end_col_offset
        spans.append((k.value, a, b))
    masked, last, values = b"", 0, []
    for key, a, b in spans:
        masked += content[last:a] + b"\0"
        values.append((key, content[a:b].decode("utf-8")))
        last = b
    return masked + content[last:], values


def make_label(old: bytes | None, new: bytes, filename: str) -> str:
    if old is None:
        return _clip(f"Opened {filename}")
    po, pn = _params_spans(old), _params_spans(new)
    if po and pn and po[0] == pn[0] and [k for k, _ in po[1]] == [k for k, _ in pn[1]]:
        changes = [f"{k} {a} → {b}" for (k, a), (_, b) in zip(po[1], pn[1]) if a != b]
        if changes:
            label = ", ".join(changes[:2])
            if len(changes) > 2:
                label += f" +{len(changes) - 2} more"
            return _clip(label)
    added, removed = _diff_counts(old, new)
    return _clip(f"Edited {filename} (+{added} −{removed} lines)")


def _diff_counts(old: bytes, new: bytes) -> tuple[int, int]:
    added = removed = 0
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, old.splitlines(), new.splitlines(), autojunk=False).get_opcodes():
        removed += i2 - i1 if op in ("delete", "replace") else 0
        added += j2 - j1 if op in ("insert", "replace") else 0
    return added, removed


# --- public API --------------------------------------------------------------------------------------------------


def tree(path) -> dict:
    """Return `{version, head, nodes}` as stored on disk."""
    data = _load(Path(path))
    return {"version": data["version"], "head": data["head"], "nodes": data["nodes"]}


def _read(path: Path) -> bytes:
    try:
        return path.read_bytes()
    except OSError as e:
        raise ModelError("file", f"cannot read {path}: {e}") from None


def _capture(path: Path, author: str, note: str | None, data: dict) -> tuple[bytes, str, bool]:
    content = _read(path)
    sha = _sha(content)
    head = _node(data, data["head"])
    if head is not None and head["sha"] == sha:
        return content, head["id"], False
    if note:
        label = _clip(note)
    else:
        old = _get_blob(path, head["sha"]) if head is not None else None
        label = make_label(old, content, path.name)
    _put_blob(path, content)
    node_id = _add_node(data, sha, author, label)
    _save(path, data)
    return content, node_id, True


def capture(path, author: str, note: str | None = None) -> tuple[bytes, str, bool]:
    """Read the model file once; if it differs from head, add a child of head. Returns (bytes, node id, created)."""
    path = Path(path)
    return _capture(path, author, note, _load(path))


def _commit(path: Path, data: dict, before: dict, base_sha: str, content: bytes) -> None:
    """Blob -> tree.json -> model file. `data` is the new tree; `before` is a copy of the tree on disk."""
    _put_blob(path, content)
    _save(path, data)

    def check():
        # Last check after the temp file is written and closed, just before the rename (003 R6): never overwrite
        # a change made after the capture.
        if _sha(_read(path)) != base_sha:
            before["version"] = data["version"]
            _save(path, before)
            raise ModelError("history", f"{path.name} changed on disk during the write; nothing was written. "
                                        "Try again.")

    _atomic_write(path, content, check)


def _move(path: Path, pick: Callable[[dict], dict], before_check: Callable[[], None] | None) -> tuple[bytes, str]:
    data = _load(path)
    base, _, _ = _capture(path, "agent", None, data)
    target = pick(data)
    content = _get_blob(path, target["sha"])
    if before_check:
        before_check()
    if _sha(_read(path)) != _sha(base):
        raise ModelError("history", f"{path.name} changed on disk during the write; nothing was written. Try again.")
    before = json.loads(json.dumps(data))
    # redo_child along the path root -> target: each step remembers where head went (R6).
    node = target
    while node["parent"] is not None:
        parent = _node(data, node["parent"])
        parent["redo_child"] = node["id"]
        node = parent
    data["head"] = target["id"]
    _commit(path, data, before, _sha(base), content)
    return content, target["id"]


def undo(path, before_check: Callable[[], None] | None = None) -> tuple[bytes, str]:
    """Capture, then move head to its parent and write its content. Returns (new bytes, new head id)."""

    def pick(data):
        head = _node(data, data["head"])
        if head["parent"] is None:
            raise ModelError("history", "nothing to undo: this is the first step in the history")
        return _node(data, head["parent"])

    return _move(Path(path), pick, before_check)


def redo(path, before_check: Callable[[], None] | None = None) -> tuple[bytes, str]:
    """Capture, then move head to its redo_child (else the newest child). Returns (new bytes, new head id)."""

    def pick(data):
        head = _node(data, data["head"])
        children = [n for n in data["nodes"] if n["parent"] == head["id"]]
        if not children:
            raise ModelError("history", "nothing to redo: this step has no later steps")
        return _node(data, head["redo_child"]) or children[-1]

    return _move(Path(path), pick, before_check)


def restore(path, node_id: str, before_check: Callable[[], None] | None = None) -> tuple[bytes, str]:
    """Capture, then move head to any node and write its content. Returns (new bytes, new head id)."""

    def pick(data):
        node = _node(data, node_id)
        if node is None:
            raise ModelError("history", f"no history step {node_id!r} for this model")
        return node

    return _move(Path(path), pick, before_check)


def write(
    path,
    new_bytes_fn: Callable[[bytes], bytes],
    author: str,
    label: str | Callable[[bytes, bytes], str | None] | None = None,
    retry: bool = True,
    before_check: Callable[[], None] | None = None,
) -> tuple[bytes, str]:
    """Rewrite the model file from its captured content (004 R4). Returns (new bytes, head id).

    Captures the on-disk content as `agent`, computes `new_bytes_fn(captured)`, then checks the sha again before
    the blob write. With `retry`, one outside change is captured (as `agent`) and the rewrite is computed again on
    it; a second change fails with `history`. The new node is a child of the last captured node.
    `label` may be a function of (old bytes, new bytes); None falls back to the 003 automatic label.
    """
    path = Path(path)
    data = _load(path)
    base, _, _ = _capture(path, "agent", None, data)
    new = new_bytes_fn(base)
    for attempt in range(2):
        if before_check:
            before_check()
        if _sha(_read(path)) == _sha(base):
            break
        if not retry or attempt == 1:
            raise ModelError("history", f"{path.name} changed on disk during the write; nothing was written. Try again.")
        base, _, _ = _capture(path, "agent", None, data)
        new = new_bytes_fn(base)
    if _sha(new) == _sha(base):
        return base, data["head"]
    before = json.loads(json.dumps(data))
    # Head is the last captured node, so the new node becomes its child.
    if callable(label):
        label = label(base, new)
    node_id = _add_node(data, _sha(new), author, _clip(label) if label else make_label(base, new, path.name))
    _commit(path, data, before, _sha(base), new)
    return new, node_id
