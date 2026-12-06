"""JSON Pointer (RFC 6901): ``""`` is the whole document, ``/a/0/b~1c`` walks into it."""

from __future__ import annotations

from .errors import PointerError


def escape(token: str) -> str:
    return token.replace("~", "~0").replace("/", "~1")


def unescape(token: str) -> str:
    out: list[str] = []
    i = 0
    while i < len(token):
        ch = token[i]
        if ch == "~":
            code = token[i + 1] if i + 1 < len(token) else ""
            if code == "0":
                out.append("~")
            elif code == "1":
                out.append("/")
            else:
                raise PointerError(f"invalid escape sequence in {token!r}")
            i += 2
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def parse_pointer(pointer: str) -> list[str]:
    """Split a pointer into unescaped reference tokens."""
    if not isinstance(pointer, str):
        raise PointerError(f"pointer must be a str, not {type(pointer).__name__}")
    if pointer == "":
        return []
    if not pointer.startswith("/"):
        raise PointerError(f"pointer must start with '/': {pointer!r}")
    return [unescape(token) for token in pointer.split("/")[1:]]


def format_pointer(tokens: list[str]) -> str:
    """Inverse of :func:`parse_pointer`."""
    return "".join("/" + escape(token) for token in tokens)


def array_index(token: str, length: int, *, allow_end: bool = False) -> int:
    """Validate an array reference token: digits without leading zeros, or ``-`` for the end."""
    if token == "-":
        if allow_end:
            return length
        raise PointerError("'-' only refers to the end of an array as the target of an add")
    if not (token == "0" or (token.isascii() and token.isdigit() and token[0] != "0")):
        raise PointerError(f"invalid array index {token!r}")
    index = int(token)
    limit = length if allow_end else length - 1
    if index > limit:
        raise PointerError(f"array index {index} out of range for length {length}")
    return index


def resolve(doc, pointer):
    """Return the value a pointer (text or token list) refers to in ``doc``."""
    tokens = parse_pointer(pointer) if isinstance(pointer, str) else list(pointer)
    node = doc
    for token in tokens:
        if isinstance(node, dict):
            if token not in node:
                raise PointerError(f"no member {token!r}")
            node = node[token]
        elif isinstance(node, list):
            node = node[array_index(token, len(node))]
        else:
            raise PointerError(f"cannot descend into {type(node).__name__} with {token!r}")
    return node
