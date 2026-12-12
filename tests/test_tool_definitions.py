"""Spec 051: the tool definitions agents read (descriptions, titles, annotations), checked over a real stdio session."""

import json
import re

import anyio
import pytest
from mcp import Client

from test_mcp_session import server_params

pytestmark = pytest.mark.anyio
# R7: base commit b5ac5ec, UTF-8 bytes of the compact JSON of tools/list (scripts/dump_tools.py), and the 35 % limit.
BASE_BYTES = 32169
# R5: (read_only, destructive, idempotent, open_world) as the spec's annotation table gives them.
HINTS = {
    "run_model": (False, False, False, False), "set_params": (False, False, False, False),
    "set_placement": (False, False, False, False), "set_joints": (False, False, False, False),
    "set_reference": (False, False, False, False), "history": (False, False, True, False),
    "undo": (False, False, False, False), "redo": (False, False, False, False), "restore": (False, False, False, False),
    "open_viewer": (False, False, False, False), "get_selection": (True, False, True, False),
    "render_image": (False, False, True, False), "measure": (False, False, True, False),
    "mass_properties": (False, False, True, False), "check_interference": (False, False, True, False),
    "bom": (False, False, True, False), "inspect": (False, True, False, True), "export": (False, True, True, False),
    "list_standard_parts": (True, False, True, False), "doctor": (False, False, True, False),
    "import_file": (False, False, False, False), "check_printable": (False, False, True, False),
    "check": (False, False, True, False), "send_to_slicer": (False, True, False, True),
}
# R2, R11: each boundary named in the description (the sibling an agent should use instead).
BOUNDARIES = {
    "run_model": ["set_params", "check"], "set_params": ["run_model", "set_placement"],
    "set_placement": ["set_reference", "set_joints"], "set_joints": ["run_model", "check"],
    "set_reference": ["set_placement", "import_file"], "history": ["undo", "redo", "restore"],
    "undo": ["restore"], "redo": ["restore"], "restore": ["undo", "redo"],
    "open_viewer": ["run_model", "get_selection"], "get_selection": ["run_model", "inspect"],
    "render_image": ["measure", "open_viewer"], "measure": ["mass_properties", "check", "inspect"],
    "mass_properties": ["measure", "bom"], "bom": ["mass_properties", "export", "list_standard_parts"],
    "inspect": ["measure", "set_params"], "check_interference": ["check", "measure"],
    "check_printable": ["check"], "check": ["measure", "check_printable", "check_interference"],
    "export": ["send_to_slicer"], "send_to_slicer": ["export", "check"],
    "import_file": ["set_reference", "list_standard_parts"], "list_standard_parts": ["bom"], "doctor": ["check"],
}


@pytest.fixture(scope="module")
def tools():
    async def load():
        async with Client(server_params()) as c:
            return [t.model_dump(mode="json", by_alias=True, exclude_none=True) for t in (await c.list_tools()).tools]

    return {t["name"]: t for t in anyio.run(load)}


def test_r5_titles_and_annotations(tools):
    assert set(tools) == set(HINTS)
    for name, t in tools.items():
        a = t["annotations"]
        got = (a["readOnlyHint"], a["destructiveHint"], a["idempotentHint"], a["openWorldHint"])
        assert got == HINTS[name], name
        assert 2 <= len(t["title"].split()) <= 4 and t["title"] == a["title"], name


def test_r1_r2_purpose_and_usage_lines(tools):
    for name, t in tools.items():
        d = t["description"]
        first = d.split("\n")[0]
        assert not re.search(r"spec \d+", d, re.I), name
        assert first.split()[0][0].isupper() and name.replace("_", " ") not in first.lower()[:len(name) + 1], name
        assert re.search(r"\bUse (to|for|when|after|before|only|this)\b", d) and re.search(r"\bNot for\b", d), name
        for sibling in BOUNDARIES[name]:
            assert sibling in d and sibling in tools, (name, sibling)
        assert not re.search(r"always call|call this first", d, re.I), name


