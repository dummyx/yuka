import copy
import random
import time

import pytest
from jpatch import Conflict, apply_patch, invert_patch, json_equal, make_patch, merge


def rm(path):
    return {"op": "remove", "path": path}


def add(path, value):
    return {"op": "add", "path": path, "value": value}


def rep(path, value):
    return {"op": "replace", "path": path, "value": value}


def lcs_len(a, b):
    row = [0] * (len(b) + 1)
    for x in a:
        prev = 0
        for j, y in enumerate(b):
            prev, row[j + 1] = row[j + 1], prev + 1 if x == y else max(row[j + 1], row[j])
    return row[-1]


# ---------------------------------------------------------------- make_patch, arrays="lcs"


def test_default_mode_is_unchanged_and_modes_are_validated():
    assert make_patch([1, 2, 3], [0, 1, 2, 3]) == [rep("/0", 0), rep("/1", 1), rep("/2", 2), add("/3", 3)]
    assert make_patch([1, 2, 3], [0, 1, 2, 3], arrays="index") == make_patch([1, 2, 3], [0, 1, 2, 3])
    assert merge([1], [1, 2], [0, 1], arrays="atomic").conflicts == merge([1], [1, 2], [0, 1]).conflicts
    for bad in ("LCS", "diff3", "", None):
        with pytest.raises(ValueError):
            make_patch([1], [2], arrays=bad)
    for bad in ("DIFF3", "lcs", "", None):
        with pytest.raises(ValueError):
            merge([1], [2], [3], arrays=bad)
    import jpatch

    assert jpatch.__all__ == ["MISSING", "Conflict", "MergeResult", "PatchError", "apply_patch", "invert_patch", "json_equal", "make_patch", "merge"]


LCS_CASES = {
    "equal": ([1, 2, 3], [1, 2, 3], []),
    "insert-front": ([1, 2, 3], [0, 1, 2, 3], [add("/0", 0)]),
    "insert-middle-and-end": (["a", "b"], ["a", "x", "b", "y", "z"], [add("/1", "x"), add("/3", "y"), add("/4", "z")]),
    "remove-middle": ([1, 2, 3], [1, 3], [rm("/1")]),
    "remove-several-highest-first": (["a", "b", "c", "d", "e"], ["b", "d"], [rm("/4"), rm("/2"), rm("/0")]),
    "replace-in-place": ([1, 2, 3], [1, 9, 3], [rep("/1", 9)]),
    "uneven-gaps": (["a", "b", "c", "d", "e"], ["a", "x", "y", "c", "e"], [rm("/3"), rm("/1"), add("/1", "x"), add("/2", "y")]),
    "even-gap-after-removals": (["a", "b", "c", "d"], ["c", "z"], [rm("/1"), rm("/0"), rep("/1", "z")]),
    "even-gap-before-additions": (["a", "b", "c"], ["x", "y", "a", "q", "c"], [rep("/1", "q"), add("/0", "x"), add("/1", "y")]),
    "all-three-phases": (
        ["k", "a", "b", "m", "c", "d", "n"],
        ["k", "m", "C", "D", "n", "t"],
        [rm("/2"), rm("/1"), rep("/2", "C"), rep("/3", "D"), add("/5", "t")],
    ),
    "nothing-in-common-same-length": ([1, 2], [3, 4], [rep("/0", 3), rep("/1", 4)]),
    "nothing-in-common-other-length": ([1, 2], [3], [rm("/1"), rm("/0"), add("/0", 3)]),
    "to-empty": ([1, 2], [], [rm("/1"), rm("/0")]),
    "from-empty": ([], [1, 2], [add("/0", 1), add("/1", 2)]),
    "json-equality-pairs-1-and-1.0": ([1, True, "1"], [1.0, "1"], [rm("/1")]),
    "objects-are-elements": (
        [{"id": 1, "v": 1}, {"id": 2, "v": 2}],
        [{"id": 0, "v": 0}, {"id": 1, "v": 1}, {"id": 2, "v": 3}],
        [rep("/1/v", 3), add("/0", {"id": 0, "v": 0})],
    ),
    "array-inside-object-inside-array": ([{"tags": ["a", "b"]}], [{"tags": ["z", "a", "b"]}], [add("/0/tags/0", "z")]),
    "array-inside-array": ([[1, 2], [3]], [[0, 1, 2], [3]], [add("/0/0", 0)]),
    "under-object-keys": (
        {"a/b": [1, 2], "m": {"l": ["x", "y", "z"]}, "s": 1},
        {"a/b": [2], "m": {"l": ["x", "z", "w"]}, "s": 2},
        [rm("/a~1b/0"), rm("/m/l/1"), add("/m/l/2", "w"), rep("/s", 2)],
    ),
    "type-change-inside-even-gap": ([1, [2], 3], [1, {"k": 2}, 3], [rep("/1", {"k": 2})]),
    "array-against-object-at-root": ([1], {"a": 1}, [rep("", {"a": 1})]),
}


