"""Shared deterministic evidence helpers."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any


def normalize_name(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical_json_bytes(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def write_new(path: Path, data: bytes) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        raise FileExistsError(f"append-only collision: {path}")
    path.write_bytes(data)


def write_json_with_sidecar(path: Path, value: Any) -> str:
    data = canonical_json_bytes(value)
    write_new(path, data)
    digest = hashlib.sha256(data).hexdigest()
    write_new(path.with_name(path.name + ".sha256"), f"{digest}  {path.name}\n".encode("ascii"))
    return digest
