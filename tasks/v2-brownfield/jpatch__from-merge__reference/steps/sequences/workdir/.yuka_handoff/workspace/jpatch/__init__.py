"""JSON Patch (RFC 6902) on plain Python JSON values."""

from .compare import json_equal
from .diff import invert_patch, make_patch
from .errors import PatchError
from .merge import MISSING, Conflict, MergeResult, merge
from .ops import apply_patch

__all__ = [
    "MISSING",
    "Conflict",
    "MergeResult",
    "PatchError",
    "apply_patch",
    "invert_patch",
    "json_equal",
    "make_patch",
    "merge",
]
