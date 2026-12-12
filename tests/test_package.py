"""Spec 032: package metadata, the public marketplace and the MCP Registry file."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def _plugins():
    spec = importlib.util.spec_from_file_location("plugins_032", REPO / "scripts" / "plugins.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _version() -> str:
    with open(REPO / "pyproject.toml", "rb") as f:
        return tomllib.load(f)["project"]["version"]


def test_r1a_version_flag():
    out = subprocess.run([sys.executable, "-c", "from instacad.server import main; main()", "--version"],
                         capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    # The installed metadata (a repo venv can lag pyproject until `uv sync`; the wheel is checked in R6).
    from importlib.metadata import version

    assert out.stdout.strip() == f"instacad {version('instacad')}"


def test_r1a_metadata():
    with open(REPO / "pyproject.toml", "rb") as f:
        project = tomllib.load(f)["project"]
    assert project["readme"] == "README.md"
    assert project["scripts"]["instacad"] == project["scripts"]["instacad-mcp"] == "instacad.server:main"
    assert project["urls"]["Homepage"] == "https://github.com/ballista-dev/InstaCAD"
    # 033 R5: Windows, macOS and Linux (best effort) in the metadata, as the README states the evidence
    assert {"Operating System :: Microsoft :: Windows", "Operating System :: MacOS",
            "Operating System :: POSIX :: Linux"} <= set(project["classifiers"])


def _rel_tree(root: Path) -> dict[str, str]:
    parts = (".claude-plugin", ".agents/plugins", "plugins/instacad")
    out = {}
    for part in parts:
        for p in sorted((root / part).rglob("*")):
            if p.is_file():
                out[p.relative_to(root).as_posix()] = hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    return out


def test_r2a_public_build_is_committed_and_reproducible(tmp_path):
    """`build --public` (into a temp tree) gives the files that are in the repo, and both marketplaces point at the
    plugin. Line endings are compared as LF, so a checkout with CRLF conversion still matches."""
    plugins = _plugins()
    plugins.build_public(tmp_path)
    assert _rel_tree(tmp_path) == _rel_tree(REPO), "run `uv run python scripts/plugins.py build --public`, commit"

    version = _version()
    claude = json.loads((REPO / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
    codex = json.loads((REPO / ".agents" / "plugins" / "marketplace.json").read_text(encoding="utf-8"))
    assert claude["name"] == codex["name"] == "instacad"
    assert claude["plugins"][0]["source"] == codex["plugins"][0]["source"]["path"] == "./plugins/instacad"
    assert claude["plugins"][0]["version"] == version
    plugin = REPO / "plugins" / "instacad"
    for manifest in (".claude-plugin/plugin.json", ".codex-plugin/plugin.json"):
        assert json.loads((plugin / manifest).read_text(encoding="utf-8"))["version"] == version
    assert (plugin / "skills" / "instacad" / "SKILL.md").is_file()
    server = json.loads((plugin / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"]["instacad"]
    assert server["command"] == "uvx"
    assert server["args"] == ["--python", "3.12", "--from", plugins.PUBLIC_SOURCE(version), "instacad-mcp"]
    assert str(REPO) not in (plugin / ".mcp.json").read_text(encoding="utf-8")  # no local path in a public file


def test_r2a_readme_uses_the_public_source():
    readme = (REPO / "README.md").read_text(encoding="utf-8")
    source = _plugins().PUBLIC_SOURCE(_version())
    lines = [line for line in readme.splitlines() if "uvx" in line and "--from" in line]
    assert lines and all(source in line for line in lines), lines


def test_r3a_server_json_matches_package_and_readme():
    data = json.loads((REPO / "server.json").read_text(encoding="utf-8"))
    readme = (REPO / "README.md").read_text(encoding="utf-8")
    names = re.findall(r"mcp-name:\s*(\S+?)\s*-->", readme)
    assert names == [data["name"]] == ["io.github.ballista-dev/instacad"]
    assert len(data["description"]) <= 100
    version = _version()
    assert data["version"] == version
    (pkg,) = data["packages"]
    assert pkg["registryType"] == "pypi" and pkg["identifier"] == "instacad" and pkg["version"] == version
    assert pkg["runtimeHint"] == "uvx" and pkg["transport"] == {"type": "stdio"}
    assert {"type": "named", "name": "--python", "value": "3.12"}.items() <= pkg["runtimeArguments"][0].items()


def test_050_r3a_glama_json():
    data = json.loads((REPO / "glama.json").read_text(encoding="utf-8"))
    assert data == {"$schema": "https://glama.ai/mcp/schemas/server.json", "maintainers": ["ballista-dev"]}


def test_050_smoke_tool_set_matches_the_session_test():
    """The Docker smoke reads the exact tool set from tests/test_mcp_session.py; the parse must find all of it."""
    spec = importlib.util.spec_from_file_location("smoke_docker_050", REPO / "scripts" / "smoke_docker.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    tools = mod.expected_tools()
    assert len(tools) == 24 and {"run_model", "get_selection", "check_interference"} <= tools


def test_050_r2_dockerignore_allows_only_install_inputs():
    lines = [ln for ln in (REPO / ".dockerignore").read_text(encoding="utf-8").splitlines() if ln and ln[0] != "#"]
    assert lines[0] == "*"
    assert {ln[1:] for ln in lines if ln.startswith("!")} == {"pyproject.toml", "uv.lock", "README.md", "LICENSE",
                                                              "instacad/", "instacad/*.py", "instacad/viewer/"}
    assert "instacad/**" in lines  # re-denied inside the package before code and viewer are allowed again
