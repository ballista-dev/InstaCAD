"""Spec 008: printer settings, bed fit, slicer resolution and launch (instacad/printing.py)."""

from __future__ import annotations

import json
import os
import shutil
import sys
import time
from pathlib import Path

import pytest

from instacad import printing
from instacad.printing import fits_bed, launch, read_printer_settings, resolve_slicer, settings_path, write_bed

FIXTURES = Path(__file__).parent / "fixtures"


def _write_settings(model_dir: Path, data) -> Path:
    p = model_dir / ".instacad" / "printer.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
    return p


# --- settings ---------------------------------------------------------------------------------------


def test_settings_default_when_missing(tmp_path):
    settings, warnings = read_printer_settings(tmp_path)
    assert settings == {"bed": [256.0, 256.0, 256.0]}
    assert warnings == []


def test_settings_valid_keeps_unknown_keys(tmp_path):
    _write_settings(tmp_path, {"bed": [180, 200.5, 300], "slicer": "C:/x/slicer.exe", "nozzle": 0.4})
    settings, warnings = read_printer_settings(tmp_path)
    assert settings == {"bed": [180.0, 200.5, 300.0], "slicer": "C:/x/slicer.exe", "nozzle": 0.4}
    assert warnings == []


@pytest.mark.parametrize(
    "bed",
    [[256, 256], [256, 256, 256, 1], [9, 256, 256], [256, 2001, 256], [256, "a", 256], [True, 256, 256], "256"],
)
def test_settings_bad_bed_gives_default_and_warning(tmp_path, bed):
    p = _write_settings(tmp_path, {"bed": bed, "slicer": "s.exe"})
    settings, warnings = read_printer_settings(tmp_path)
    assert settings["bed"] == [256.0, 256.0, 256.0]
    assert settings["slicer"] == "s.exe"
    assert len(warnings) == 1 and str(p) in warnings[0]


def test_settings_nonfinite_bed(tmp_path):
    p = _write_settings(tmp_path, '{"bed": [NaN, 256, 256]}')  # Python's json accepts NaN; the schema must not
    settings, warnings = read_printer_settings(tmp_path)
    assert settings["bed"] == [256.0, 256.0, 256.0]
    assert str(p) in warnings[0]


@pytest.mark.parametrize("text", ["{not json", "[1, 2, 3]", ""])
def test_settings_bad_file_gives_defaults_and_warning(tmp_path, text):
    p = _write_settings(tmp_path, text)
    settings, warnings = read_printer_settings(tmp_path)
    assert settings == {"bed": [256.0, 256.0, 256.0]}
    assert len(warnings) == 1 and str(p) in warnings[0]


def test_settings_bad_slicer_type(tmp_path):
    p = _write_settings(tmp_path, {"slicer": 5})
    settings, warnings = read_printer_settings(tmp_path)
    assert "slicer" not in settings
    assert str(p) in warnings[0]


def test_write_bed_creates_dir_and_keeps_keys(tmp_path):
    write_bed(tmp_path, [100, 100, 100])
    assert read_printer_settings(tmp_path) == ({"bed": [100.0, 100.0, 100.0]}, [])
    p = _write_settings(tmp_path, {"bed": [1, 2, 3], "slicer": "s.exe", "extra": {"a": 1}})
    write_bed(tmp_path, [180, 180, 180])
    assert json.loads(p.read_text(encoding="utf-8")) == {"bed": [180.0, 180.0, 180.0], "slicer": "s.exe", "extra": {"a": 1}}
    assert os.listdir(p.parent) == ["printer.json"]  # no temp file left


def test_write_bed_rejects_bad_and_keeps_file(tmp_path):
    p = _write_settings(tmp_path, {"bed": [200, 200, 200]})
    before = p.read_bytes()
    for bad in ([5, 200, 200], [200, 200], [float("inf"), 1, 1], ["a", 1, 1]):
        with pytest.raises(ValueError):
            write_bed(tmp_path, bad)
    assert p.read_bytes() == before
    assert os.listdir(p.parent) == ["printer.json"]


def test_write_bed_failed_replace_leaves_no_temp(tmp_path, monkeypatch):
    p = _write_settings(tmp_path, {"bed": [200, 200, 200]})
    before = p.read_bytes()

    def boom(src, dst):
        raise OSError("disk full")

    monkeypatch.setattr(printing.os, "replace", boom)
    with pytest.raises(OSError):
        write_bed(tmp_path, [100, 100, 100])
    assert p.read_bytes() == before
    assert os.listdir(p.parent) == ["printer.json"]


