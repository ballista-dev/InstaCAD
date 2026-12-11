"""Worker supervisor: one spawned process per call, one deadline, one worker at a time.

One spare worker is started ahead of time and has already imported build123d, so a call does not pay the
~3 s import. Each call still uses a fresh process. The user timeout starts when the request is sent.

This is the Python API that the MCP tools (and the viewer in spec 002) call. It never imports build123d.
"""

import hashlib
import io
import json
import multiprocessing
import os
import pickle
import tempfile
import threading
import time
from multiprocessing.connection import wait
from pathlib import Path

import anyio
import anyio.to_thread

from instacad import materials, printing, worker
from instacad.params import ModelError, apply_overrides, check_joint_values, joint_values, parse_model

DEFAULT_TIMEOUT = 60.0
MAX_TIMEOUT = 600.0
LOG_LIMIT = 20_000  # bytes of model stdout+stderr returned in `log`
DEFAULT_MAX_RESULT_BYTES = 200 * 1024 * 1024
STARTUP_TIMEOUT = 60.0  # spawn + import build123d; separate from the user timeout
MAX_OUTPUT_BYTES = 50 * 1024 * 1024  # model stdout+stderr; more kills the worker (too_large)
POLL = 0.25  # s between log-size checks while waiting
IMPORT_TMP_PREFIX = ".instacad-import-"  # step 1 of import_file (006 R2)

_ctx = multiprocessing.get_context("spawn")


