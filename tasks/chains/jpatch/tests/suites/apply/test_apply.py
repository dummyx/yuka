import copy

import pytest
from jpatch import PatchError, apply_patch, errors, json_equal
from jpatch.errors import InvalidPatch, PointerError
from jpatch.pointer import format_pointer, parse_pointer, resolve

RFC_DOC = {"foo": ["bar", "baz"], "": 0, "a/b": 1, "c%d": 2, "e^f": 3, "g|h": 4, "i\\j": 5, 'k"l': 6, " ": 7, "m~n": 8}


def test_json_equal_semantics():
    assert json_equal(1, 1.0) and json_equal({"a": [1, "x", None]}, {"a": [1.0, "x", None]})
    assert not json_equal(True, 1) and not json_equal(0, False) and not json_equal(1, "1")
    assert json_equal(True, True) and not json_equal(None, 0) and not json_equal([], {})
    assert not json_equal({"a": 1}, {"a": 1, "b": 2}) and not json_equal([1, 2], [2, 1])


def test_pointer_parse_format_and_rfc6901_examples():
    assert parse_pointer("") == [] and parse_pointer("/") == [""] and parse_pointer("/a~1b/m~0n") == ["a/b", "m~n"]
    assert format_pointer(["a/b", "m~n", ""]) == "/a~1b/m~0n/"
    assert resolve(RFC_DOC, "") is RFC_DOC
    for ptr, expected in [("/foo", ["bar", "baz"]), ("/foo/0", "bar"), ("/", 0), ("/a~1b", 1), ("/c%d", 2), ("/e^f", 3),
                          ("/g|h", 4), ("/i\\j", 5), ('/k"l', 6), ("/ ", 7), ("/m~0n", 8)]:
        assert resolve(RFC_DOC, ptr) == expected
    assert resolve(RFC_DOC, ["foo", "1"]) == "baz"


@pytest.mark.parametrize("bad", ["a", "foo/0", "/~", "/~2", "/a~", None, 1])
def test_pointer_syntax_errors(bad):
    with pytest.raises(PointerError):
        parse_pointer(bad)
    assert issubclass(PointerError, PatchError)


@pytest.mark.parametrize("bad", ["/nope", "/foo/2", "/foo/-", "/foo/01", "/foo/-1", "/foo/1.0", "/foo/", "/foo/0/x", "/a~1b/0"])
def test_pointer_resolution_errors(bad):
    with pytest.raises(PointerError):
        resolve(RFC_DOC, bad)


def test_rfc6902_appendix_examples():
    assert apply_patch({"foo": "bar"}, [{"op": "add", "path": "/baz", "value": "qux"}]) == {"foo": "bar", "baz": "qux"}
    assert apply_patch({"foo": ["bar", "baz"]}, [{"op": "add", "path": "/foo/1", "value": "qux"}]) == {"foo": ["bar", "qux", "baz"]}
    assert apply_patch({"baz": "qux", "foo": "bar"}, [{"op": "remove", "path": "/baz"}]) == {"foo": "bar"}
    assert apply_patch({"foo": ["bar", "qux", "baz"]}, [{"op": "remove", "path": "/foo/1"}]) == {"foo": ["bar", "baz"]}
    assert apply_patch({"baz": "qux", "foo": "bar"}, [{"op": "replace", "path": "/baz", "value": "boo"}]) == {"baz": "boo", "foo": "bar"}
    moved = apply_patch({"foo": {"bar": "baz", "waldo": "fred"}, "qux": {"corge": "grault"}},
                        [{"op": "move", "from": "/foo/waldo", "path": "/qux/thud"}])
    assert moved == {"foo": {"bar": "baz"}, "qux": {"corge": "grault", "thud": "fred"}}
    assert apply_patch({"foo": ["all", "grass", "cows", "eat"]}, [{"op": "move", "from": "/foo/1", "path": "/foo/3"}]) == {"foo": ["all", "cows", "eat", "grass"]}
    doc = {"baz": "qux", "foo": ["a", 2, "c"]}
    assert apply_patch(doc, [{"op": "test", "path": "/baz", "value": "qux"}, {"op": "test", "path": "/foo/1", "value": 2}]) == doc
    with pytest.raises(errors.TestFailed):
        apply_patch({"baz": "qux"}, [{"op": "test", "path": "/baz", "value": "bar"}])
    assert apply_patch({"foo": "bar"}, [{"op": "add", "path": "/child", "value": {"grandchild": {}}}]) == {"foo": "bar", "child": {"grandchild": {}}}
    assert apply_patch({"foo": "bar"}, [{"op": "add", "path": "/baz", "value": "qux", "xyz": 123}]) == {"foo": "bar", "baz": "qux"}
    with pytest.raises(PointerError):
        apply_patch({"foo": "bar"}, [{"op": "add", "path": "/baz/bat", "value": "qux"}])
    assert apply_patch({"/": 9, "~1": 10}, [{"op": "test", "path": "/~01", "value": 10}]) == {"/": 9, "~1": 10}
    with pytest.raises(errors.TestFailed):
        apply_patch({"/": 9, "~1": 10}, [{"op": "test", "path": "/~01", "value": "10"}])
    assert apply_patch({"foo": ["bar"]}, [{"op": "add", "path": "/foo/-", "value": ["abc", "def"]}]) == {"foo": ["bar", ["abc", "def"]]}
    with pytest.raises(PointerError):
        apply_patch({"foo": ["bar"]}, [{"op": "add", "path": "/foo/2", "value": "x"}])  # beyond the end (RFC A.16 variant)
    assert apply_patch({"foo": ["bar"]}, [{"op": "add", "path": "/foo/1", "value": "x"}]) == {"foo": ["bar", "x"]}


