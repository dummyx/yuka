"""Three-way merge of JSON documents with conflict records."""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import Any

from .compare import json_equal
from .pointer import format_pointer
from .sequence import lcs_pairs


class _Missing:
    """Marker for an object member that does not exist on one side of a merge."""

    __slots__ = ()

    def __repr__(self) -> str:
        return "MISSING"


MISSING = _Missing()


@dataclass(frozen=True)
class Conflict:
    """Both sides changed ``path`` differently. Absent members are ``MISSING``."""

    path: str
    base: Any
    ours: Any
    theirs: Any


@dataclass
class MergeResult:
    document: Any
    conflicts: list[Conflict] = field(default_factory=list)

    @property
    def clean(self) -> bool:
        return not self.conflicts


def _same(a, b) -> bool:
    if a is MISSING or b is MISSING:
        return a is b
    return json_equal(a, b)


ARRAY_MODES = ("atomic", "diff3")


def _merge(base, ours, theirs, tokens: list[str], conflicts: list[Conflict], arrays: str):
    if _same(ours, theirs):
        return ours
    if _same(base, ours):
        return theirs
    if _same(base, theirs):
        return ours
    if isinstance(base, dict) and isinstance(ours, dict) and isinstance(theirs, dict):
        out = {}
        for key in sorted(set(base) | set(ours) | set(theirs)):
            merged = _merge(
                base.get(key, MISSING), ours.get(key, MISSING), theirs.get(key, MISSING), tokens + [key], conflicts, arrays
            )
            if merged is not MISSING:
                out[key] = merged
        return out
    if arrays == "diff3" and isinstance(base, list) and isinstance(ours, list) and isinstance(theirs, list):
        return _merge_arrays(base, ours, theirs, tokens, conflicts, arrays)
    conflicts.append(Conflict(format_pointer(tokens), base, ours, theirs))
    return base


def _merge_arrays(base: list, ours: list, theirs: list, tokens: list[str], conflicts: list[Conflict], arrays: str) -> list:
    """Sequence merge: base elements paired on both sides are kept, the gaps between them merged."""
    in_ours = dict(lcs_pairs(base, ours))
    in_theirs = dict(lcs_pairs(base, theirs))
    stable = [i for i in range(len(base)) if i in in_ours and i in in_theirs]
    out: list = []
    b0 = o0 = t0 = 0
    for i in stable:
        o1, t1 = in_ours[i], in_theirs[i]
        out.extend(_merge_gap(base[b0:i], ours[o0:o1], theirs[t0:t1], tokens, b0, conflicts, arrays))
        out.append(ours[o1])
        b0, o0, t0 = i + 1, o1 + 1, t1 + 1
    out.extend(_merge_gap(base[b0:], ours[o0:], theirs[t0:], tokens, b0, conflicts, arrays))
    return out


def _merge_gap(base: list, ours: list, theirs: list, tokens: list[str], start: int, conflicts: list[Conflict], arrays: str) -> list:
    """One gap; ``start`` is the index in the base array at which it begins."""
    if json_equal(ours, theirs):
        return ours
    if json_equal(base, ours):
        return theirs
    if json_equal(base, theirs):
        return ours
    if len(base) == len(ours) == len(theirs):
        return [
            _merge(base[k], ours[k], theirs[k], tokens + [str(start + k)], conflicts, arrays) for k in range(len(base))
        ]
    conflicts.append(Conflict(format_pointer(tokens + [str(start)]), base, ours, theirs))
    return base


def merge(base, ours, theirs, arrays: str = "atomic") -> MergeResult:
    """Merge two edits of ``base``. See README.md for the rules.

    With ``arrays="atomic"`` two different edits of one array conflict as a whole; with
    ``arrays="diff3"`` arrays are merged as sequences.
    """
    if arrays not in ARRAY_MODES:
        raise ValueError(f"arrays must be one of {ARRAY_MODES}, not {arrays!r}")
    conflicts: list[Conflict] = []
    document = _merge(copy.deepcopy(base), copy.deepcopy(ours), copy.deepcopy(theirs), [], conflicts, arrays)
    return MergeResult(document, conflicts)
