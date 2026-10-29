"""Small shared helpers."""

from __future__ import annotations

import hashlib
import json
import re
import tomllib
from pathlib import Path
from typing import Any

import tomli_w
import yaml


def find_repo_root(start: Path | None = None) -> Path:
    """Walk up from ``start`` to the directory holding ``pyproject.toml`` with the yuka project."""
    here = (start or Path.cwd()).resolve()
    for candidate in [here, *here.parents]:
        pp = candidate / "pyproject.toml"
        if pp.exists() and 'name = "yuka"' in pp.read_text():
            return candidate
    return here


def slugify(text: str, max_len: int = 48) -> str:
    slug = re.sub(r"[^A-Za-z0-9._-]+", "-", text).strip("-._").lower()
    slug = re.sub(r"-{2,}", "-", slug)
    return slug[:max_len] or "x"


def short_hash(data: str | bytes, n: int = 8) -> str:
    if isinstance(data, str):
        data = data.encode()
    return hashlib.sha256(data).hexdigest()[:n]


def read_toml(path: Path) -> dict[str, Any]:
    return tomllib.loads(Path(path).read_text())


def write_toml(path: Path, data: dict[str, Any]) -> None:
    Path(path).write_text(tomli_w.dumps(data))


def read_yaml(path: Path) -> Any:
    return yaml.safe_load(Path(path).read_text())


def write_yaml(path: Path, data: Any) -> None:
    Path(path).write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True))


def read_json(path: Path, default: Any = None) -> Any:
    try:
        return json.loads(Path(path).read_text())
    except (OSError, json.JSONDecodeError):
        return default


def write_json(path: Path, data: Any, indent: int = 2) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(data, indent=indent, sort_keys=False, default=str))


def deep_merge(base: dict, override: dict) -> dict:
    """Recursive dict merge; lists are concatenated, scalars overridden."""
    out = dict(base)
    for key, value in override.items():
        if key in out and isinstance(out[key], dict) and isinstance(value, dict):
            out[key] = deep_merge(out[key], value)
        elif key in out and isinstance(out[key], list) and isinstance(value, list):
            out[key] = [*out[key], *value]
        else:
            out[key] = value
    return out
