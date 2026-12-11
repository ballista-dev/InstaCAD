"""Unit tests for the history store (spec 003 T1). Pure file I/O on copies of the examples, no workers."""

import importlib
import json
import shutil
from pathlib import Path

import anyio
import pytest

from instacad import history
from instacad.params import ModelError

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


@pytest.fixture
def model(tmp_path):
    p = tmp_path / "box_lid.py"
    shutil.copy(EXAMPLES / "box_lid.py", p)
    return p


def hdir(p):
    return p.parent / ".instacad" / "history" / p.stem


def edit(p, old, new):
    data = p.read_bytes()
    assert old.encode() in data
    p.write_bytes(data.replace(old.encode(), new.encode(), 1))
    return p.read_bytes()


def nodes(p):
    return {n["id"]: n for n in history.tree(p)["nodes"]}


def chain(p):
    """A -> B -> C, all captured by the agent. Returns the three byte strings and node ids."""
    a, ia, _ = history.capture(p, "agent")
    edit(p, '"width": 60.0', '"width": 61.0')
    b, ib, _ = history.capture(p, "agent")
    edit(p, '"width": 61.0', '"width": 62.0')
    c, ic, _ = history.capture(p, "agent")
    return (a, b, c), (ia, ib, ic)


def test_r1a_first_capture(model):
    content, nid, created = history.capture(model, "agent")
    assert created and content == model.read_bytes()
    t = history.tree(model)
    assert t["head"] == nid and t["version"] == 1 and len(t["nodes"]) == 1
    n = t["nodes"][0]
    assert n["parent"] is None and n["author"] == "agent" and n["label"] == "Opened box_lid.py"
    assert (hdir(model) / n["sha"]).read_bytes() == content


def test_r2a_bad_tree_is_never_replaced(model):
    hdir(model).mkdir(parents=True)
    tf = hdir(model) / "tree.json"
    tf.write_bytes(b"{not json")
    before = model.read_bytes()
    with pytest.raises(ModelError) as e:
        history.capture(model, "agent")
    assert e.value.code == "history"
    assert "tree.json" in e.value.message and "aside" in e.value.message
    assert tf.read_bytes() == b"{not json" and model.read_bytes() == before


def test_r2_bad_tree_shape(model):
    hdir(model).mkdir(parents=True)
    (hdir(model) / "tree.json").write_text(json.dumps({"version": 1, "head": "n9", "nodes": []}))
    with pytest.raises(ModelError) as e:
        history.undo(model)
    assert e.value.code == "history"


def test_r3a_outside_edit_and_no_duplicate(model):
    history.capture(model, "agent")
    edit(model, '"wall": 2.0', '"wall": 2.5')
    _, nid, created = history.capture(model, "agent")
    assert created
    _, nid2, created2 = history.capture(model, "agent")
    assert not created2 and nid2 == nid
    t = history.tree(model)
    assert len(t["nodes"]) == 2 and t["nodes"][1]["author"] == "agent" and t["version"] == 2


def test_r4a_gui_write_after_agent_edit(model):
    history.capture(model, "agent")
    edit(model, '"wall": 2.0', '"wall": 2.5')
    new, wid = history.write(model, lambda b: b.replace(b'"width": 60.0', b'"width": 50.0'), "you", None, True)
    ns = nodes(model)
    w = ns[wid]
    e = ns[w["parent"]]
    assert e["author"] == "agent" and e["label"] == "wall 2.0 → 2.5"
    assert w["author"] == "you" and w["label"] == "width 60.0 → 50.0"
    assert model.read_bytes() == new and b'"wall": 2.5' in new and b'"width": 50.0' in new


def test_r4a_retry_on_change_after_capture(model):
    history.capture(model, "agent")
    fired = []

    def hook():
        if not fired:
            fired.append(1)
            edit(model, '"lip": 3.0', '"lip": 4.0')

    _, wid = history.write(
        model, lambda b: b.replace(b'"width": 60.0', b'"width": 50.0'), "you", None, True, before_check=hook
    )
    final = model.read_bytes()
    assert b'"lip": 4.0' in final and b'"width": 50.0' in final
    ns = nodes(model)
    outside = ns[ns[wid]["parent"]]
    assert outside["author"] == "agent" and outside["label"] == "lip 3.0 → 4.0"
    assert history.tree(model)["head"] == wid


