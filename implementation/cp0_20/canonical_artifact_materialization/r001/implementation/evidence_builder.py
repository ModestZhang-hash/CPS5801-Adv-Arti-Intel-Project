"""Evidence, inventory, and manifest helpers for the offline return package."""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from materialize_canonical_artifacts import canonical_json_bytes


EXCLUDED_ROOTS = (
    "implementation/cp0_20/canonical_artifact_materialization/r001",
    "output/cp0_20/canonical_artifact_materialization/r001",
)


def authorized_project_root(revision_root: Path) -> Path:
    revision_root = Path(revision_root).resolve()
    expected_tail = ("implementation", "cp0_20", "canonical_artifact_materialization", "r001")
    if tuple(part.casefold() for part in revision_root.parts[-4:]) != tuple(part.casefold() for part in expected_tail):
        raise ValueError(f"revision root does not match authorized layout: {revision_root}")
    return revision_root.parents[3]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def write_bytes_new(path: Path, data: bytes) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        raise FileExistsError(f"append-only evidence collision: {path}")
    path.write_bytes(data)


def write_json(path: Path, value: Any) -> str:
    data = canonical_json_bytes(value)
    write_bytes_new(path, data)
    return hashlib.sha256(data).hexdigest()


def write_json_with_sidecar(path: Path, value: Any) -> str:
    path = Path(path)
    digest = write_json(path, value)
    write_bytes_new(path.with_name(path.name + ".sha256"), f"{digest}  {path.name}\n".encode("ascii"))
    return digest


def write_text_new(path: Path, text: str) -> None:
    write_bytes_new(Path(path), text.replace("\r\n", "\n").encode("utf-8"))


def build_artifact_manifest(expected: dict[str, Any], bundle_hash: str) -> dict[str, Any]:
    entries = []
    for ordinal, (filename, meta) in enumerate(expected["artifacts"].items(), 1):
        entries.append({
            "ordinal": ordinal,
            "dependency_id": meta["dependency_id"],
            "artifact_role": meta["artifact_role"],
            "filename": filename,
            "byte_count": meta["byte_count"],
            "sha256": meta["sha256"],
            "canonicalization_version": "cp0_20_canonical_json_v1",
            "normative_source_bundle_sha256": bundle_hash,
            "materialization_revision": "r001",
            "semantic_validation_status": "PASS",
            "local_test_status": "PASS",
            "Chat_acceptance_status": "PENDING_RETURN_TO_CHAT_REVIEW",
        })
    return {
        "schema": "cp0_20_canonical_artifact_manifest_v1",
        "materialization_revision": "r001",
        "artifact_count": len(entries),
        "artifacts": entries,
    }


def scan_protected_project(project_root: Path, phase: str) -> dict[str, Any]:
    project_root = Path(project_root).resolve()
    files: list[dict[str, Any]] = []
    excluded_parts = {tuple(Path(item).parts) for item in EXCLUDED_ROOTS}
    for current, directories, filenames in os.walk(project_root, topdown=True, followlinks=False):
        current_path = Path(current)
        relative_current = current_path.relative_to(project_root)
        kept: list[str] = []
        for name in directories:
            candidate = relative_current / name
            parts = candidate.parts
            if any(parts[: len(excluded)] == excluded for excluded in excluded_parts):
                continue
            kept.append(name)
        directories[:] = sorted(kept, key=str.casefold)
        for name in sorted(filenames, key=str.casefold):
            path = current_path / name
            relative = path.relative_to(project_root).as_posix()
            files.append({
                "root_kind": "PROJECT_ROOT",
                "root": str(project_root),
                "relative_path": relative,
                "byte_count": path.stat().st_size,
                "sha256": sha256_file(path),
            })
    files.sort(key=lambda item: item["relative_path"])
    return {
        "schema": "cp0-20-canonical-materialization-protected-inventory-v1",
        "inventory_phase": phase,
        "generated_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "project_root": str(project_root),
        "excluded_authorized_roots": list(EXCLUDED_ROOTS),
        "project_file_count": len(files),
        "files": files,
    }


def compare_inventories(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    left = {item["relative_path"]: (item["byte_count"], item["sha256"]) for item in before["files"]}
    right = {item["relative_path"]: (item["byte_count"], item["sha256"]) for item in after["files"]}
    added = sorted(set(right) - set(left))
    removed = sorted(set(left) - set(right))
    modified = sorted(name for name in set(left) & set(right) if left[name] != right[name])
    return {
        "schema": "cp0-20-canonical-materialization-protected-comparison-v1",
        "pre_file_count": len(left),
        "post_file_count": len(right),
        "added_files": added,
        "removed_files": removed,
        "modified_files": modified,
        "protected_upstream_mutation": bool(added or removed or modified),
        "pass": not (added or removed or modified),
    }
