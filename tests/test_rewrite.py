"""004 R2 and R3: byte-span rewrites of PARAMS and PLACEMENTS."""

import ast
import difflib

import pytest

from instacad.params import ModelError, parse_model, rewrite_params, rewrite_placements


# R2.a: comments, CRLF, multi-line PARAMS, inline comment, non-ASCII before the value, a
# negative value, two keys on one line.
R2_FILE = (
    "# Box lid — größe in mm\r\n"
    "from build123d import *\r\n"
    "\r\n"
    "PARAMS = {\r\n"
    '    "label": "Größe ✓", "width": 40.0,  # outer width, mm\r\n'
    '    "offset": -5, "holes": 4,\r\n'
    '    "on": True,\r\n'
    "}  # end of params\r\n"
    "\r\n"
    "def build(p):\r\n"
    '    return {"body": Box(p["width"], 10, 10)}\r\n'
)
R2 = R2_FILE.encode("utf-8")


def test_r2a_only_the_width_value_changes():
    out = rewrite_params(R2, {"width": 50.5})
    assert out == R2.replace(b'"width": 40.0,', b'"width": 50.5,')
    start = R2.index(b"40.0")
    for op, i1, i2, _, _ in difflib.SequenceMatcher(None, R2, out, autojunk=False).get_opcodes():
        assert op == "equal" or start <= i1 <= i2 <= start + 4
    assert out.count(b"\r\n") == R2.count(b"\r\n") and b"\n" not in out.replace(b"\r\n", b"")
    assert parse_model(out)["params"]["width"] == 50.5


def test_r2a_negative_value_span_includes_the_sign():
    out = rewrite_params(R2, {"offset": 7})
    assert out == R2.replace(b'"offset": -5,', b'"offset": 7,')
    out = rewrite_params(R2, {"offset": -12})
    assert out == R2.replace(b'"offset": -5,', b'"offset": -12,')


def test_two_values_on_one_line_and_non_ascii_str():
    out = rewrite_params(R2, {"label": "Ñandú \"x\" \\ é", "width": 41})
    expected = R2.replace('"label": "Größe ✓", "width": 40.0,'.encode(),
                          '"label": "Ñandú \\"x\\" \\\\ é", "width": 41.0,'.encode())
    assert out == expected
    assert parse_model(out)["params"]["label"] == "Ñandú \"x\" \\ é"


@pytest.mark.parametrize("values, old, new", [
    ({"width": 70}, b'"width": 40.0,', b'"width": 70.0,'),    # int for a float param
    ({"holes": 6}, b'"holes": 4,', b'"holes": 6,'),
    ({"on": False}, b'"on": True,', b'"on": False,'),
    ({"label": "a"}, '"label": "Größe ✓",'.encode(), b'"label": "a",'),
    ({"width": 1e-7}, b'"width": 40.0,', b'"width": 1e-07,'),
])
def test_write_rules(values, old, new):
    assert rewrite_params(R2, values) == R2.replace(old, new)


def test_unchanged_value_keeps_its_bytes():
    src = b'PARAMS = {"w": 40.}\n'
    assert rewrite_params(src, {"w": 40.0}) == src


def test_lf_and_strings_with_control_chars():
    src = b'PARAMS = {"s": "a"}  # c\n'
    out = rewrite_params(src, {"s": "tab\there\nnew"})
    assert ast.literal_eval(out.split(b"=", 1)[1].split(b"#")[0].strip().decode())["s"] == "tab\there\nnew"
    assert out.endswith(b"  # c\n")


def test_bom_file():
    src = b'\xef\xbb\xbfPARAMS = {"w": 1.0}\n'
    assert rewrite_params(src, {"w": 2.0}) == b'\xef\xbb\xbfPARAMS = {"w": 2.0}\n'


@pytest.mark.parametrize("values", [
    {"depth": 1.0},           # unknown key
    {"width": "wide"},
    {"width": True},          # bool is not a number
    {"holes": 2.5},
    {"on": 1},
    {"width": float("nan")},
    {"width": 5},             # below META min
    {"servo": "XYZ"},         # not in choices
    {"width": 50, "holes": "x"},  # one bad value: nothing changes
])
def test_bad_values_raise_and_change_nothing(values):
    src = (b'PARAMS = {"width": 40.0, "holes": 4, "on": True, "servo": "SG90"}\n'
           b'PARAMS_META = {"width": {"min": 10}, "servo": {"choices": ["SG90"]}}\n')
    with pytest.raises(ModelError) as e:
        rewrite_params(src, values)
    assert e.value.code == "params"


