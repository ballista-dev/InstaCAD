"""Spec 009: scripts/plugins.py build, install, uninstall, restore (R1.a, R3.a, R4.a, R5 Codex package).

Every test runs a copy of the script in a temporary repo at a path with a space and a non-ASCII
character, with a fake home (HOME, USERPROFILE, CLAUDE_CONFIG_DIR, CODEX_HOME) and fake `claude` and
`codex` programs first on PATH and passed with --claude/--codex. The real harness configs are never
touched.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
FAKE_CLI = ROOT / "tests" / "fixtures" / "fake_cli.py"
PLUGIN_ID = "instacad@instacad-local"
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
MUTATING = [
    ["claude", "plugin", "marketplace", "add"],
    ["claude", "plugin", "install"],
    ["claude", "plugin", "update"],
    ["claude", "plugin", "uninstall"],
    ["claude", "plugin", "marketplace", "remove"],
    ["codex", "plugin", "marketplace", "add"],
    ["codex", "plugin", "add"],
    ["codex", "plugin", "remove"],
    ["codex", "plugin", "marketplace", "remove"],
]


def sha(p: Path) -> str | None:
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None


class Env:
    def __init__(self, tmp: Path):
        self.repo = tmp / "repo dir ñandú"
        (self.repo / "scripts").mkdir(parents=True)
        shutil.copy2(ROOT / "scripts" / "plugins.py", self.repo / "scripts" / "plugins.py")
        shutil.copy2(ROOT / "pyproject.toml", self.repo / "pyproject.toml")
        shutil.copytree(ROOT / "plugin", self.repo / "plugin")
        self.home = tmp / "home"
        self.claude_dir = self.home / ".claude"
        self.codex_dir = self.home / ".codex"
        self.claude_dir.mkdir(parents=True)
        self.codex_dir.mkdir(parents=True)
        self.bin = tmp / "bin"
        self.bin.mkdir()
        for prog in ("claude", "codex"):
            (self.bin / f"{prog}.cmd").write_text(
                f'@"{sys.executable}" "{FAKE_CLI}" {prog} %*\r\n', encoding="utf-8"
            )
        self.log = tmp / "argv.log"
        self.log.touch()
        self.env = {
            **os.environ,
            "HOME": str(self.home),
            "USERPROFILE": str(self.home),
            "CLAUDE_CONFIG_DIR": str(self.claude_dir),
            "CODEX_HOME": str(self.codex_dir),
            "FAKE_CLI_LOG": str(self.log),
            "PATH": str(self.bin) + os.pathsep + os.environ.get("PATH", ""),
            "PYTHONUTF8": "1",
        }
        self.env.pop("FAKE_CLI_FAIL", None)

    @property
    def settings(self) -> Path:
        return self.claude_dir / "settings.json"

    @property
    def known(self) -> Path:
        return self.claude_dir / "plugins" / "known_marketplaces.json"

    @property
    def installed(self) -> Path:
        return self.claude_dir / "plugins" / "installed_plugins.json"

    @property
    def codex_cfg(self) -> Path:
        return self.codex_dir / "config.toml"

    @property
    def files(self) -> list[Path]:
        return [self.settings, self.known, self.installed, self.codex_cfg]

    def run(self, *args: str, fakes: bool = True, **extra_env) -> subprocess.CompletedProcess:
        flags = ["--claude", str(self.bin / "claude.cmd"), "--codex", str(self.bin / "codex.cmd")] if fakes else []
        return subprocess.run(
            [sys.executable, str(self.repo / "scripts" / "plugins.py"), *flags, *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            env={**self.env, **extra_env},
            timeout=120,
        )

    def calls(self) -> list[list[str]]:
        return [json.loads(l) for l in self.log.read_text(encoding="utf-8").splitlines() if l]

    def mutating_calls(self) -> list[list[str]]:
        return [c for c in self.calls() if any(c[: len(m)] == m for m in MUTATING)]

    def records(self, kind: str = "install") -> list[Path]:
        d = self.repo / "dist" / "plugin-installs"
        return sorted(d.glob(f"{kind}-*.json")) if d.exists() else []

    def configure(self) -> None:
        """A home that already has other plugins and settings."""
        self.settings.write_text(json.dumps({"theme": "dark", "enabledPlugins": {"other@else": True}}), encoding="utf-8")
        self.installed.parent.mkdir(parents=True, exist_ok=True)
        self.installed.write_text(
            json.dumps({"version": 2, "plugins": {"other@else": [{"scope": "user"}]}}), encoding="utf-8"
        )
        self.codex_cfg.write_text('model = "x"\n\n[plugins."other@else"]\nenabled = true\n', encoding="utf-8")


@pytest.fixture
def env(tmp_path: Path) -> Env:
    e = Env(tmp_path)
    r = e.run("build")
    assert r.returncode == 0, r.stderr
    return e


def ok(r: subprocess.CompletedProcess) -> subprocess.CompletedProcess:
    assert r.returncode == 0, f"exit {r.returncode}\n{r.stdout}\n{r.stderr}"
    return r


# --- build (R1.a, R5) -----------------------------------------------------


def test_build_layout_in_path_with_space_and_non_ascii(env: Env):
    dist = env.repo / "dist" / "plugins"
    expected = [
        ".claude-plugin/marketplace.json",
        ".agents/plugins/marketplace.json",
        "instacad/.claude-plugin/plugin.json",
        "instacad/.codex-plugin/plugin.json",
        "instacad/.mcp.json",
        "instacad/skills/instacad/SKILL.md",
    ]
    for rel in expected:
        assert (dist / rel).is_file(), rel
        if rel.endswith(".json"):
            json.loads((dist / rel).read_text(encoding="utf-8"))
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    for rel in ("instacad/.claude-plugin/plugin.json", "instacad/.codex-plugin/plugin.json"):
        assert json.loads((dist / rel).read_text(encoding="utf-8"))["version"] == version
    claude_mp = json.loads((dist / ".claude-plugin/marketplace.json").read_text(encoding="utf-8"))
    assert claude_mp["name"] == "instacad-local"
    assert claude_mp["plugins"][0]["source"] == "./instacad"
    assert claude_mp["plugins"][0]["version"] == version
    server = json.loads((dist / "instacad/.mcp.json").read_text(encoding="utf-8"))["mcpServers"]["instacad"]
    args = server["args"]
    assert args[0] == "run" and args[1] == "--directory" and args[3] == "instacad-mcp"
    assert args[2] == str(env.repo.resolve())
    assert Path(server["command"]).stem.lower() == "uv"
    assert "{{" not in (dist / "instacad/.mcp.json").read_text(encoding="utf-8")


def check_codex_package(market_root: Path, plugin_dir: Path | None = None) -> None:
    """The Codex package structure: marketplace entry, manifest paths, version, MCP command."""
    market = json.loads((market_root / ".agents/plugins/marketplace.json").read_text(encoding="utf-8"))
    assert market["name"] == "instacad-local"
    (entry,) = [p for p in market["plugins"] if p["name"] == "instacad"]
    assert entry["source"]["source"] == "local"
    assert entry["policy"]["installation"] == "AVAILABLE"
    plugin_dir = plugin_dir or (market_root / entry["source"]["path"])
    manifest = json.loads((plugin_dir / ".codex-plugin/plugin.json").read_text(encoding="utf-8"))
    assert manifest["name"] == "instacad"
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    assert manifest["version"] == version
    skills = plugin_dir / manifest["skills"]
    assert (skills / "instacad" / "SKILL.md").is_file()
    mcp_path = plugin_dir / manifest["mcpServers"]
    servers = json.loads(mcp_path.read_text(encoding="utf-8"))["mcpServers"]
    server = servers["instacad"]
    assert isinstance(server["command"], str) and server["command"]
    assert all(isinstance(a, str) for a in server["args"])
    i = server["args"].index("--directory")
    repo = Path(server["args"][i + 1])
    assert repo.is_absolute() and (repo / "pyproject.toml").is_file()
    assert server["args"][-1] == "instacad-mcp"


def test_build_codex_package_and_cache_copy(env: Env, tmp_path: Path):
    dist = env.repo / "dist" / "plugins"
    check_codex_package(dist)
    cache = tmp_path / "codex home" / "plugins" / "cache" / "instacad-local" / "instacad" / VERSION
    shutil.copytree(dist / "instacad", cache)
    check_codex_package(dist, cache)


def test_build_is_rerunnable_and_keeps_install_records(env: Env):
    rec = env.repo / "dist" / "plugin-installs" / "install-20260101-000000.json"
    rec.parent.mkdir(parents=True)
    rec.write_text("{}", encoding="utf-8")
    ok(env.run("build"))
    assert rec.is_file()


# --- install (R3.a) -------------------------------------------------------


def test_install_clean_home(env: Env):
    r = ok(env.run("install"))
    assert env.mutating_calls() == [
        ["claude", "plugin", "marketplace", "add", str(env.repo / "dist" / "plugins"), "--scope", "user"],
        ["claude", "plugin", "install", PLUGIN_ID, "--scope", "user"],
        ["codex", "plugin", "marketplace", "add", str(env.repo / "dist" / "plugins")],
        ["codex", "plugin", "add", PLUGIN_ID],
    ]
    (rec_path,) = env.records()
    rec = json.loads(rec_path.read_text(encoding="utf-8"))
    assert rec["ok"] is True
    assert {f["path"] for f in rec["files"]} == {str(p) for p in env.files}
    for f in rec["files"]:
        assert f["existed_before"] is False and f["backup"] is None
        assert f["sha256_after"] == sha(Path(f["path"]))
    assert [c["exit_code"] for c in rec["commands"]] == [0, 0, 0, 0, 0]
    assert "default_tools_approval_mode" in rec["commands"][-1]["edit"]  # 010 R8, after `codex plugin add`
    assert (env.repo / ".private" / "docs" / "ledger" / f"plugin-{rec_path.name}").is_file()
    assert "did not exist" in r.stdout and "undo" in r.stdout and "restore" in r.stdout
    cfg = tomllib.loads(env.codex_cfg.read_text(encoding="utf-8"))
    assert cfg["plugins"][PLUGIN_ID]["enabled"] is True
    assert cfg["plugins"][PLUGIN_ID]["mcp_servers"]["instacad"] == {"default_tools_approval_mode": "approve"}
    assert (env.codex_dir / f"plugins/cache/instacad-local/instacad/{VERSION}/.codex-plugin/plugin.json").is_file()


def test_install_configured_home_makes_backups(env: Env):
    env.configure()
    originals = {p: p.read_bytes() for p in env.files if p.is_file()}
    ok(env.run("install"))
    rec = json.loads(env.records()[0].read_text(encoding="utf-8"))
    by_path = {f["path"]: f for f in rec["files"]}
    for p, data in originals.items():
        f = by_path[str(p)]
        assert f["existed_before"] is True
        assert Path(f["backup"]).read_bytes() == data
        assert f["backup"].endswith(f".instacad-backup-{rec['timestamp']}")
    assert by_path[str(env.known)]["existed_before"] is False
    assert json.loads(env.settings.read_text(encoding="utf-8"))["theme"] == "dark"


def test_install_failing_command_stops_the_rest(env: Env):
    r = env.run("install", FAKE_CLI_FAIL="claude plugin install")
    assert r.returncode == 1
    assert [c[:3] for c in env.mutating_calls()] == [
        ["claude", "plugin", "marketplace"],
        ["claude", "plugin", "install"],
    ]
    rec = json.loads(env.records()[0].read_text(encoding="utf-8"))
    assert rec["ok"] is False and rec["commands"][-1]["exit_code"] == 1
    assert "FAILED" in r.stdout and "undo" in r.stdout
    assert not env.codex_cfg.exists()


def test_second_install_changes_nothing(env: Env):
    env.configure()
    ok(env.run("install"))
    hashes = {p: sha(p) for p in env.files}
    n_calls, n_records = len(env.mutating_calls()), len(env.records())
    r = ok(env.run("install"))
    assert "nothing changed" in r.stdout
    assert {p: sha(p) for p in env.files} == hashes
    assert len(env.mutating_calls()) == n_calls
    assert len(env.records()) == n_records


@pytest.mark.parametrize("harness", ["claude", "codex"])
def test_conflicting_marketplace_stops_install(env: Env, harness: str, tmp_path: Path):
    elsewhere = tmp_path / "other marketplace"
    if harness == "claude":
        env.known.parent.mkdir(parents=True)
        env.known.write_text(
            json.dumps({"instacad-local": {"source": {"source": "directory", "path": str(elsewhere)}}}),
            encoding="utf-8",
        )
    else:
        env.codex_cfg.write_text(
            f"[marketplaces.instacad-local]\nsource_type = \"local\"\nsource = '{elsewhere}'\n", encoding="utf-8"
        )
    hashes = {p: sha(p) for p in env.files}
    r = env.run("install")
    assert r.returncode == 2
    assert "instacad-local" in r.stderr and str(elsewhere) in r.stderr and "not replaced" in r.stderr
    assert env.mutating_calls() == []
    assert {p: sha(p) for p in env.files} == hashes
    assert env.records() == []


def test_harness_not_on_path_is_skipped(env: Env):
    (env.bin / "claude.cmd").unlink()
    path = os.pathsep.join([str(env.bin), os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32")])
    r = ok(env.run("install", fakes=False, PATH=path))
    assert "claude: not on PATH, skipped" in r.stdout
    assert [c[0] for c in env.mutating_calls()] == ["codex", "codex"]


# --- restore and uninstall (R4.a) -----------------------------------------


def _installed(env: Env) -> tuple[str, dict[Path, bytes]]:
    env.configure()
    originals = {p: p.read_bytes() for p in env.files if p.is_file()}
    ok(env.run("install"))
    return json.loads(env.records()[0].read_text(encoding="utf-8"))["timestamp"], originals


def test_restore_refuses_after_unrelated_edit(env: Env):
    ts, _ = _installed(env)
    data = json.loads(env.settings.read_text(encoding="utf-8"))
    data["theme"] = "light"
    env.settings.write_text(json.dumps(data), encoding="utf-8")
    hashes = {p: sha(p) for p in env.files}
    r = env.run("restore", ts)
    assert r.returncode == 1
    assert str(env.settings) in r.stdout and "nothing was restored" in r.stdout
    assert {p: sha(p) for p in env.files} == hashes


def test_restore_without_edit_puts_backups_back(env: Env):
    ts, originals = _installed(env)
    after = {p: p.read_bytes() for p in env.files if p.is_file()}
    r = ok(env.run("restore", ts))
    for p, data in originals.items():
        assert p.read_bytes() == data
    assert not env.known.exists()  # it did not exist before the install
    saved = list(env.claude_dir.rglob("*.instacad-before-restore-*")) + list(
        env.codex_dir.glob("*.instacad-before-restore-*")
    )
    assert {s.read_bytes() for s in saved} == set(after.values())
    assert "restored" in r.stdout


@pytest.mark.parametrize("bad", ["../x", "..\\x", "20260101-000000", "x"])
def test_restore_bad_timestamp_refused(env: Env, bad: str):
    ok(env.run("install"))
    hashes = {p: sha(p) for p in env.files}
    r = env.run("restore", bad)
    assert r.returncode == 2 and "stopped" in r.stderr
    assert {p: sha(p) for p in env.files} == hashes


def test_uninstall_leaves_other_plugins(env: Env):
    env.configure()
    ok(env.run("install"))
    ok(env.run("uninstall"))
    assert env.mutating_calls()[-4:] == [
        ["claude", "plugin", "uninstall", PLUGIN_ID, "--scope", "user"],
        ["claude", "plugin", "marketplace", "remove", "instacad-local"],
        ["codex", "plugin", "remove", PLUGIN_ID],
        ["codex", "plugin", "marketplace", "remove", "instacad-local"],
    ]
    inst = json.loads(env.installed.read_text(encoding="utf-8"))["plugins"]
    assert "other@else" in inst and PLUGIN_ID not in inst
    settings = json.loads(env.settings.read_text(encoding="utf-8"))
    assert settings["enabledPlugins"] == {"other@else": True} and settings["theme"] == "dark"
    cfg = tomllib.loads(env.codex_cfg.read_text(encoding="utf-8"))
    assert "other@else" in cfg["plugins"] and PLUGIN_ID not in cfg["plugins"]
    assert "instacad-local" not in cfg.get("marketplaces", {})
    assert not (env.codex_dir / "plugins/cache/instacad-local/instacad").exists()
    r = ok(env.run("uninstall"))
    assert "nothing changed" in r.stdout


def test_r2a_skill_names_every_tool_and_only_real_arguments():
    """009 R2.a: the skill and the server cannot drift apart."""
    import re
    import anyio
    from mcp import Client
    from instacad import server

    async def tools():
        async with Client(server.mcp) as c:
            return {t.name: set((t.input_schema or {}).get("properties", {})) for t in (await c.list_tools()).tools}

    schema = anyio.run(tools)
    text = (Path(__file__).resolve().parents[1] / "plugin" / "skills" / "instacad" / "SKILL.md").read_text(
        encoding="utf-8")
    assert len(text.splitlines()) <= 300
    missing = [name for name in schema if f"`{name}" not in text and f"{name}(" not in text]
    assert not missing, f"tools not named in SKILL.md: {missing}"
    # every keyword argument shown in a call like `tool(path, name=...)` must exist in that tool's schema
    for name, args in re.findall(r"\b(\w+)\(([^()`]*)\)", text):
        if name in schema:
            for kw in re.findall(r"(\w+)=", args):
                assert kw in schema[name], f"{name}: argument {kw!r} is not in the schema"
    assert "Never claim a size without measuring it" in text
    assert "absolute" in text.lower() and r"C:\Users" in text

    # 010 R2.a: the "Show the viewer" section
    section = text[text.index("## Show the viewer"):]
    section = section[: section.index("\n## ", 5)]
    for must in ("showing the viewer IS the request", "at most one viewer tab per task",
                 "`viewer.connected` is false, also `goto(viewer.url)`", "open one even when `viewer.connected` is true",
                 "do not open it again unless the user asks", "browser.tabs.list()", "browser.tabs.get(found.id)",
                 "browser.tabs.new()", "tab.goto(viewer.url)", 'browser.capabilities.get("visibility")).set(true)',
                 "Codex browser plugin's own tool", "missing, blocked or fails, give the user `viewer.url` in one line",
                 "**In Claude Code and the Codex CLI:** give the user `viewer.url` in one line",
                 "Do not call `open_viewer` only to get the URL"):
        assert must in section, must
    assert "give the user the URL" not in text and "Call `open_viewer(path)` once" not in text


def test_010_r3a_open_viewer_description_and_hint():
    import anyio
    from mcp import Client
    from instacad import server

    async def description():
        async with Client(server.mcp) as c:
            return next(t.description for t in (await c.list_tools()).tools if t.name == "open_viewer")

    for text in (anyio.run(description), server.VIEWER_HINT):
        assert "in-app browser" in text and "reuse" in text and "once per task" in text
    assert "\n" not in server.VIEWER_HINT and len(server.VIEWER_HINT) <= 120


# --- 010 R4.a: update ------------------------------------------------------


def _loaded_skills(env: Env) -> list[Path]:
    inst = json.loads(env.installed.read_text(encoding="utf-8"))["plugins"][PLUGIN_ID][0]["installPath"]
    return [Path(inst) / "skills/instacad/SKILL.md",
            env.codex_dir / f"plugins/cache/instacad-local/instacad/{VERSION}/skills/instacad/SKILL.md"]


def test_010_r4a_update_refreshes_both_harnesses_and_restores(env: Env):
    env.configure()
    ok(env.run("install"))
    n = len(env.mutating_calls())
    skill = env.repo / "plugin/skills/instacad/SKILL.md"
    skill.write_text(skill.read_text(encoding="utf-8") + "\nNew line from a later edit.\n", encoding="utf-8")
    pre = {p: p.read_bytes() for p in env.files if p.is_file()}

    r = ok(env.run("update"))
    assert env.mutating_calls()[n:] == [
        ["claude", "plugin", "update", PLUGIN_ID, "--scope", "user"],
        ["codex", "plugin", "remove", PLUGIN_ID],
        ["codex", "plugin", "add", PLUGIN_ID],
    ]
    built = (env.repo / "dist/plugins/instacad/skills/instacad/SKILL.md").read_bytes()
    assert b"New line from a later edit." in built  # update rebuilt first
    assert all(p.read_bytes() == built for p in _loaded_skills(env))
    (rec_path,) = env.records("update")
    rec = json.loads(rec_path.read_text(encoding="utf-8"))
    assert rec["ok"] is True and [s["equal"] for s in rec["skill_check"]] == [True, True]
    assert (env.repo / ".private/docs/ledger" / f"plugin-{rec_path.name}").is_file()
    by_path = {f["path"]: f for f in rec["files"]}
    for p, data in pre.items():
        f = by_path[str(p)]
        assert Path(f["backup"]).read_bytes() == data and f["sha256_before"] == sha(Path(f["backup"]))
        assert f["sha256_after"] == sha(p)
    assert f"codex plugin add {PLUGIN_ID}" in r.stdout and f"restore {rec['timestamp']}" in r.stdout

    # restore <update time>: the 009 sha rule, then the files from before the update
    installed = env.installed.read_bytes()  # changed by `claude plugin update`
    env.installed.write_text("{}", encoding="utf-8")
    assert env.run("restore", rec["timestamp"]).returncode == 1
    env.installed.write_bytes(installed)
    ok(env.run("restore", rec["timestamp"]))
    changed = [Path(f["path"]) for f in rec["files"] if f["sha256_before"] != f["sha256_after"]]
    assert changed and all(p.read_bytes() == pre[p] for p in changed)


def test_010_r4a_update_stops_on_a_failure(env: Env):
    ok(env.run("install"))
    n = len(env.mutating_calls())
    r = env.run("update", FAKE_CLI_FAIL="codex plugin add")
    assert r.returncode == 1 and "FAILED" in r.stdout and f"codex plugin add {PLUGIN_ID}" in r.stdout
    assert [c[:3] for c in env.mutating_calls()[n:]] == [["claude", "plugin", "update"], ["codex", "plugin", "remove"],
                                                         ["codex", "plugin", "add"]]
    rec = json.loads(env.records("update")[0].read_text(encoding="utf-8"))
    assert rec["ok"] is False and rec["commands"][-1]["exit_code"] == 1 and "skill_check" not in rec


def test_010_r4a_update_when_not_installed_changes_nothing(env: Env):
    r = ok(env.run("update"))
    assert "nothing changed" in r.stdout and env.mutating_calls() == [] and env.records("update") == []


# --- 010 R8.a: the Codex approval key --------------------------------------

APPROVAL_TABLE = '[plugins."instacad@instacad-local".mcp_servers.instacad]'
APPROVAL_LINE = 'default_tools_approval_mode = "approve"'


def _approval(env: Env):
    cfg = tomllib.loads(env.codex_cfg.read_text(encoding="utf-8")) if env.codex_cfg.is_file() else {}
    return cfg.get("plugins", {}).get(PLUGIN_ID, {}).get("mcp_servers", {}).get("instacad", {}).get(
        "default_tools_approval_mode")


def test_010_r8a_install_update_uninstall_restore_own_only_the_approval_key(env: Env):
    env.configure()
    original = env.codex_cfg.read_text(encoding="utf-8")
    ok(env.run("install"))
    text = env.codex_cfg.read_text(encoding="utf-8")
    assert text.count(APPROVAL_TABLE) == 1 and text.endswith(f"\n{APPROVAL_TABLE}\n{APPROVAL_LINE}\n")
    without = text[: -len(f"\n{APPROVAL_TABLE}\n{APPROVAL_LINE}\n")] + "\n"
    assert without.startswith(original)  # the rest is the `codex plugin` commands' own appends
    cfg = tomllib.loads(text)
    assert cfg["model"] == "x" and cfg["plugins"]["other@else"] == {"enabled": True}
    assert "approval_policy" not in cfg and "mcp_servers" not in cfg  # no global or other-server approval

    ok(env.run("update"))
    after_update = env.codex_cfg.read_text(encoding="utf-8")
    assert after_update.count(APPROVAL_LINE) == 1 and _approval(env) == "approve"

    ok(env.run("uninstall"))
    assert _approval(env) is None and APPROVAL_TABLE not in env.codex_cfg.read_text(encoding="utf-8")
    assert tomllib.loads(env.codex_cfg.read_text(encoding="utf-8")) == tomllib.loads(original)

    ok(env.run("install"))
    newest = max(env.records(), key=lambda p: p.stat().st_mtime_ns)
    ts = json.loads(newest.read_text(encoding="utf-8"))["timestamp"]
    ok(env.run("restore", ts))
    assert _approval(env) is None


def test_010_r8a_restore_of_an_update_keeps_the_approval_key(env: Env):
    """Owner decision 2026-10-23 (010 review 2): restore returns config.toml to its state before that record."""
    env.configure()
    ok(env.run("install"))
    ok(env.run("update"))
    rec = env.records("update")[-1]
    ok(env.run("restore", json.loads(rec.read_text(encoding="utf-8"))["timestamp"]))
    assert _approval(env) == "approve"


def _plugins_module():
    import importlib.util

    spec = importlib.util.spec_from_file_location("plugins_script", ROOT / "scripts" / "plugins.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.parametrize("nl", ["\n", "\r\n"])
def test_010_r8a_approval_edit_keeps_every_other_byte(tmp_path: Path, nl: str):
    mod = _plugins_module()
    cfg = tmp_path / "config.toml"
    # As on the owner's machine: the app already wrote a per-tool approval under the same server table.
    original = nl.join(['model = "x"  # a comment', "", f'[plugins."{PLUGIN_ID}"]', "enabled = true", "",
                        f'[plugins."{PLUGIN_ID}".mcp_servers.instacad.tools.inspect]', 'approval_mode = "approve"',
                        "", "[tui]", "theme = 'dark'", ""])
    cfg.write_bytes(original.encode())
    mod._edit_approval(cfg, True)
    data = cfg.read_bytes().decode()
    assert data.startswith(original) and data[len(original):] == f"{nl}{APPROVAL_TABLE}{nl}{APPROVAL_LINE}{nl}"
    mod._edit_approval(cfg, True)  # idempotent
    assert cfg.read_bytes().decode() == data
    mod._edit_approval(cfg, False)
    assert cfg.read_bytes().decode() == original

    # An existing table with another key: only our line goes in, and comes out again.
    other = nl.join([APPROVAL_TABLE, "enabled_tools = ['run_model']", "", "[tui]", ""])
    cfg.write_bytes(other.encode())
    mod._edit_approval(cfg, True)
    assert cfg.read_bytes().decode() == other.replace(APPROVAL_TABLE + nl, APPROVAL_TABLE + nl + APPROVAL_LINE + nl)
    mod._edit_approval(cfg, False)
    assert cfg.read_bytes().decode() == other


def test_010_r8a_approval_edit_finds_a_header_with_a_comment(tmp_path: Path):
    mod = _plugins_module()
    cfg = tmp_path / "config.toml"
    head = f"{APPROVAL_TABLE}  # set by hand"
    original = "\n".join(['model = "x"', "", head, "enabled_tools = ['run_model']", "", "[tui]", ""])
    cfg.write_bytes(original.encode())
    mod._edit_approval(cfg, True)  # install: the key goes in under the commented header, no second table
    data = cfg.read_bytes().decode()
    assert data == original.replace(head + "\n", head + "\n" + APPROVAL_LINE + "\n")
    assert data.count("mcp_servers.instacad]") == 1
    mod._edit_approval(cfg, False)  # uninstall: the key comes out again
    assert cfg.read_bytes().decode() == original

    # A wrong value under the commented header is set in place; a table that held only our key goes away.
    only = "\n".join(['model = "x"', "", head, 'default_tools_approval_mode = "prompt"', ""])
    cfg.write_bytes(only.encode())
    mod._edit_approval(cfg, True)
    assert cfg.read_bytes().decode() == only.replace('"prompt"', '"approve"')
    mod._edit_approval(cfg, False)
    assert cfg.read_bytes().decode() == 'model = "x"\n'


def test_010_r8a_approval_edit_stops_on_a_header_it_cannot_find(tmp_path: Path):
    mod = _plugins_module()
    cfg = tmp_path / "config.toml"
    original = "\n".join(['model = "x"', "", f"[plugins.'{PLUGIN_ID}'.mcp_servers.instacad]", APPROVAL_LINE, ""])
    cfg.write_bytes(original.encode())
    with pytest.raises(mod.Stop, match="could not remove"):
        mod._edit_approval(cfg, False)
    assert cfg.read_bytes().decode() == original
    with pytest.raises(mod.Stop, match="nothing written"):  # a second table would be added: invalid TOML
        mod._edit_approval(cfg, True)
    assert cfg.read_bytes().decode() == original


def test_010_r8a_uninstall_reports_an_approval_key_it_cannot_remove(env: Env):
    env.configure()
    ok(env.run("install"))
    alt = env.codex_cfg.read_text(encoding="utf-8").replace(APPROVAL_TABLE, f"[plugins.'{PLUGIN_ID}'.mcp_servers.instacad]")
    env.codex_cfg.write_text(alt, encoding="utf-8")
    before = len(env.mutating_calls())
    r = env.run("uninstall")
    assert r.returncode == 1, r.stdout + r.stderr
    assert "FAILED: edit" in r.stdout and "could not remove default_tools_approval_mode" in r.stdout
    assert env.codex_cfg.read_text(encoding="utf-8") == alt and _approval(env) == "approve"
    codex_after = [c for c in env.mutating_calls()[before:] if c[0] == "codex"]
    assert codex_after == []  # the Codex edit failed first: no `codex plugin remove` ran
    rec = json.loads(env.records("uninstall")[-1].read_text(encoding="utf-8"))
    assert rec["ok"] is False and rec["commands"][-1]["exit_code"] == 1


# --- 010 R6.a: no viewer token in kept files -------------------------------


def test_010_r6a_no_token_in_ledger_or_report():
    import re

    # The ledgers and reports are private notes (.private/, git-ignored): a public clone has none, which is fine.
    notes = ROOT / ".private" / "docs"
    files = [p for p in notes.rglob("*") if p.is_file() and p.suffix in (".md", ".json", ".txt")] if notes.is_dir() else []
    token = re.compile(r"[?&]t=(?!<token>)[A-Za-z0-9_-]{8,}")
    found = [f"{p}: {m.group(0)[:12]}…" for p in files for m in token.finditer(p.read_text(encoding="utf-8",
                                                                                           errors="replace"))]
    assert not found, found
    mod = _plugins_module()
    assert mod.redact("see http://127.0.0.1:47800/?t=Ab3_-xYz012345678901234567890123 now") == \
        "see http://127.0.0.1:47800/?t=<token> now"
    assert mod.redact("?t=<token>") == "?t=<token>"
