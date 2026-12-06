"""Generating patches: ``make_patch`` (src -> dst) and ``invert_patch`` (undo)."""

from __future__ import annotations

import copy

from .compare import json_equal
from .errors import PatchError
from .ops import apply_operation, validate_patch
from .pointer import format_pointer, parse_pointer, resolve


def make_patch(src, dst) -> list[dict]:
    """A patch that turns ``src`` into ``dst`` using add/remove/replace only. See README.md."""
    out: list[dict] = []
    _diff(src, dst, [], out)
    return out


def _diff(src, dst, tokens: list[str], out: list[dict]) -> None:
    # Paths are built from token lists so that keys containing '/' or '~' are escaped.
    if isinstance(src, dict) and isinstance(dst, dict):
        for key in sorted(set(src) | set(dst)):
            child = format_pointer(tokens + [key])
            if key not in dst:
                out.append({"op": "remove", "path": child})
            elif key not in src:
                out.append({"op": "add", "path": child, "value": copy.deepcopy(dst[key])})
            else:
                _diff(src[key], dst[key], tokens + [key], out)
    elif isinstance(src, list) and isinstance(dst, list):
        common = min(len(src), len(dst))
        for i in range(len(src) - 1, common - 1, -1):
            out.append({"op": "remove", "path": format_pointer(tokens + [str(i)])})
        for i in range(common):
            _diff(src[i], dst[i], tokens + [str(i)], out)
        for i in range(common, len(dst)):
            out.append({"op": "add", "path": format_pointer(tokens + [str(i)]), "value": copy.deepcopy(dst[i])})
    elif not json_equal(src, dst):
        out.append({"op": "replace", "path": format_pointer(tokens), "value": copy.deepcopy(dst)})


_NOTHING = object()


def _invert_one(work, op: dict) -> tuple[list[dict], object]:
    """Inverse operations for ``op`` (in undo order) and the document after applying ``op``."""
    kind = op["op"]
    tokens = parse_pointer(op["path"])
    if kind == "test":
        return [dict(op)], apply_operation(work, op)
    if kind == "remove":
        old = copy.deepcopy(resolve(work, tokens))
        return [{"op": "add", "path": op["path"], "value": old}], apply_operation(work, op)
    if kind == "replace":
        old = copy.deepcopy(resolve(work, tokens))
        return [{"op": "replace", "path": op["path"], "value": old}], apply_operation(work, op)
    # add / copy / move: the target may overwrite an object member (or the root), or be '-' in an array.
    # `before` is the document the target is looked up in: for a move, the one without `from`.
    before = copy.deepcopy(work)
    new_work = apply_operation(work, op)  # raises what apply_patch raises
    if kind == "move" and op["from"] != op["path"]:
        before = apply_operation(before, {"op": "remove", "path": op["from"]})
    overwritten = _NOTHING
    if not tokens:
        overwritten = before
    else:
        parent = resolve(before, tokens[:-1])
        if isinstance(parent, dict):
            if tokens[-1] in parent:
                overwritten = parent[tokens[-1]]
        elif tokens[-1] == "-":
            tokens = tokens[:-1] + [str(len(parent))]
    target = format_pointer(tokens)
    if kind == "move":
        undo = [{"op": "move", "from": target, "path": op["from"]}]
        if overwritten is not _NOTHING:
            undo.append({"op": "add", "path": target, "value": overwritten})
        return undo, new_work
    if overwritten is not _NOTHING:
        return [{"op": "replace", "path": target, "value": overwritten}], new_work
    return [{"op": "remove", "path": target}], new_work


def invert_patch(patch: list[dict], src) -> list[dict]:
    """A patch that undoes ``patch`` once it has been applied to ``src``."""
    ops = validate_patch(patch)
    work = copy.deepcopy(src)
    inverse: list[dict] = []
    for index, op in enumerate(ops):
        try:
            undo, work = _invert_one(work, op)
        except PatchError as exc:
            if exc.index is None:
                exc.index = index
            raise
        inverse.extend(reversed(undo))  # the whole list is reversed below
    inverse.reverse()
    return inverse