def _canonical(d: dict) -> bytes:
    return json.dumps(d, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def imports_list(model) -> list:
    """006 R3: [name, size, mtime_ns] of every file in <model dir>/imports/ (an import in progress left out)."""
    folder = Path(model).parent / "imports"
    out = []
    try:
        for p in sorted(folder.rglob("*")):
            if p.is_file() and not p.name.startswith(IMPORT_TMP_PREFIX):
                st = p.stat()
                out.append([p.relative_to(folder).as_posix(), st.st_size, st.st_mtime_ns])
    except OSError:
        pass
    return out


def revision_of(source: bytes, params: dict, joints: dict | None = None, imports: list | None = None,
                material: str | None = None, print_settings: dict | None = None) -> str:
    """joints: the effective joint values (005 R3); imports: imports_list (006 R3); material: the effective default
    material (012 R8); print_settings: the valid 020 print settings or None. Each is left out when empty (material:
    when PLA), so an older model keeps its revision."""
    data = source + b"\0" + _canonical(params)
    if joints:
        data += b"\0" + _canonical(joints)
    if imports:
        data += b"\0imports" + json.dumps(imports).encode()
    if material and material != materials.DEFAULT:
        data += b"\0material" + material.encode()
    if print_settings:
        data += b"\0print" + _canonical(print_settings)
    return hashlib.sha256(data).hexdigest()[:16]


def printer_inputs(model) -> tuple[str, dict | None, list[dict]]:
    """One read of <model dir>/.instacad/printer.json: the default material (012 R2/R8), the print settings
    (020 R1) and their warnings, as {key, message}."""
    settings, _ = printing.read_printer_settings(Path(model).parent)
    material, warning = materials.resolve_default(settings.get("default_material"))
    ps, ps_warnings = printing.print_settings(settings)
    warnings = [{"key": "default_material", "message": warning}] if warning else []
    return material, ps, warnings + [{"key": "print_settings", "message": m} for m in ps_warnings]


def file_revision(source: bytes, model=None) -> str:
    """The revision of a build of these bytes with no overrides (model: its path, for the imports list)."""
    parsed = parse_model(source)
    material, ps, _ = printer_inputs(model) if model is not None else (None, None, [])
    return revision_of(source, parsed["params"], joint_values(parsed["joints"]),
                       imports_list(model) if model is not None else None, material, ps)


def _read_log(path: str) -> str:
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        data = f.read(LOG_LIMIT)
    text = data.decode("utf-8", errors="replace")
    if size > LOG_LIMIT:
        text += f"\n[log cut: showing {LOG_LIMIT} of {size} bytes]"
    return text


class _Worker:
    """A started worker process: its pipe and its log file."""

    def __init__(self):
        fd, self.log_path = tempfile.mkstemp(prefix="instacad-", suffix=".log")
        os.close(fd)
        self.conn, child_conn = _ctx.Pipe(duplex=True)
        self.proc = _ctx.Process(target=worker.main, args=(child_conn, self.log_path), daemon=True)
        self.proc.start()
        child_conn.close()  # so a dead child shows as EOF on our end
        self.ready = False

    def wait_ready(self, timeout: float) -> bool:
        if not self.ready and wait([self.conn, self.proc.sentinel], timeout=timeout):
            try:
                self.ready = self.conn.poll() and self.conn.recv() == "ready"
            except (EOFError, OSError):
                pass
        return self.ready and self.proc.is_alive()

    def close(self) -> str:
        """Kill if needed, clean up, return the log."""
        if self.proc.is_alive():
            self.proc.kill()
        self.proc.join(5)
        self.conn.close()
        log = _read_log(self.log_path)
        try:
            os.unlink(self.log_path)
        except OSError:
            pass
        return log


class _Unpickler(pickle.Unpickler):
    # Replies hold only plain data and numpy arrays. Refusing other classes keeps build123d/OCP out of
    # the server even if an operation returns a shape by mistake.
    def find_class(self, module, name):
        if module.split(".")[0] in ("builtins", "numpy", "copyreg", "collections"):
            return super().find_class(module, name)
        raise pickle.UnpicklingError(f"refused {module}.{name} in a worker reply")


def _serve(w: _Worker, request: dict, timeout: float) -> dict:
    """Send the request to a ready worker and wait for its reply or death, with one deadline."""
    deadline = time.monotonic() + timeout
    try:
        w.conn.send(request)
    except OSError:
        pass  # it died; the wait below sees that
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return {"error": {"code": "timeout", "message": f"the call took longer than {timeout:g} s"}}
        ready = wait([w.conn, w.proc.sentinel], timeout=min(remaining, POLL))
        if not ready:
            if os.path.getsize(w.log_path) > MAX_OUTPUT_BYTES:
                return {"error": {"code": "too_large", "message": f"the model wrote more than "
                                  f"{MAX_OUTPUT_BYTES // 2**20} MB of output (stdout/stderr); the worker was stopped"}}
            continue
        if w.conn in ready:
            try:
                data = w.conn.recv_bytes(request["max_result_bytes"] + 4096)
            except (EOFError, OSError):
                pass  # it died before or while sending
            else:
                try:
                    return _Unpickler(io.BytesIO(data)).load()
                except pickle.UnpicklingError as e:
                    return {"error": {"code": "bad_result", "message": str(e)}}
        if ready:
            w.proc.join(1)
            return {"error": {"code": "worker_died",
                              "message": f"the worker exited with code {w.proc.exitcode} before it returned a result"}}


def check_timeout(timeout: float) -> None:
    if not (0 < timeout <= MAX_TIMEOUT):
        raise ModelError("params", f"timeout must be in (0, {MAX_TIMEOUT:g}] seconds, got {timeout!r}")


def _prepare(path, params, source_bytes: bytes | None = None, joints=None,
             zero_pose: bool = False) -> tuple[Path, str, dict, str, dict]:
    model = Path(path).resolve()
    if source_bytes is None:
        try:
            source_bytes = model.read_bytes()
        except OSError as e:
            raise ModelError("path", f"cannot read model file {str(model)!r}: {e.strerror or e}") from None
    try:
        try:
            source = source_bytes.decode("utf-8")
        except UnicodeDecodeError as e:
            raise ModelError("syntax", f"the model file is not UTF-8: {e}") from None
        parsed = parse_model(source, str(model))
    except ModelError as e:
        # The file still has an identity: a failed undo/restore must return the revision it moved to (003 R6).
        e.revision = revision_of(source_bytes, {}, None, imports_list(model))
        raise
    effective = apply_overrides(parsed["params"], params, parsed["params_meta"])
    # The whole joints argument is checked here, before any worker runs (005 R2).
    parsed["joint_values"] = {**joint_values(parsed["joints"]),
                              **check_joint_values(parsed["joints"], joints if joints is not None else {})}
    imports = imports_list(model)
    # 012 R8, 020 R5: printer.json is read once per call; the same material and print settings go into the
    # revision and to the worker.
    material, ps, warnings = printer_inputs(model)
    parsed["default_material"], parsed["print_settings"] = material, ps
    parsed["warnings"] = [*parsed["warnings"], *warnings]
    if zero_pose:  # export pose="zero": the result and its revision say what was built
        # The revision of the requested pose, so an expect_revision from run_model still matches (007 review 2).
        parsed["requested_revision"] = revision_of(source_bytes, effective, parsed["joint_values"], imports, material,
                                                   ps)
        parsed["joint_values"] = dict.fromkeys(parsed["joint_values"], 0.0)
    revision = revision_of(source_bytes, effective, parsed["joint_values"], imports, material, ps)
    return model, source, effective, revision, parsed


def _remove_temps(out_dir: str | None) -> None:
    """After a failed export: a killed or timed-out worker cannot clean up its own temp files."""
    if out_dir and os.path.isdir(out_dir):
        for p in Path(out_dir).glob("*" + worker.TMP_SUFFIX):
            try:
                if p.is_file():
                    p.unlink()
            except OSError:
                pass


class Runner:
    """Runs one operation on a model file in a fresh worker process."""

    def __init__(self, max_result_bytes: int = DEFAULT_MAX_RESULT_BYTES):
        self.max_result_bytes = max_result_bytes
        self._lock = threading.Lock()  # held by the waiting thread, so it works across event loops
        self._spare: _Worker | None = None

    def start_spare(self) -> None:
        if self._spare is None:
            self._spare = _Worker()

    def close(self) -> None:
        """Kill the spare. Call on server exit and in tests."""
        with self._lock:
            if self._spare is not None:
                self._spare.close()
                self._spare = None

    def _call(self, request: dict, timeout: float) -> tuple[dict, str]:
        with self._lock:
            self.start_spare()
            w, self._spare = self._spare, None
            if not w.wait_ready(STARTUP_TIMEOUT):
                w.close()  # a broken spare never fails the call: start a fresh one
                w = _Worker()
                if not w.wait_ready(STARTUP_TIMEOUT):
                    log = w.close()
                    return {"error": {"code": "worker_died", "message": "the worker did not start"}}, log
            self._spare = _Worker()  # starts importing while this call runs
            try:
                reply = _serve(w, request, timeout)
            finally:
                log = w.close()
            return reply, log

    def part_names(self, path, source: bytes, timeout: float = DEFAULT_TIMEOUT) -> list[str]:
        """Blocking (call from a thread): build these bytes with no overrides, PLACEMENTS or JOINTS and return the
        part names, to check a name before a write (004 review). Raises ModelError."""
        model, text, params, _, parsed = _prepare(path, None, source)
        request = {"op": "build", "path": str(model), "source": text, "params": params, "placements": {},
                   "references": parsed["references"], "args": {}, "max_result_bytes": self.max_result_bytes}
        reply, _ = self._call(request, timeout)
        if "error" in reply:
            e = reply["error"]
            raise ModelError(e["code"], e["message"], e.get("line"))
        return [p["name"] for p in reply["result"]["parts"]]

    async def probe(self, file: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[dict, str]:
        """006 R2 step 2: read and check an import file in a worker. Returns (reply, log)."""
        request = {"op": "probe", "args": {"file": str(file)}, "max_result_bytes": self.max_result_bytes}
        return await anyio.to_thread.run_sync(self._call, request, timeout)

    async def doctor(self, timeout: float = DEFAULT_TIMEOUT) -> tuple[dict, str]:
        request = {"op": "doctor", "max_result_bytes": self.max_result_bytes}
        return await anyio.to_thread.run_sync(self._call, request, timeout)

    async def run(self, path: str | os.PathLike, op: str = "build", params: dict | None = None,
                  timeout: float = DEFAULT_TIMEOUT, expect_revision: str | None = None,
                  args: dict | None = None, source: bytes | None = None, joints: dict | None = None) -> dict:
        """Return {revision, params, warnings, model_info, log, result} or {revision?, ..., log, error}.
        Never raises ModelError.

        `source`: build these bytes instead of reading the file (the bytes a history capture just read, 003 R3).
        `joints`: overrides for JOINTS values, this call only (005 R2). args["pose"] == "zero" builds every joint at 0.
        """
        out: dict = {"log": ""}
        try:
            check_timeout(timeout)
            # File read, parse and hash in a thread: a big file must not block the event loop.
            model, source, out["params"], out["revision"], parsed = await anyio.to_thread.run_sync(
                _prepare, path, params, source, joints, (args or {}).get("pose") == "zero")
            if parsed["joints"]:
                out["joints"] = parsed["joint_values"]
            out["warnings"] = parsed["warnings"]
            # For the viewer scene (004 R7); server.py takes it out of the tool reply.
            out["model_info"] = {"file_params": parsed["params"], "param_order": list(parsed["params"]),
                                 "param_types": {k: type(v).__name__ for k, v in parsed["params"].items()},
                                 "params_meta": parsed["params_meta"], "placements": parsed["placements"],
                                 "joint_defs": parsed["joints"], "joints": parsed["joint_values"],
                                 "reference_defs": parsed["references"]}
            if expect_revision is not None and expect_revision not in (out["revision"],
                                                                        parsed.get("requested_revision")):
                raise ModelError("stale_revision",
                                 f"expected revision {expect_revision}, the file is now {out['revision']}")
            values = parsed["joint_values"]
            request = {"op": op, "path": str(model), "source": source, "params": out["params"],
                       "placements": parsed["placements"], "joints": parsed["joints"], "joint_values": values,
                       "references": parsed["references"],
                       "part_info": parsed["part_info"], "default_material": parsed["default_material"],
                       "print_settings": parsed["print_settings"], "args": args or {},
                       "max_result_bytes": self.max_result_bytes}
            reply, out["log"] = await anyio.to_thread.run_sync(self._call, request, timeout)
        except ModelError as e:
            out["error"] = e.to_dict()
            if getattr(e, "revision", None) and "revision" not in out:
                out["revision"] = e.revision
            return out
        if "error" in reply:
            out["error"] = reply["error"]
            if op in ("export", "slicer"):
                _remove_temps((args or {}).get("out_dir"))
        else:
            out["result"] = reply["result"]
        return out