@pytest.mark.parametrize("name", sorted(LCS_CASES))
def test_lcs_patch_exact(name):
    src, dst, expected = LCS_CASES[name]
    before = copy.deepcopy((src, dst))
    patch = make_patch(src, dst, arrays="lcs")
    assert patch == expected
    assert json_equal(apply_patch(src, patch), dst)
    assert (src, dst) == before


def test_lcs_patch_values_are_deep_copies():
    dst = {"l": [{"new": [1]}, "keep"]}
    patch = make_patch({"l": ["keep"]}, dst, arrays="lcs")
    assert patch == [add("/l/0", {"new": [1]})]
    patch[0]["value"]["new"].append(2)
    assert dst == {"l": [{"new": [1]}, "keep"]}


def test_lcs_patch_of_a_shifted_long_array_is_small_and_fast():
    src = [{"id": i, "port": 8000 + i} for i in range(300)]
    dst = [{"id": -1}] + src[:150] + src[151:] + [{"id": 300}]
    started = time.perf_counter()
    patch = make_patch(src, dst, arrays="lcs")
    assert time.perf_counter() - started < 5
    assert patch == [rm("/150"), add("/0", {"id": -1}), add("/300", {"id": 300})]
    assert len(make_patch(src, dst)) > 100  # the index mode rewrites the shifted elements


def _random_array(rng, alphabet, low, high):
    return [rng.choice(alphabet) for _ in range(rng.randint(low, high))]


def test_lcs_patch_length_is_bounded_by_the_alignment():
    rng = random.Random(20261116)
    for _ in range(300):
        src = _random_array(rng, "abcd", 0, 12)
        dst = _random_array(rng, "abcd", 0, 12)
        patch = make_patch(src, dst, arrays="lcs")
        common = lcs_len(src, dst)
        assert max(len(src), len(dst)) - common <= len(patch) <= len(src) + len(dst) - 2 * common, (src, dst, patch)
        assert apply_patch(src, patch) == dst


def _random_doc(rng, depth=0):
    roll = rng.random()
    if depth >= 3 or roll < 0.3:
        return rng.choice([0, 1, 2, "a", "b", True, None, 1.5])
    if roll < 0.65:
        return [_random_doc(rng, depth + 1) for _ in range(rng.randint(0, 5))]
    return {rng.choice(["k", "l", "m/n", "o~p", ""]): _random_doc(rng, depth + 1) for _ in range(rng.randint(0, 4))}


def _mutate(rng, doc, depth=0):
    roll = rng.random()
    if roll < 0.15:
        return _random_doc(rng, depth + 1)
    if isinstance(doc, list):
        out = [_mutate(rng, item, depth + 1) if rng.random() < 0.3 else copy.deepcopy(item) for item in doc]
        for _ in range(rng.randint(0, 2)):
            if out and rng.random() < 0.5:
                del out[rng.randrange(len(out))]
            else:
                out.insert(rng.randint(0, len(out)), _random_doc(rng, depth + 1))
        return out
    if isinstance(doc, dict):
        out = {key: _mutate(rng, value, depth + 1) if rng.random() < 0.4 else copy.deepcopy(value) for key, value in doc.items()}
        if out and rng.random() < 0.3:
            del out[rng.choice(sorted(out))]
        if rng.random() < 0.3:
            out[rng.choice(["k", "q", "m/n"])] = _random_doc(rng, depth + 1)
        return out
    return doc


def test_lcs_patch_round_trips_on_random_documents():
    rng = random.Random(6902)
    for _ in range(400):
        src = _random_doc(rng)
        dst = _mutate(rng, src)
        patch = make_patch(src, dst, arrays="lcs")
        assert all(op["op"] in ("add", "remove", "replace") for op in patch)
        after = apply_patch(src, patch)
        assert json_equal(after, dst), (src, dst, patch)
        assert json_equal(apply_patch(after, invert_patch(patch, src)), src), (src, dst, patch)
        assert make_patch(dst, dst, arrays="lcs") == []


