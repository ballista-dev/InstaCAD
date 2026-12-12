"""Printer settings, bed fit, slicer detection and the detached slicer start (spec 008).

Server side and stdlib only: the worker imports `fits_bed` too, so keep this module import-light.
"""

from __future__ import annotations

import glob
import itertools
import json
import math
import os
import posixpath
import subprocess
import sys
import tempfile
from pathlib import Path

DEFAULT_BED = [256.0, 256.0, 256.0]
BED_MIN, BED_MAX = 10.0, 2000.0
FIT_TOL = 0.01

_WIN_SLICERS = [
    # (folder under a root, exe name or glob)
    ("Bambu Studio", "bambu-studio.exe"),
    ("OrcaSlicer", "orca-slicer.exe"),
    (os.path.join("Prusa3D", "PrusaSlicer"), "prusa-slicer.exe"),
    ("PrusaSlicer", "prusa-slicer.exe"),
    ("UltiMaker Cura *", "UltiMaker-Cura.exe"),  # Cura installs into a versioned folder
    ("Ultimaker Cura *", "Ultimaker-Cura.exe"),
]
_MAC_APPS = ["BambuStudio.app", "OrcaSlicer.app", "PrusaSlicer.app", "UltiMaker Cura.app"]


def settings_path(model_dir) -> Path:
    return Path(model_dir) / ".instacad" / "printer.json"


def _check_bed(bed) -> list[float]:
    if not isinstance(bed, (list, tuple)) or len(bed) != 3:
        raise ValueError("bed must be three numbers")
    out = []
    for v in bed:
        # bool is an int subclass; true/false in JSON is not a size
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
            raise ValueError("bed sizes must be finite numbers")
        if not BED_MIN <= v <= BED_MAX:
            raise ValueError(f"bed sizes must be from {BED_MIN:g} to {BED_MAX:g} mm")
        out.append(float(v))
    return out


def read_printer_settings(model_dir) -> tuple[dict, list[str]]:
    """Return (settings, warnings). settings always has a valid `bed`; `slicer` only when set and valid."""
    path = settings_path(model_dir)
    settings: dict = {"bed": list(DEFAULT_BED)}
    warnings: list[str] = []
    if not path.exists():
        return settings, warnings
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return settings, [f"{path}: cannot read ({e}); using the default bed 256 x 256 x 256 mm"]
    if not isinstance(raw, dict):
        return settings, [f"{path}: not a JSON object; using the default bed 256 x 256 x 256 mm"]
    settings.update({k: v for k, v in raw.items() if k not in ("bed", "slicer")})
    if "bed" in raw:
        try:
            settings["bed"] = _check_bed(raw["bed"])
        except ValueError as e:
            warnings.append(f"{path}: bad bed ({e}); using the default bed 256 x 256 x 256 mm")
    if "slicer" in raw:
        if isinstance(raw["slicer"], str) and raw["slicer"].strip():
            settings["slicer"] = raw["slicer"]
        else:
            warnings.append(f"{path}: slicer must be a path string; using auto-detect")
    return settings, warnings


PRINT_KEYS = {"infill_percent": (0.0, 100.0, "from 0 to 100"), "wall_mm": (0.0, 10.0, "more than 0 and at most 10")}


def print_settings(settings: dict) -> tuple[dict | None, list[str]]:
    """020 R1: (the valid {infill_percent, wall_mm} as floats, or None; warnings). Both keys or no estimate."""
    out, warnings = {}, []
    for key, (lo, hi, text) in PRINT_KEYS.items():
        if key not in settings:
            continue
        v = settings[key]
        try:  # a huge JSON integer makes math.isfinite raise OverflowError (020 code review 1)
            ok = not isinstance(v, bool) and isinstance(v, (int, float)) and math.isfinite(v) and (
                lo <= v <= hi if key == "infill_percent" else lo < v <= hi)
        except OverflowError:
            ok = False
        if ok:
            out[key] = float(v)
        else:
            warnings.append(f"printer.json: {key} must be a number {text}, got {v!r}; no printed mass estimate")
    present = [k for k in PRINT_KEYS if k in settings]
    if len(present) == 1:
        missing = next(k for k in PRINT_KEYS if k not in settings)
        warnings.append(f"printer.json: {present[0]} is set but {missing} is missing; no printed mass estimate")
    return (out if len(out) == 2 else None), warnings