def test_write_second_change_fails(model):
    history.capture(model, "agent")
    n = [0]

    def hook():
        n[0] += 1
        edit(model, '"lip": ', f'"lip": {n[0]}')

    with pytest.raises(ModelError) as e:
        history.write(model, lambda b: b.replace(b'"width": 60.0', b'"width": 50.0'), "you", None, True, before_check=hook)
    assert e.value.code == "history"
    assert b'"width": 60.0' in model.read_bytes()
    assert all(x["author"] == "agent" for x in history.tree(model)["nodes"])


def test_write_no_retry_fails_and_writes_nothing(model):
    history.capture(model, "agent")
    v = history.tree(model)["version"]
    with pytest.raises(ModelError) as e:
        history.write(model, lambda b: b + b"\n", "you", "x", retry=False,
                      before_check=lambda: edit(model, '"lip": 3.0', '"lip": 4.0'))
    assert e.value.code == "history"
    assert b'"lip": 4.0' in model.read_bytes() and history.tree(model)["version"] == v


def test_write_same_bytes_adds_no_node(model):
    history.capture(model, "agent")
    _, nid = history.write(model, lambda b: b, "you", None, True)
    assert len(history.tree(model)["nodes"]) == 1 and nid == history.tree(model)["head"]


def test_r5a_labels(model):
    history.capture(model, "agent")
    edit(model, '"width": 60.0', '"width": 50.0')
    _, nid, _ = history.capture(model, "agent")
    assert nodes(model)[nid]["label"] == "width 60.0 → 50.0"
    edit(model, '"depth": 40.0', '"depth": 41.0')
    _, nid, _ = history.capture(model, "agent", note="Added lid")
    assert nodes(model)[nid]["label"] == "Added lid"
    _, nid = history.write(
        model,
        lambda b: b.replace(b"50.0", b"51.0").replace(b"41.0", b"42.0").replace(b'"wall": 2.0', b'"wall": 3.0')
        .replace(b'"lid": 2.0', b'"lid": 3.0'),
        "you",
    )
    assert nodes(model)[nid]["label"] == "width 50.0 → 51.0, depth 41.0 → 42.0 +2 more"
    edit(model, "def build(p):", "# hi\ndef build(p):")
    _, nid, _ = history.capture(model, "agent")
    assert nodes(model)[nid]["label"] == "Edited box_lid.py (+1 −0 lines)"
    _, nid = history.write(model, lambda b: b + b"x = 1\n", "you", "n" * 200)
    assert len(nodes(model)[nid]["label"]) == 80


def test_r5_label_param_and_code_change_is_edited(model):
    history.capture(model, "agent")
    edit(model, '"width": 60.0', '"width": 50.0')
    edit(model, "    box = Box", "    box =  Box")
    _, nid, _ = history.capture(model, "agent")
    assert nodes(model)[nid]["label"] == "Edited box_lid.py (+2 −2 lines)"


def test_r5_label_crlf(tmp_path):
    p = tmp_path / "m.py"
    p.write_bytes(b'PARAMS = {\r\n    "a": 1,  # \xc3\xa9\r\n    "b": "x",\r\n}\r\n\r\ndef build(p):\r\n    pass\r\n')
    history.capture(p, "agent")
    p.write_bytes(p.read_bytes().replace(b'"b": "x"', b'"b": "yz"'))
    _, nid, _ = history.capture(p, "agent")
    assert nodes(p)[nid]["label"] == 'b "x" → "yz"'


