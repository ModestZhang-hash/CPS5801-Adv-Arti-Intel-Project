"""Bind and later verify immutable Phase A outputs."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from common import sha256_file


def build_seal(paths: list[Path], root: Path) -> dict[str, Any]:
    root = Path(root).resolve()
    bindings = []
    for path in sorted((Path(item).resolve() for item in paths), key=lambda item: item.relative_to(root).as_posix()):
        bindings.append({"relative_path": path.relative_to(root).as_posix(), "byte_count": path.stat().st_size, "sha256": sha256_file(path)})
    return {"schema": "cp0_20_runtime_phase_a_seal_v1", "network_barrier_after_seal": True, "bindings": bindings}


def verify_seal(seal: dict[str, Any], root: Path) -> dict[str, Any]:
    errors = []
    root = Path(root)
    for item in seal["bindings"]:
        path = root / item["relative_path"]
        if not path.is_file() or path.stat().st_size != item["byte_count"] or sha256_file(path) != item["sha256"]:
            errors.append(item["relative_path"])
    return {"pass": not errors, "mismatches": errors}
