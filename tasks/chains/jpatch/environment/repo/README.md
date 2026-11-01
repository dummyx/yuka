# jpatch

A small JSON Patch library (RFC 6902) with JSON Pointer (RFC 6901) addressing, used by an
internal configuration service to record and replay document changes.

Layout:

- `jpatch/errors.py` – exception hierarchy (`PatchError` is the base class)
- `jpatch/pointer.py` – JSON Pointer parsing, formatting and resolution
- `jpatch/compare.py` – `json_equal`, equality with JSON semantics
- `jpatch/ops.py` – `apply_patch` (public API)
- `tests/` – visible unit tests (`python -m pytest -q tests`)

Documents are plain Python values as produced by `json.loads`: `dict`, `list`, `str`, `int`,
`float`, `bool`, `None`. Conventions: stdlib only (no third-party dependencies); functions
never modify their inputs. Keep the package importable as `jpatch` from the repository root.
