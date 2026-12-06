import copy
import random

import pytest
from jpatch import apply_patch, invert_patch, json_equal, make_patch
from jpatch.errors import InvalidPatch, PointerError


def test_exports():
    import jpatch

    assert {"PatchError", "apply_patch", "invert_patch", "json_equal", "make_patch"} <= set(jpatch.__all__)


def test_make_patch_exact_output_for_objects():
    assert make_patch({"a": 1}, {"a": 1}) == []
    assert make_patch({"a": 1, "b": 2}, {"a": 1, "b": 3}) == [{"op": "replace", "path": "/b", "value": 3}]
    assert make_patch({"b": 1, "a": {"x": 1}}, {"a": {"x": 2, "y": 0}, "c": [1]}) == [
        {"op": "replace", "path": "/a/x", "value": 2},
        {"op": "add", "path": "/a/y", "value": 0},
        {"op": "remove", "path": "/b"},
        {"op": "add", "path": "/c", "value": [1]},
    ]
    assert make_patch({"a": 1}, {"a": True}) == [{"op": "replace", "path": "/a", "value": True}]
    assert make_patch({"a": 1}, {"a": 1.0}) == []
    assert make_patch({"a": [1]}, {"a": {"0": 1}}) == [{"op": "replace", "path": "/a", "value": {"0": 1}}]
    assert make_patch(1, [1]) == [{"op": "replace", "path": "", "value": [1]}]
    assert make_patch(None, None) == [] and make_patch({}, {}) == []


def test_make_patch_exact_output_for_arrays():
    assert make_patch([1, 2, 3, 4], [1, 9]) == [
        {"op": "remove", "path": "/3"},
        {"op": "remove", "path": "/2"},
        {"op": "replace", "path": "/1", "value": 9},
    ]
    assert make_patch([1], [1, 2, 3]) == [{"op": "add", "path": "/1", "value": 2}, {"op": "add", "path": "/2", "value": 3}]
    assert make_patch({"l": [{"a": 1}, 2]}, {"l": [{"a": 2}, 2, 3]}) == [
        {"op": "replace", "path": "/l/0/a", "value": 2},
        {"op": "add", "path": "/l/2", "value": 3},
    ]


def _random_doc(rng: random.Random, depth: int = 0):
    kind = rng.choice(["obj", "arr", "int", "str", "bool", "none", "float"]) if depth < 3 else rng.choice(["int", "str", "bool", "none"])
    if kind == "obj":
        return {rng.choice("abcdefgh"): _random_doc(rng, depth + 1) for _ in range(rng.randint(0, 4))}
    if kind == "arr":
        return [_random_doc(rng, depth + 1) for _ in range(rng.randint(0, 4))]
    if kind == "int":
        return rng.randint(-3, 3)
    if kind == "float":
        return rng.choice([0.5, 1.0, 2.5])
    if kind == "str":
        return rng.choice(["x", "y", "zz", ""])
    if kind == "bool":
        return rng.choice([True, False])
    return None


def test_make_patch_round_trip_and_only_three_ops():
    rng = random.Random(2026)
    for _ in range(300):
        src, dst = _random_doc(rng), _random_doc(rng)
        src_copy, dst_copy = copy.deepcopy(src), copy.deepcopy(dst)
        patch = make_patch(src, dst)
        assert {op["op"] for op in patch} <= {"add", "remove", "replace"}
        assert json_equal(apply_patch(src, patch), dst)
        assert src == src_copy and dst == dst_copy
        assert patch == make_patch(src, dst)  # deterministic


def test_make_patch_values_are_copies():
    dst = {"a": [1, {"b": 2}]}
    patch = make_patch({}, dst)
    patch[0]["value"][1]["b"] = 99
    assert dst == {"a": [1, {"b": 2}]}


def test_invert_exact_output():
    src = {"a": 1, "b": [1, 2], "c": {"d": 4}}
    patch = [
        {"op": "remove", "path": "/a"},
        {"op": "replace", "path": "/b/0", "value": 9},
        {"op": "add", "path": "/b/-", "value": 3},
        {"op": "add", "path": "/c/d", "value": 5},
        {"op": "add", "path": "/e", "value": None},
        {"op": "copy", "from": "/c", "path": "/f"},
        {"op": "move", "from": "/f", "path": "/g"},
        {"op": "test", "path": "/g/d", "value": 5},
    ]
    inverse = invert_patch(patch, src)
    assert inverse == [
        {"op": "test", "path": "/g/d", "value": 5},
        {"op": "move", "from": "/g", "path": "/f"},
        {"op": "remove", "path": "/f"},
        {"op": "remove", "path": "/e"},
        {"op": "replace", "path": "/c/d", "value": 4},
        {"op": "remove", "path": "/b/2"},
        {"op": "replace", "path": "/b/0", "value": 1},
        {"op": "add", "path": "/a", "value": 1},
    ]
    assert json_equal(apply_patch(apply_patch(src, patch), inverse), src)
    assert invert_patch([], src) == []


def test_invert_move_onto_existing_member_and_root():
    src = {"a": 1, "b": 2}
    patch = [{"op": "move", "from": "/a", "path": "/b"}]
    inverse = invert_patch(patch, src)
    assert inverse == [{"op": "move", "from": "/b", "path": "/a"}, {"op": "add", "path": "/b", "value": 2}]
    assert json_equal(apply_patch(apply_patch(src, patch), inverse), src)
    root = invert_patch([{"op": "add", "path": "", "value": [1]}], src)
    assert root == [{"op": "replace", "path": "", "value": {"a": 1, "b": 2}}]
    assert invert_patch([{"op": "add", "path": "/x", "value": 1}], src) == [{"op": "remove", "path": "/x"}]


def test_invert_round_trip_on_generated_patches():
    rng = random.Random(7)
    for _ in range(200):
        src, dst = _random_doc(rng), _random_doc(rng)
        patch = make_patch(src, dst)
        inverse = invert_patch(patch, src)
        assert json_equal(apply_patch(apply_patch(src, patch), inverse), src)
        assert len(inverse) == len(patch)


def test_invert_old_values_are_copies_and_errors_match_apply():
    src = {"a": {"b": [1]}}
    inverse = invert_patch([{"op": "remove", "path": "/a"}], src)
    inverse[0]["value"]["b"].append(2)
    assert src == {"a": {"b": [1]}}
    with pytest.raises(PointerError) as info:
        invert_patch([{"op": "add", "path": "/a/b/-", "value": 1}, {"op": "remove", "path": "/zzz"}], src)
    assert info.value.index == 1
    with pytest.raises(InvalidPatch) as info:
        invert_patch([{"op": "remove"}], src)
    assert info.value.index == 0
