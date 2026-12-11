"""Build and install the InstaCAD plugins for Claude Code and Codex (specs 009, 010).

Stdlib only. Run with the repo's Python, for example ``uv run python scripts/plugins.py build``.

    build                 write dist/plugins/ (marketplace instacad-local, plugin instacad)
    build --public        write the public marketplace in the repo (spec 032 R2): .claude-plugin/,
                          .agents/plugins/ and plugins/instacad/, whose server runs with uvx from PUBLIC_SOURCE
    install               add the marketplace and install the plugin in each harness on PATH; in Codex also
                          let the InstaCAD tools run without an approval prompt (spec 010 R8)
    update                rebuild, then refresh the installed plugin in each harness (spec 010 R4)
    uninstall             remove the approval setting, the plugin and the marketplace again
    restore <timestamp>   put back the config files backed up by one install or update

``--claude <exe>`` and ``--codex <exe>`` override the harness programs found on PATH.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
TEMPLATES = REPO / "plugin" / "templates"
SKILLS = REPO / "plugin" / "skills"
DIST = REPO / "dist"
PLUGINS_DIR = DIST / "plugins"
INSTALLS_DIR = DIST / "plugin-installs"
LEDGER_DIR = REPO / ".private" / "docs" / "ledger"  # private notes, git-ignored (not in the public repo)

MARKETPLACE = "instacad-local"
PLUGIN = "instacad"
PLUGIN_ID = f"{PLUGIN}@{MARKETPLACE}"
TIMESTAMP_RE = re.compile(r"^\d{8}-\d{6}(-\d{1,3})?$")
PLACEHOLDER_RE = re.compile(r"\{\{[A-Z_]+\}\}")
RECORD_KINDS = ("install", "update", "uninstall")

# 032 R2: where the public plugin's server comes from. Until the owner uploads to PyPI it is the pinned git tag;
# after the first upload, change this one line to f"instacad=={version}" and run `build --public` again.
GITHUB = "https://github.com/ballista-dev/InstaCAD"
def PUBLIC_SOURCE(version: str) -> str:  # noqa: N802 (a constant in spirit; it depends on the version)
    return f"git+{GITHUB}@v{version}"

# 010 R8: the approval mode of the InstaCAD plugin's MCP server in Codex 0.164.0 (PluginConfig.mcp_servers ->
# PluginMcpServerConfig.default_tools_approval_mode; values auto, prompt, writes, approve). Checked with
# `codex -c 'plugins."instacad@instacad-local".mcp_servers.instacad.default_tools_approval_mode="bogus"' mcp list`,
# which refuses the value, and the Codex app writes `.tools.<tool>.approval_mode` under the same table.
APPROVAL_TABLE = f'[plugins."{PLUGIN_ID}".mcp_servers.{PLUGIN}]'
APPROVAL_KEY = "default_tools_approval_mode"
APPROVAL_VALUE = "approve"

# 010 R6: the viewer token never goes into a kept file.
TOKEN_RE = re.compile(r"([?&]t=)(?!<token>)[A-Za-z0-9_-]+")


def redact(text: str) -> str:
    """Replace the viewer token in `...?t=<token>` with `<token>`."""
    return TOKEN_RE.sub(r"\1<token>", text)


class Stop(Exception):
    """A preflight or safety check failed; nothing (more) is changed."""


# ---------------------------------------------------------------------------
# build


def _version() -> str:
    with open(REPO / "pyproject.toml", "rb") as f:
        return tomllib.load(f)["project"]["version"]


def _substitute(value, subs: dict[str, str]):
    """Fill placeholders in parsed JSON values (never in raw JSON text)."""
    if isinstance(value, dict):
        return {k: _substitute(v, subs) for k, v in value.items()}
    if isinstance(value, list):
        return [_substitute(v, subs) for v in value]
    if isinstance(value, str):
        for key, repl in subs.items():
            value = value.replace(key, repl)
        left = PLACEHOLDER_RE.search(value)
        if left:
            raise Stop(f"unknown placeholder {left.group(0)} in a template")
    return value


def _write_templates(src: Path, dest: Path, subs: dict[str, str], newline: str | None = None) -> None:
    for path in sorted(src.rglob("*.json")):
        data = _substitute(json.loads(path.read_text(encoding="utf-8")), subs)
        out = dest / path.relative_to(src)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline=newline)


def build() -> Path:
    subs = {
        "{{REPO}}": str(REPO),
        "{{VERSION}}": _version(),
        "{{UV}}": shutil.which("uv") or "uv",
    }
    if PLUGINS_DIR.exists():
        shutil.rmtree(PLUGINS_DIR)
    _write_templates(TEMPLATES / "marketplace", PLUGINS_DIR, subs)
    plugin_dir = PLUGINS_DIR / PLUGIN
    _write_templates(TEMPLATES / "plugin", plugin_dir, subs)
    shutil.copytree(SKILLS, plugin_dir / "skills")
    print(f"built {PLUGINS_DIR} (version {subs['{{VERSION}}']}, server dir {REPO})")
    return PLUGINS_DIR


def build_public(root: Path = REPO) -> Path:
    """032 R2: the marketplace that a public GitHub repo serves to Claude Code and Codex. The files go in the repo
    and are committed (LF line endings on every system); the local `build` output does not change. `root` is the
    repo, or a temp folder for a test."""
    version = _version()
    subs = {"{{VERSION}}": version, "{{SOURCE}}": PUBLIC_SOURCE(version)}
    plugin_dir = root / "plugins" / PLUGIN
    if plugin_dir.exists():
        shutil.rmtree(plugin_dir)
    _write_templates(TEMPLATES / "public", root, subs, newline="\n")
    _write_templates(TEMPLATES / "plugin", plugin_dir, subs | {"{{UV}}": "uvx", "{{REPO}}": ""}, newline="\n")
    _write_templates(TEMPLATES / "public-server", plugin_dir, subs, newline="\n")  # replaces the local .mcp.json
    shutil.copytree(SKILLS, plugin_dir / "skills")
    print(f"built the public marketplace in {root} (version {version}, server from {subs['{{SOURCE}}']})")
    return plugin_dir


# ---------------------------------------------------------------------------
# helpers


def _sha(path: Path) -> str | None:
    if not path.is_file():
        return None
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _norm(p: str | os.PathLike) -> str:
    s = str(p)
    if s.startswith("\\\\?\\"):
        s = s[4:]
    return os.path.normcase(os.path.normpath(os.path.abspath(s)))


def _now() -> str:
    return _dt.datetime.now().strftime("%Y%m%d-%H%M%S")


def _read_json(path: Path):
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise Stop(f"cannot read {path}: {e}") from e


def _read_toml(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        with open(path, "rb") as f:
            return tomllib.load(f)
    except (OSError, tomllib.TOMLDecodeError) as e:
        raise Stop(f"cannot read {path}: {e}") from e


def _approval(cfg: dict):
    server = cfg.get("plugins", {}).get(PLUGIN_ID, {}).get("mcp_servers", {}).get(PLUGIN, {})
    return server.get(APPROVAL_KEY) if isinstance(server, dict) else None


def _without_approval(cfg: dict) -> dict:
    """The config without our key and without the tables that only held it (for the "only our key" check)."""
    import copy

    cfg = copy.deepcopy(cfg)
    chain = [cfg]
    for k in ("plugins", PLUGIN_ID, "mcp_servers", PLUGIN):
        nxt = chain[-1].get(k)
        if not isinstance(nxt, dict):
            return cfg
        chain.append(nxt)
    chain[-1].pop(APPROVAL_KEY, None)
    for parent, key in zip(reversed(chain[:-1]), reversed(("plugins", PLUGIN_ID, "mcp_servers", PLUGIN))):
        if parent[key] == {}:
            del parent[key]
    return cfg


def _edit_approval(path: Path, on: bool) -> None:
    """Set (on) or remove our one key with a line edit; every other byte of config.toml stays as it was."""
    raw = path.read_bytes() if path.is_file() else b""
    text = raw.decode("utf-8")
    nl = "\r\n" if "\r\n" in text else "\n"
    lines = text.splitlines(keepends=True)
    line = f'{APPROVAL_KEY} = "{APPROVAL_VALUE}"{nl}'
    # The header line may carry a trailing comment; other spellings (quoting, spaces) are caught by the check below.
    head = next((i for i, l in enumerate(lines) if l.split("#", 1)[0].strip() == APPROVAL_TABLE), None)
    if head is not None:
        end = next((i for i in range(head + 1, len(lines)) if lines[i].lstrip().startswith("[")), len(lines))
        keys = [i for i in range(head + 1, end) if re.match(rf"\s*{APPROVAL_KEY}\s*=", lines[i])]
        if on and keys:
            lines[keys[0]] = line
        elif on:
            lines.insert(head + 1, line)
        else:
            for i in reversed(keys):
                del lines[i]
            end -= len(keys)
            if all(not l.strip() for l in lines[head + 1:end]):  # the table held only our key: drop it
                del lines[head:end]
                if head == len(lines) and head > 0 and not lines[head - 1].strip():  # undo the append exactly
                    del lines[head - 1]
    elif on:
        if lines and not lines[-1].endswith("\n"):
            lines[-1] += nl
        lines += ([nl] if lines else []) + [APPROVAL_TABLE + nl, line]
    new = "".join(lines)
    try:
        old_cfg, new_cfg = tomllib.loads(text), tomllib.loads(new)
    except tomllib.TOMLDecodeError as e:
        raise Stop(f"{path}: the approval edit would not be valid TOML ({e}); nothing written") from e
    if (_approval(new_cfg) == APPROVAL_VALUE) != on:  # checked also when no byte changed
        raise Stop(
            f"{path}: could not {'set' if on else 'remove'} {APPROVAL_KEY} (the table is not spelled "
            f"{APPROVAL_TABLE}?); nothing written. Edit the file yourself."
        )
    if new == text:
        return
    if _without_approval(old_cfg) != _without_approval(new_cfg):
        raise Stop(f"{path}: the approval edit would change more than {APPROVAL_KEY}; nothing written")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".instacad-tmp")
    tmp.write_bytes(new.encode("utf-8"))
    os.replace(tmp, path)


class Edit:
    """A plan step that changes a config file directly instead of running a harness command."""

    def __init__(self, harness: str, path: Path, on: bool):
        self.harness, self.path, self.on = harness, path, on

    def __str__(self) -> str:
        what = f'set {APPROVAL_KEY} = "{APPROVAL_VALUE}"' if self.on else f"remove {APPROVAL_KEY}"
        return f"edit {self.path}: {what} in {APPROVAL_TABLE}"


def _paths_in(entry) -> list[str]:
    """Collect path-like values from one marketplace listing entry."""
    out = []
    if not isinstance(entry, dict):
        return out
    for key in ("path", "root", "installLocation", "source"):
        v = entry.get(key)
        if isinstance(v, str) and key != "source":
            out.append(v)
        elif isinstance(v, str) and ("\\" in v or "/" in v):
            out.append(v)
        elif isinstance(v, dict):
            out.extend(x for x in (v.get("path"), v.get("source")) if isinstance(x, str) and ("\\" in x or "/" in x))
    return out


class Harness:
    name = ""
    log: list[dict]

    def __init__(self, exe: str, log: list[dict]):
        self.exe = exe
        self.log = log

    def run(self, args: list[str], record: bool = True) -> subprocess.CompletedProcess:
        proc = subprocess.run(
            [self.exe, *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=600,
            stdin=subprocess.DEVNULL,
        )
        if record:
            self.log.append(
                {
                    "harness": self.name,
                    "command": [self.name, *args],
                    "exit_code": proc.returncode,
                    "stdout": proc.stdout,
                    "stderr": proc.stderr,
                }
            )
        return proc

    def display(self, args: list[str]) -> str:
        return " ".join([self.name, *(f'"{a}"' if " " in a else a for a in args)])

    # Subclasses: config_files(), marketplace_paths(), installed(), add/install/remove args.

    def state(self) -> tuple[bool, bool]:
        """(marketplace is ours and present, plugin installed). Raises Stop on a conflict."""
        found, paths = self.marketplace_paths()
        ours = _norm(PLUGINS_DIR)
        if found and ours not in {_norm(p) for p in paths}:
            where = ", ".join(sorted(set(paths))) or "an unknown place"
            raise Stop(
                f"{self.name}: a marketplace named {MARKETPLACE} already exists and points to {where}, "
                f"not {PLUGINS_DIR}. It is not replaced. Remove it yourself "
                f"({self.display(self.remove_marketplace_args())}) and run install again."
            )
        return found, self.installed()


class Claude(Harness):
    name = "claude"

    @staticmethod
    def config_dir() -> Path:
        env = os.environ.get("CLAUDE_CONFIG_DIR")
        return Path(env) if env else Path.home() / ".claude"

    def config_files(self) -> list[Path]:
        d = self.config_dir()
        return [d / "settings.json", d / "plugins" / "known_marketplaces.json", d / "plugins" / "installed_plugins.json"]

    def marketplace_paths(self) -> tuple[bool, list[str]]:
        found, paths = False, []
        proc = self.run(["plugin", "marketplace", "list", "--json"])
        if proc.returncode != 0:
            raise Stop(f"claude plugin marketplace list failed (exit {proc.returncode}): {proc.stderr.strip()}")
        try:
            listing = json.loads(proc.stdout or "[]")
        except ValueError as e:
            raise Stop(f"claude plugin marketplace list --json printed no JSON: {e}") from e
        for entry in listing if isinstance(listing, list) else []:
            if isinstance(entry, dict) and entry.get("name") == MARKETPLACE:
                found = True
                paths += _paths_in(entry)
        known = _read_json(self.config_dir() / "plugins" / "known_marketplaces.json") or {}
        if isinstance(known, dict) and MARKETPLACE in known:
            found = True
            paths += _paths_in(known[MARKETPLACE])
        return found, paths

    def installed(self) -> bool:
        data = _read_json(self.config_dir() / "plugins" / "installed_plugins.json") or {}
        plugins = data.get("plugins", data) if isinstance(data, dict) else {}
        return isinstance(plugins, dict) and bool(plugins.get(PLUGIN_ID))

    def add_marketplace_args(self):
        return ["plugin", "marketplace", "add", str(PLUGINS_DIR), "--scope", "user"]

    def install_args(self):
        return ["plugin", "install", PLUGIN_ID, "--scope", "user"]

    def uninstall_args(self):
        return ["plugin", "uninstall", PLUGIN_ID, "--scope", "user"]

    def remove_marketplace_args(self):
        return ["plugin", "marketplace", "remove", MARKETPLACE]

    def update_steps(self) -> list:
        return [["plugin", "update", PLUGIN_ID, "--scope", "user"]]

    def loaded_skill(self) -> Path | None:
        data = _read_json(self.config_dir() / "plugins" / "installed_plugins.json") or {}
        entries = (data.get("plugins", data) if isinstance(data, dict) else {}).get(PLUGIN_ID) or []
        paths = [e.get("installPath") for e in entries if isinstance(e, dict) and e.get("installPath")]
        return Path(paths[0]) / "skills" / PLUGIN / "SKILL.md" if paths else None


class Codex(Harness):
    name = "codex"

    @staticmethod
    def config_dir() -> Path:
        env = os.environ.get("CODEX_HOME")
        return Path(env) if env else Path.home() / ".codex"

    def config_files(self) -> list[Path]:
        return [self.config_dir() / "config.toml"]

    def marketplace_paths(self) -> tuple[bool, list[str]]:
        found, paths = False, []
        proc = self.run(["plugin", "marketplace", "list", "--json"])
        if proc.returncode != 0:
            raise Stop(f"codex plugin marketplace list failed (exit {proc.returncode}): {proc.stderr.strip()}")
        try:
            listing = json.loads(proc.stdout or "{}")
        except ValueError as e:
            raise Stop(f"codex plugin marketplace list --json printed no JSON: {e}") from e
        entries = listing.get("marketplaces", []) if isinstance(listing, dict) else listing
        for entry in entries if isinstance(entries, list) else []:
            if isinstance(entry, dict) and entry.get("name") == MARKETPLACE:
                found = True
                paths += _paths_in(entry)
        cfg = _read_toml(self.config_dir() / "config.toml")
        mp = cfg.get("marketplaces", {}).get(MARKETPLACE)
        if mp is not None:
            found = True
            paths += _paths_in(mp)
        return found, paths

    def installed(self) -> bool:
        # `enabled`, not just the table: our approval table (R8) or the app's per-tool approvals also create it.
        entry = _read_toml(self.config_dir() / "config.toml").get("plugins", {}).get(PLUGIN_ID)
        return isinstance(entry, dict) and "enabled" in entry

    def approval_set(self) -> bool:
        return _approval(_read_toml(self.config_dir() / "config.toml")) == APPROVAL_VALUE

    def approval_step(self, on: bool) -> Edit:
        return Edit(self.name, self.config_dir() / "config.toml", on)

    def add_marketplace_args(self):
        return ["plugin", "marketplace", "add", str(PLUGINS_DIR)]

    def install_args(self):
        return ["plugin", "add", PLUGIN_ID]

    def uninstall_args(self):
        return ["plugin", "remove", PLUGIN_ID]

    def remove_marketplace_args(self):
        return ["plugin", "marketplace", "remove", MARKETPLACE]

    def update_steps(self) -> list:
        # Codex 0.164.0 has no `plugin update`; remove and add again refreshes the cache copy.
        return [self.uninstall_args(), self.install_args(), self.approval_step(True)]

    def loaded_skill(self) -> Path | None:
        return self.config_dir() / "plugins" / "cache" / MARKETPLACE / PLUGIN / _version() / "skills" / PLUGIN / "SKILL.md"


def _harnesses(opts, log: list[dict]) -> list[Harness]:
    out = []
    for cls, override in ((Claude, opts.claude), (Codex, opts.codex)):
        exe = override or shutil.which(cls.name)
        if not exe:
            print(f"{cls.name}: not on PATH, skipped")
            continue
        out.append(cls(exe, log))
    return out


def _snapshot(files: list[Path]) -> list[dict]:
    return [{"path": str(p), "existed": p.is_file(), "sha256": _sha(p)} for p in files]


def _undo_lines(ts: str | None, harnesses: list[Harness]) -> list[str]:
    script = f'"{Path(__file__).resolve()}"'
    lines = [f"  uv run python {script} uninstall"]
    for h in harnesses:
        lines.append(f"    ({h.display(h.uninstall_args())}; {h.display(h.remove_marketplace_args())})")
    if ts:
        lines.append(f"  or, to put back the exact config files: uv run python {script} restore {ts}")
    return lines


# ---------------------------------------------------------------------------
# install / uninstall


def _write_record(kind: str, ts: str, record: dict) -> Path:
    INSTALLS_DIR.mkdir(parents=True, exist_ok=True)
    path = INSTALLS_DIR / f"{kind}-{ts}.json"
    text = redact(json.dumps(record, indent=2, ensure_ascii=False) + "\n")
    path.write_text(text, encoding="utf-8")
    LEDGER_DIR.mkdir(parents=True, exist_ok=True)
    (LEDGER_DIR / f"plugin-{kind}-{ts}.json").write_text(text, encoding="utf-8")
    return path


def _new_timestamp() -> str:
    base = _now()
    ts, n = base, 0
    while any((INSTALLS_DIR / f"{k}-{ts}.json").exists() for k in RECORD_KINDS):
        n += 1
        ts = f"{base}-{n}"
    return ts


def _run_step(h: Harness, step, log: list[dict]) -> bool:
    if isinstance(step, Edit):
        print(f"run: {step}")
        try:
            _edit_approval(step.path, step.on)
        except (Stop, OSError, UnicodeDecodeError) as e:
            log.append({"harness": h.name, "edit": str(step), "exit_code": 1, "error": str(e)})
            print(f"FAILED: {step}\n{e}")
            return False
        log.append({"harness": h.name, "edit": str(step), "exit_code": 0})
        return True
    print(f"run: {h.display(step)}")
    proc = h.run(step)
    if proc.returncode != 0:
        print(f"FAILED (exit {proc.returncode}): {h.display(step)}\n{proc.stdout}{proc.stderr}")
    return proc.returncode == 0


def _change(kind: str, opts, plan_fn, check_fn=None) -> int:
    """Shared install/update/uninstall flow: preflight, backups, steps (stop at the first failure), records.
    check_fn(touched) -> (extra record fields, ok) runs after the steps when they all passed."""
    log: list[dict] = []
    harnesses = _harnesses(opts, log)
    plan: list[tuple[Harness, list[str] | Edit]] = []
    for h in harnesses:
        plan += [(h, step) for step in plan_fn(h)]
    if not plan:
        print(f"nothing to do: {'already installed' if kind == 'install' else 'not installed'}; nothing changed")
        return 0

    ts = _new_timestamp()
    touched = [h for h in harnesses if any(p[0] is h for p in plan)]
    files = [f for h in touched for f in h.config_files()]
    before = _snapshot(files)
    for entry in before:
        if entry["existed"]:
            backup = Path(entry["path"] + f".instacad-backup-{ts}")
            shutil.copy2(entry["path"], backup)
            entry["backup"] = str(backup)
            print(f"backup: {backup}")
        else:
            entry["backup"] = None
            print(f"did not exist: {entry['path']}")

    log.clear()  # keep only the changing steps in the record
    ok = all(_run_step(h, step, log) for h, step in plan)  # all() stops at the first failure
    extra = {}
    if ok and check_fn is not None:
        extra, ok = check_fn(touched)

    after = {e["path"]: e for e in _snapshot(files)}
    record = {
        "kind": kind,
        "timestamp": ts,
        "plugin": PLUGIN_ID,
        "marketplace_dir": str(PLUGINS_DIR),
        "commands": log,
        "ok": ok,
        **extra,
        "files": [
            {
                "path": e["path"],
                "existed_before": e["existed"],
                "sha256_before": e["sha256"],
                "backup": e["backup"],
                "existed_after": after[e["path"]]["existed"],
                "sha256_after": after[e["path"]]["sha256"],
            }
            for e in before
        ],
    }
    path = _write_record(kind, ts, record)
    print(f"record: {path}")
    print("ran:")
    for c in log:
        print(f"  [{c['exit_code']}] {' '.join(c['command']) if 'command' in c else c['edit']}")
    if kind == "install":
        print("undo:")
        print("\n".join(_undo_lines(ts, touched)))
    elif kind == "update":
        script = f'"{Path(__file__).resolve()}"'
        print("undo:")
        for h in touched:
            if isinstance(h, Codex):
                print(f"  if Codex lost the plugin (a step after `plugin remove` failed): {h.display(h.install_args())}")
        print(f"  to put back the exact config files: uv run python {script} restore {ts}")
    return 0 if ok else 1


def _check_built() -> None:
    for f in (PLUGINS_DIR / ".claude-plugin" / "marketplace.json", PLUGINS_DIR / ".agents" / "plugins" / "marketplace.json"):
        if not f.is_file():
            raise Stop(f"{f} is missing: run `build` first")


def install(opts) -> int:
    _check_built()

    def plan(h: Harness):
        found, inst = h.state()  # raises Stop on a conflicting marketplace
        steps = []
        if not found:
            steps.append(h.add_marketplace_args())
        if not inst:
            steps.append(h.install_args())
        if isinstance(h, Codex) and not h.approval_set():
            steps.append(h.approval_step(True))  # 010 R8
        return steps

    return _change("install", opts, plan)


def update(opts) -> int:
    """010 R4: rebuild, then refresh each harness that has the plugin, with the install backups and records."""
    build()
    _check_built()
    built = PLUGINS_DIR / PLUGIN / "skills" / PLUGIN / "SKILL.md"

    def plan(h: Harness):
        _, inst = h.state()
        if not inst:
            print(f"{h.name}: {PLUGIN_ID} is not installed, skipped (use install)")
            return []
        return h.update_steps()

    def check(touched: list[Harness]):
        want = _sha(built)
        rows = []
        for h in touched:
            p = h.loaded_skill()
            got = _sha(p) if p else None
            rows.append({"harness": h.name, "path": str(p) if p else None, "sha256": got, "equal": got == want})
            print(f"{h.name}: loaded SKILL.md {'equals' if got == want else 'DIFFERS FROM'} the built one ({p})")
        return {"built_skill_sha256": want, "skill_check": rows}, all(r["equal"] for r in rows)

    return _change("update", opts, plan, check)


def uninstall(opts) -> int:
    def plan(h: Harness):
        try:
            found, inst = h.state()
        except Stop as e:
            print(f"{e}\n{h.name}: skipped, the other marketplace and its plugins are left alone")
            return []
        steps = []
        if isinstance(h, Codex) and h.approval_set():
            steps.append(h.approval_step(False))  # 010 R8
        if inst:
            steps.append(h.uninstall_args())
        if found:
            steps.append(h.remove_marketplace_args())
        return steps

    return _change("uninstall", opts, plan)


# ---------------------------------------------------------------------------
# restore


def restore(ts: str) -> int:
    if not TIMESTAMP_RE.match(ts):
        raise Stop(f"bad timestamp {ts!r}: expected YYYYMMDD-HHMMSS from an install or update record")
    paths = [INSTALLS_DIR / f"{k}-{ts}.json" for k in ("install", "update")]
    rec_path = next((p for p in paths if p.is_file()), None)
    if rec_path is None:
        raise Stop(f"no install or update record {paths[0]} or {paths[1]}")
    record = _read_json(rec_path)
    kind = record.get("kind", "install")
    changed = [f for f in record["files"] if f["sha256_before"] != f["sha256_after"]]
    conflicts = []
    for f in changed:
        p = Path(f["path"])
        if _sha(p) != f["sha256_after"]:
            conflicts.append(str(p))
        if f["existed_before"] and _sha(Path(f["backup"])) != f["sha256_before"]:
            raise Stop(f"backup {f['backup']} is missing or changed; nothing restored")
    if conflicts:
        print(f"restore stopped: these files changed since the {kind}, nothing was restored:")
        for c in conflicts:
            print(f"  {c}")
        return 1
    if not changed:
        print(f"the {kind} changed no config file; nothing to restore")
        return 0
    now = _now()
    for f in changed:
        p = Path(f["path"])
        if p.is_file():
            keep = Path(f"{p}.instacad-before-restore-{now}")
            shutil.copy2(p, keep)
            print(f"saved current: {keep}")
        if f["existed_before"]:
            tmp = Path(f"{p}.instacad-restore-tmp")
            shutil.copy2(f["backup"], tmp)
            os.replace(tmp, p)
            print(f"restored: {p}")
        elif p.is_file():
            p.unlink()
            print(f"removed (did not exist before): {p}")
    print("note: restore puts back config files only; harness plugin caches stay until `uninstall`.")
    return 0


# ---------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--claude", help="path to the claude program (default: from PATH)")
    ap.add_argument("--codex", help="path to the codex program (default: from PATH)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--public", action="store_true", help="write the public marketplace in the repo (spec 032)")
    sub.add_parser("install")
    sub.add_parser("update")
    sub.add_parser("uninstall")
    r = sub.add_parser("restore")
    r.add_argument("timestamp")
    opts = ap.parse_args(argv)
    try:
        if opts.cmd == "build":
            build_public() if opts.public else build()
            return 0
        if opts.cmd == "install":
            return install(opts)
        if opts.cmd == "update":
            return update(opts)
        if opts.cmd == "uninstall":
            return uninstall(opts)
        return restore(opts.timestamp)
    except Stop as e:
        print(f"stopped: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
