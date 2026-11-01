Two requests for the `jpatch` package at `/app`:

**A. Three-way merge.** Two users edit the same configuration document concurrently; the
service must combine their versions. Add `jpatch/merge.py` with `merge(base, ours, theirs)
-> MergeResult` and export `merge`, `MergeResult`, `Conflict` and `MISSING` from the package
(`__all__` sorted: `["MISSING", "Conflict", "MergeResult", "PatchError", "apply_patch",
"invert_patch", "json_equal", "make_patch", "merge"]`).

- `MergeResult` has `document` (the merged value) and `conflicts: list[Conflict]`, plus a
  `clean` property that is `True` when there are no conflicts. `Conflict` is a frozen dataclass
  with `path` (a JSON Pointer string), `base`, `ours`, `theirs`. `MISSING` is a sentinel
  (`repr` `MISSING`) standing for an object member that is absent on a side.
- Merging is recursive over values and defined by the first rule that applies:
  1. `ours` and `theirs` are `json_equal` (or both `MISSING`): take `ours`.
  2. `ours` is unchanged from `base`: take `theirs` (this covers a deletion by `theirs`).
  3. `theirs` is unchanged from `base`: take `ours`.
  4. All three are objects: merge member-wise over the sorted union of keys, passing `MISSING`
     for absent members; a member whose merge is `MISSING` is left out of the result.
  5. Otherwise it is a conflict at this path: record `Conflict(path, base, ours, theirs)` and
     keep `base` in the result (if `base` is `MISSING`, the member is left out).
  Consequences worth noting: arrays are atomic (two different edits of one array conflict as a
  whole); a member deleted on one side and changed on the other conflicts and keeps the base
  value; a member added on both sides with different values conflicts and is left out; a
  member added as an object on both sides with different content is one conflict at that
  member, not a member-wise merge, because `base` is not an object there.
- Conflicts are listed in the order they are found (depth-first, keys sorted). The merged
  document shares no structure with any input.

**B. Bug fix.** `make_patch` builds paths by string concatenation, so a key containing `/`
or `~` produces a pointer that `apply_patch` cannot resolve (or resolves to the wrong place):
`make_patch({"a/b": 1}, {"a/b": 2})` currently returns a path `/a/b`. Paths emitted by
`make_patch` (and by `invert_patch` for `-` targets) must be properly escaped with
`format_pointer`, e.g. `/a~1b`, so that the round-trip property holds for every document.

Keep all previous behaviour working. Hidden tests cover both requests and re-run the previous
steps' tests.
