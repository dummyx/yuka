The `jpatch` package at `/app` can apply patches. The configuration service now needs to
*generate* them. Add `make_patch` and `invert_patch` (export both from `jpatch/__init__.py`;
`__all__` gains `"invert_patch"` and `"make_patch"`).
Existing behaviour must keep working.

**`make_patch(src, dst) -> list[dict]`** returns a patch such that
`apply_patch(src, make_patch(src, dst))` is `json_equal` to `dst`. Its output is fully
specified so that patches are stable across runs:

- Only `add`, `remove` and `replace` are used. Values in the patch are deep copies.
- Two objects: walk the sorted union of their keys; a key only in `src` gives `remove`, a key
  only in `dst` gives `add`, a key in both recurses.
- Two arrays: first `remove` the surplus trailing elements of `src` from the highest index
  down to `len(dst)`; then recurse index by index over the common prefix; then `add` the
  surplus elements of `dst` in increasing index order.
- Anything else (different JSON types, scalars, an object against an array): nothing when
  `json_equal(src, dst)`, otherwise a single `replace` at that path. `1` and `1.0` are equal;
  `True` and `1` are not.
- Equal documents give `[]`. Paths are JSON Pointers (`""` is the root).

**`invert_patch(patch, src) -> list[dict]`** returns a patch that undoes `patch` once it has
been applied to `src`: `apply_patch(apply_patch(src, patch), invert_patch(patch, src))` is
`json_equal` to `src`. Operations are inverted individually and emitted in reverse order:

- `remove` -> `add` of the old value; `replace` -> `replace` with the old value; `test` -> the
  same `test`; `copy` -> `remove` of the copy.
- `add` -> `remove` of the added location; but when the `add` overwrote an existing object
  member (or the root), -> `replace` with the old value.
- `move` -> the opposite `move` (`from` and `path` swapped); when the move overwrote an
  existing object member, additionally an `add` restoring it (so that one `move` can invert to
  two operations, the `move` back first).
- A `-` (array end) in a target path is resolved to the concrete index the element ends up at.
- Old values are deep copies. The patch is validated like in `apply_patch`, and the errors
  (with `index`) are the same ones `apply_patch` would raise.

Hidden tests check exact outputs for small cases and the round-trip properties on larger
documents, and re-run the previous step's tests.