def write_bed(model_dir, bed) -> None:
    """Set `bed` in printer.json, keeping every other key. Atomic: temp file + os.replace."""
    bed = _check_bed(bed)
    path = settings_path(model_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        data = {}
    # Any other read error or bad JSON raises: the file is never replaced with less than it had (008 review 2).
    if not isinstance(data, dict):
        raise ValueError(f"{path} is not a JSON object; fix or delete it first")
    data["bed"] = bed
    fd, tmp = tempfile.mkstemp(prefix=".printer-", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
            f.write("\n")
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def fits_bed(size_xyz, bed) -> str:
    """'yes' if the bbox fits as is, 'rotated' if one of the 6 axis permutations fits, else 'no'."""
    size = [float(s) for s in size_xyz]
    b = [float(x) for x in bed]

    def fits(s):
        return all(si <= bi + FIT_TOL for si, bi in zip(s, b))

    if fits(size):
        return "yes"
    if any(fits(p) for p in itertools.permutations(size)):
        return "rotated"
    return "no"


def known_slicer_paths(env=os.environ, platform=sys.platform) -> list[str]:
    """Candidate install paths for this platform (not checked for existence)."""
    if platform == "darwin":  # 033 R8: also an app installed for one user only (~/Applications)
        home = env.get("HOME") or os.path.expanduser("~")
        return [f"/Applications/{a}" for a in _MAC_APPS] + [posixpath.join(home, "Applications", a) for a in _MAC_APPS]
    if not platform.startswith("win"):
        return []
    roots = [env.get("ProgramFiles"), env.get("ProgramFiles(x86)")]
    if env.get("LOCALAPPDATA"):
        roots.append(os.path.join(env["LOCALAPPDATA"], "Programs"))
    out: list[str] = []
    for folder, exe in _WIN_SLICERS:
        for root in roots:
            if not root:
                continue
            pattern = os.path.join(root, folder, exe)
            if "*" in folder:
                out.extend(sorted(glob.glob(pattern), reverse=True))  # newest version first
            else:
                out.append(pattern)
    return out


def _kind_for(path: str, platform: str) -> str:
    return "app" if platform == "darwin" and path.rstrip("/").endswith(".app") else "exe"


SCRIPT_EXT = (".cmd", ".bat")


def resolve_slicer(model_dir, env=os.environ, known_paths=None, platform=sys.platform):
    """Return (kind, path_or_none, warnings). kind: 'exe', 'app' (macOS bundle) or 'default'.

    A .cmd or .bat file runs through cmd.exe, which re-parses the file path; only INSTACAD_SLICER (for tests, with the
    fake slicer shim) may name one. printer.json and the known paths skip it with a warning (008 review 3)."""
    warnings: list[str] = []
    env_path = env.get("INSTACAD_SLICER")
    if env_path:
        if os.path.exists(env_path):
            return _kind_for(env_path, platform), env_path, warnings
        warnings.append(f"INSTACAD_SLICER: {env_path} does not exist; trying the next slicer source")
    settings, _ = read_printer_settings(model_dir)  # file warnings come from the checks, not here
    cfg = settings.get("slicer")
    if cfg and cfg.lower().endswith(SCRIPT_EXT):
        warnings.append(f"{settings_path(model_dir)}: slicer {cfg} is a .cmd or .bat script; skipped")
        cfg = None
    if cfg:
        if os.path.exists(cfg):
            return _kind_for(cfg, platform), cfg, warnings
        warnings.append(f"{settings_path(model_dir)}: slicer {cfg} does not exist; trying the next slicer source")
    if known_paths is None:
        known_paths = known_slicer_paths(env, platform)
    for p in known_paths:
        if p.lower().endswith(SCRIPT_EXT):
            warnings.append(f"{p} is a .cmd or .bat script; skipped")
            continue
        if os.path.exists(p):
            return _kind_for(p, platform), p, warnings
    return "default", None, warnings


def launch(kind: str, path, file, platform=sys.platform) -> None:
    """Start the slicer on `file`, detached, with null streams so it can never write into the MCP stream.

    Raises OSError with the reason on failure.
    """
    file = str(file)
    if kind == "default":
        if platform.startswith("win"):
            os.startfile(file)  # type: ignore[attr-defined]  # Windows only
            return
        args = ["open", file] if platform == "darwin" else ["xdg-open", file]
    elif kind == "app":
        args = ["open", "-a", str(path), file]
    elif kind == "exe":
        args = [str(path), file]
    else:
        raise OSError(f"unknown slicer kind {kind!r}")
    kwargs: dict = dict(
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True
    )
    if platform.startswith("win"):
        kwargs["creationflags"] = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kwargs["start_new_session"] = True
    try:
        subprocess.Popen(args, **kwargs)
    except OSError as e:
        raise OSError(f"cannot start slicer {args[0]}: {e.strerror or e}") from e