def test_r5_label_unparsable_or_non_utf8(tmp_path):
    p = tmp_path / "m.py"
    p.write_bytes(b'PARAMS = {"a": 1}\n')
    history.capture(p, "agent")
    p.write_bytes(b'PARAMS = {"a": 2\n')  # syntax error
    _, nid, _ = history.capture(p, "agent")
    assert nodes(p)[nid]["label"] == "Edited m.py (+1 −1 lines)"
    p.write_bytes(b'PARAMS = {"a": 3}\n# \xff\n')  # not UTF-8
    _, nid, _ = history.capture(p, "agent")
    assert nodes(p)[nid]["label"] == "Edited m.py (+2 −1 lines)"


def test_r6a_undo_twice_and_redo(model):
    (a, b, c), (ia, ib, ic) = chain(model)
    content, head = history.undo(model)
    assert content == b and head == ib and model.read_bytes() == b
    content, head = history.undo(model)
    assert content == a and head == ia and model.read_bytes() == a
    assert history.tree(model)["head"] == ia
    content, head = history.redo(model)
    assert model.read_bytes() == b and head == ib


def test_r6_root_undo_and_leaf_redo(model):
    history.capture(model, "agent")
    v = history.tree(model)["version"]
    with pytest.raises(ModelError, match="nothing to undo") as e:
        history.undo(model)
    assert e.value.code == "history"
    with pytest.raises(ModelError, match="nothing to redo"):
        history.redo(model)
    assert history.tree(model)["version"] == v


def test_r6_missing_blob(model):
    (a, b, c), (ia, ib, ic) = chain(model)
    (hdir(model) / nodes(model)[ib]["sha"]).unlink()
    v = history.tree(model)["version"]
    with pytest.raises(ModelError) as e:
        history.undo(model)
    assert e.value.code == "history" and nodes(model)[ib]["sha"] in e.value.message
    assert model.read_bytes() == c and history.tree(model)["version"] == v


def test_r6_change_before_rename_writes_nothing(model):
    (a, b, c), _ = chain(model)
    t0 = history.tree(model)
    with pytest.raises(ModelError) as e:
        history.undo(model, before_check=lambda: edit(model, '"lip": 3.0', '"lip": 4.0'))
    assert e.value.code == "history"
    assert b'"lip": 4.0' in model.read_bytes() and history.tree(model) == t0


def test_r6_change_while_temp_file_is_written(model, monkeypatch):
    """Review 003 #1: an edit after the last tree save, while the temp model file is written, is never overwritten."""
    (a, b, c), _ = chain(model)
    t0 = history.tree(model)
    real = history._write_temp

    def slow_write(target, data):
        tmp = real(target, data)
        if Path(target) == model:
            edit(model, '"lip": 3.0', '"lip": 4.0')
        return tmp

    monkeypatch.setattr(history, "_write_temp", slow_write)
    with pytest.raises(ModelError) as e:
        history.undo(model)
    assert e.value.code == "history"
    assert b'"lip": 4.0' in model.read_bytes()
    t1 = history.tree(model)
    assert (t1["head"], t1["nodes"]) == (t0["head"], t0["nodes"])
    assert not list(model.parent.glob("*.tmp"))
    monkeypatch.undo()
    history.undo(model)  # the edit is captured first, then undo goes to its parent C
    assert model.read_bytes() == c


BAD_GRAPHS = {
    "self parent": lambda n: n[0].update(parent="n1"),
    "cycle": lambda n: (n[0].update(parent="n2"), n[1].update(parent="n1")),
    "duplicate id": lambda n: n[1].update(id="n1"),
    "missing parent": lambda n: n[1].update(parent="n9"),
    "two roots": lambda n: n[1].update(parent=None),
    "bad sha": lambda n: n[1].update(sha="x"),
    "redo_child not a child": lambda n: n[1].update(redo_child="n1"),
    "id not a string": lambda n: n[1].update(id=["n2"]),
}


