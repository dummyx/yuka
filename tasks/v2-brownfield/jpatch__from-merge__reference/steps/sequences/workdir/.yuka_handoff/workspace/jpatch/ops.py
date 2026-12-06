"""Applying JSON Patch documents. Public API of the package."""

from __future__ import annotations

import copy

from .compare import json_equal
from .errors import InvalidPatch, PatchError, PointerError, TestFailed
from .pointer import array_index, parse_pointer, resolve

# operation -> required members besides "op"
OPERATIONS = {
    "add": ("path", "value"),
    "remove": ("path",),
    "replace": ("path", "value"),
    "move": ("from", "path"),
    "copy": ("from", "path"),
    "test": ("path", "value"),
}


def validate_patch(patch) -> list[dict]:
    """Structural validation of a whole patch, before anything is applied."""
    if not isinstance(patch, list):
        raise InvalidPatch("a patch is a list of operations")
    for index, op in enumerate(patch):
        if not isinstance(op, dict):
            raise InvalidPatch("an operation is an object", index=index)
        kind = op.get("op")
        if not isinstance(kind, str) or kind not in OPERATIONS:
            raise InvalidPatch(f"unknown op {kind!r}", index=index)
        for member in OPERATIONS[kind]:
            if member not in op:
                raise InvalidPatch(f"{kind!r} requires {member!r}", index=index)
            if member in ("path", "from") and not isinstance(op[member], str):
                raise InvalidPatch(f"{member!r} must be a string", index=index)
    return patch


def _parent(doc, tokens):
    return resolve(doc, tokens[:-1]), tokens[-1]


def _add(doc, tokens, value):
    if not tokens:
        return value
    parent, last = _parent(doc, tokens)
    if isinstance(parent, dict):
        parent[last] = value
    elif isinstance(parent, list):
        parent.insert(array_index(last, len(parent), allow_end=True), value)
    else:
        raise PointerError(f"cannot add into {type(parent).__name__}")
    return doc


def _remove(doc, tokens):
    if not tokens:
        raise PatchError("cannot remove the document root")
    parent, last = _parent(doc, tokens)
    if isinstance(parent, dict):
        if last not in parent:
            raise PointerError(f"no member {last!r}")
        del parent[last]
    elif isinstance(parent, list):
        del parent[array_index(last, len(parent))]
    else:
        raise PointerError(f"cannot remove from {type(parent).__name__}")
    return doc


def _replace(doc, tokens, value):
    if not tokens:
        return value
    parent, last = _parent(doc, tokens)
    if isinstance(parent, dict):
        if last not in parent:
            raise PointerError(f"no member {last!r}")
        parent[last] = value
    elif isinstance(parent, list):
        parent[array_index(last, len(parent))] = value
    else:
        raise PointerError(f"cannot replace inside {type(parent).__name__}")
    return doc


def apply_operation(doc, op: dict):
    """Apply one validated operation to ``doc`` in place; return the (possibly new) root."""
    kind = op["op"]
    path = parse_pointer(op["path"])
    if kind == "add":
        return _add(doc, path, copy.deepcopy(op["value"]))
    if kind == "remove":
        return _remove(doc, path)
    if kind == "replace":
        return _replace(doc, path, copy.deepcopy(op["value"]))
    if kind == "test":
        if not json_equal(resolve(doc, path), op["value"]):
            raise TestFailed(f"test failed at {op['path']!r}")
        return doc
    source = parse_pointer(op["from"])
    value = resolve(doc, source)
    if kind == "copy":
        return _add(doc, path, copy.deepcopy(value))
    if source == path:
        return doc
    if path[: len(source)] == source:
        raise PatchError(f"cannot move {op['from']!r} into its own child {op['path']!r}")
    doc = _remove(doc, source)
    return _add(doc, path, value)


def apply_patch(doc, patch: list[dict]):
    """Return a new document with ``patch`` applied to ``doc``. See README.md.

    The input document and the patch are never modified and share no structure with the
    result. Any failure leaves the caller's document untouched and carries ``index``.
    """
    ops = validate_patch(patch)
    work = copy.deepcopy(doc)
    for index, op in enumerate(ops):
        try:
            work = apply_operation(work, op)
        except PatchError as exc:
            if exc.index is None:
                exc.index = index
            raise
    return work
