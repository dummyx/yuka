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