@pytest.mark.parametrize("name", BAD_GRAPHS)
def test_r2_valid_json_bad_graph(model, name):
    """Review 003 #2: valid JSON with a bad graph gives `history` and is never rewritten."""
    chain(model)
    tf = hdir(model) / "tree.json"
    data = json.loads(tf.read_text(encoding="utf-8"))
    BAD_GRAPHS[name](data["nodes"])
    raw = json.dumps(data).encode()
    tf.write_bytes(raw)
    for op in (lambda: history.undo(model), lambda: history.capture(model, "agent"), lambda: history.tree(model)):
        with pytest.raises(ModelError) as e:
            op()
        assert e.value.code == "history"
    assert tf.read_bytes() == raw


def test_r6b_redo_child_survives_restart(model):
    a, ia, _ = history.capture(model, "agent")
    edit(model, '"width": 60.0', '"width": 61.0')
    b, ib, _ = history.capture(model, "agent")
    history.undo(model)
    c = edit(model, '"width": 60.0', '"width": 62.0')
    _, ic, _ = history.capture(model, "agent")
    assert nodes(model)[ib]["parent"] == nodes(model)[ic]["parent"] == ia
    history.restore(model, ib)
    history.restore(model, ic)
    history.undo(model)
    importlib.reload(history)  # restart: fresh module state, all state comes from disk
    content, head = history.redo(model)
    assert head == ic and content == c and model.read_bytes() == c


def test_r6_redo_without_redo_child_takes_newest(model):
    a, ia, _ = history.capture(model, "agent")
    edit(model, '"width": 60.0', '"width": 61.0')
    history.capture(model, "agent")
    history.undo(model)
    c = edit(model, '"width": 60.0', '"width": 62.0')
    _, ic, _ = history.capture(model, "agent")
    history.undo(model)
    tf = hdir(model) / "tree.json"
    data = json.loads(tf.read_text(encoding="utf-8"))
    for n in data["nodes"]:
        n["redo_child"] = None
    tf.write_text(json.dumps(data), encoding="utf-8")
    _, head = history.redo(model)
    assert head == ic and model.read_bytes() == c


def test_r7a_branch_and_restore(model):
    (a, b, c), (ia, ib, ic) = chain(model)
    history.undo(model)
    d = edit(model, '"width": 61.0', '"width": 70.0')
    _, idd, _ = history.capture(model, "agent")
    ns = nodes(model)
    assert [n for n in ns if ns[n]["parent"] == ib] == [ic, idd]
    assert history.tree(model)["head"] == idd and ns[ib]["redo_child"] == idd
    content, head = history.restore(model, ic)
    assert head == ic and model.read_bytes() == c == content
    assert len(nodes(model)) == 4


def test_r8a_undo_captures_uncaptured_edit(model):
    a, ia, _ = history.capture(model, "agent")
    edit(model, '"width": 60.0', '"width": 61.0')
    b, ib, _ = history.capture(model, "agent")
    edit(model, '"lip": 3.0', '"lip": 4.0')
    content, head = history.undo(model)
    ns = nodes(model)
    e = [n for n in ns.values() if n["parent"] == ib]
    assert len(e) == 1 and e[0]["author"] == "agent" and e[0]["label"] == "lip 3.0 → 4.0"
    assert head == ib and content == b and model.read_bytes() == b
    assert ns[ib]["redo_child"] == e[0]["id"]


def test_restore_unknown_id(model):
    history.capture(model, "agent")
    with pytest.raises(ModelError) as e:
        history.restore(model, "n99")
    assert e.value.code == "history"


def test_version_increments(model):
    chain(model)
    v = history.tree(model)["version"]
    history.undo(model)
    assert history.tree(model)["version"] == v + 1
    assert history.tree(model.parent / "other.py") == {"version": 0, "head": None, "nodes": []}


@pytest.mark.anyio
async def test_model_lock_serializes_same_model(model, tmp_path):
    order = []

    async def hold(tag, p):
        async with history.model_lock(p):
            order.append(tag + "+")
            await anyio.sleep(0.05)
            order.append(tag + "-")

    async with anyio.create_task_group() as tg:
        tg.start_soon(hold, "a", model)
        tg.start_soon(hold, "b", model.parent / "." / model.name)
    assert order in (["a+", "a-", "b+", "b-"], ["b+", "b-", "a+", "a-"])
