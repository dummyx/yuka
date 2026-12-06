"""Aligning two arrays: longest common subsequence under JSON equality, and the gaps it leaves."""

from __future__ import annotations

from collections.abc import Iterator

from .compare import json_equal


def lcs_pairs(a: list, b: list) -> list[tuple[int, int]]:
    """Index pairs ``(i, j)`` of a longest common subsequence of ``a`` and ``b``.

    The pairs increase in both indices and ``json_equal(a[i], b[j])`` holds for each. Where
    several longest subsequences exist, the one that pairs the earliest elements is returned.
    """
    n, m = len(a), len(b)
    equal = [[json_equal(x, y) for y in b] for x in a]
    # length[i][j] = length of an LCS of a[i:] and b[j:]
    length = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        row, below = length[i], length[i + 1]
        for j in range(m - 1, -1, -1):
            row[j] = below[j + 1] + 1 if equal[i][j] else max(below[j], row[j + 1])
    pairs: list[tuple[int, int]] = []
    i = j = 0
    while i < n and j < m:
        if equal[i][j]:
            pairs.append((i, j))
            i, j = i + 1, j + 1
        elif length[i + 1][j] >= length[i][j + 1]:
            i += 1
        else:
            j += 1
    return pairs


def gaps(pairs: list[tuple[int, int]], n: int, m: int) -> Iterator[tuple[int, int, int, int]]:
    """The runs between paired elements as ``(a_start, a_end, b_start, b_end)``, ends exclusive.

    There is one gap before the first pair, one between consecutive pairs and one after the
    last pair; a gap may be empty on either side or on both.
    """
    a0 = b0 = 0
    for i, j in pairs:
        yield a0, i, b0, j
        a0, b0 = i + 1, j + 1
    yield a0, n, b0, m