# --- fits_bed (R1.a) --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "size,bed,want",
    [
        ((300, 10, 200), (256, 256, 256), "no"),
        ((256, 256, 256), (256, 256, 256), "yes"),
        ((300, 10, 10), (256, 256, 310), "rotated"),
        ((256.009, 10, 10), (256, 256, 256), "yes"),  # inside the 0.01 mm tolerance
        ((256.02, 10, 10), (256, 256, 256), "no"),
        ((10, 10, 300), (256, 300, 100), "rotated"),
    ],
)
def test_fits_bed(size, bed, want):
    assert fits_bed(size, bed) == want


# --- resolve_slicer (R3.a) --------------------------------------------------------------------------


def test_resolve_env_wins(tmp_path):
    exe = tmp_path / "env.exe"
    exe.write_text("")
    cfg = tmp_path / "cfg.exe"
    cfg.write_text("")
    _write_settings(tmp_path, {"slicer": str(cfg)})
    assert resolve_slicer(tmp_path, env={"INSTACAD_SLICER": str(exe)}, known_paths=[]) == ("exe", str(exe), [])


def test_resolve_missing_env_falls_to_printer_json(tmp_path):
    cfg = tmp_path / "cfg.exe"
    cfg.write_text("")
    _write_settings(tmp_path, {"slicer": str(cfg)})
    missing = str(tmp_path / "nope.exe")
    kind, path, warnings = resolve_slicer(tmp_path, env={"INSTACAD_SLICER": missing}, known_paths=[])
    assert (kind, path) == ("exe", str(cfg))
    assert len(warnings) == 1 and "INSTACAD_SLICER" in warnings[0] and missing in warnings[0]


def test_resolve_missing_cfg_falls_to_known(tmp_path):
    known = tmp_path / "known.exe"
    known.write_text("")
    _write_settings(tmp_path, {"slicer": str(tmp_path / "gone.exe")})
    kind, path, warnings = resolve_slicer(tmp_path, env={}, known_paths=[str(tmp_path / "x.exe"), str(known)])
    assert (kind, path) == ("exe", str(known))
    assert len(warnings) == 1 and "printer.json" in warnings[0]


def test_resolve_nothing_gives_default(tmp_path):
    assert resolve_slicer(tmp_path, env={}, known_paths=[str(tmp_path / "x.exe")]) == ("default", None, [])


def test_resolve_macos_app(tmp_path):
    app = tmp_path / "OrcaSlicer.app"
    app.mkdir()
    assert resolve_slicer(tmp_path, env={}, known_paths=[str(app)], platform="darwin") == ("app", str(app), [])


def test_known_paths_windows(tmp_path):
    pf, pf86, local = tmp_path / "PF", tmp_path / "PF86", tmp_path / "Local"
    (pf / "UltiMaker Cura 5.7.1").mkdir(parents=True)
    (pf / "UltiMaker Cura 5.7.1" / "UltiMaker-Cura.exe").write_text("")
    env = {"ProgramFiles": str(pf), "ProgramFiles(x86)": str(pf86), "LOCALAPPDATA": str(local)}
    paths = printing.known_slicer_paths(env, "win32")
    assert str(pf / "Bambu Studio" / "bambu-studio.exe") in paths
    assert str(pf86 / "OrcaSlicer" / "orca-slicer.exe") in paths
    assert str(local / "Programs" / "OrcaSlicer" / "orca-slicer.exe") in paths
    assert str(pf / "Prusa3D" / "PrusaSlicer" / "prusa-slicer.exe") in paths
    cura = str(pf / "UltiMaker Cura 5.7.1" / "UltiMaker-Cura.exe")
    assert cura in paths
    assert resolve_slicer(tmp_path, env=env, platform="win32") == ("exe", cura, [])


def test_known_paths_macos():
    assert "/Applications/BambuStudio.app" in printing.known_slicer_paths({}, "darwin")
    # 033 R8: each app also under ~/Applications (installed for one user)
    mac = printing.known_slicer_paths({"HOME": "/Users/s"}, "darwin")
    for app in ("BambuStudio.app", "OrcaSlicer.app", "PrusaSlicer.app", "UltiMaker Cura.app"):
        assert f"/Applications/{app}" in mac and f"/Users/s/Applications/{app}" in mac


# --- launch ------------------------------------------------------------------------------------------


