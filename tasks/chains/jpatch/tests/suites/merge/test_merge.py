import copy
import dataclasses

import pytest
from jpatch import MISSING, Conflict, MergeResult, apply_patch, json_equal, make_patch, merge


def test_exports_and_result_types():
    import jpatch

    assert jpatch.__all__ == ["MISSING", "Conflict", "MergeResult", "PatchError", "apply_patch", "invert_patch", "json_equal", "make_patch", "merge"]
    assert repr(MISSING) == "MISSING"
    res = merge({"a": 1}, {"a": 1}, {"a": 1})
    assert isinstance(res, MergeResult) and res.document == {"a": 1} and res.conflicts == [] and res.clean
    with pytest.raises(dataclasses.FrozenInstanceError):
        Conflict("/a", 1, 2, 3).path = "/b"  # frozen


def test_disjoint_and_identical_changes_merge_cleanly():
    base = {"name": "svc", "replicas": 2, "env": {"A": "1", "B": "2"}, "ports": [80]}
    ours = {"name": "svc", "replicas": 3, "env": {"A": "1", "B": "2", "C": "3"}, "ports": [80]}
    theirs = {"name": "service", "replicas": 2, "env": {"A": "1"}, "ports": [80, 443]}
    res = merge(base, ours, theirs)
    assert res.clean
    assert res.document == {"name": "service", "replicas": 3, "env": {"A": "1", "C": "3"}, "ports": [80, 443]}
    same = merge({"a": 1}, {"a": 2}, {"a": 2.0})
    assert same.clean and same.document == {"a": 2}


def test_scalar_conflict_keeps_base():
    res = merge({"a": 1, "b": 1}, {"a": 2, "b": 1}, {"a": 3, "b": 1})
    assert res.document == {"a": 1, "b": 1}
    assert res.conflicts == [Conflict("/a", 1, 2, 3)] and not res.clean


def test_delete_versus_change_and_double_add():
    res = merge({"a": 1, "b": 1}, {"b": 1}, {"a": 2, "b": 1})
    assert res.document == {"a": 1, "b": 1} and res.conflicts == [Conflict("/a", 1, MISSING, 2)]
    res = merge({"a": 1}, {}, {})
    assert res.clean and res.document == {}
    res = merge({}, {"n": 1}, {"n": 2})
    assert res.document == {} and res.conflicts == [Conflict("/n", MISSING, 1, 2)]
    res = merge({}, {"n": {"x": 1}}, {"n": {"y": 2}})
    assert res.document == {} and res.conflicts == [Conflict("/n", MISSING, {"x": 1}, {"y": 2})]
    res = merge({}, {"n": 1}, {"n": 1})
    assert res.clean and res.document == {"n": 1}


def test_arrays_are_atomic_and_type_changes_conflict():
    res = merge({"l": [1, 2]}, {"l": [1, 2, 3]}, {"l": [0, 1, 2]})
    assert res.document == {"l": [1, 2]} and res.conflicts == [Conflict("/l", [1, 2], [1, 2, 3], [0, 1, 2])]
    res = merge({"l": [1, 2]}, {"l": [1, 2, 3]}, {"l": [1, 2]})
    assert res.clean and res.document == {"l": [1, 2, 3]}
    res = merge({"v": {"a": 1}}, {"v": [1]}, {"v": {"a": 2}})
    assert res.document == {"v": {"a": 1}} and res.conflicts == [Conflict("/v", {"a": 1}, [1], {"a": 2})]
    res = merge(1, 2, 3)
    assert res.document == 1 and res.conflicts == [Conflict("", 1, 2, 3)]


def test_nested_paths_and_conflict_order():
    base = {"z": {"k": 1, "a": {"deep/key": 1}}, "m": 0}
    ours = {"z": {"k": 2, "a": {"deep/key": 2}}, "m": 5}
    theirs = {"z": {"k": 3, "a": {"deep/key": 3}}, "m": 6}
    res = merge(base, ours, theirs)
    assert res.document == base
    assert [c.path for c in res.conflicts] == ["/m", "/z/a/deep~1key", "/z/k"]


def test_result_shares_no_structure_with_inputs():
    base = {"a": {"x": [1]}, "b": {"y": [2]}}
    ours = {"a": {"x": [1]}, "b": {"y": [2, 3]}}
    theirs = {"a": {"x": [1, 1]}, "b": {"y": [2]}}
    snapshots = [copy.deepcopy(d) for d in (base, ours, theirs)]
    res = merge(base, ours, theirs)
    assert res.document == {"a": {"x": [1, 1]}, "b": {"y": [2, 3]}}
    res.document["a"]["x"].append(9)
    res.document["b"]["y"].append(9)
    assert [base, ours, theirs] == snapshots


def test_make_patch_escapes_special_keys():
    assert make_patch({"a/b": 1}, {"a/b": 2}) == [{"op": "replace", "path": "/a~1b", "value": 2}]
    assert make_patch({}, {"~": 1}) == [{"op": "add", "path": "/~0", "value": 1}]
    assert make_patch({"x": {"": 1}}, {"x": {}}) == [{"op": "remove", "path": "/x/"}]
    for src, dst in [({"a/b": {"c~d": [1, 2]}}, {"a/b": {"c~d": [1], "/": 0}}), ({"~1": 1, "/": 2}, {"~1": 2, "~0": 3})]:
        patch = make_patch(src, dst)
        assert json_equal(apply_patch(src, patch), dst)
        from jpatch import invert_patch

        assert json_equal(apply_patch(apply_patch(src, patch), invert_patch(patch, src)), src)
