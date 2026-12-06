"""JSON Patch (RFC 6902) on plain Python JSON values."""

from .compare import json_equal
from .errors import PatchError
from .ops import apply_patch

__all__ = ["PatchError", "apply_patch", "json_equal"]