@pytest.mark.skipif(sys.platform != "win32", reason="the .cmd shim is Windows only")
def test_launch_real_fake_slicer(tmp_path, capfd, monkeypatch):
    slicer_dir = tmp_path / "slicer ñ dir"
    slicer_dir.mkdir()
    shutil.copy(FIXTURES / "fake_slicer.py", slicer_dir / "fake_slicer.py")
    shim = slicer_dir / "fake slicer.cmd"
    shim.write_text(f'@"{sys.executable}" "%~dp0fake_slicer.py" %*\r\n', encoding="utf-8")
    log = tmp_path / "argv.json"
    monkeypatch.setenv("FAKE_SLICER_LOG", str(log))
    model = tmp_path / "out ñ" / "robot arm.3mf"
    model.parent.mkdir()
    model.write_bytes(b"3mf")

    kind, path, warnings = resolve_slicer(tmp_path, env={"INSTACAD_SLICER": str(shim)}, known_paths=[])
    assert (kind, path, warnings) == ("exe", str(shim), [])
    capfd.readouterr()
    launch(kind, path, model)

    deadline = time.monotonic() + 10
    while not log.exists() and time.monotonic() < deadline:
        time.sleep(0.05)
    assert log.exists(), "the fake slicer did not run"
    assert json.loads(log.read_text(encoding="utf-8")) == [str(model)]
    out, err = capfd.readouterr()
    assert out == "" and err == ""


def test_launch_missing_exe_raises_oserror(tmp_path):
    with pytest.raises(OSError, match="cannot start slicer"):
        launch("exe", str(tmp_path / "missing.exe"), tmp_path / "a.3mf")


def test_launch_default_app_windows(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(printing.os, "startfile", lambda f: calls.append(f), raising=False)
    monkeypatch.setattr(printing.subprocess, "Popen", lambda *a, **k: pytest.fail("Popen must not run"))
    launch("default", None, tmp_path / "a.3mf", platform="win32")
    assert calls == [str(tmp_path / "a.3mf")]


@pytest.mark.parametrize(
    "kind,path,want",
    [
        ("default", None, ["open", "F"]),
        ("app", "/Applications/OrcaSlicer.app", ["open", "-a", "/Applications/OrcaSlicer.app", "F"]),
        ("exe", "/opt/slicer", ["/opt/slicer", "F"]),
    ],
)
def test_launch_macos_args(monkeypatch, kind, path, want):
    seen = {}

    def fake_popen(args, **kw):
        seen.update(args=args, **kw)

    monkeypatch.setattr(printing.subprocess, "Popen", fake_popen)
    launch(kind, path, "F", platform="darwin")
    assert seen["args"] == want
    assert seen["stdin"] is seen["stdout"] is seen["stderr"] is printing.subprocess.DEVNULL
    assert "shell" not in seen and seen["start_new_session"] is True


def test_launch_windows_flags(monkeypatch):
    seen = {}
    monkeypatch.setattr(printing.subprocess, "Popen", lambda args, **kw: seen.update(args=args, **kw))
    monkeypatch.setattr(printing.subprocess, "DETACHED_PROCESS", 0x8, raising=False)
    monkeypatch.setattr(printing.subprocess, "CREATE_NEW_PROCESS_GROUP", 0x200, raising=False)
    launch("exe", "C:/s.exe", "F", platform="win32")
    assert seen["args"] == ["C:/s.exe", "F"]
    assert seen["creationflags"] == 0x8 | 0x200
    assert seen["close_fds"] is True and "shell" not in seen


# --- Codex code review of 008 ---


@pytest.mark.parametrize("text", ["{not json", "[1, 2]"], ids=["bad json", "not an object"])
def test_review2_write_bed_never_replaces_a_bad_file(tmp_path, text):
    p = settings_path(tmp_path)
    p.parent.mkdir(parents=True)
    p.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError):
        write_bed(tmp_path, [100, 100, 100])
    assert p.read_text(encoding="utf-8") == text and os.listdir(p.parent) == ["printer.json"]


def test_review2_write_bed_unreadable_file_raises(tmp_path):
    settings_path(tmp_path).mkdir(parents=True)  # a folder where the file should be: not FileNotFoundError
    with pytest.raises(OSError):
        write_bed(tmp_path, [100, 100, 100])
    assert settings_path(tmp_path).is_dir()


def test_review3_script_slicers_skipped_except_env(tmp_path):
    cmd = tmp_path / "slicer.cmd"
    bat = tmp_path / "known.BAT"
    cmd.write_text("")
    bat.write_text("")
    _write_settings(tmp_path, {"slicer": str(cmd)})
    kind, path, warnings = resolve_slicer(tmp_path, env={}, known_paths=[str(bat)])
    assert (kind, path) == ("default", None)
    assert any("slicer.cmd" in w for w in warnings) and any("known.BAT" in w for w in warnings)
    assert resolve_slicer(tmp_path, env={"INSTACAD_SLICER": str(cmd)}, known_paths=[])[1] == str(cmd)