# ---------------------------------------------------------------- merge, arrays="diff3"

# name: (base, ours, theirs, document, [(path, base, ours, theirs), ...])
DIFF3_CASES = {
    "insertions-at-both-ends": ([1, 2], [1, 2, 3], [0, 1, 2], [0, 1, 2, 3], []),
    "same-insertion-on-both-sides": (["a", "b"], ["a", "x", "b"], ["a", "x", "b", "c"], ["a", "x", "b", "c"], []),
    "same-removal-on-both-sides": (["a", "b", "c", "d"], ["a", "c", "d"], ["a", "c"], ["a", "c"], []),
    "removal-and-insertion-apart": (["a", "b", "c", "d", "e"], ["a", "c", "d", "e"], ["a", "b", "c", "d", "x", "e"], ["a", "c", "d", "x", "e"], []),
    "replacement-on-one-side": (["a", "b", "c"], ["a", "B", "c"], ["a", "b", "c", "d"], ["a", "B", "c", "d"], []),
    "different-insertions-at-one-place": (["a", "b"], ["a", "x", "b"], ["a", "y", "b", "c"], ["a", "b", "c"], [("/1", [], ["x"], ["y"])]),
    "removal-against-change": (
        ["a", {"k": 1}, "c"],
        ["a", "c"],
        ["a", {"k": 2}, "c", "d"],
        ["a", {"k": 1}, "c", "d"],
        [("/1", [{"k": 1}], [], [{"k": 2}])],
    ),
    "gap-of-other-lengths": (["a", "b", "c"], ["a", "c"], ["a", "x", "y", "c", "d"], ["a", "b", "c", "d"], [("/1", ["b"], [], ["x", "y"])]),
    "scalar-against-scalar-in-even-gap": (["a", "b", "c"], ["a", "X", "c"], ["a", "Y", "c", "d"], ["a", "b", "c", "d"], [("/1", "b", "X", "Y")]),
    "neighbouring-elements-changed": (
        [{"n": 1}, {"n": 2}],
        [{"n": 10}, {"n": 2}],
        [{"n": 1}, {"n": 20}],
        [{"n": 10}, {"n": 20}],
        [],
    ),
    "members-of-one-element": (
        ["h", {"id": 1, "a": 1, "b": 1}, "z"],
        ["h", {"id": 1, "a": 2, "b": 1}, "z"],
        ["h", {"id": 1, "a": 1, "b": 3}, "z", "t"],
        ["h", {"id": 1, "a": 2, "b": 3}, "z", "t"],
        [],
    ),
    "changed-element-next-to-an-insertion": (
        ["h", {"id": 1, "a": 1}],
        ["h", {"id": 1, "a": 2}],
        ["h", {"id": 1, "a": 1, "b": 3}, "t"],
        ["h", {"id": 1, "a": 1}],
        [("/1", [{"id": 1, "a": 1}], [{"id": 1, "a": 2}], [{"id": 1, "a": 1, "b": 3}, "t"])],
    ),
    "member-conflict-inside-element": (
        ["h", {"id": 1, "a": 1, "b": 1}],
        ["h", {"id": 1, "a": 2, "b": 5}],
        ["h", {"id": 1, "a": 3, "b": 1}],
        ["h", {"id": 1, "a": 1, "b": 5}],
        [("/1/a", 1, 2, 3)],
    ),
    "path-uses-the-base-index": (
        ["a", "b", "c", "d"],
        ["p", "q", "a", "b", "c", "X", "d"],
        ["a", "b", "c", "Y", "d"],
        ["p", "q", "a", "b", "c", "d"],
        [("/3", [], ["X"], ["Y"])],
    ),
    "path-after-a-removal": (
        ["a", "b", "c", "d", "e"],
        ["c", "D1", "e"],
        ["a", "b", "c", "D2", "e"],
        ["c", "d", "e"],
        [("/3", "d", "D1", "D2")],
    ),
    "conflict-at-the-end": (["a"], ["a", "x"], ["a", "y", "z"], ["a"], [("/1", [], ["x"], ["y", "z"])]),
    "conflict-at-the-start": (["a", "b"], ["x", "b"], ["b", "c"], ["a", "b", "c"], [("/0", ["a"], ["x"], [])]),
    "several-gaps-in-order": (
        ["a", "b", "c", "d", "e"],
        ["a", "B1", "c", "d", "e", "f"],
        ["a", "B2", "c", "e", "g"],
        ["a", "b", "c", "e"],
        [("/1", "b", "B1", "B2"), ("/5", [], ["f"], ["g"])],
    ),
    "array-inside-array": ([[1, 2], "s"], [[1, 2, 3], "s"], [[0, 1, 2], "s", "t"], [[0, 1, 2, 3], "s", "t"], []),
    "nothing-stable-same-length": ([1, 2], [3, 2], [1, 4], [3, 4], []),
    "nothing-stable-other-length": ([1, 2], [3], [4, 5, 6], [1, 2], [("/0", [1, 2], [3], [4, 5, 6])]),
    "repeated-elements": (["x", "y", "x"], ["x", "y", "x", "z"], ["w", "x", "y", "x"], ["w", "x", "y", "x", "z"], []),
}


