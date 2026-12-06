"""Exception hierarchy for the jpatch package."""


class PatchError(Exception):
    """Base class for all jpatch errors.

    ``index`` is the position of the failing operation in the patch, or ``None`` when the
    error is not tied to one operation.
    """

    def __init__(self, message: str = "", index: int | None = None) -> None:
        super().__init__(message)
        self.index = index


class PointerError(PatchError):
    """A malformed JSON Pointer, or one that does not refer to an existing location."""


class InvalidPatch(PatchError):
    """The patch document itself is malformed (not a list, unknown op, missing member...)."""


class TestFailed(PatchError):
    """A ``test`` operation found a different value."""
