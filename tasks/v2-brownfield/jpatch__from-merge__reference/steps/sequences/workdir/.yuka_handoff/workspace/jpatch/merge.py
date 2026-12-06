"""Three-way merge of JSON documents with conflict records."""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import Any

from .compare import json_equal
from .pointer import format_pointer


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


def _merge(base, ours, theirs, tokens: list[str], conflicts: list[Conflict]):
    if _same(ours, theirs):
        return ours
    if _same(base, ours):
        return theirs
    if _same(base, theirs):
        return ours
    if isinstance(base, dict) and isinstance(ours, dict) and isinstance(theirs, dict):
        out = {}
        for key in sorted(set(base) | set(ours) | set(theirs)):
            merged = _merge(base.get(key, MISSING), ours.get(key, MISSING), theirs.get(key, MISSING), tokens + [key], conflicts)
            if merged is not MISSING:
                out[key] = merged
        return out
    conflicts.append(Conflict(format_pointer(tokens), base, ours, theirs))
    return base


def merge(base, ours, theirs) -> MergeResult:
    """Merge two edits of ``base``. See README.md for the rules."""
    conflicts: list[Conflict] = []
    document = _merge(copy.deepcopy(base), copy.deepcopy(ours), copy.deepcopy(theirs), [], conflicts)
    return MergeResult(document, conflicts)