@pytest.mark.parametrize("name", sorted(DIFF3_CASES))
def test_diff3_exact(name):
    base, ours, theirs, document, conflicts = DIFF3_CASES[name]
    before = copy.deepcopy((base, ours, theirs))
    res = merge(base, ours, theirs, arrays="diff3")
    assert res.document == document
    assert res.conflicts == [Conflict(*c) for c in conflicts]
    assert res.clean == (not conflicts)
    assert (base, ours, theirs) == before


def test_diff3_inside_objects_with_paths_and_order():
    def hosts(tags1, tags2, *more):
        return [{"name": "h1", "tags": tags1}, {"name": "h2", "tags": tags2}, {"name": "h3"}, *more]

    base = {"z": {"l/1": ["a", "b"]}, "hosts": hosts(["x"], []), "k": 1}
    ours = {"z": {"l/1": ["a", "o", "b"]}, "hosts": hosts(["x", "y"], ["p"]), "k": 2}
    theirs = {"z": {"l/1": ["a", "t", "b"]}, "hosts": hosts(["w", "x"], ["q"], {"name": "h4"}), "k": 3}
    res = merge(base, ours, theirs, arrays="diff3")
    assert res.document == {"z": {"l/1": ["a", "b"]}, "hosts": hosts(["w", "x", "y"], [], {"name": "h4"}), "k": 1}
    assert res.conflicts == [Conflict("/hosts/1/tags/0", [], ["p"], ["q"]), Conflict("/k", 1, 2, 3), Conflict("/z/l~11/1", [], ["o"], ["t"])]


def test_diff3_only_when_all_three_are_arrays():
    res = merge({"v": [1]}, {"v": {"a": 1}}, {"v": [1, 2]}, arrays="diff3")
    assert res.document == {"v": [1]} and res.conflicts == [Conflict("/v", [1], {"a": 1}, [1, 2])]
    res = merge({}, {"v": [1]}, {"v": [2]}, arrays="diff3")
    assert res.document == {} and len(res.conflicts) == 1 and res.conflicts[0].path == "/v"
    res = merge(["a", 1], ["a", [1]], ["a", {"k": 1}], arrays="diff3")
    assert res.document == ["a", 1] and res.conflicts == [Conflict("/1", 1, [1], {"k": 1})]


def test_diff3_whole_array_rules_come_first():
    assert merge([1, 2], [2, 1], [1, 2], arrays="diff3").document == [2, 1]
    assert merge([1, 2], [1, 2], [], arrays="diff3").document == []
    same = merge([1, 2], [5, 6, 7], [5, 6, 7], arrays="diff3")
    assert same.clean and same.document == [5, 6, 7]


def test_diff3_result_shares_no_structure_with_inputs():
    base = [{"a": [1]}, {"b": [2]}, {"c": [3]}]
    ours = [{"a": [1]}, {"b": [2]}, {"c": [3]}, {"o": [4]}]
    theirs = [{"t": [0]}, {"a": [1]}, {"b": [2, 2]}, {"c": [3]}]
    snapshots = copy.deepcopy((base, ours, theirs))
    res = merge(base, ours, theirs, arrays="diff3")
    assert res.clean and res.document == [{"t": [0]}, {"a": [1]}, {"b": [2, 2]}, {"c": [3]}, {"o": [4]}]
    for item in res.document:
        for value in item.values():
            value.append(9)
        item["touched"] = True
    assert (base, ours, theirs) == snapshots


