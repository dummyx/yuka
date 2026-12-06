"""Exceptions raised by the gridcalc API."""


class InvalidReference(ValueError):
    """A cell reference such as ``"A0"`` or ``"AAA1"`` that does not name a cell."""


class FormulaSyntaxError(ValueError):
    """A formula that cannot be parsed."""