# R3.a: placements at file level.
P_FILE = (
    b"# model\r\n"
    b'PARAMS = {"w": 1.0,\r\n'
    b'          "h": 2.0}  # sizes\r\n'
    b"\r\n"
    b"def build(p):\r\n"
    b"    pass\r\n"
)


def test_r3a_inserted_right_after_params():
    out = rewrite_placements(P_FILE, "lid", move=[0, 0, 25])
    block = b'PLACEMENTS = {\r\n    "lid": {"move": [0.0, 0.0, 25.0]},\r\n}\r\n'
    assert out == P_FILE.replace(b"# sizes\r\n", b"# sizes\r\n" + block)
    assert parse_model(out)["placements"] == {"lid": {"move": [0.0, 0.0, 25.0]}}


def test_r3a_merge_keeps_rotate_and_scale():
    src = rewrite_placements(P_FILE, "lid", move=[1, 2, 3], rotate=[0, 0, 90], scale=[1, 1.5, 1])
    out = rewrite_placements(src, "lid", move=[0, 0, 5])
    assert parse_model(out)["placements"]["lid"] == {
        "move": [0.0, 0.0, 5.0], "rotate": [0.0, 0.0, 90.0], "scale": [1.0, 1.5, 1.0]}
    head, tail = P_FILE.split(b"# sizes\r\n")
    assert out.startswith(head + b"# sizes\r\n") and out.endswith(tail)


def test_r3a_identity_removes_the_entry():
    src = rewrite_placements(P_FILE, "lid", move=[0, 0, 5], rotate=[0, 0, 90])
    src = rewrite_placements(src, "base", scale=[2, 2, 2])
    out = rewrite_placements(src, "lid", move=[0, 0, 0], rotate=[0, 0, 0])
    assert parse_model(out)["placements"] == {"base": {"scale": [2.0, 2.0, 2.0]}}
    out = rewrite_placements(out, "base", scale=[1, 1, 1])
    assert out == P_FILE.replace(b"# sizes\r\n", b"# sizes\r\nPLACEMENTS = {}\r\n")


def test_fixed_format_sorted_and_comments_outside_kept():
    src = (b'PARAMS = {"w": 1.0}\n'
           b'x = 1  # keep\n'
           b'PLACEMENTS = {  # this comment is not kept\n'
           b'  "z": {"scale": [1, 1, 2], "move": [1, 0, 0]},\n'
           b'}\n'
           b'y = 2\n')
    out = rewrite_placements(src, "a", rotate=[-15, 0, 0])
    assert out == (b'PARAMS = {"w": 1.0}\n'
                   b'x = 1  # keep\n'
                   b'PLACEMENTS = {\n'
                   b'    "a": {"rotate": [-15.0, 0.0, 0.0]},\n'
                   b'    "z": {"move": [1.0, 0.0, 0.0], "scale": [1.0, 1.0, 2.0]},\n'
                   b'}\n'
                   b'y = 2\n')


def test_params_at_end_of_file_without_newline():
    out = rewrite_placements(b'PARAMS = {"w": 1.0}', "lid", move=[0, 0, 1])
    assert out == b'PARAMS = {"w": 1.0}\nPLACEMENTS = {\n    "lid": {"move": [0.0, 0.0, 1.0]},\n}\n'


def test_r3a_semicolon_after_params_is_refused():
    src = b'PARAMS = {"w": 1.0}; x = 1\n'
    with pytest.raises(ModelError) as e:
        rewrite_placements(src, "lid", move=[0, 0, 1])
    assert (e.value.code, e.value.line) == ("params", 1)


@pytest.mark.parametrize("kw", [
    {"move": [0, 0]},
    {"move": [0, 0, True]},
    {"rotate": [0, 0, float("inf")]},
    {"scale": [1, 0, 1]},
    {"scale": "big"},
])
def test_bad_placement_values(kw):
    with pytest.raises(ModelError) as e:
        rewrite_placements(P_FILE, "lid", **kw)
    assert e.value.code == "params"
