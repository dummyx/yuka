The configuration documents handled by the `jpatch` package at `/app` are full of arrays
(servers, rules, steps), and both `make_patch` and `merge` treat them poorly: inserting one
element at the front of an array gives a patch that rewrites every element after it, and two
users who each touch a different element of the same array get a conflict. Add a
sequence-aware mode to both. The defaults keep today's behaviour exactly.

Both modes rest on the same alignment. A **longest common subsequence** (LCS) of two arrays
`x` and `y` is a list of index pairs `(i, j)`, increasing in both `i` and `j`, with
`json_equal(x[i], y[j])` for every pair, and with as many pairs as possible. The paired
elements cut the two arrays into corresponding **gaps**: one before the first pair, one
between each two consecutive pairs, one after the last pair. A gap is a run of `x` and a run
of `y`; either run, or both, may be empty. Where several LCSs exist you may use any of them;
the hidden tests with exact expected outputs use inputs for which the choice does not matter.

**A. `make_patch(src, dst, arrays="index")`.** `arrays="index"` is the present behaviour.
`arrays="lcs"` changes only the rule for two arrays, wherever in the documents they occur.
Take an LCS of the two arrays. Paired elements are left alone. The operations for the array
are emitted in three phases:

1. For every gap whose two runs differ in length: a `remove` for each element of its `src`
   run. All of these removes come first, from the highest index down; the index is the
   element's index in `src`.
2. For every gap whose two runs have the same length, taken from left to right: its elements
   are compared pairwise, first with first, second with second, by the general rules of
   `make_patch` (recursively, in `lcs` mode). The path index of such an element is its
   position in the array once phase 1 has been applied, that is its index in `src` minus the
   number of elements phase 1 removed before it.
3. For every gap whose two runs differ in length: an `add` for each element of its `dst`
   run. All of these adds come last, in increasing index; the index is the element's index
   in `dst`.

Example: `make_patch(["a","b","c","d"], ["c","z"], arrays="lcs")` pairs the two `"c"` and
returns `remove /1`, `remove /0`, `replace /1` with `"z"`.

Everything else about `make_patch` is unchanged (only `add`, `remove`, `replace`; deep
copies; escaped paths; `apply_patch(src, patch)` is `json_equal` to `dst`).

**B. `merge(base, ours, theirs, arrays="atomic")`.** `arrays="atomic"` is the present
behaviour. `arrays="diff3"` adds one rule between rules 4 and 5 of the merge:

- 4a. All three are arrays: merge them as sequences.

Take an LCS of `base` and `ours` and an LCS of `base` and `theirs`. An element of `base` that
is paired in both is *stable*. The stable elements cut the three arrays into corresponding
gaps, each a triple of runs `(b, o, t)`. The merged array is, in order, every merged gap and
every stable element. A gap is merged by the first rule that applies:

- a. `o` and `t` are equal as arrays (`json_equal`): take `o`.
- b. `o` equals `b`: take `t`.
- c. `t` equals `b`: take `o`.
- d. The three runs have the same length: merge them element by element, first with first
  and so on, each by the general rules 1–5 (recursively, in `diff3` mode). The path of such
  an element is the path of the array plus the element's index in `base`.
- e. Otherwise it is one conflict for the whole gap: `Conflict(path, b, o, t)` with the three
  runs as lists, where `path` is the path of the array plus the index in `base` at which the
  gap starts (the number of `base` elements before it). The result keeps `b`.

Example: `merge(["a","b"], ["a","x","b"], ["a","y","b","c"], arrays="diff3")` has the stable
elements `"a"` and `"b"`. The gap between them is `([], ["x"], ["y"])`, a conflict at `/1`
that keeps nothing; the gap after `"b"` is `([], [], ["c"])` and gives `["c"]`. The document is
`["a","b","c"]` with one conflict, `Conflict("/1", [], ["x"], ["y"])`.

Rules 1–3 still come first for the arrays as wholes, a value that is not an array on all
three sides is not merged as a sequence, conflicts are listed in the order they are found
(gaps from left to right), and the merged document shares no structure with any input.

**Both.** An `arrays` value other than the two named for the function raises `ValueError`.
`__all__` is unchanged. Arrays of a few hundred elements must be handled in well under a
second.

Keep all previous behaviour working. Hidden tests cover both parts, with exact outputs for
small cases and properties on larger documents, and re-run the previous steps' tests.