def test_r3_r4_changes_and_results(tools):
    for name, t in tools.items():
        d = t["description"]
        assert re.search(r"change|\bwrites?\b|records|replaces|starts|publishes", d, re.I), name  # what it changes, or not
        assert re.search(r"Returns|result|Compact|Each line|[Pp]er part|\{", d), name  # what comes back (fields)
    for name in ("run_model", "render_image", "measure", "mass_properties", "bom", "inspect", "check",
                 "check_printable", "check_interference", "export", "send_to_slicer"):
        assert "Runs the model's Python with your permissions (timeout default 60 s)" in \
            tools[name]["description"].replace("\n", " "), name


def test_r6_no_description_contradicts_its_hints(tools):
    for name, t in tools.items():
        d = t["description"].lower().replace("\n", " ")
        if t["annotations"]["readOnlyHint"]:
            assert not re.search(r"\b(writes(?! nothing)|records a|replaces|starts another)\b", d), name
        else:  # no unconditional "changes nothing" ("without path it changes nothing" is a condition)
            assert "read-only" not in d and not re.search(r"(^|\. )changes nothing", d), name


def test_r7_size_and_length(tools):
    size = len(json.dumps(list(tools.values()), separators=(",", ":")).encode("utf-8"))
    assert size <= BASE_BYTES * 1.35, size
    assert max(len(t["description"]) for t in tools.values()) <= 900


def test_r11_routing_details(tools):
    d = {n: t["description"].replace("\n", " ") for n, t in tools.items()}
    assert "zero pose" in d["check"] and "parts limits the overlap pairs only" in d["check"]
    assert "skipped or incomplete" in d["run_model"] and "skipped or incomplete" in d["check"]
    for text in ("in-app browser", "reuse", "once per task"):  # spec 010 R3, kept
        assert text in d["open_viewer"]
    assert "only when the user asks to print" in d["send_to_slicer"].lower()
    assert "starts no slicer" in d["export"]
    assert "mass_g" in d["measure"] and "stale" in d["get_selection"] and "expect_revision" in d["get_selection"]
    assert "same params and joints" in d["get_selection"] and "PART_INFO or the catalog" in d["bom"]
    assert d["open_viewer"].index("After the first successful build") < d["open_viewer"].index("Use this tool only")


# R6.a, R6.b: what the hints claim, checked on the real tools (in process, the session's runner).

@pytest.fixture
def _runner(runner):
    """The session runner and its warm spare."""


def _tree_state(folder):
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()}


async def test_r6_repeat_set_params_and_read_only_selection(tmp_path, _runner):
    from conftest import FIX
    from instacad import history as hist
    from instacad import server

    model = tmp_path / "box.py"
    model.write_text((FIX / "box.py").read_text(encoding="utf-8"), encoding="utf-8")
    first = (await server.set_params(str(model), values={"width": 42})).structured_content
    head = hist.tree(model)["head"]
    second = (await server.set_params(str(model), values={"width": 42})).structured_content
    assert "error" not in first and "error" not in second, (first, second)
    assert hist.tree(model)["head"] == head  # no new step: the same values change no byte
    assert second["generation"] > first["generation"]  # but it rebuilt and published: not idempotent (R5 table)



async def test_r6_read_only_tools_succeed_and_change_nothing(tmp_path):
    """R6.a over stdio, where the viewer runs: both read-only tools answer without error, twice, and no file, no
    viewer generation changes (code review 2: in process the viewer is down, so an error would pass)."""
    from conftest import FIX

    model = tmp_path / "box.py"
    model.write_text((FIX / "box.py").read_text(encoding="utf-8"), encoding="utf-8")
    async with Client(server_params()) as c:
        built = (await c.call_tool("run_model", {"path": str(model)})).structured_content
        assert "error" not in built, built
        before, gen = _tree_state(tmp_path), built["generation"]
        for _ in range(2):
            for tool in ("get_selection", "list_standard_parts"):
                r = await c.call_tool(tool, {})
                assert not r.is_error and "error" not in r.structured_content, (tool, r.structured_content)
        after = (await c.call_tool("open_viewer", {})).structured_content
    assert _tree_state(tmp_path) == before and after["generation"] == gen
