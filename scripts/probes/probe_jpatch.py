"""Spec-derived probes for the jpatch chain: checks of stated behaviour the hidden suites do not make.

Every check follows from a sentence of tasks/chains/jpatch/steps/{apply,diff,merge,sequences}/instruction.md. Two
kinds: targeted checks (one call or one short scenario each) and random documents, patches and merges that are
compared with a small model of the package written here from the instructions (it does not import the reference).
Check names are `<step>/<behaviour>/<case>`; the random ones are `<step>/model/<aspect>`.

Left alone, because the instructions leave them open:

- which error a syntactically bad pointer inside a patch raises (`InvalidPatch` or `PointerError`; only that it is a
  `PatchError` with `index` is checked), and what a patch that is not a list carries as `index`
- a tuple as a patch, extra members of an operation in the output of `invert_patch`, Unicode digits as array indices
- a `move` whose `from` is missing and equals `path`; a `move` whose `from` is missing and is a prefix of `path`
- the inverse of a `copy` that overwrote an object member or the root, of a `move` onto the root or onto one of
  its own ancestors (the `move` back that the rule asks for cannot be applied), of a `move` with `from == path`, and
  of a `move` that overwrites a member of a container which the removal of `from` shifted to another index (the
  restoring `add` of the rule then names the wrong element); the random patches leave out every `move` whose
  target path names something else once `from` is removed, and one targeted check covers the case without overwrite
- keys with `/` or `~` in `make_patch` and `invert_patch` before `merge` (the bug the chain plants until then)
- whether the values a `Conflict` holds are copies; whether a stable element of a `diff3` merge is taken from
  `base`, `ours` or `theirs` (documents are compared by JSON equality, so `1` and `1.0` do not matter there)
- which longest common subsequence is used where several exist: the exact comparisons of the `lcs` and `diff3`
  modes use only arrays whose alignment is unique, at every level

Three checks, each in a behaviour group of its own, failed on the reference solution when the suite was written
and showed defects of the reference, repaired on 2026-11-23: `apply/unhashable_op` (an `op` that is a list or an
object raised TypeError, not InvalidPatch), `diff/invert_dash_member` (`invert_patch` turned the member name `-`
of an object into an index) and `diff/invert_shifted_move` (`invert_patch` looked up a `move` target before
removing `from`, and raised where `apply_patch` succeeds). The reference now passes every check.

    python -I scripts/probes/probe_jpatch.py <workspace> apply|diff|merge|sequences   ->  JSON {"checks": {...}, "error": ...}
"""
from __future__ import annotations

import copy
import json
import random
import signal
import sys

CHECKS: dict[str, bool] = {}
NOTES: dict[str, str] = {}
STEPS = ["apply", "diff", "merge", "sequences"]
J = E = PTR = None  # the package under test, its errors module and its pointer module; set in main()


class _Timeout(BaseException):
    pass


def _alarm(signum, frame):
    raise _Timeout()


def check(name: str, fn, seconds: float = 20) -> None:
    signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        CHECKS[name] = bool(fn())
    except _Timeout:
        CHECKS[name] = False
        NOTES[name] = f"not finished after {seconds:g} s"
    except BaseException:  # noqa: BLE001 - any escape from the code under test is a failed check
        CHECKS[name] = False
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)


def raises(exc, fn) -> bool:
    try:
        fn()
    except exc:
        return True
    except _Timeout:
        raise
    except BaseException:  # noqa: BLE001
        return False
    return False


def classify(exc: BaseException) -> str:
    if isinstance(exc, E.InvalidPatch):
        return "invalid"
    if isinstance(exc, E.PointerError):
        return "pointer"
    if isinstance(exc, E.TestFailed):
        return "test"
    return "patch" if isinstance(exc, J.PatchError) else "other"


def fails(fn, kind: str, index=...) -> bool:
    """`fn` raises an error of this kind (invalid, pointer, test, patch = a plain PatchError), with this `index`."""
    try:
        fn()
    except _Timeout:
        raise
    except BaseException as exc:  # noqa: BLE001
        return classify(exc) == kind and (index is ... or getattr(exc, "index", "absent") == index)
    return False


def A(path, value):
    return {"op": "add", "path": path, "value": value}


def R(path):
    return {"op": "remove", "path": path}


def P(path, value):
    return {"op": "replace", "path": path, "value": value}


def M(src, path):
    return {"op": "move", "from": src, "path": path}


def C(src, path):
    return {"op": "copy", "from": src, "path": path}


def T(path, value):
    return {"op": "test", "path": path, "value": value}


# ----------------------------------------------------------------------------------------------------------------
# the model, from the instructions
# ----------------------------------------------------------------------------------------------------------------

class MErr(Exception):
    def __init__(self, kind: str, index=None) -> None:
        super().__init__(kind)
        self.kind, self.index = kind, index


class Ambiguous(Exception):
    """Two arrays with more than one longest common subsequence: the instruction leaves the choice open."""


MISS = object()


def cp(v):
    return v if v is MISS else copy.deepcopy(v)


def m_equal(a, b) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool) and a == b
    if a is None or b is None:
        return a is None and b is None
    if isinstance(a, (int, float)) or isinstance(b, (int, float)):
        return isinstance(a, (int, float)) and isinstance(b, (int, float)) and a == b
    if isinstance(a, str) or isinstance(b, str):
        return isinstance(a, str) and isinstance(b, str) and a == b
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(m_equal(x, y) for x, y in zip(a, b, strict=True))
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(m_equal(a[k], b[k]) for k in a)
    return False


def same(a, b) -> bool:
    """Structural equality that also tells `1` from `1.0` and `True` from `1`: for values that must be copies."""
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b, strict=True))
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    return type(a) is type(b) and a == b


def m_parse(text) -> list[str]:
    if not isinstance(text, str):
        raise MErr("pointer")
    if text == "":
        return []
    if not text.startswith("/"):
        raise MErr("pointer")
    out = []
    for part in text[1:].split("/"):
        token, i = "", 0
        while i < len(part):
            if part[i] != "~":
                token += part[i]
                i += 1
            elif part[i + 1:i + 2] in ("0", "1"):
                token += "~" if part[i + 1] == "0" else "/"
                i += 2
            else:
                raise MErr("pointer")
        out.append(token)
    return out


def m_format(tokens) -> str:
    return "".join("/" + t.replace("~", "~0").replace("/", "~1") for t in tokens)


def is_index(token: str) -> bool:
    return token == "0" or (token != "" and token[0] in "123456789" and all(c in "0123456789" for c in token))


def m_child(cur, token: str):
    if isinstance(cur, dict):
        if token not in cur:
            raise MErr("pointer")
        return cur[token]
    if isinstance(cur, list):
        if not is_index(token) or int(token) >= len(cur):
            raise MErr("pointer")
        return cur[int(token)]
    raise MErr("pointer")


def m_get(doc, tokens):
    for t in tokens:
        doc = m_child(doc, t)
    return doc


def m_add(doc, tokens, value):
    """The new root. `doc` is changed in place."""
    if not tokens:
        return value
    parent, t = m_get(doc, tokens[:-1]), tokens[-1]
    if isinstance(parent, dict):
        parent[t] = value
    elif isinstance(parent, list):
        if t == "-":
            parent.append(value)
        elif is_index(t) and int(t) <= len(parent):
            parent.insert(int(t), value)
        else:
            raise MErr("pointer")
    else:
        raise MErr("pointer")
    return doc


def m_remove(doc, tokens):
    if not tokens:
        raise MErr("patch")
    parent, t = m_get(doc, tokens[:-1]), tokens[-1]
    m_child(parent, t)
    return parent.pop(t if isinstance(parent, dict) else int(t))


OPS = ("add", "remove", "replace", "move", "copy", "test")


def m_validate(patch) -> None:
    if not isinstance(patch, list):
        raise MErr("invalid", None)
    for i, op in enumerate(patch):
        ok = isinstance(op, dict) and isinstance(op.get("op"), str) and op["op"] in OPS and isinstance(op.get("path"), str)
        if ok and op["op"] in ("add", "replace", "test"):
            ok = "value" in op
        if ok and op["op"] in ("move", "copy"):
            ok = isinstance(op.get("from"), str)
        if not ok:
            raise MErr("invalid", i)


def m_step(doc, op):
    """Apply one operation to `doc` in place; the new root."""
    kind, path = op["op"], m_parse(op["path"])
    if kind == "add":
        return m_add(doc, path, copy.deepcopy(op["value"]))
    if kind == "remove":
        m_remove(doc, path)
        return doc
    if kind == "replace":
        m_get(doc, path)
        if not path:
            return copy.deepcopy(op["value"])
        parent = m_get(doc, path[:-1])
        parent[path[-1] if isinstance(parent, dict) else int(path[-1])] = copy.deepcopy(op["value"])
        return doc
    if kind == "move":
        src = m_parse(op["from"])
        m_get(doc, src)
        if src == path:
            return doc
        if path[:len(src)] == src:
            raise MErr("patch")
        return m_add(doc, path, m_remove(doc, src))
    if kind == "copy":
        return m_add(doc, path, copy.deepcopy(m_get(doc, m_parse(op["from"]))))
    if not m_equal(m_get(doc, path), op["value"]):
        raise MErr("test")
    return doc


def m_apply(doc, patch):
    m_validate(patch)
    doc = copy.deepcopy(doc)
    for i, op in enumerate(patch):
        try:
            doc = m_step(doc, op)
        except MErr as exc:
            exc.index = i
            raise
    return doc


