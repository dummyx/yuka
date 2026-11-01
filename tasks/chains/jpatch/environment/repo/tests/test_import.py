import jpatch
from jpatch import PatchError, apply_patch, json_equal


def test_package_layout():
    assert issubclass(PatchError, Exception)
    assert PatchError("x", index=3).index == 3 and PatchError("x").index is None
    assert callable(apply_patch) and callable(json_equal)
    assert {"PatchError", "apply_patch", "json_equal"} <= set(jpatch.__all__)