---
*Note:* this request continues work on an existing codebase. The previous request(s) have already been worked on by another developer; their changes are in the repository as you find it. Review the code before extending it.

For reference, these were the previous requests, in order:

Request 1:

> You are working in the `jpatch` repository at `/app` (read `README.md` first).
>
> Implement JSON Pointer and JSON Patch. `jpatch/pointer.py`, `jpatch/compare.py` and
> `jpatch/ops.py` are skeletons that raise `NotImplementedError`. Documents are plain Python
> JSON values (`dict`, `list`, `str`, `int`, `float`, `bool`, `None`). Required behaviour:
>
> **Errors** (`jpatch/errors.py`): add `PointerError`, `InvalidPatch` and `TestFailed`, all
> subclasses of `PatchError`. Every error raised by `apply_patch` has its `index` attribute
> set to the position of the offending operation in the patch.
>
> **Equality** (`json_equal(a, b) -> bool`): JSON semantics, not Python's. `True` and `1` are
> different values (likewise `False`/`0`), `1 == 1.0`, strings, `None`, lists (same length,
> element-wise) and objects (same keys, member-wise) compare structurally.
>
> **Pointers** (RFC 6901, `jpatch/pointer.py`):
>
> - `parse_pointer(text) -> list[str]`: `""` is the whole document (`[]`); otherwise the text
>   must start with `/` and splits on `/` into tokens, unescaping `~1` to `/` and `~0` to `~`.
>   A pointer not starting with `/`, a `~` followed by anything other than `0` or `1`, or a
>   non-`str` argument raises `PointerError`.
> - `format_pointer(tokens) -> str` is the inverse (`format_pointer(["a/b", "~"]) == "/a~1b/~0"`).
> - `resolve(doc, pointer)` (text or token list) returns the referenced value. In an object the
>   member must exist. In an array the token must be a decimal index without leading zeros
>   (`"0"`, `"10"`; not `"01"`, `"-1"`, `"1.0"`, `""`) and within range; `"-"` is *not* a valid
>   index when resolving. Descending into a scalar fails. All failures raise `PointerError`.
>
> **Patch application** (RFC 6902, `apply_patch(doc, patch) -> doc`):
>
> - Returns a new document. The input document and the patch are never modified and the result
>   shares no structure with either (inserted values are deep copies).
> - Structural validation of the *whole* patch happens before any operation is applied:
>   the patch must be a list of objects, each with an `op` of `add`, `remove`, `replace`,
>   `move`, `copy` or `test`; `add`/`replace`/`test` require `value` (which may be `None`,
>   i.e. JSON `null`), `move`/`copy` require `from`; `path` and `from` must be strings. Any
>   violation raises `InvalidPatch` with the operation's `index`, even if an earlier operation
>   would have failed when applied.
> - Operations are applied in order; the first failure raises and nothing is returned, so the
>   caller's document is unchanged ("all or nothing").
>   - `add`: into an object, sets the member (replacing an existing one); into an array,
>     *inserts* at the index, where the index may equal the array length and `-` means the end;
>     an index greater than the length is an error. Path `""` replaces the whole document.
>   - `remove`: the location must exist; `-` is not allowed; removing the root is an error.
>   - `replace`: the location must exist; path `""` replaces the whole document.
>   - `move`: `from` must exist and must not be a proper prefix of `path` (moving a value into
>     one of its own children is an error); `from == path` is a no-op. Otherwise it is a
>     `remove` of `from` followed by an `add` at `path` of the removed value.
>   - `copy`: `from` must exist; a deep copy of its value is added at `path`.
>   - `test`: the value at `path` must be `json_equal` to `value`, otherwise `TestFailed`.
>   - Location errors raise `PointerError`; the root `remove` and the self-move raise a plain
>     `PatchError`. All carry `index`.
>
> Keep the visible tests in `tests/` passing and add your own tests if you like. Hidden tests
> import `jpatch` from `/app` and exercise exactly the behaviour above, including the examples
> of RFC 6902 appendix A.

Request 2:

> The `jpatch` package at `/app` can apply patches. The configuration service now needs to
> *generate* them. Add `make_patch` and `invert_patch` (export both from `jpatch/__init__.py`;
> `__all__` gains `"invert_patch"` and `"make_patch"`).
> Existing behaviour must keep working.
>
> **`make_patch(src, dst) -> list[dict]`** returns a patch such that
> `apply_patch(src, make_patch(src, dst))` is `json_equal` to `dst`. Its output is fully
> specified so that patches are stable across runs:
>
> - Only `add`, `remove` and `replace` are used. Values in the patch are deep copies.
> - Two objects: walk the sorted union of their keys; a key only in `src` gives `remove`, a key
>   only in `dst` gives `add`, a key in both recurses.
> - Two arrays: first `remove` the surplus trailing elements of `src` from the highest index
>   down to `len(dst)`; then recurse index by index over the common prefix; then `add` the
>   surplus elements of `dst` in increasing index order.
> - Anything else (different JSON types, scalars, an object against an array): nothing when
>   `json_equal(src, dst)`, otherwise a single `replace` at that path. `1` and `1.0` are equal;
>   `True` and `1` are not.
> - Equal documents give `[]`. Paths are JSON Pointers (`""` is the root).
>
> **`invert_patch(patch, src) -> list[dict]`** returns a patch that undoes `patch` once it has
> been applied to `src`: `apply_patch(apply_patch(src, patch), invert_patch(patch, src))` is
> `json_equal` to `src`. Operations are inverted individually and emitted in reverse order:
>
> - `remove` -> `add` of the old value; `replace` -> `replace` with the old value; `test` -> the
>   same `test`; `copy` -> `remove` of the copy.
> - `add` -> `remove` of the added location; but when the `add` overwrote an existing object
>   member (or the root), -> `replace` with the old value.
> - `move` -> the opposite `move` (`from` and `path` swapped); when the move overwrote an
>   existing object member, additionally an `add` restoring it (so that one `move` can invert to
>   two operations, the `move` back first).
> - A `-` (array end) in a target path is resolved to the concrete index the element ends up at.
> - Old values are deep copies. The patch is validated like in `apply_patch`, and the errors
>   (with `index`) are the same ones `apply_patch` would raise.
>
> Hidden tests check exact outputs for small cases and the round-trip properties on larger
> documents, and re-run the previous step's tests.

Request 3:

> Two requests for the `jpatch` package at `/app`:
>
> **A. Three-way merge.** Two users edit the same configuration document concurrently; the
> service must combine their versions. Add `jpatch/merge.py` with `merge(base, ours, theirs)
> -> MergeResult` and export `merge`, `MergeResult`, `Conflict` and `MISSING` from the package
> (`__all__` sorted: `["MISSING", "Conflict", "MergeResult", "PatchError", "apply_patch",
> "invert_patch", "json_equal", "make_patch", "merge"]`).
>
> - `MergeResult` has `document` (the merged value) and `conflicts: list[Conflict]`, plus a
>   `clean` property that is `True` when there are no conflicts. `Conflict` is a frozen dataclass
>   with `path` (a JSON Pointer string), `base`, `ours`, `theirs`. `MISSING` is a sentinel
>   (`repr` `MISSING`) standing for an object member that is absent on a side.
> - Merging is recursive over values and defined by the first rule that applies:
>   1. `ours` and `theirs` are `json_equal` (or both `MISSING`): take `ours`.
>   2. `ours` is unchanged from `base`: take `theirs` (this covers a deletion by `theirs`).
>   3. `theirs` is unchanged from `base`: take `ours`.
>   4. All three are objects: merge member-wise over the sorted union of keys, passing `MISSING`
>      for absent members; a member whose merge is `MISSING` is left out of the result.
>   5. Otherwise it is a conflict at this path: record `Conflict(path, base, ours, theirs)` and
>      keep `base` in the result (if `base` is `MISSING`, the member is left out).
>   Consequences worth noting: arrays are atomic (two different edits of one array conflict as a
>   whole); a member deleted on one side and changed on the other conflicts and keeps the base
>   value; a member added on both sides with different values conflicts and is left out; a
>   member added as an object on both sides with different content is one conflict at that
>   member, not a member-wise merge, because `base` is not an object there.
> - Conflicts are listed in the order they are found (depth-first, keys sorted). The merged
>   document shares no structure with any input.
>
> **B. Bug fix.** `make_patch` builds paths by string concatenation, so a key containing `/`
> or `~` produces a pointer that `apply_patch` cannot resolve (or resolves to the wrong place):
> `make_patch({"a/b": 1}, {"a/b": 2})` currently returns a path `/a/b`. Paths emitted by
> `make_patch` (and by `invert_patch` for `-` targets) must be properly escaped with
> `format_pointer`, e.g. `/a~1b`, so that the round-trip property holds for every document.
>
> Keep all previous behaviour working. Hidden tests cover both requests and re-run the previous
> steps' tests.
