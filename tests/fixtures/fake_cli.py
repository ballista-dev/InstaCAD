"""Fake `claude` and `codex` programs for tests/test_plugins.py.

Run as ``python fake_cli.py <claude|codex> <args...>`` through a .cmd shim. It appends its argv to
``$FAKE_CLI_LOG`` (one JSON list per line) and changes the config files under ``$CLAUDE_CONFIG_DIR`` or
``$CODEX_HOME`` the way the real programs do (simplified; both copy the plugin into their cache). ``$FAKE_CLI_FAIL`` holds a command prefix
such as ``codex plugin add``: that command exits 1 without changing anything.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import time
import tomllib
from pathlib import Path


def _load(path: Path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else default


def _save(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def fail(msg: str) -> int:
    print(msg, file=sys.stderr)
    return 1


# --- claude ---------------------------------------------------------------


def claude(args: list[str]) -> int:
    d = Path(os.environ["CLAUDE_CONFIG_DIR"])
    known_p = d / "plugins" / "known_marketplaces.json"
    inst_p = d / "plugins" / "installed_plugins.json"
    settings_p = d / "settings.json"
    known = _load(known_p, {})
    inst = _load(inst_p, {"version": 2, "plugins": {}})
    settings = _load(settings_p, {})
    pos = [a for a in args if not a.startswith("-") and a not in ("user",)]

    if pos[:3] == ["plugin", "marketplace", "list"]:
        print(json.dumps([{"name": n, "source": "directory", "path": v["source"]["path"]} for n, v in known.items()]))
        return 0
    if pos[:3] == ["plugin", "marketplace", "add"]:
        root = Path(pos[3])
        name = _load(root / ".claude-plugin" / "marketplace.json", {})["name"]
        if name in known and known[name]["source"]["path"] != str(root):
            return fail(f"marketplace {name} already exists")
        known[name] = {"source": {"source": "directory", "path": str(root)}, "installLocation": str(root)}
        _save(known_p, known)
        settings.setdefault("extraKnownMarketplaces", {})[name] = {"source": {"source": "directory", "path": str(root)}}
        _save(settings_p, settings)
        print(f"Added marketplace {name}")
        return 0
    if pos[:3] == ["plugin", "marketplace", "remove"]:
        name = pos[3]
        if name not in known:
            return fail(f"marketplace {name} not found")
        del known[name]
        _save(known_p, known)
        settings.get("extraKnownMarketplaces", {}).pop(name, None)
        _save(settings_p, settings)
        return 0
    if pos[:2] in (["plugin", "install"], ["plugin", "update"]):
        pid = pos[2]
        plugin, mp = pid.split("@")
        if mp not in known:
            return fail("marketplace not found")
        if pos[1] == "update" and pid not in inst["plugins"]:
            return fail("not installed")
        root = Path(known[mp]["source"]["path"])
        src = root / plugin
        version = _load(src / ".claude-plugin" / "plugin.json", {})["version"]
        dest = d / "plugins" / "cache" / mp / plugin / version
        shutil.rmtree(dest, ignore_errors=True)
        shutil.copytree(src, dest)
        inst["plugins"][pid] = [{"scope": "user", "installPath": str(dest), "lastUpdated": time.time_ns()}]
        _save(inst_p, inst)
        settings.setdefault("enabledPlugins", {})[pid] = True
        _save(settings_p, settings)
        return 0
    if pos[:2] == ["plugin", "uninstall"]:
        pid = pos[2]
        if pid not in inst["plugins"]:
            return fail("not installed")
        del inst["plugins"][pid]
        _save(inst_p, inst)
        settings.get("enabledPlugins", {}).pop(pid, None)
        _save(settings_p, settings)
        return 0
    if pos[:2] == ["plugin", "list"]:
        print(json.dumps([{"id": k} for k in inst["plugins"]]))
        return 0
    return fail(f"fake claude: unknown command {args}")


# --- codex ----------------------------------------------------------------


def _sections(text: str) -> list[tuple[str, list[str]]]:
    out: list[tuple[str, list[str]]] = [("", [])]
    for line in text.splitlines():
        if line.startswith("["):
            out.append((line.strip(), []))
        else:
            out[-1][1].append(line)
    return out


def _write_sections(path: Path, secs) -> None:
    lines = []
    for head, body in secs:
        if head:
            lines.append(head)
        lines.extend(body)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines).rstrip("\n") + "\n", encoding="utf-8")


def codex(args: list[str]) -> int:
    home = Path(os.environ["CODEX_HOME"])
    cfg_p = home / "config.toml"
    text = cfg_p.read_text(encoding="utf-8") if cfg_p.is_file() else ""
    cfg = tomllib.loads(text)
    secs = _sections(text)
    mps = cfg.get("marketplaces", {})
    pos = [a for a in args if not a.startswith("-")]

    if pos[:3] == ["plugin", "marketplace", "list"]:
        print(json.dumps({"marketplaces": [{"name": n, "root": v["source"]} for n, v in mps.items()]}))
        return 0
    if pos[:3] == ["plugin", "marketplace", "add"]:
        root = Path(pos[3])
        name = _load(root / ".agents" / "plugins" / "marketplace.json", {})["name"]
        if name in mps:
            return fail(f"marketplace {name} already added")
        secs.append((f"[marketplaces.{name}]", ['source_type = "local"', f"source = '\\\\?\\{root}'", ""]))
        _write_sections(cfg_p, secs)
        return 0
    if pos[:3] == ["plugin", "marketplace", "remove"]:
        name = pos[3]
        if name not in mps:
            return fail("not configured")
        _write_sections(cfg_p, [s for s in secs if s[0] != f"[marketplaces.{name}]"])
        return 0
    if pos[:2] == ["plugin", "add"]:
        pid = pos[2]
        plugin, mp = pid.split("@")
        if mp not in mps:
            return fail("marketplace not found")
        root = Path(mps[mp]["source"].removeprefix("\\\\?\\"))
        market = _load(root / ".agents" / "plugins" / "marketplace.json", {})
        entry = next(p for p in market["plugins"] if p["name"] == plugin)
        src = root / entry["source"]["path"]
        version = _load(src / ".codex-plugin" / "plugin.json", {})["version"]
        dest = home / "plugins" / "cache" / mp / plugin / version
        shutil.copytree(src, dest, dirs_exist_ok=True)
        secs.append((f'[plugins."{pid}"]', ["enabled = true", ""]))
        _write_sections(cfg_p, secs)
        return 0
    if pos[:2] == ["plugin", "remove"]:
        pid = pos[2]
        if "enabled" not in cfg.get("plugins", {}).get(pid, {}):
            return fail("not installed")
        _write_sections(cfg_p, [s for s in secs if s[0] != f'[plugins."{pid}"]'])
        plugin, mp = pid.split("@")
        shutil.rmtree(home / "plugins" / "cache" / mp / plugin, ignore_errors=True)
        return 0
    return fail(f"fake codex: unknown command {args}")


def main() -> int:
    prog, args = sys.argv[1], sys.argv[2:]
    with open(os.environ["FAKE_CLI_LOG"], "a", encoding="utf-8") as f:
        f.write(json.dumps([prog, *args]) + "\n")
    failing = os.environ.get("FAKE_CLI_FAIL", "")
    if failing and " ".join([prog, *args]).startswith(failing):
        return fail(f"fake {prog}: forced failure")
    return claude(args) if prog == "claude" else codex(args)


if __name__ == "__main__":
    sys.exit(main())
