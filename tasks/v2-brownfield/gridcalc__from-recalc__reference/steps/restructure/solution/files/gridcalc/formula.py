"""Formula syntax: tokens and the syntax tree.

Grammar (lowest precedence first)::

    expr     := concat (("=" | "<>" | "<" | "<=" | ">" | ">=") concat)*
    concat   := additive ("&" additive)*
    additive := term (("+" | "-") term)*
    term     := unary (("*" | "/") unary)*
    unary    := ("-" | "+") unary | primary
    primary  := NUMBER | STRING | TRUE | FALSE | REF | "#REF!" | NAME "(" [arg ("," arg)*] ")" | "(" expr ")"
    arg      := REF ":" REF | expr

Every reference node keeps the offsets of its text in the formula body, so that later code can
point at it or replace it without re-tokenising.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterator

from .errors import FormulaSyntaxError
from .refs import Coord, is_ref, parse_ref


@dataclass(frozen=True)
class Num:
    value: int | float


@dataclass(frozen=True)
class Text:
    value: str


@dataclass(frozen=True)
class Bool:
    value: bool


@dataclass(frozen=True)
class Ref:
    coord: Coord
    start: int
    end: int


@dataclass(frozen=True)
class Range:
    first: Ref
    last: Ref


@dataclass(frozen=True)
class Lost:
    """``#REF!``: what is left of a reference whose cell was deleted."""


@dataclass(frozen=True)
class Unary:
    op: str
    operand: "Node"


@dataclass(frozen=True)
class Binary:
    op: str
    left: "Node"
    right: "Node"


@dataclass(frozen=True)
class Call:
    name: str  # upper-cased
    args: tuple["Node", ...]


Node = Num | Text | Bool | Ref | Range | Lost | Unary | Binary | Call

COMPARISONS = ("=", "<>", "<", "<=", ">", ">=")

_TOKEN = re.compile(
    r"""(?P<num>\d+(?:\.\d+)?)
      | (?P<str>"(?:[^"]|"")*")
      | (?P<name>[A-Za-z][A-Za-z0-9]*)
      | (?P<lost>\#REF!)
      | (?P<op><>|<=|>=|[-+*/&(),:=<>])""",
    re.VERBOSE,
)


@dataclass(frozen=True)
class Token:
    kind: str  # "num", "str", "name", "lost", "op" or "end"
    text: str
    start: int
    end: int


def tokenize(body: str) -> list[Token]:
    tokens, pos = [], 0
    while True:
        while pos < len(body) and body[pos] in " \t":
            pos += 1
        if pos == len(body):
            tokens.append(Token("end", "", pos, pos))
            return tokens
        match = _TOKEN.match(body, pos)
        if match is None:
            raise FormulaSyntaxError(f"unexpected character {body[pos]!r} at offset {pos}")
        tokens.append(Token(match.lastgroup, match.group(), match.start(), match.end()))
        pos = match.end()


class _Parser:
    def __init__(self, body: str) -> None:
        self.tokens = tokenize(body)
        self.pos = 0

    @property
    def tok(self) -> Token:
        return self.tokens[self.pos]

    def take(self) -> Token:
        tok = self.tok
        self.pos += 1
        return tok

    def at_op(self, *ops: str) -> bool:
        return self.tok.kind == "op" and self.tok.text in ops

    def expect_op(self, op: str) -> None:
        if not self.at_op(op):
            raise FormulaSyntaxError(f"expected {op!r} at offset {self.tok.start}")
        self.pos += 1

    def binary(self, operand, ops: tuple[str, ...]) -> Node:
        node = operand()
        while self.at_op(*ops):
            node = Binary(self.take().text, node, operand())
        return node

    def expr(self) -> Node:
        return self.binary(self.concat, COMPARISONS)

    def concat(self) -> Node:
        return self.binary(self.additive, ("&",))

    def additive(self) -> Node:
        return self.binary(self.term, ("+", "-"))

    def term(self) -> Node:
        return self.binary(self.unary, ("*", "/"))

    def unary(self) -> Node:
        if self.at_op("-", "+"):
            return Unary(self.take().text, self.unary())
        return self.primary()

    def primary(self) -> Node:
        tok = self.take()
        if tok.kind == "num":
            return Num(float(tok.text) if "." in tok.text else int(tok.text))
        if tok.kind == "str":
            return Text(tok.text[1:-1].replace('""', '"'))
        if tok.kind == "lost":
            return Lost()
        if tok.kind == "name":
            if self.at_op("("):
                return self.call(tok)
            if tok.text.upper() in ("TRUE", "FALSE"):
                return Bool(tok.text.upper() == "TRUE")
            return self.ref(tok)
        if tok.kind == "op" and tok.text == "(":
            node = self.expr()
            self.expect_op(")")
            return node
        raise FormulaSyntaxError(f"unexpected {tok.text or 'end of formula'!r} at offset {tok.start}")

    def ref(self, tok: Token) -> Ref:
        if tok.kind != "name" or not is_ref(tok.text):
            raise FormulaSyntaxError(f"not a cell reference: {tok.text!r} at offset {tok.start}")
        return Ref(parse_ref(tok.text), tok.start, tok.end)

    def call(self, name: Token) -> Call:
        self.expect_op("(")
        args: list[Node] = []
        if not self.at_op(")"):
            args.append(self.arg())
            while self.at_op(","):
                self.pos += 1
                args.append(self.arg())
        self.expect_op(")")
        return Call(name.text.upper(), tuple(args))

    def arg(self) -> Node:
        nxt = self.tokens[self.pos + 1]
        if self.tok.kind == "name" and nxt.kind == "op" and nxt.text == ":":
            first = self.ref(self.take())
            self.pos += 1
            return Range(first, self.ref(self.take()))
        return self.expr()


def parse(body: str) -> Node:
    """Parse a formula body (the text after the leading ``=``)."""
    parser = _Parser(body)
    node = parser.expr()
    if parser.tok.kind != "end":
        raise FormulaSyntaxError(f"unexpected {parser.tok.text!r} at offset {parser.tok.start}")
    return node


def walk(node: Node) -> Iterator[Node]:
    """All nodes of the tree, in formula order. A range is yielded whole; its two corners are not."""
    yield node
    if isinstance(node, Unary):
        yield from walk(node.operand)
    elif isinstance(node, Binary):
        yield from walk(node.left)
        yield from walk(node.right)
    elif isinstance(node, Call):
        for arg in node.args:
            yield from walk(arg)