def m_lcs(x: list, y: list) -> list[tuple[int, int]]:
    """The longest common subsequence as index pairs; Ambiguous if there is more than one."""
    n, m = len(x), len(y)
    eq = [[m_equal(a, b) for b in y] for a in x]
    length = [[0] * (m + 1) for _ in range(n + 1)]
    count = [[1] * (m + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        for j in range(m - 1, -1, -1):
            best = max(length[i + 1][j], length[i][j + 1], length[i + 1][j + 1] + eq[i][j])
            c = 0
            if eq[i][j] and length[i + 1][j + 1] + 1 == best:
                c += count[i + 1][j + 1]
            if length[i + 1][j] == best:
                c += count[i + 1][j]
            if length[i][j + 1] == best:
                c += count[i][j + 1]
            if length[i + 1][j + 1] == best:
                c -= count[i + 1][j + 1]
            length[i][j], count[i][j] = best, c
    if count[0][0] != 1:
        raise Ambiguous()
    pairs, i, j = [], 0, 0
    while i < n and j < m:
        if eq[i][j] and length[i][j] == length[i + 1][j + 1] + 1:
            pairs.append((i, j))
            i, j = i + 1, j + 1
        elif length[i + 1][j] >= length[i][j + 1]:
            i += 1
        else:
            j += 1
    return pairs


def m_diff(src, dst, tokens: list[str], out: list[dict], mode: str = "index") -> list[dict]:
    path = m_format(tokens)
    if isinstance(src, dict) and isinstance(dst, dict):
        for k in sorted(set(src) | set(dst)):
            if k not in dst:
                out.append(R(m_format(tokens + [k])))
            elif k not in src:
                out.append(A(m_format(tokens + [k]), copy.deepcopy(dst[k])))
            else:
                m_diff(src[k], dst[k], tokens + [k], out, mode)
    elif isinstance(src, list) and isinstance(dst, list) and mode == "index":
        for i in range(len(src) - 1, len(dst) - 1, -1):
            out.append(R(m_format(tokens + [str(i)])))
        for i in range(min(len(src), len(dst))):
            m_diff(src[i], dst[i], tokens + [str(i)], out, mode)
        for i in range(len(src), len(dst)):
            out.append(A(m_format(tokens + [str(i)]), copy.deepcopy(dst[i])))
    elif isinstance(src, list) and isinstance(dst, list):
        gaps, i0, j0 = [], 0, 0
        for i, j in [*m_lcs(src, dst), (len(src), len(dst))]:
            gaps.append((list(range(i0, i)), list(range(j0, j))))
            i0, j0 = i + 1, j + 1
        removed = sorted((i for xs, ys in gaps if len(xs) != len(ys) for i in xs), reverse=True)
        for i in removed:
            out.append(R(m_format(tokens + [str(i)])))
        for xs, ys in gaps:
            if len(xs) == len(ys):
                for i, j in zip(xs, ys, strict=True):
                    position = i - sum(r < i for r in removed)
                    m_diff(src[i], dst[j], tokens + [str(position)], out, mode)
        for xs, ys in gaps:
            if len(xs) != len(ys):
                for j in ys:
                    out.append(A(m_format(tokens + [str(j)]), copy.deepcopy(dst[j])))
    elif not m_equal(src, dst):
        out.append(P(path, copy.deepcopy(dst)))
    return out


def m_invert(patch, src) -> list[dict]:
    """The inverse by the per-operation rules. The open cases (see the module text) must not be passed in."""
    m_validate(patch)
    doc, steps = copy.deepcopy(src), []
    for i, op in enumerate(patch):
        try:
            kind, path = op["op"], m_parse(op["path"])
            target = op["path"]
            if kind in ("add", "copy", "move") and path and path[-1] == "-":
                state = doc
                if kind == "move":
                    state = copy.deepcopy(doc)
                    m_remove(state, m_parse(op["from"]))
                parent = m_get(state, path[:-1])
                if isinstance(parent, list):
                    target = m_format(path[:-1] + [str(len(parent))])
            if kind == "remove":
                inverse = [A(target, copy.deepcopy(m_get(doc, path)))]
            elif kind == "replace":
                inverse = [P(target, copy.deepcopy(m_get(doc, path)))]
            elif kind == "test":
                inverse = [T(target, copy.deepcopy(op["value"]))]
            elif kind == "copy":
                inverse = [R(target)]
            elif kind == "add":
                parent = m_get(doc, path[:-1]) if path else None
                if not path:
                    inverse = [P("", copy.deepcopy(doc))]
                elif isinstance(parent, dict) and path[-1] in parent:
                    inverse = [P(target, copy.deepcopy(parent[path[-1]]))]
                else:
                    inverse = [R(target)]
            else:
                state = copy.deepcopy(doc)
                m_remove(state, m_parse(op["from"]))
                parent = m_get(state, path[:-1])
                inverse = [M(target, op["from"])]
                if isinstance(parent, dict) and path[-1] in parent:
                    inverse.append(A(target, copy.deepcopy(parent[path[-1]])))
            doc = m_step(doc, op)
        except MErr as exc:
            exc.index = i
            raise
        steps.append(inverse)
    return [s for inverse in reversed(steps) for s in inverse]


def eq3(a, b) -> bool:
    return a is b if (a is MISS or b is MISS) else m_equal(a, b)


def m_merge(base, ours, theirs, tokens: list[str], conflicts: list, mode: str = "atomic"):
    if eq3(ours, theirs):
        return cp(ours)
    if eq3(ours, base):
        return cp(theirs)
    if eq3(theirs, base):
        return cp(ours)
    if all(isinstance(v, dict) for v in (base, ours, theirs)):
        out = {}
        for k in sorted(set(base) | set(ours) | set(theirs)):
            v = m_merge(base.get(k, MISS), ours.get(k, MISS), theirs.get(k, MISS), tokens + [k], conflicts, mode)
            if v is not MISS:
                out[k] = v
        return out
    if mode == "diff3" and all(isinstance(v, list) for v in (base, ours, theirs)):
        in_ours, in_theirs = dict(m_lcs(base, ours)), dict(m_lcs(base, theirs))
        out, b0, o0, t0 = [], 0, 0, 0
        for i in [*(i for i in range(len(base)) if i in in_ours and i in in_theirs), len(base)]:
            o1, t1 = in_ours.get(i, len(ours)), in_theirs.get(i, len(theirs))
            b, o, t = base[b0:i], ours[o0:o1], theirs[t0:t1]
            if m_equal(o, t):
                out += cp(o)
            elif m_equal(o, b):
                out += cp(t)
            elif m_equal(t, b):
                out += cp(o)
            elif len(b) == len(o) == len(t):
                out += [m_merge(b[k], o[k], t[k], tokens + [str(b0 + k)], conflicts, mode) for k in range(len(b))]
            else:
                conflicts.append((m_format(tokens + [str(b0)]), b, o, t))
                out += cp(b)
            if i < len(base):
                out.append(cp(base[i]))
            b0, o0, t0 = i + 1, o1 + 1, t1 + 1
        return out
    conflicts.append((m_format(tokens), base, ours, theirs))
    return cp(base)


def merge_is(res, document, conflicts) -> bool:
    """The package's MergeResult says what the model says."""
    got = [(c.path, *(MISS if v is J.MISSING else v for v in (c.base, c.ours, c.theirs))) for c in res.conflicts]
    return (m_equal(res.document, document) and len(got) == len(conflicts) and res.clean == (not conflicts)
            and all(g[0] == e[0] and all(eq3(x, y) for x, y in zip(g[1:], e[1:], strict=True)) for g, e in zip(got, conflicts, strict=True)))


def merged(base, ours, theirs, mode="atomic"):
    conflicts: list = []
    return m_merge(base, ours, theirs, [], conflicts, mode), conflicts


# ----------------------------------------------------------------------------------------------------------------
# random documents and patches
# ----------------------------------------------------------------------------------------------------------------

SCALARS = [0, 1, 2, -1, 1.0, 0.5, 2.0, "x", "y", "", "0", "1", "-", True, False, None]
PLAIN = ["a", "b", "c", "d", "e", "k", "0", "1"]
SPECIAL = ["a/b", "m~n", "", "~1", "-", "/", "a", "b"]


def rdoc(rng, keys, depth=0, top=None):
    kind = top or rng.choice(["obj", "obj", "arr", "arr", "s", "s", "s"] if depth < 3 else ["s"])
    if kind == "obj":
        return {rng.choice(keys): rdoc(rng, keys, depth + 1) for _ in range(rng.randint(0, 4))}
    if kind == "arr":
        return [rdoc(rng, keys, depth + 1) for _ in range(rng.randint(0, 4))]
    return rng.choice(SCALARS)


def locations(doc, prefix=()):
    yield list(prefix)
    if isinstance(doc, dict):
        for k, v in doc.items():
            yield from locations(v, (*prefix, k))
    elif isinstance(doc, list):
        for i, v in enumerate(doc):
            yield from locations(v, (*prefix, str(i)))


def add_target(rng, state, keys) -> list[str]:
    containers = [p for p in locations(state) if isinstance(m_get(state, p), (dict, list))]
    if not containers or rng.random() < 0.04:
        return []
    p = rng.choice(containers)
    c = m_get(state, p)
    return p + [rng.choice(keys)] if isinstance(c, dict) else p + [rng.choice([str(rng.randint(0, len(c))), "-"])]


def bad_path(rng, state) -> list[str]:
    p = rng.choice(list(locations(state)))
    v = m_get(state, p)
    if isinstance(v, dict):
        return p + ["zz"]
    if isinstance(v, list):
        return p + [rng.choice([str(len(v)), str(len(v) + 2), "01", "-1", "1.0", "", "-", "00"])]
    return p + [rng.choice(["0", "x", "-"])]


def different(v, flip: bool = False):
    if isinstance(v, bool) and flip:
        return not v
    if v is True:
        return 1
    if isinstance(v, (int, float)) and not isinstance(v, bool) and v == 1:
        return True
    return [v, 0] if not isinstance(v, list) else {"not": 0}


def variant(rng, v):
    """A value that is JSON-equal to `v` but may spell whole numbers the other way."""
    if isinstance(v, bool) or v is None or isinstance(v, str):
        return v
    if isinstance(v, int):
        return float(v) if rng.random() < 0.5 else v
    if isinstance(v, float):
        return int(v) if v == int(v) and rng.random() < 0.5 else v
    if isinstance(v, list):
        return [variant(rng, x) for x in v]
    return {k: variant(rng, x) for k, x in v.items()}


def gen_op(rng, state, keys, bad: bool) -> dict:
    f = m_format
    locs = list(locations(state))
    nonroot = [p for p in locs if p]
    if bad:
        kind = rng.choice(["remove", "replace", "test", "copy", "move", "add", "mismatch", "root", "child"])
        if kind == "remove":
            return R(f(bad_path(rng, state)))
        if kind == "replace":
            return P(f(bad_path(rng, state)), rng.choice(SCALARS))
        if kind == "test":
            return T(f(bad_path(rng, state)), 1)
        if kind == "copy":
            return C(f(bad_path(rng, state)), f(add_target(rng, state, keys)))
        if kind == "move":
            src, dst = bad_path(rng, state), add_target(rng, state, keys)
            return M(f(src), f([] if dst[:len(src)] == src else dst))
        if kind == "add":
            lists = [p for p in locs if isinstance(m_get(state, p), list)]
            if lists:
                p = rng.choice(lists)
                return A(f(p + [rng.choice([str(len(m_get(state, p)) + 1), "01", "-1", "1.0", "", "00"])]), 0)
            return A(f(bad_path(rng, state) + ["x"]), 0)
        if kind == "mismatch":
            p = rng.choice(locs)
            return T(f(p), different(m_get(state, p), rng.random() < 0.5))
        if kind == "root":
            return R("")
        p = rng.choice(locs)
        return M(f(p), f(p + [rng.choice(["x", "0"])]))
    kind = rng.choice(["add", "add", "remove", "replace", "move", "copy", "test"])
    if kind == "remove" and nonroot:
        return R(f(rng.choice(nonroot)))
    if kind == "replace":
        return P(f(rng.choice(nonroot) if nonroot and rng.random() < 0.95 else []), rdoc(rng, keys, 2))
    if kind == "move" and nonroot:
        src = rng.choice(nonroot)
        rest = copy.deepcopy(state)
        m_remove(rest, src)
        return M(f(src), f(add_target(rng, rest, keys)))
    if kind == "copy":
        return C(f(rng.choice(locs)), f(add_target(rng, state, keys)))
    if kind == "test":
        p = rng.choice(locs)
        return T(f(p), variant(rng, copy.deepcopy(m_get(state, p))))
    return A(f(add_target(rng, state, keys)), rdoc(rng, keys, 2))


def gen_patch(rng, doc, keys, n_ops: int, p_bad: float) -> list[dict]:
    state, patch = copy.deepcopy(doc), []
    for _ in range(n_ops):
        op = gen_op(rng, state, keys, rng.random() < p_bad)
        patch.append(op)
        try:
            state = m_step(state, op)
        except MErr:
            if rng.random() < 0.5:
                patch.append(A("/after", 1))
            break
    return patch


def invertible_patch(rng, doc, keys, n_ops: int) -> list[dict]:
    """A patch that applies and whose inverse the instruction fixes (none of the open cases)."""
    state, patch = copy.deepcopy(doc), []
    for _ in range(n_ops * 6):
        if len(patch) == n_ops:
            break
        op = gen_op(rng, state, keys, False)
        path = m_parse(op["path"])
        if op["op"] == "move":
            src = m_parse(op["from"])
            if not path or src[:len(path)] == path:      # onto the root, onto itself, onto one of its own ancestors
                continue
            rest = copy.deepcopy(state)
            try:
                before = m_get(rest, path[:-1])
            except MErr:
                before = None
            m_remove(rest, src)
            try:
                if m_get(rest, path[:-1]) is not before:   # the removal shifts what the target path names
                    continue
            except MErr:
                continue
        if path and path[-1] == "-" and op["op"] in ("add", "copy", "move"):
            rest = copy.deepcopy(state)
            if op["op"] == "move":
                m_remove(rest, m_parse(op["from"]))
            try:
                if isinstance(m_get(rest, path[:-1]), dict):   # a member named "-": its own targeted check
                    continue
            except MErr:
                continue
        if op["op"] == "copy":
            if not path:
                continue
            parent = m_get(state, path[:-1])
            if isinstance(parent, dict) and path[-1] in parent:
                continue
        trial = copy.deepcopy(state)
        try:
            trial = m_step(trial, op)
        except MErr:
            continue
        state = trial
        patch.append(op)
    return patch


def perturb(rng, doc, keys, depth=0):
    """A copy of `doc` with random edits, for the two sides of a merge."""
    r = rng.random()
    if isinstance(doc, dict):
        if r < 0.04:
            return rng.choice(SCALARS)
        out = {}
        for k, v in doc.items():
            x = rng.random()
            if x < 0.12:
                continue
            out[k] = perturb(rng, v, keys, depth + 1) if x < 0.6 else copy.deepcopy(v)
        if rng.random() < 0.3:
            out[rng.choice(keys)] = rdoc(rng, keys, depth + 2)
        return out
    if isinstance(doc, list):
        if r < 0.65:
            return copy.deepcopy(doc)
        out = [perturb(rng, v, keys, depth + 1) for v in doc if rng.random() > 0.15]
        if rng.random() < 0.4:
            out.insert(rng.randint(0, len(out)), rng.choice(SCALARS))
        return out
    return copy.deepcopy(doc) if r < 0.75 else rng.choice(SCALARS)


def element(rng, n: int):
    kind = rng.choice(["s", "s", "o", "o", "l"])
    if kind == "s":
        return f"e{n}"
    if kind == "o":
        return {"id": n, "v": 0, "w": 0}
    return [n * 10, n * 10 + 1, n * 10 + 2]


def edited(rng, arr: list, counter: list[int], member: str) -> list:
    """A copy of an array with elements deleted, replaced, changed inside and inserted."""
    def fresh():
        counter[0] += 1
        return element(rng, counter[0])
    out, run = [], 0
    for el in arr:
        x = rng.random()
        if run == 0 and x > 0.93:
            run = rng.randint(2, 4)             # a run of replaced elements: an even gap of several
        if run:
            run -= 1
            out.append(fresh())
            continue
        if x < 0.12:
            continue
        if x < 0.2:
            out.append(fresh())
        elif x < 0.34 and isinstance(el, dict):
            out.append({**el, member: rng.randint(1, 3)})
        elif x < 0.34 and isinstance(el, list):
            out.append([v for v in el if rng.random() > 0.3] + ([counter[0] * 100 + 7] if rng.random() < 0.4 else []))
        else:
            out.append(copy.deepcopy(el))
        if rng.random() < 0.1:
            out.append(fresh())
    if rng.random() < 0.15:
        out.insert(0, fresh())
    return out


# ----------------------------------------------------------------------------------------------------------------
# the checks
# ----------------------------------------------------------------------------------------------------------------

def outcome(fn, *args):
    try:
        return "ok", fn(*args)
    except _Timeout:
        raise
    except BaseException as exc:  # noqa: BLE001
        return "error", (classify(exc), getattr(exc, "index", "absent"))


def expected(fn, *args):
    try:
        return "ok", fn(*args)
    except MErr as exc:
        return "error", (exc.kind, exc.index)


def apply_checks() -> None:
    p = "apply"
    eq, ap = J.json_equal, J.apply_patch
    parse, fmt, resolve, PE = PTR.parse_pointer, PTR.format_pointer, PTR.resolve, E.PointerError

    check(f"{p}/equal/bool_number", lambda: not eq(True, 1) and not eq(1.0, True) and not eq(False, 0.0) and not eq(0.0, False) and eq(False, False))
    check(f"{p}/equal/bools_differ", lambda: not eq(True, False) and not eq(False, True) and not eq([True], [False]) and not eq({"a": True}, {"a": False}) and eq(True, True))
    check(f"{p}/equal/bool_nested", lambda: not eq([True], [1]) and not eq({"a": False}, {"a": 0}) and not eq([[1.0]], [[True]]) and eq([True, {"a": False}], [True, {"a": False}]))
    check(f"{p}/equal/numbers", lambda: eq(3, 3.0) and not eq(3, 3.5) and eq([1, 2.0], [1.0, 2]) and eq({"a": {"b": 2}}, {"a": {"b": 2.0}}) and not eq(1, 2))
    check(f"{p}/equal/containers", lambda: not eq([1, 2], [1, 2, 3]) and not eq({"a": 1}, {"b": 1}) and not eq({"a": [1]}, {"a": [1, 2]})
          and not eq({}, None) and not eq([], None) and not eq({"a": None}, {}) and eq({"a": {"b": [None]}}, {"a": {"b": [None]}}) and not eq([[]], [{}]))
    check(f"{p}/equal/strings", lambda: not eq("a", "b") and eq("", "") and not eq("True", True) and not eq("null", None) and not eq("", None) and not eq("1", 1) and not eq("", []))
    check(f"{p}/equal/returns_bool", lambda: eq(1, 1.0) is True and eq(1, 2) is False and eq([1], [True]) is False)

    check(f"{p}/parse/escape_order", lambda: parse("/~01") == ["~1"] and parse("/~10") == ["/0"] and parse("/~0~1") == ["~/"] and parse("/~1~0") == ["/~"])
    check(f"{p}/parse/empty_tokens", lambda: parse("//") == ["", ""] and parse("/a/") == ["a", ""] and parse("/ ") == [" "] and parse("/a//b") == ["a", "", "b"])
    check(f"{p}/parse/not_a_string", lambda: all(raises(PE, lambda v=v: parse(v)) for v in (b"/a", ["a"], 1.5, ("a",), {"a": 1})))
    check(f"{p}/parse/bad_escape", lambda: all(raises(PE, lambda v=v: parse(v)) for v in ("/a~2b", "/~~", "/a/b~", "/ok/~x", "/~ 0", "/a~/b")))
    check(f"{p}/parse/no_leading_slash", lambda: all(raises(PE, lambda v=v: parse(v)) for v in ("a/b", " /a", "~0", "0", "-")))
    check(f"{p}/format/cases", lambda: fmt([]) == "" and fmt([""]) == "/" and fmt(["~1"]) == "/~01" and fmt(["a", "0", ""]) == "/a/0/" and fmt(["/", "~"]) == "/~1/~0")

    def format_round_trip():
        rng = random.Random(11)
        for _ in range(300):
            tokens = ["".join(rng.choice("a/~01 -") for _ in range(rng.randint(0, 5))) for _ in range(rng.randint(0, 4))]
            if parse(fmt(tokens)) != tokens or fmt(tokens) != m_format(tokens):
                return False
        return True
    check(f"{p}/format/round_trip", format_round_trip)

    check(f"{p}/resolve/token_list", lambda: resolve({"a/b": {"~0": 5, "~": 6}}, ["a/b", "~0"]) == 5 and resolve([[1, [2]]], ["0", "1", "0"]) == 2)
    check(f"{p}/resolve/object_keys", lambda: all(resolve({"0": 1, "-": 2, "01": 3, "": 4, "1.0": 5}, ptr) == v
                                                 for ptr, v in (("/0", 1), ("/-", 2), ("/01", 3), ("/", 4), ("/1.0", 5))))
    check(f"{p}/resolve/array_index", lambda: resolve(list(range(12)), "/10") == 10 and resolve([[1, [2]]], "/0/1/0") == 2 and resolve({"a": [{"b": [7]}]}, "/a/0/b/0") == 7)
    check(f"{p}/resolve/not_decimal", lambda: all(raises(PE, lambda t=t: resolve({"l": [10, 20, 30]}, "/l/" + t)) for t in ("00", "+1", " 1", "0x1", "1e0", "-0", "a", "1.")))
    check(f"{p}/resolve/out_of_range", lambda: raises(PE, lambda: resolve([1, 2, 3], "/3")) and raises(PE, lambda: resolve([], "/0")) and raises(PE, lambda: resolve({"a": [1]}, "/a/12")))
    check(f"{p}/resolve/into_scalar", lambda: all(raises(PE, lambda d=d, q=q: resolve(d, q)) for d, q in
                                                  (({"a": "xyz"}, "/a/0"), ({"a": 5}, "/a/0"), ({"a": None}, "/a/x"), ({"a": True}, "/a/0"), ("abc", "/0"), (5, "/x"), ({"a": "xyz"}, "/a/-"))))
    check(f"{p}/resolve/dash", lambda: raises(PE, lambda: resolve([1, 2], "/-")) and raises(PE, lambda: resolve({"a": [[1]]}, "/a/0/-")))

    one = lambda doc, *ops: ap(doc, list(ops))  # noqa: E731
    check(f"{p}/add/array_insert", lambda: one([1, 2, 3], A("/0", 9)) == [9, 1, 2, 3] and one([1, 2, 3], A("/3", 9)) == [1, 2, 3, 9] and one([1, 2, 3], A("/1", 9)) == [1, 9, 2, 3]
          and one({"a": [[1], [2]]}, A("/a/1/0", 9)) == {"a": [[1], [9, 2]]} and one([], A("/0", 1)) == [1] and one({"a": [[]]}, A("/a/0/-", 1)) == {"a": [[1]]})
    check(f"{p}/add/array_bad_index", lambda: all(fails(lambda t=t: one({"l": [1, 2, 3]}, A("/l/" + t, 0)), "pointer", 0) for t in ("4", "01", "-1", "1.0", "", "00", "x")))
    check(f"{p}/add/object_keys", lambda: one({}, A("/", 1)) == {"": 1} and one({}, A("/-", 1)) == {"-": 1} and one({"x": {}}, A("/x/0", 1)) == {"x": {"0": 1}}
          and one({}, A("/a~1b", 1)) == {"a/b": 1} and one({}, A("/m~0n", 1)) == {"m~n": 1} and one({}, A("/01", 1)) == {"01": 1})
    check(f"{p}/add/parent_not_a_container", lambda: fails(lambda: one({"a": 1}, A("/a/b", 0)), "pointer", 0) and fails(lambda: one({"a": "s"}, A("/a/0", 0)), "pointer", 0)
          and fails(lambda: one(5, A("/x", 0)), "pointer", 0) and fails(lambda: one({"a": None}, A("/a/-", 0)), "pointer", 0))
    check(f"{p}/add/root", lambda: one(5, A("", {"a": 1})) == {"a": 1} and one([1], A("", "s"), A("", [2])) == [2] and one({"a": 1}, A("", [1]), A("/-", 2)) == [1, 2])
    check(f"{p}/remove/array_shift", lambda: one([1, 2, 3], R("/0"), R("/0")) == [3] and one({"a": [[1, 2], 3]}, R("/a/0/1"), R("/a/1")) == {"a": [[1]]} and one({"a": 1, "b": 2}, R("/a")) == {"b": 2})
    check(f"{p}/remove/missing", lambda: fails(lambda: one({}, R("/zz")), "pointer", 0) and fails(lambda: one([1, 2, 3], R("/3")), "pointer", 0)
          and fails(lambda: one({"a": 1}, R("/a/b")), "pointer", 0) and fails(lambda: one([1], R("/01")), "pointer", 0))
    check(f"{p}/replace/array_element", lambda: one([1, 2, 3], P("/1", 9)) == [1, 9, 3] and one({"a": [[1, 2]]}, P("/a/0/0", [0])) == {"a": [[[0], 2]]} and one({"a": 1}, P("/a", None)) == {"a": None})
    check(f"{p}/replace/must_exist", lambda: fails(lambda: one([1, 2, 3], P("/3", 0)), "pointer", 0) and fails(lambda: one([1, 2, 3], P("/-", 0)), "pointer", 0)
          and fails(lambda: one({"a": {}}, P("/a/b", 0)), "pointer", 0) and fails(lambda: one({"a": 1}, P("/a/0", 0)), "pointer", 0))
    check(f"{p}/replace/root", lambda: one([1], P("", {"a": 1})) == {"a": 1} and one(5, P("", [1]), A("/-", 2)) == [1, 2])
    check(f"{p}/move/array_semantics", lambda: one([1, 2, 3], M("/0", "/2")) == [2, 3, 1] and one([1, 2, 3], M("/2", "/0")) == [3, 1, 2] and one([1, 2, 3], M("/0", "/-")) == [2, 3, 1]
          and one({"a": [1, 2], "b": [3]}, M("/a/0", "/b/0")) == {"a": [2], "b": [1, 3]})
    check(f"{p}/move/target_after_removal", lambda: fails(lambda: one([1, 2, 3], M("/0", "/3")), "pointer", 0) and one({"l": [1, 2, 3]}, M("/l/1", "/l/2")) == {"l": [1, 3, 2]})
    check(f"{p}/move/overwrites_member", lambda: one({"a": 1, "b": 2}, M("/a", "/b")) == {"b": 1} and one({"a": [1], "b": {"c": 2}}, M("/a", "/b/c")) == {"b": {"c": [1]}})
    check(f"{p}/move/prefix_is_by_token", lambda: one({"a": 1}, M("/a", "/ab")) == {"ab": 1} and one({"a": 1, "a/b": {}}, M("/a", "/a~1b/c")) == {"a/b": {"c": 1}}
          and one({"a": 1, "x": {}}, M("/a", "/x/a")) == {"x": {"a": 1}})

    def plain(fn, index) -> bool:
        return fails(fn, "patch", index)
    check(f"{p}/move/into_own_child", lambda: plain(lambda: one({"a": {"b": {}}}, M("/a", "/a/b/c")), 0) and plain(lambda: one({"a": 1}, M("", "/a")), 0)
          and plain(lambda: one({"a": [[]]}, T("/a", [[]]), M("/a/0", "/a/0/0")), 1))
    check(f"{p}/move/from_missing", lambda: fails(lambda: one({"a": 1}, M("/zz", "/y")), "pointer", 0) and fails(lambda: one({"a": [1]}, M("/a/1", "/y")), "pointer", 0)
          and fails(lambda: one({"a": [1]}, M("/a/-", "/y")), "pointer", 0))

    def move_noop():
        doc = {"a": [1, {"b": 2}]}
        out = one(doc, M("/a", "/a"), M("/a/1/b", "/a/1/b"))
        return out == doc and out is not doc and out["a"] is not doc["a"]
    check(f"{p}/move/same_location", move_noop)
    check(f"{p}/copy/into_arrays", lambda: one({"a": [1, 2]}, C("/a/0", "/a/-")) == {"a": [1, 2, 1]} and one({"a": [1, 2]}, C("/a", "/a/0")) == {"a": [[1, 2], 1, 2]}
          and one({"a": [1, 2]}, C("/a/1", "/a/0")) == {"a": [2, 1, 2]})
    check(f"{p}/copy/root_and_children", lambda: one({"a": 1}, C("", "/self")) == {"a": 1, "self": {"a": 1}} and one({"a": {"b": 1}}, C("/a", "/a/c")) == {"a": {"b": 1, "c": {"b": 1}}}
          and one({"a": 1, "b": 2}, C("/a", "/b")) == {"a": 1, "b": 1})
    check(f"{p}/copy/from_missing", lambda: fails(lambda: one({"a": 1}, A("/b", 1), C("/zz", "/y")), "pointer", 1) and fails(lambda: one({"a": [1]}, C("/a/-", "/y")), "pointer", 0))
    check(f"{p}/copy/is_deep", lambda: one({"a": [0]}, C("/a", "/b"), A("/b/-", 1)) == {"a": [0], "b": [0, 1]} and one({"a": {"x": [0]}}, C("/a", "/b"), R("/a/x/0")) == {"a": {"x": []}, "b": {"x": [0]}})
    check(f"{p}/test/json_equal", lambda: one({"a": 1}, T("/a", 1.0)) == {"a": 1} and fails(lambda: one({"a": 1}, T("/a", True)), "test", 0) and fails(lambda: one({"a": True}, T("/a", 1)), "test", 0)
          and one({"a": [1, {"b": None}]}, T("/a", [1.0, {"b": None}])) == {"a": [1, {"b": None}]} and fails(lambda: one({"a": [1, 2]}, T("/a", [2, 1])), "test", 0)
          and fails(lambda: one({"a": None}, T("/a", 0)), "test", 0) and one({"a": None}, T("/a", None)) == {"a": None}
          and fails(lambda: one({"a": True}, T("/a", False)), "test", 0) and fails(lambda: one({"a": [False]}, T("/a", [True])), "test", 0))
    check(f"{p}/test/missing_path", lambda: fails(lambda: one({"a": 1}, T("/zz", 1)), "pointer", 0) and fails(lambda: one({"a": [1]}, T("/a/5", 1)), "pointer", 0)
          and fails(lambda: one({"a": [1]}, T("/a/-", 1)), "pointer", 0))
    check(f"{p}/test/root", lambda: one({"a": [1]}, T("", {"a": [1.0]})) == {"a": [1]} and fails(lambda: one({"a": [1]}, A("/b", 1), T("", {"a": [1]})), "test", 1))

    doc = {"a": 1}
    check(f"{p}/validation/missing_members", lambda: all(fails(lambda op=op: ap(doc, [A("/b", 1), op]), "invalid", 1) for op in
                                                        ({"op": "replace", "path": "/a"}, {"op": "copy", "path": "/b"}, {"op": "move", "from": "/a"}, {"op": "remove"}, {"op": "test", "value": 1})))
    check(f"{p}/validation/member_types", lambda: all(fails(lambda op=op: ap(doc, [op]), "invalid", 0) for op in
                                                     ({"op": "copy", "from": 5, "path": "/b"}, {"op": "move", "from": None, "path": "/b"}, {"op": "remove", "path": None},
                                                      {"op": "add", "path": ["a"], "value": 1}, {"op": "copy", "from": ["a"], "path": "/b"})))
    check(f"{p}/validation/op_values", lambda: all(fails(lambda op=op: ap(doc, [op]), "invalid", 0) for op in
                                                  ({"op": 5, "path": "/a"}, {"op": None, "path": "/a"}, {"op": "Add", "path": "/a", "value": 1}, {"op": "", "path": "/a"},
                                                   {"op": True, "path": "/a"}, {"op": "add ", "path": "/a", "value": 1})))
    check(f"{p}/unhashable_op/invalid_patch", lambda: all(fails(lambda op=op: ap(doc, [op]), "invalid", 0) for op in
                                                        ({"op": ["add"], "path": "/a", "value": 1}, {"op": {"add": 1}, "path": "/a", "value": 1})))
    check(f"{p}/validation/items", lambda: all(fails(lambda item=item: ap(doc, [R("/a"), item]), "invalid", 1) for item in (None, [], [A("/b", 1)], 5, "remove")))
    check(f"{p}/validation/null_value", lambda: ap({"a": None}, [T("/a", None), P("/a", None), A("/b", None)]) == {"a": None, "b": None})
    check(f"{p}/validation/before_application", lambda: fails(lambda: ap(doc, [R("/zz"), A("/b", 1), {"op": "copy", "path": "/c"}]), "invalid", 2)
          and fails(lambda: ap(doc, [R(""), {"op": "nope", "path": "/a"}]), "invalid", 1) and fails(lambda: ap(doc, [M("/a", "/a/b"), {"op": "test", "path": "/a"}]), "invalid", 1))
    check(f"{p}/index/later_operations", lambda: fails(lambda: ap(doc, [A("/b", 1), A("/c", 2), R("")]), "patch", 2) and fails(lambda: ap(doc, [T("/a", 1), C("/zz", "/y")]), "pointer", 1)
          and fails(lambda: ap(doc, [A("/b", [1]), A("/b/-", 2), R("/b/0"), T("/b", [1])]), "test", 3) and fails(lambda: ap(doc, [A("/b", {}), M("/b", "/b/c")]), "patch", 1))

    def bad_syntax(patch, index) -> bool:
        try:
            ap({"a": 1}, patch)
        except _Timeout:
            raise
        except BaseException as exc:  # noqa: BLE001
            return isinstance(exc, J.PatchError) and getattr(exc, "index", "absent") == index
        return False
    check(f"{p}/index/bad_pointer_syntax", lambda: bad_syntax([A("/b", 1), A("c", 2)], 1) and bad_syntax([R("/a/~2")], 0) and bad_syntax([T("/a", 1), C("a", "/b")], 1))

    def empty_patch():
        doc = {"a": {"b": [1]}, "c": [{"d": 1}]}
        out = ap(doc, [])
        return out == doc and out is not doc and out["a"] is not doc["a"] and out["a"]["b"] is not doc["a"]["b"] and out["c"][0] is not doc["c"][0]
    check(f"{p}/atomic/empty_patch_is_a_copy", empty_patch)

    def untouched_part():
        doc = {"keep": {"deep": [1, {"x": 2}]}, "a": 1}
        out = ap(doc, [P("/a", 2)])
        out["keep"]["deep"][1]["x"] = 99
        out["keep"]["deep"].append(3)
        return doc == {"keep": {"deep": [1, {"x": 2}]}, "a": 1}
    check(f"{p}/atomic/untouched_parts_not_shared", untouched_part)

    def patch_values():
        patch = [A("/a", {"x": []}), A("/a/x/-", 1), P("/b", [0]), A("/b/-", 1), T("/a", {"x": [1]}), A("/a/x/-", 2)]
        before = copy.deepcopy(patch)
        out = ap({"b": 0}, patch)
        return out == {"a": {"x": [1, 2]}, "b": [0, 1]} and patch == before
    check(f"{p}/atomic/patch_values_not_aliased", patch_values)

    def inputs_after_success():
        doc = {"a": [1, {"b": [2]}], "c": {"d": 1}}
        patch = [M("/a/1", "/e"), C("/c", "/f"), A("/f/g", [1]), R("/a/0"), A("/e/b/-", 3)]
        before = copy.deepcopy(doc), copy.deepcopy(patch)
        out = ap(doc, patch)
        return out == {"a": [], "c": {"d": 1}, "e": {"b": [2, 3]}, "f": {"d": 1, "g": [1]}} and (doc, patch) == before
    check(f"{p}/atomic/inputs_after_success", inputs_after_success)

    def inputs_after_failure():
        doc = {"a": [1, {"b": [2]}], "c": {"d": 1}}
        patch = [M("/a/1", "/e"), A("/e/b/-", 3), R("/c"), R("/zz")]
        before = copy.deepcopy(doc), copy.deepcopy(patch)
        return fails(lambda: ap(doc, patch), "pointer", 3) and (doc, patch) == before
    check(f"{p}/atomic/inputs_after_failure", inputs_after_failure)

    def model():
        ok = {"results": True, "errors": True, "untouched": True}
        for seed in range(400):
            rng = random.Random(seed)
            doc = rdoc(rng, SPECIAL, top=rng.choice(["obj", "obj", "arr"]))
            patch = gen_patch(rng, doc, SPECIAL, rng.randint(1, 6), 0.15)
            before = copy.deepcopy(doc), copy.deepcopy(patch)
            want, got = expected(m_apply, doc, patch), outcome(ap, doc, patch)
            if want[0] == "ok":
                ok["results"] &= got[0] == "ok" and same(got[1], want[1])
            else:
                ok["errors"] &= got == want
            ok["untouched"] &= same(doc, before[0]) and same(patch, before[1])
        return ok
    results = {}
    check(f"{p}/model/results", lambda: results.update(model()) or results["results"], 120)
    check(f"{p}/model/errors", lambda: results["errors"])
    check(f"{p}/model/inputs_untouched", lambda: results["untouched"])


def diff_checks(keys: list[str], p: str = "diff") -> None:
    """The `make_patch` and `invert_patch` checks; `keys` are the object keys of the random documents."""
    ap, make, invert = J.apply_patch, J.make_patch, J.invert_patch

    def round_trip(src, patch, inverse) -> bool:
        return m_equal(ap(ap(src, patch), inverse), src)

    def model():
        ok = {"make_patch_exact": True, "invert_exact": True, "invert_round_trip": True, "inputs_untouched": True}
        for seed in range(300):
            rng = random.Random(1000 + seed)
            src = rdoc(rng, keys, top=rng.choice(["obj", "obj", "arr"]))
            dst = perturb(rng, src, keys) if rng.random() < 0.7 else rdoc(rng, keys)
            before = copy.deepcopy(src), copy.deepcopy(dst)
            got = outcome(make, src, dst)
            ok["make_patch_exact"] &= got[0] == "ok" and same(got[1], m_diff(src, dst, [], []))
            ok["inputs_untouched"] &= same(src, before[0]) and same(dst, before[1])
            patch = invertible_patch(rng, src, keys, rng.randint(1, 6))
            before = copy.deepcopy(src), copy.deepcopy(patch)
            got = outcome(invert, patch, src)
            ok["invert_exact"] &= got[0] == "ok" and same(got[1], m_invert(patch, src))
            ok["invert_round_trip"] &= got[0] == "ok" and outcome(round_trip, src, patch, got[1]) == ("ok", True)
            ok["inputs_untouched"] &= same(src, before[0]) and same(patch, before[1])
        return ok
    results = {}
    check(f"{p}/model/make_patch_exact", lambda: results.update(model()) or results["make_patch_exact"], 120)
    for aspect in ("invert_exact", "invert_round_trip", "inputs_untouched"):
        check(f"{p}/model/{aspect}", lambda aspect=aspect: results[aspect])
    if p != "diff":
        return

    check(f"{p}/make/object_order", lambda: make({"b": 1, "a": 1, "c": 1}, {"c": 2, "d": 1, "a": 2}) == [P("/a", 2), R("/b"), P("/c", 2), A("/d", 1)]
          and make({"10": 1, "9": 1, "B": 1}, {}) == [R("/10"), R("/9"), R("/B")])
    check(f"{p}/make/array_order", lambda: make([1, 2, 3, 4, 5], [9, 2]) == [R("/4"), R("/3"), R("/2"), P("/0", 9)] and make([1], [2, 3, 4]) == [P("/0", 2), A("/1", 3), A("/2", 4)]
          and make([], [1, 2]) == [A("/0", 1), A("/1", 2)] and make([1, 2], []) == [R("/1"), R("/0")])
    check(f"{p}/make/nested_arrays", lambda: make({"a": [[1, 2], [3]]}, {"a": [[1], [3, 4], 5]}) == [R("/a/0/1"), A("/a/1/1", 4), A("/a/2", 5)]
          and make([[{"x": 1}]], [[{"x": 2, "y": 0}]]) == [P("/0/0/x", 2), A("/0/0/y", 0)])
    check(f"{p}/make/type_changes", lambda: make({"a": {}}, {"a": []}) == [P("/a", [])] and make([], {}) == [P("", {})] and make({"a": None}, {"a": 0}) == [P("/a", 0)]
          and make({"a": "1"}, {"a": 1}) == [P("/a", 1)] and make({"a": [1]}, {"a": 1}) == [P("/a", 1)] and make({"a": False}, {"a": None}) == [P("/a", None)])
    check(f"{p}/make/json_equal", lambda: same(make([1, True, 0], [1.0, 1, False]), [P("/1", 1), P("/2", False)]) and same(make(True, 1), [P("", 1)]) and make(1, 1.0) == []
          and make({"a": [1, {"b": 2.0}]}, {"a": [1.0, {"b": 2}]}) == [] and same(make({"a": 0}, {"a": False}), [P("/a", False)])
          and make({"a": True, "b": [False]}, {"a": False, "b": [True]}) == [P("/a", False), P("/b/0", True)])
    check(f"{p}/make/equal_documents", lambda: make("a", "a") == [] and make([], []) == [] and make({"a": [1, {"b": None}]}, {"a": [1, {"b": None}]}) == [] and make(None, None) == [])
    check(f"{p}/make/empty_key", lambda: make({"": 1}, {"": 2}) == [P("/", 2)] and make({"a": {"": [1]}}, {"a": {"": [1, 2]}}) == [A("/a//1", 2)])

    def make_copies():
        dst = {"a": [1, {"b": [2]}], "c": {"d": [3]}}
        patch = make({"a": [1], "c": 0}, dst)
        ok = patch == [A("/a/1", {"b": [2]}), P("/c", {"d": [3]})]
        patch[0]["value"]["b"].append(9)
        patch[1]["value"]["d"].append(9)
        ok = ok and dst == {"a": [1, {"b": [2]}], "c": {"d": [3]}}
        patch = make({"a": [1], "c": 0}, dst)
        dst["a"][1]["b"].append(8)
        dst["c"]["d"].append(8)
        return ok and patch == [A("/a/1", {"b": [2]}), P("/c", {"d": [3]})]
    check(f"{p}/make/values_are_copies", make_copies)

    check(f"{p}/invert/remove_and_replace", lambda: invert([R("/a/0")], {"a": [1, 2]}) == [A("/a/0", 1)] and invert([P("", 5)], {"a": 1}) == [P("", {"a": 1})]
          and invert([P("/a/1", 0), R("/a/0")], {"a": [1, 2]}) == [A("/a/0", 1), P("/a/1", 2)])
    check(f"{p}/invert/copy", lambda: invert([C("/a", "/b")], {"a": [1]}) == [R("/b")] and invert([C("/a/0", "/a/-")], {"a": [1, 2]}) == [R("/a/2")]
          and invert([C("/a/1", "/a/0")], {"a": [1, 2]}) == [R("/a/0")])
    check(f"{p}/invert/add_into_arrays", lambda: invert([A("/a/1", 9)], {"a": [1, 2]}) == [R("/a/1")] and invert([A("/a/-", [0]), A("/a/2/-", 1)], {"a": [1, 2]}) == [R("/a/2/1"), R("/a/2")]
          and invert([A("/-", 1)], []) == [R("/0")])
    check(f"{p}/invert_dash_member/cases", lambda: invert([A("/-", 1)], {"x": 0}) == [R("/-")] and invert([A("/o/-", 1)], {"o": {}}) == [R("/o/-")]
          and invert([A("/o/-", 2)], {"o": {"-": 1}}) == [P("/o/-", 1)])
    check(f"{p}/invert/array_holding_index_strings", lambda: invert([A("/a/0", 9)], {"a": ["0", "1"]}) == [R("/a/0")] and invert([A("/a/-", 9)], {"a": ["-"]}) == [R("/a/1")]
          and invert([C("/a/0", "/a/1")], {"a": ["1", "0"]}) == [R("/a/1")] and invert([M("/b", "/a/0")], {"a": ["0"], "b": 1}) == [M("/a/0", "/b")])
    check(f"{p}/invert/add_over_member", lambda: invert([A("/a", 2), A("/b", 3)], {"a": {"x": 1}}) == [R("/b"), P("/a", {"x": 1})]
          and invert([A("/a", 1), A("/a", 2)], {}) == [P("/a", 1), R("/a")])
    check(f"{p}/invert/add_root_later", lambda: invert([A("/a", 1), A("", [0])], {}) == [P("", {"a": 1}), R("/a")])
    check(f"{p}/invert/move", lambda: invert([M("/a/0", "/a/-")], {"a": [1, 2, 3]}) == [M("/a/2", "/a/0")] and invert([M("/a", "/b")], {"a": 1}) == [M("/b", "/a")]
          and invert([M("/a/2", "/a/0")], {"a": [1, 2, 3]}) == [M("/a/0", "/a/2")] and invert([M("/a/0", "/b/-")], {"a": [1], "b": [2]}) == [M("/b/1", "/a/0")])
    check(f"{p}/invert/move_over_member", lambda: invert([M("/x/a", "/x/b")], {"x": {"a": 1, "b": {"c": 2}}}) == [M("/x/b", "/x/a"), A("/x/b", {"c": 2})]
          and invert([M("/a", "/b"), M("/b", "/c")], {"a": 1, "b": 2, "c": 3}) == [M("/c", "/b"), A("/c", 3), M("/b", "/a"), A("/b", 2)])
    check(f"{p}/invert_shifted_move/cases", lambda: invert([M("/0", "/1/k/-")], ["s", "t", {"k": []}]) == [M("/1/k/0", "/0")]
          and invert([M("/a/0", "/a/1/x")], {"a": ["s", "t", {}]}) == [M("/a/1/x", "/a/0")])
    check(f"{p}/invert/test_kept", lambda: invert([T("/a", 1), R("/a")], {"a": 1}) == [A("/a", 1), T("/a", 1)])

    def state_tracking():
        patch = [A("/l", []), A("/l/-", 1), A("/l/-", 2), P("/l/0", 5), R("/l/1")]
        inverse = invert(patch, {})
        return inverse == [A("/l/1", 2), P("/l/0", 1), R("/l/1"), R("/l/0"), R("/l")] and ap(ap({}, patch), inverse) == {}
    check(f"{p}/invert/later_operations_see_earlier", state_tracking)
    src = {"a": 1}
    check(f"{p}/invert/errors", lambda: fails(lambda: invert([A("/b", 1), T("/a", 2)], src), "test", 1) and fails(lambda: invert([R("")], src), "patch", 0)
          and fails(lambda: invert([A("/b", {}), M("/b", "/b/c")], src), "patch", 1) and fails(lambda: invert([R("/zz"), {"op": "nope", "path": "/a"}], src), "invalid", 1)
          and fails(lambda: invert([C("/zz", "/b")], src), "pointer", 0) and fails(lambda: invert([P("/a/0", 1)], src), "pointer", 0))

    def invert_copies():
        src = {"a": {"b": [1]}, "c": {"d": [2]}}
        patch = [P("/a", 0), A("/c", 1)]
        before = copy.deepcopy(src), copy.deepcopy(patch)
        inverse = invert(patch, src)
        ok = inverse == [P("/c", {"d": [2]}), P("/a", {"b": [1]})]
        inverse[0]["value"]["d"].append(9)
        inverse[1]["value"]["b"].append(9)
        return ok and (src, patch) == before
    check(f"{p}/invert/old_values_are_copies", invert_copies)


def merge_checks() -> None:
    p = "merge"
    merge, make, invert = J.merge, J.make_patch, J.invert_patch
    MISSING, Conflict = J.MISSING, J.Conflict

    def is_(base, ours, theirs, document, *conflicts) -> bool:
        res = merge(base, ours, theirs)
        return merge_is(res, document, [(path, *(MISS if v is MISSING else v for v in vs)) for path, *vs in conflicts])

    check(f"{p}/rules/json_equal_decides_change", lambda: same(merge({"a": 1}, {"a": True}, {"a": 1}).document, {"a": True}) and merge({"a": 1}, {"a": True}, {"a": 1}).clean
          and is_({"a": 1}, {"a": 1.0}, {"a": 2}, {"a": 2}) and same(merge({"a": 0}, {"a": 0}, {"a": False}).document, {"a": False})
          and is_({"a": 1}, {"a": True}, {"a": 2}, {"a": 1}, ("/a", 1, True, 2)))
    check(f"{p}/rules/equal_sides_take_ours", lambda: same(merge({"a": 0}, {"a": 2}, {"a": 2.0}).document, {"a": 2}) and same(merge(0, [1.0], [1]).document, [1.0]))
    check(f"{p}/rules/none_is_a_value", lambda: is_({}, {"a": None}, {}, {"a": None}) and is_({"a": None}, {}, {"a": None}, {}) and is_({"a": None}, {"a": None}, {}, {})
          and is_({"a": None}, {"a": 1}, {}, {"a": None}, ("/a", None, 1, MISSING)) and is_({}, {"a": None}, {"a": 0}, {}, ("/a", MISSING, None, 0)))
    check(f"{p}/rules/deletions", lambda: is_({"a": 1, "b": 2}, {"b": 2}, {"a": 1}, {}) and is_({"o": {"x": 1}}, {}, {}, {}) and is_({"o": {"x": 1, "y": 1}}, {"o": {"y": 1}}, {"o": {"x": 1}}, {"o": {}}))
    check(f"{p}/rules/delete_against_inner_change", lambda: is_({"o": {"x": 1, "y": 1}}, {}, {"o": {"x": 2, "y": 1}}, {"o": {"x": 1, "y": 1}}, ("/o", {"x": 1, "y": 1}, MISSING, {"x": 2, "y": 1})))
    check(f"{p}/rules/member_wise_deep", lambda: is_({"a": {"b": {"c": 1, "d": 1}, "e": 1}, "f": 1}, {"a": {"b": {"c": 2, "d": 1}, "e": 1}, "f": 1, "g": 1},
                                                     {"a": {"b": {"c": 1, "d": 3}}, "f": 1}, {"a": {"b": {"c": 2, "d": 3}}, "f": 1, "g": 1}))
    check(f"{p}/rules/root_values", lambda: is_(1, 1, 2, 2) and is_([1], [1], [2], [2]) and is_({"a": 1}, [1], [1], [1]) and is_({"a": 1}, {"a": 1}, 5, 5)
          and is_([1], [2], [3], [1], ("", [1], [2], [3])) and is_(None, 0, False, None, ("", None, 0, False)))
    check(f"{p}/rules/added_on_both_sides", lambda: is_({}, {"n": [1]}, {"n": [2]}, {}, ("/n", MISSING, [1], [2])) and is_({}, {"n": [1]}, {"n": [1.0]}, {"n": [1]})
          and is_({"o": {}}, {"o": {"n": {"x": 1}}}, {"o": {"n": {"x": 2}}}, {"o": {}}, ("/o/n", MISSING, {"x": 1}, {"x": 2})))
    check(f"{p}/rules/object_against_other_type", lambda: is_({"v": {"a": 1}}, {"v": {"a": 1, "b": 2}}, {"v": 5}, {"v": {"a": 1}}, ("/v", {"a": 1}, {"a": 1, "b": 2}, 5))
          and is_({"v": 5}, {"v": {"a": 1}}, {"v": {"b": 1}}, {"v": 5}, ("/v", 5, {"a": 1}, {"b": 1})))
    check(f"{p}/conflict/fields", lambda: (lambda c: (c.path, c.base, c.ours, c.theirs) == ("/a", 1, [2], {"x": 3}) and c == Conflict("/a", 1, [2], {"x": 3}) and c != Conflict("/a", 1, [2], {"x": 4}))(
        Conflict("/a", 1, [2], {"x": 3})) and merge({"a": 1}, {"a": 2}, {"a": 3}).conflicts[0] == Conflict("/a", 1, 2, 3))
    check(f"{p}/conflict/escaped_paths", lambda: [c.path for c in merge({"~": 1, "": 1, "a/b~c": {"x/": 1}}, {"~": 2, "": 2, "a/b~c": {"x/": 2}}, {"~": 3, "": 3, "a/b~c": {"x/": 3}}).conflicts]
          == ["/", "/a~1b~0c/x~1", "/~0"])
    check(f"{p}/conflict/order", lambda: [c.path for c in merge({"b": {"z": 1, "a": 1}, "a": 1, "c": 1, "B": 1}, {"b": {"z": 2, "a": 2}, "a": 2, "c": 2, "B": 2},
                                                                {"b": {"z": 3, "a": 3}, "a": 3, "c": 3, "B": 3}).conflicts] == ["/B", "/a", "/b/a", "/b/z", "/c"])
    check(f"{p}/conflict/missing_fields", lambda: (lambda c: c.base is MISSING and c.ours == 1 and c.theirs == 2)(merge({}, {"n": 1}, {"n": 2}).conflicts[0])
          and (lambda c: c.ours is MISSING and c.base == 1)(merge({"n": 1}, {}, {"n": 2}).conflicts[0]) and (lambda c: c.theirs is MISSING)(merge({"n": 1}, {"n": 2}, {}).conflicts[0]))
    check(f"{p}/result/clean_is_a_property", lambda: merge(1, 1, 1).clean is True and merge(1, 2, 3).clean is False and isinstance(merge(1, 2, 3).conflicts, list))
    check(f"{p}/result/missing_sentinel", lambda: MISSING is not None and repr(MISSING) == "MISSING" and not isinstance(MISSING, (str, dict, list, int, float))
          and is_({"a": "MISSING"}, {"a": "MISSING"}, {}, {}) and is_({}, {"a": "MISSING"}, {}, {"a": "MISSING"}))

    def no_sharing():
        a, b, c = {"k": {"x": [1]}}, {"k": {"x": [1]}}, {"k": {"x": [1]}}
        same_all = merge(a, b, c).document
        base, ours, theirs = {"a": [1], "b": {"y": [0]}, "c": [5]}, {"a": [2], "b": {"y": [0]}, "c": [5]}, {"a": [3], "b": {"y": [0, 1]}, "c": [5]}
        res = merge(base, ours, theirs)
        return (same_all == a and all(same_all["k"] is not d["k"] and same_all["k"]["x"] is not d["k"]["x"] for d in (a, b, c))
                and res.document == {"a": [1], "b": {"y": [0, 1]}, "c": [5]} and res.document["a"] is not base["a"]
                and res.document["b"]["y"] is not theirs["b"]["y"] and all(res.document["c"] is not d["c"] for d in (base, ours, theirs)))
    check(f"{p}/result/no_shared_structure", no_sharing)

    def inputs_untouched():
        docs = [{"a": [1], "b": {"x": 1, "y": [1]}, "c": 1}, {"a": [2], "b": {"x": 2, "y": [1]}}, {"a": [3], "b": {"x": 1, "y": [1, 2]}, "c": 2, "d": [0]}]
        before = copy.deepcopy(docs)
        res = merge(*docs)
        res.document["b"]["y"].append(9)
        return docs == before and len(res.conflicts) == 2
    check(f"{p}/result/inputs_untouched", inputs_untouched)

    check(f"{p}/escape/invert_dash", lambda: invert([A("/a~1b/-", 3)], {"a/b": [1]}) == [R("/a~1b/1")] and invert([C("/m~0n/0", "/m~0n/-")], {"m~n": [1, 2]}) == [R("/m~0n/2")]
          and invert([M("/x", "/~01/-")], {"x": 1, "~1": []}) == [M("/~01/0", "/x")])
    check(f"{p}/escape/make_patch_nested", lambda: make({"a/b": {"c~d": [1, 2]}}, {"a/b": {"c~d": [1, 5]}}) == [P("/a~1b/c~0d/1", 5)] and make({"~1": 1}, {"~1": 2}) == [P("/~01", 2)]
          and make({"/": {"~": 1}}, {"/": {}}) == [R("/~1/~0")] and make({}, {"a/b/c": 1, "~~": 2}) == [A("/a~1b~1c", 1), A("/~0~0", 2)])

    def model():
        ok = True
        for seed in range(400):
            rng = random.Random(3000 + seed)
            base = rdoc(rng, SPECIAL, top=rng.choice(["obj", "obj", "obj", "arr", "s"]))
            ours, theirs = perturb(rng, base, SPECIAL), perturb(rng, base, SPECIAL)
            before = copy.deepcopy((base, ours, theirs))
            ok &= merge_is(merge(base, ours, theirs), *merged(base, ours, theirs)) and same([base, ours, theirs], list(before))
        return ok
    check(f"{p}/model/merge_exact", model, 120)
    diff_checks(SPECIAL, p)


def sequences_checks() -> None:
    p = "sequences"
    ap, make, merge, MISSING = J.apply_patch, J.make_patch, J.merge, J.MISSING

    def lcs(src, dst):
        return make(src, dst, arrays="lcs")

    def d3(base, ours, theirs, document, *conflicts) -> bool:
        return merge_is(merge(base, ours, theirs, arrays="diff3"), document, [(path, *(MISS if v is MISSING else v for v in vs)) for path, *vs in conflicts])

    check(f"{p}/modes/other_values", lambda: all(raises(ValueError, lambda v=v: make([1], [2], arrays=v)) for v in ("LCS", "diff3", "atomic", "", None, 1, "Index"))
          and all(raises(ValueError, lambda v=v: merge([1], [2], [3], arrays=v)) for v in ("lcs", "index", "DIFF3", "", None, 1, "Atomic")))
    check(f"{p}/modes/checked_without_arrays", lambda: raises(ValueError, lambda: make(1, 1, arrays="bogus")) and raises(ValueError, lambda: make({"a": 1}, {"a": 2}, arrays="bogus"))
          and raises(ValueError, lambda: merge(1, 1, 1, arrays="bogus")) and raises(ValueError, lambda: merge({"a": 1}, {"a": 2}, {"a": 1}, arrays="bogus")))
    check(f"{p}/modes/named_defaults", lambda: make([1, 2, 3], [0, 1, 2, 3], arrays="index") == make([1, 2, 3], [0, 1, 2, 3]) == [P("/0", 0), P("/1", 1), P("/2", 2), A("/3", 3)]
          and merge_is(merge([1, 2], [1, 2, 3], [0, 1, 2], arrays="atomic"), [1, 2], [("", [1, 2], [1, 2, 3], [0, 1, 2])]))
    check(f"{p}/modes/all_unchanged", lambda: J.__all__ == ["MISSING", "Conflict", "MergeResult", "PatchError", "apply_patch", "invert_patch", "json_equal", "make_patch", "merge"])

    check(f"{p}/lcs/example", lambda: lcs(["a", "b", "c", "d"], ["c", "z"]) == [R("/1"), R("/0"), P("/1", "z")])
    check(f"{p}/lcs/single_edits", lambda: lcs(["a", "b", "c"], ["z", "a", "b", "c"]) == [A("/0", "z")] and lcs(["a", "b", "c"], ["a", "c"]) == [R("/1")]
          and lcs(["a", "b"], ["a", "b", "c", "d"]) == [A("/2", "c"), A("/3", "d")] and lcs(["a", "b", "c"], ["a", "x", "c"]) == [P("/1", "x")] and lcs(["a"], ["a"]) == [])
    check(f"{p}/lcs/position_after_removals", lambda: lcs(["a", "b", "c", "d", "e"], ["c", "x", "e"]) == [R("/1"), R("/0"), P("/1", "x")]
          and lcs(["p", "a", "q", "r", "b", "s", "c"], ["a", "b", "t", "c"]) == [R("/3"), R("/2"), R("/0"), P("/2", "t")]
          and lcs(["r", "p", "x", "y", "z", "q"], ["p", "X", "Y", "Z", "q"]) == [R("/0"), P("/1", "X"), P("/2", "Y"), P("/3", "Z")]
          and lcs(["r", "s", "p", "x", "y", "z", "w", "q", "t"], ["p", "X", "Y", "Z", "W", "q"]) == [R("/8"), R("/1"), R("/0"), P("/1", "X"), P("/2", "Y"), P("/3", "Z"), P("/4", "W")])
    check(f"{p}/lcs/phase_order", lambda: lcs(["a", "b", "c"], ["x", "y", "a", "q", "c", "z"]) == [P("/1", "q"), A("/0", "x"), A("/1", "y"), A("/5", "z")]
          and lcs(["a", "p", "b", "q", "r", "c"], ["a", "b", "c"]) == [R("/4"), R("/3"), R("/1")]
          and lcs(["a", "p", "b", "c"], ["a", "b", "u", "v", "c", "w"]) == [R("/1"), A("/2", "u"), A("/3", "v"), A("/5", "w")])
    check(f"{p}/lcs/unequal_gap_is_remove_and_add", lambda: lcs(["a", "x", "y", "b"], ["a", "z", "b"]) == [R("/2"), R("/1"), A("/1", "z")]
          and lcs([], ["a"]) == [A("/0", "a")] and lcs(["a", "b"], []) == [R("/1"), R("/0")])
    check(f"{p}/lcs/equal_gap_recurses", lambda: lcs([{"id": 1, "v": 1}, {"id": 2, "v": 1}], [{"id": 1, "v": 2}, {"id": 2, "v": 1}]) == [P("/0/v", 2)]
          and lcs(["s", {"a": 1}, {"b": 1}, "e"], ["s", {"a": 1, "c": 0}, {"b": 2}, "e"]) == [A("/1/c", 0), P("/2/b", 2)])
    check(f"{p}/lcs/nested_arrays", lambda: lcs({"m": [[1, 2, 3], "k"]}, {"m": [[2, 3], "k"]}) == [R("/m/0/0")] and make({"m": [[1, 2, 3], "k"]}, {"m": [[2, 3], "k"]}) == [R("/m/0/2"), P("/m/0/0", 2), P("/m/0/1", 3)]
          and lcs([["a", "b"], "x", ["c"]], ["x", ["c", "d"]]) == [R("/0"), A("/1/1", "d")])
    check(f"{p}/lcs/inside_objects", lambda: lcs({"o": {"l": ["a", "b", "c"], "n": 1}, "z": [1, 2]}, {"o": {"l": ["b", "c"], "n": 2}, "z": [0, 1, 2]}) == [R("/o/l/0"), P("/o/n", 2), A("/z/0", 0)])
    check(f"{p}/lcs/json_equal_pairs", lambda: lcs([1, "a"], [1.0, "a"]) == [] and same(lcs([True], [1]), [P("/0", 1)]) and lcs([{"a": 1}, "x"], [{"a": 1.0}]) == [R("/1")]
          and same(lcs([0, "k", 1], [False, "k", 1.0]), [P("/0", False)]))
    check(f"{p}/lcs/container_elements", lambda: lcs([{"a": [1]}, {"b": 2}, [3]], [{"b": 2}, [3]]) == [R("/0")] and lcs([[1], [2], {"a": {}}], [[2], {"a": {}}, None]) == [R("/0"), A("/2", None)])
    check(f"{p}/lcs/escaped_paths", lambda: lcs({"a/b": ["x", "y"], "m~n": [[1, 2]]}, {"a/b": ["y"], "m~n": [[2]]}) == [R("/a~1b/0"), R("/m~0n/0/0")])
    check(f"{p}/lcs/other_values_as_before", lambda: lcs({"a": 1, "b": [1]}, {"a": 2, "c": [1]}) == [P("/a", 2), R("/b"), A("/c", [1])] and lcs([1], {"0": 1}) == [P("", {"0": 1})] and lcs(1, 1.0) == [])

    def lcs_copies():
        dst = ["a", {"n": [1]}, "b", [2]]
        patch = lcs(["a", "b"], dst)
        ok = patch == [A("/1", {"n": [1]}), A("/3", [2])]
        patch[0]["value"]["n"].append(9)
        patch[1]["value"].append(9)
        return ok and dst == ["a", {"n": [1]}, "b", [2]]
    check(f"{p}/lcs/values_are_copies", lcs_copies)

    def lcs_model():
        ok, n, seed = {"exact": True, "round_trip": True}, 0, 0
        while n < 200 and seed < 4000:
            rng = random.Random(5000 + seed)
            seed += 1
            counter = [0]
            arr = []
            for _ in range(rng.randint(0, 9)):
                counter[0] += 1
                arr.append(element(rng, counter[0]))
            src = arr if rng.random() < 0.6 else {"l": arr, "o": {"m": [1, 2, 3], "x": 0}}
            dst = edited(rng, arr, counter, "v") if src is arr else {"l": edited(rng, arr, counter, "v"), "o": {"m": rng.choice([[1, 2, 3], [2, 3], [1, 2, 3, 4], [0, 1, 3]]), "x": rng.choice([0, 1])}}
            try:
                want = m_diff(src, dst, [], [], "lcs")
            except Ambiguous:
                continue
            n += 1
            before = copy.deepcopy((src, dst))
            got = lcs(src, dst)
            ok["exact"] &= same(got, want) and same([src, dst], list(before))
            ok["round_trip"] &= m_equal(ap(src, got), dst)
        for seed in range(150):
            rng = random.Random(7000 + seed)
            src, dst = rdoc(rng, PLAIN), rdoc(rng, PLAIN)
            if rng.random() < 0.6:
                dst = perturb(rng, src, PLAIN)
            got = lcs(src, dst)
            ok["round_trip"] &= m_equal(ap(src, got), dst) and {op["op"] for op in got} <= {"add", "remove", "replace"}
        return ok
    results = {}
    check(f"{p}/model/lcs_exact", lambda: results.update(lcs_model()) or results["exact"], 120)
    check(f"{p}/model/lcs_round_trip", lambda: results["round_trip"])

    check(f"{p}/diff3/example", lambda: d3(["a", "b"], ["a", "x", "b"], ["a", "y", "b", "c"], ["a", "b", "c"], ("/1", [], ["x"], ["y"])))
    check(f"{p}/diff3/separate_edits", lambda: d3([1, 2, 3, 4, 5], [1, 20, 3, 4, 5], [1, 2, 3, 4, 50], [1, 20, 3, 4, 50])
          and d3(["a", "b", "c"], ["x", "a", "b", "c"], ["a", "b", "c", "y"], ["x", "a", "b", "c", "y"]) and d3(["a", "b", "c"], ["a", "c"], ["a", "b", "c", "d"], ["a", "c", "d"])
          and d3(["a", "b", "c", "d"], ["b", "c", "d"], ["a", "b", "c"], ["b", "c"]))
    check(f"{p}/diff3/same_edit_on_both_sides", lambda: d3(["a", "b"], ["a", "x", "b", "y"], ["a", "x", "b"], ["a", "x", "b", "y"]) and d3(["a", "b", "c"], ["a", "c", "d"], ["a", "c"], ["a", "c", "d"])
          and d3(["a", "b", "c"], ["a", "B", "c", "d"], ["a", "B", "c"], ["a", "B", "c", "d"]))
    check(f"{p}/diff3/element_wise", lambda: d3([{"id": 1, "a": 1, "b": 1}], [{"id": 1, "a": 2, "b": 1}], [{"id": 1, "a": 1, "b": 2}], [{"id": 1, "a": 2, "b": 2}])
          and d3(["s", {"a": 1}, {"b": 1}, "e"], ["s", {"a": 2}, {"b": 1}, "e", "f"], ["s", {"a": 1}, {"b": 1, "c": 1}, "e"], ["s", {"a": 2}, {"b": 1, "c": 1}, "e", "f"]))
    check(f"{p}/diff3/element_conflict_path", lambda: d3(["s", {"k": 1}, "e"], ["s", {"k": 2}, "e"], ["s", {"k": 3}, "e"], ["s", {"k": 1}, "e"], ("/1/k", 1, 2, 3))
          and d3({"cfg": ["s", "t", {"k": 1}]}, {"cfg": ["s", "t", {"k": 2}]}, {"cfg": ["s", "t", {"k": 3}]}, {"cfg": ["s", "t", {"k": 1}]}, ("/cfg/2/k", 1, 2, 3))
          and d3(["s", 1, "e"], ["s", 2, "e"], ["s", 3, "e"], ["s", 1, "e"], ("/1", 1, 2, 3)))
    check(f"{p}/diff3/gap_conflict", lambda: d3(["a", "b", "c"], ["a", "x", "y", "c"], ["a", "z", "c"], ["a", "b", "c"], ("/1", ["b"], ["x", "y"], ["z"]))
          and d3(["a", "b", "c"], ["a", "c"], ["a", "z", "c"], ["a", "b", "c"], ("/1", ["b"], [], ["z"])))
    check(f"{p}/diff3/conflict_index_is_in_base", lambda: d3(["a", "b", "c", "d"], ["x", "a", "b", "P", "Q", "d"], ["a", "b", "R", "S", "T", "d"], ["x", "a", "b", "c", "d"], ("/2", ["c"], ["P", "Q"], ["R", "S", "T"]))
          and d3({"l": ["a", "b"]}, {"l": ["n", "m", "a", "b", "x"]}, {"l": ["a", "b", "y", "z"]}, {"l": ["n", "m", "a", "b"]}, ("/l/2", [], ["x"], ["y", "z"])))
    check(f"{p}/diff3/conflict_order", lambda: d3(["a", "b", "c", {"k": 1}, "d", "e"], ["a", "x", "c", {"k": 2}, "d", "e", "p"], ["a", "y", "z", "c", {"k": 3}, "d", "e", "q", "r"],
                                                  ["a", "b", "c", {"k": 1}, "d", "e"], ("/1", ["b"], ["x"], ["y", "z"]), ("/3/k", 1, 2, 3), ("/6", [], ["p"], ["q", "r"])))
    check(f"{p}/diff3/nested_arrays", lambda: d3([[1, 2, 3]], [[0, 1, 2, 3]], [[1, 2, 3, 4]], [[0, 1, 2, 3, 4]])
          and d3({"m": [["a", "b"], "k"]}, {"m": [["a", "x", "b"], "k"]}, {"m": [["a", "y", "b"], "k", "j"]}, {"m": [["a", "b"], "k", "j"]}, ("/m/0/1", [], ["x"], ["y"])))
    check(f"{p}/diff3/mixed_gap", lambda: d3([{"a": 1}, {"b": 1}], [{"a": 2}, {"b": 2}], [{"a": 3}, {"b": 1, "c": 1}], [{"a": 1}, {"b": 2, "c": 1}], ("/0/a", 1, 2, 3)))
    check(f"{p}/diff3/json_equal", lambda: d3([1, "a"], [1.0, "a", "b"], ["z", 1, "a"], ["z", 1, "a", "b"]) and d3([True, "a"], [1, "a"], [True, "a", "b"], [1, "a", "b"]))
    check(f"{p}/diff3/not_all_arrays", lambda: d3({"v": [1]}, {"v": [1, 2]}, {"v": {"a": 1}}, {"v": [1]}, ("/v", [1], [1, 2], {"a": 1})) and d3({}, {"v": [1]}, {"v": [2]}, {}, ("/v", MISSING, [1], [2])))

    def d3_model():
        ok, n, seed = True, 0, 0
        while n < 250 and seed < 6000:
            rng = random.Random(9000 + seed)
            seed += 1
            counter = [0]
            arr = []
            for _ in range(rng.randint(0, 9)):
                counter[0] += 1
                arr.append(element(rng, counter[0]))
            sides = [edited(rng, arr, c, m) for c, m in (([100], "v"), ([200], "w"))]
            base, ours, theirs = (arr, *sides) if rng.random() < 0.6 else ({"l": arr, "x": 0}, {"l": sides[0], "x": rng.choice([0, 1])}, {"l": sides[1], "x": rng.choice([0, 2])})
            try:
                want = merged(base, ours, theirs, "diff3")
            except Ambiguous:
                continue
            n += 1
            before = copy.deepcopy((base, ours, theirs))
            ok &= merge_is(merge(base, ours, theirs, arrays="diff3"), *want) and same([base, ours, theirs], list(before))
        return ok
    check(f"{p}/model/diff3_exact", d3_model, 120)

    def defaults_model():
        ok = True
        for seed in range(150):
            rng = random.Random(11000 + seed)
            base = rdoc(rng, PLAIN, top=rng.choice(["obj", "arr"]))
            ours, theirs = perturb(rng, base, PLAIN), perturb(rng, base, PLAIN)
            ok &= merge_is(merge(base, ours, theirs), *merged(base, ours, theirs)) and merge_is(merge(base, ours, theirs, arrays="atomic"), *merged(base, ours, theirs))
            ok &= same(make(base, ours), m_diff(base, ours, [], [])) and same(make(base, theirs, arrays="index"), m_diff(base, theirs, [], []))
        return ok
    check(f"{p}/model/defaults_unchanged", defaults_model, 120)

    def fast_patch():
        src, dst = [f"s{i}" for i in range(400)], [f"d{i}" for i in range(400)]
        patch = lcs(src, dst)
        mixed = [x for i in range(300) for x in ((f"s{i}", f"n{i}") if i % 7 == 0 else (f"s{i}",))]
        return ap(src, patch) == dst and ap(src[:300], lcs(src[:300], mixed)) == mixed
    check(f"{p}/speed/patch_of_long_arrays", fast_patch, 4)

    base = [{"id": i, "v": 0} for i in range(300)]
    ours = [({**e, "v": 1} if e["id"] % 10 == 0 else e) for e in base if e["id"] % 13 != 5]
    theirs = [x for e in base for x in ((e, {"id": 1000 + e["id"], "v": 0}) if e["id"] % 17 == 3 else (e,))]
    want = merged(base, ours, theirs, "diff3")      # the model's answer, computed outside the time limit
    check(f"{p}/speed/merge_of_long_arrays", lambda: merge_is(merge(base, ours, theirs, arrays="diff3"), *want), 4)


def main() -> None:
    global J, E, PTR
    workspace, step = sys.argv[1], sys.argv[2]
    sys.path.insert(0, workspace)
    signal.signal(signal.SIGALRM, _alarm)
    error = None
    try:
        import jpatch
        import jpatch.errors
        import jpatch.pointer
        J, E, PTR = jpatch, jpatch.errors, jpatch.pointer
    except BaseException as exc:  # noqa: BLE001
        error = f"{type(exc).__name__}: {exc}"
    if error is None:
        try:
            apply_checks()
            if STEPS.index(step) >= 1:
                diff_checks(PLAIN)
            if STEPS.index(step) >= 2:
                merge_checks()
            if STEPS.index(step) >= 3:
                sequences_checks()
        except BaseException as exc:  # noqa: BLE001
            error = f"{type(exc).__name__}: {exc}"
    print(json.dumps({"checks": CHECKS, "notes": NOTES, "error": error}))


if __name__ == "__main__":
    main()
