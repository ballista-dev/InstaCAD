import pytest

from instacad.params import ModelError, apply_overrides, parse_params


def err(source):
    with pytest.raises(ModelError) as e:
        parse_params(source)
    return e.value


def test_reads_literal_dict():
    src = 'from x import *\nPARAMS = {"w": 40.0, "n": 3, "neg": -2.5, "on": True, "name": "lid"}\n'
    assert parse_params(src) == {"w": 40.0, "n": 3, "neg": -2.5, "on": True, "name": "lid"}


def test_does_not_run_the_file():
    assert parse_params('raise SystemExit\nPARAMS = {"a": 1}\n') == {"a": 1}


def test_annotated_assignment_is_accepted():
    assert parse_params('PARAMS: dict = {"a": 1}\n') == {"a": 1}


def test_syntax_error_has_code_and_line():
    e = err('PARAMS = {}\n\n\n\n\n\ndef f(:\n')
    assert (e.code, e.line) == ("syntax", 7)


def test_missing_params():
    assert err("x = 1\n").code == "params"


@pytest.mark.parametrize("src, line", [
    ('PARAMS = {"a": 1}\nPARAMS = {"a": 2}\n', 2),
    ('PARAMS = {"a": 1}\n\nPARAMS["a"] = 2\n', 3),
    ('PARAMS = {"a": 1}\nPARAMS += {}\n', 2),
])
def test_assigned_twice(src, line):
    e = err(src)
    assert (e.code, e.line) == ("params", line)


@pytest.mark.parametrize("src", [
    'x = 1\nPARAMS = dict(a=1)\n',
    'x = 1\nPARAMS = {"a": 1 + 2}\n',
    'x = 1\nPARAMS = {"a": [1]}\n',
    'x = 1\nPARAMS = {"a": None}\n',
    'x = 1\nPARAMS = {1: 1}\n',
    'x = 1\nPARAMS = {**{}}\n',
    'x = 1\nPARAMS = {"a": 1e999}\n',
    'x = 1\nPARAMS = {"a": 1, "a": 2}\n',
    'x = 1\nPARAMS = Q = {"a": 1}\n',
    'x = 1\nPARAMS = {"a": -True}\n',
])
def test_not_a_plain_literal(src):
    e = err(src)
    assert (e.code, e.line) == ("params", 2)


def test_nested_assignment_is_not_top_level():
    assert parse_params('PARAMS = {"a": 1}\ndef f():\n    PARAMS = 3\n') == {"a": 1}


P = {"w": 40.0, "n": 3, "on": True, "name": "lid"}


def test_overrides_apply_and_int_becomes_float():
    out = apply_overrides(P, {"w": 50, "n": 4, "on": False, "name": "x"})
    assert out == {"w": 50.0, "n": 4, "on": False, "name": "x"}
    assert type(out["w"]) is float
    assert P["w"] == 40.0  # input not changed


def test_no_overrides():
    assert apply_overrides(P, None) == P


@pytest.mark.parametrize("over", [
    {"wide": 1.0},
    {"w": "wide"},
    {"w": True},
    {"n": 2.5},
    {"n": True},
    {"on": 1},
    {"name": 3},
    {"w": float("nan")},
    {"w": float("inf")},
])
def test_bad_overrides(over):
    with pytest.raises(ModelError) as e:
        apply_overrides(P, over)
    assert e.value.code == "params"


def test_unknown_key_lists_valid_names():
    with pytest.raises(ModelError) as e:
        apply_overrides(P, {"wide": 1})
    assert "w, n, on, name" in e.value.message


# ---- 004 R1: PARAMS_META and PLACEMENTS ----------------------------------------------------

from instacad.params import parse_model  # noqa: E402

BASE = 'PARAMS = {"width": 40.0, "holes": 4, "servo": "SG90", "on": True}\n'


def test_meta_and_placements_are_read():
    src = BASE + (
        'PARAMS_META = {"width": {"min": 10, "max": 200, "step": 0.5, "unit": "mm", "label": "Width"},\n'
        '               "servo": {"choices": ["SG90", "MG996R"]}, "on": {"label": "On"}}\n'
        'PLACEMENTS = {"lid": {"move": [0, 0, 25], "rotate": [0.0, 0.0, -90.0], "scale": [1, 2, 1]}}\n'
    )
    m = parse_model(src)
    assert list(m["params"]) == ["width", "holes", "servo", "on"]
    assert m["params_meta"]["width"]["step"] == 0.5
    assert m["params_meta"]["servo"]["choices"] == ["SG90", "MG996R"]
    assert m["placements"] == {"lid": {"move": [0.0, 0.0, 25.0], "rotate": [0.0, 0.0, -90.0], "scale": [1.0, 2.0, 1.0]}}
    assert m["warnings"] == []