def _edit_script(rng, n):
    """Edits of a base of ``n`` distinct elements; every third element is a site, the others never change."""
    base, ours, theirs, merged, conflicts = [], [], [], [], []
    fresh = iter(range(10_000))
    for i in range(n):
        x = {"id": i, "v": 0} if i % 6 == 1 else f"b{i}"
        base.append(x)
        kind = rng.choice(["keep", "keep", "o-del", "t-del", "o-ins", "t-ins", "o-rep", "t-rep", "same-rep", "same-del", "both-fields"]
                          + ["c-del-rep", "c-rep-rep", "c-ins-ins"]) if i % 3 == 1 else "keep"
        f1, f2 = f"f{next(fresh)}", f"f{next(fresh)}"
        if kind == "both-fields" and not isinstance(x, dict):
            kind = "keep"
        o, t, m = {
            "keep": ([x], [x], [x]),
            "o-del": ([], [x], []),
            "t-del": ([x], [], []),
            "o-ins": ([f1, x], [x], [f1, x]),
            "t-ins": ([x], [x, f2], [x, f2]),
            "o-rep": ([f1], [x], [f1]),
            "t-rep": ([x], [f2], [f2]),
            "same-rep": ([f1], [f1], [f1]),
            "same-del": ([], [], []),
            "both-fields": ([{**x, "v": 1}] if isinstance(x, dict) else [x], [{**x, "w": 2}] if isinstance(x, dict) else [x],
                            [{**x, "v": 1, "w": 2}] if isinstance(x, dict) else [x]),
            "c-del-rep": ([], [f2], [x]),
            "c-rep-rep": ([f1], [f2], [x]),
            "c-ins-ins": ([f1, x], [f2, x], [x]),
        }[kind]
        if kind == "c-del-rep":
            conflicts.append(Conflict(f"/{i}", [x], [], [f2]))
        elif kind == "c-rep-rep":
            conflicts.append(Conflict(f"/{i}", x, f1, f2))
        elif kind == "c-ins-ins":
            conflicts.append(Conflict(f"/{i}", [], [f1], [f2]))
        ours += copy.deepcopy(o)
        theirs += copy.deepcopy(t)
        merged += copy.deepcopy(m)
    return base, ours, theirs, merged, conflicts


def test_diff3_separate_edits_merge_and_overlapping_ones_conflict():
    rng = random.Random(7386)
    for _ in range(200):
        base, ours, theirs, merged, conflicts = _edit_script(rng, rng.randint(1, 24))
        res = merge({"list": base}, {"list": ours}, {"list": theirs}, arrays="diff3")
        expected = [Conflict("/list" + c.path, c.base, c.ours, c.theirs) for c in conflicts]
        assert res.document == {"list": merged}, (base, ours, theirs)
        assert res.conflicts == expected, (base, ours, theirs)
        swapped = merge({"list": base}, {"list": theirs}, {"list": ours}, arrays="diff3")
        assert swapped.document == res.document
        assert swapped.conflicts == [Conflict(c.path, c.base, c.theirs, c.ours) for c in expected]


def test_diff3_of_long_arrays_is_fast():
    rng = random.Random(3)
    base, ours, theirs, merged, conflicts = _edit_script(rng, 300)
    started = time.perf_counter()
    res = merge(base, ours, theirs, arrays="diff3")
    assert time.perf_counter() - started < 5
    assert res.document == merged and res.conflicts == conflicts


def test_merged_arrays_can_be_patched_onto_either_side():
    base = {"steps": [{"run": "lint"}, {"run": "test", "env": {"CI": "1"}}, {"run": "deploy"}], "v": 1}
    ours = {"steps": [{"run": "lint"}, {"run": "test", "env": {"CI": "1", "X": "2"}}, {"run": "deploy"}, {"run": "notify"}], "v": 1}
    theirs = {"steps": [{"run": "setup"}, {"run": "lint"}, {"run": "test", "env": {"CI": "1"}}, {"run": "deploy"}], "v": 2}
    res = merge(base, ours, theirs, arrays="diff3")
    assert res.clean
    assert res.document == {
        "steps": [{"run": "setup"}, {"run": "lint"}, {"run": "test", "env": {"CI": "1", "X": "2"}}, {"run": "deploy"}, {"run": "notify"}],
        "v": 2,
    }
    assert make_patch(ours, res.document, arrays="lcs") == [add("/steps/0", {"run": "setup"}), rep("/v", 2)]
    assert make_patch(theirs, res.document, arrays="lcs") == [add("/steps/2/env/X", "2"), add("/steps/4", {"run": "notify"})]
