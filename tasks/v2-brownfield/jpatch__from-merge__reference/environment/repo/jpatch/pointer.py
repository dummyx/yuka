"""JSON Pointer (RFC 6901): ``""`` is the whole document, ``/a/0/b~1c`` walks into it."""

from __future__ import annotations


def parse_pointer(pointer: str) -> list[str]:
    """Split a pointer into unescaped reference tokens."""
    raise NotImplementedError


def format_pointer(tokens: list[str]) -> str:
    """Inverse of :func:`parse_pointer`."""
    raise NotImplementedError


def resolve(doc, pointer):
    """Return the value a pointer (text or token list) refers to in ``doc``."""
    raise NotImplementedError