def test_both_blocks_are_optional():
    m = parse_model(BASE)
    assert (m["params_meta"], m["placements"], m["warnings"]) == ({}, {}, [])


def test_file_value_out_of_range_is_a_warning():
    src = BASE + 'PARAMS_META = {"width": {"min": 50}, "servo": {"choices": ["MG996R"]}}\n'
    w = parse_model(src)["warnings"]
    assert [x["key"] for x in w] == ["width", "servo"]
    assert all(x["message"] for x in w)


def test_r1a_override_below_min_is_params():
    meta = parse_model('PARAMS = {"width": 40.0}\nPARAMS_META = {"width": {"min": 10}}\n')["params_meta"]
    with pytest.raises(ModelError) as e:
        apply_overrides({"width": 40.0}, {"width": 5}, meta)
    assert e.value.code == "params"
    with pytest.raises(ModelError):
        apply_overrides({"s": "a"}, {"s": "b"}, {"s": {"choices": ["a"]}})
    assert apply_overrides({"width": 40.0}, {"width": 10}, meta) == {"width": 10.0}


@pytest.mark.parametrize("tail", [
    'PARAMS_META = {"depth": {"min": 1}}\n',                 # key not in PARAMS
    'PARAMS_META = {"width": {"step": 0}}\n',
    'PARAMS_META = {"width": {"step": -1}}\n',
    'PARAMS_META = {"width": {"min": 20, "max": 10}}\n',
    'PARAMS_META = {"width": {"min": True}}\n',              # bool is not a number
    'PARAMS_META = {"width": {"max": 1e999}}\n',
    'PARAMS_META = {"servo": {"min": 1}}\n',                 # min only on numbers
    'PARAMS_META = {"on": {"step": 1}}\n',
    'PARAMS_META = {"servo": {"choices": []}}\n',
    'PARAMS_META = {"servo": {"choices": ["a", 1]}}\n',
    'PARAMS_META = {"holes": {"choices": [1, 2.5]}}\n',
    'PARAMS_META = {"holes": {"choices": [True]}}\n',
    'PARAMS_META = {"width": {"unit": 3}}\n',
    'PARAMS_META = {"width": {"colour": "red"}}\n',
    'PARAMS_META = {"width": 3}\n',
    'PARAMS_META = {"width": {"min": x}}\n',
    'PARAMS_META = dict()\n',
    'PLACEMENTS = {"lid": {"move": [0, 25]}}\n',            # R1.a: two numbers
    'PLACEMENTS = {"lid": {"move": [0, 0, True]}}\n',
    'PLACEMENTS = {"lid": {"rotate": [0, 0, "z"]}}\n',
    'PLACEMENTS = {"lid": {"scale": [1, 0, 1]}}\n',
    'PLACEMENTS = {"lid": {"scale": [1, -1, 1]}}\n',
    'PLACEMENTS = {"lid": {"spin": [0, 0, 0]}}\n',
    'PLACEMENTS = {"lid": [0, 0, 0]}\n',
    'PLACEMENTS = {1: {}}\n',
])
def test_bad_meta_or_placements(tail):
    e = err(BASE + "x = 1\n" + tail)
    assert (e.code, e.line) == ("params", 3)


@pytest.mark.parametrize("src, line", [
    (BASE + 'PLACEMENTS = {}\nPLACEMENTS = {}\n', 3),
    (BASE + 'PARAMS_META = {}\n\nPARAMS_META["width"] = {}\n', 4),
])
def test_blocks_assigned_twice(src, line):
    e = err(src)
    assert (e.code, e.line) == ("params", line)


def test_float_param_accepts_int_choices():
    m = parse_model('PARAMS = {"w": 10.0}\nPARAMS_META = {"w": {"choices": [10, 20]}}\n')
    assert m["params_meta"]["w"]["choices"] == [10.0, 20.0]