def test_root_add_replace_and_object_overwrite():
    assert apply_patch({"a": 1}, [{"op": "add", "path": "", "value": [1]}]) == [1]
    assert apply_patch({"a": 1}, [{"op": "replace", "path": "", "value": None}]) is None
    assert apply_patch({"a": 1}, [{"op": "add", "path": "/a", "value": 2}]) == {"a": 2}
    assert apply_patch({"a": {"b": 1}}, [{"op": "copy", "from": "/a", "path": "/c"}, {"op": "add", "path": "/c/b", "value": 9}]) == {"a": {"b": 1}, "c": {"b": 9}}
    assert apply_patch({"a": [1, 2]}, [{"op": "move", "from": "/a", "path": "/a"}]) == {"a": [1, 2]}
    assert apply_patch({"a": 1}, [{"op": "add", "path": "/b", "value": None}]) == {"a": 1, "b": None}


def test_errors_carry_index_and_input_is_untouched():
    doc = {"a": [1, 2], "b": {"c": 1}}
    snapshot = copy.deepcopy(doc)
    patch = [{"op": "add", "path": "/a/-", "value": 3}, {"op": "replace", "path": "/b/zzz", "value": 0}]
    with pytest.raises(PointerError) as info:
        apply_patch(doc, patch)
    assert info.value.index == 1
    assert doc == snapshot
    with pytest.raises(errors.TestFailed) as info:
        apply_patch(doc, [{"op": "remove", "path": "/a/0"}, {"op": "remove", "path": "/a/0"}, {"op": "test", "path": "/a", "value": [2]}])
    assert info.value.index == 2 and doc == snapshot
    with pytest.raises(PatchError) as info:
        apply_patch(doc, [{"op": "remove", "path": ""}])
    assert info.value.index == 0
    with pytest.raises(PatchError) as info:
        apply_patch(doc, [{"op": "move", "from": "/b", "path": "/b/c"}])
    assert info.value.index == 0
    with pytest.raises(PointerError) as info:
        apply_patch(doc, [{"op": "remove", "path": "/a/-"}])
    assert info.value.index == 0


@pytest.mark.parametrize("patch,index", [
    ({"op": "add", "path": "/a", "value": 1}, None),
    ([{"op": "add", "path": "/a"}], 0),
    ([{"op": "remove", "path": "/a"}, {"op": "frobnicate", "path": "/a"}], 1),
    ([{"op": "move", "path": "/a"}], 0),
    ([{"op": "copy", "from": "/a"}], 0),
    ([{"op": "test", "path": "/a"}], 0),
    ([{"op": "add", "path": 5, "value": 1}], 0),
    (["add"], 0),
    ([{"path": "/a", "value": 1}], 0),
])
def test_structural_validation(patch, index):
    doc = {"a": 1}
    with pytest.raises(InvalidPatch) as info:
        apply_patch(doc, patch)
    assert info.value.index == index and issubclass(InvalidPatch, PatchError)
    assert doc == {"a": 1}


def test_validation_happens_before_application():
    doc = {"a": 1}
    with pytest.raises(InvalidPatch) as info:
        apply_patch(doc, [{"op": "test", "path": "/a", "value": 2}, {"op": "nope", "path": "/a"}])
    assert info.value.index == 1


def test_result_shares_no_structure():
    value = {"deep": [1, {"x": 2}]}
    doc = {"a": {"b": [1]}}
    out = apply_patch(doc, [{"op": "add", "path": "/v", "value": value}, {"op": "copy", "from": "/a", "path": "/c"}])
    assert out == {"a": {"b": [1]}, "v": value, "c": {"b": [1]}}
    out["v"]["deep"].append(3)
    out["a"]["b"].append(2)
    out["c"]["b"].append(3)
    assert value == {"deep": [1, {"x": 2}]} and doc == {"a": {"b": [1]}} and out["a"]["b"] == [1, 2]
