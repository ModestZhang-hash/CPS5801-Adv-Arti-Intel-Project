"""Exact CP0-04..19 dependency resolution under accepted r002-f1 semantics."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


class BindingError(RuntimeError):
    pass


def canonical_json_bytes(value: Any) -> bytes:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _verify_evidence(record: dict[str, Any]) -> dict[str, Any]:
    raw_path = record.get("absolute_path") or record.get("path")
    if not raw_path:
        raise BindingError("selected evidence has no path")
    path = Path(raw_path)
    if not path.is_file():
        raise BindingError(f"missing selected evidence: {path}")
    size = path.stat().st_size
    expected_size = record.get("byte_count")
    if expected_size is not None and size != int(expected_size):
        raise BindingError(f"byte-count drift: {path}")
    actual = sha256_file(path)
    if actual != str(record["sha256"]).lower():
        raise BindingError(f"sha256 drift: {path}")
    return {"path": str(path), "byte_count": size, "sha256": actual}


def resolve_exact_dependencies(
    corrected_registry_path: str | Path,
    source_manifest_path: str | Path,
    canonical_root: str | Path,
) -> dict[str, Any]:
    corrected = _load(Path(corrected_registry_path))
    manifest = _load(Path(source_manifest_path))
    canonical_root = Path(canonical_root)
    canonical_by_role = {
        item["artifact_role"]: {"filename": filename, **item}
        for filename, item in manifest.get("canonical_artifacts", {}).items()
    }
    resolved: list[dict[str, Any]] = []
    seen_roles: set[str] = set()

    for dependency in corrected.get("dependencies", []):
        dependency_id = dependency["dependency_id"]
        for requirement in dependency.get("artifact_requirements", []):
            role = requirement["artifact_role"]
            seen_roles.add(role)
            canonical = canonical_by_role.get(role)
            if canonical:
                path = canonical_root / canonical["filename"]
                if not path.is_file():
                    raise BindingError(f"missing canonical artifact: {path}")
                actual = sha256_file(path)
                if path.stat().st_size != int(canonical["byte_count"]) or actual != canonical["sha256"]:
                    raise BindingError(f"canonical artifact drift: {path}")
                resolved.append(
                    {
                        "dependency_id": canonical["dependency_id"],
                        "artifact_role": role,
                        "resolution_status": "RESOLVED_EXACT",
                        "resolution_form": "SINGLE_CANONICAL_ARTIFACT",
                        "path": str(path),
                        "byte_count": path.stat().st_size,
                        "sha256": actual,
                        "binding_basis": "ACCEPTED_CANONICAL_MATERIALIZATION",
                    }
                )
                continue

            disposition = requirement.get("requirement_disposition")
            verified = [_verify_evidence(item) for item in requirement.get("selected_evidence", [])]
            if disposition == "REQUIRED_UPSTREAM" and not verified:
                selected = requirement.get("canonical_selected_solution")
                if not selected:
                    raise BindingError(f"required role has no exact evidence: {role}")
                if not Path(selected).exists():
                    raise BindingError(f"selected solution missing: {selected}")
            if disposition == "NOT_APPLICABLE":
                form = "ACCEPTED_EXACT_SEMANTIC_RECORD"
            elif disposition == "IMPLEMENTATION_CREATED":
                form = "IMPLEMENTATION_CREATED_EXACT_ROLE"
            else:
                form = requirement.get("resolution_form") or "ACCEPTED_EXACT_BINDING"
            resolved.append(
                {
                    "dependency_id": dependency_id,
                    "artifact_role": role,
                    "resolution_status": "RESOLVED_EXACT",
                    "resolution_form": form,
                    "path": requirement.get("canonical_selected_solution"),
                    "semantic_identity_sha256": requirement.get("canonical_solution_sha256"),
                    "verified_evidence": verified,
                    "binding_basis": "ACCEPTED_R002_F1_CORRECTED_SEMANTICS",
                }
            )

    for role, canonical in canonical_by_role.items():
        if role in seen_roles:
            continue
        path = canonical_root / canonical["filename"]
        if not path.is_file() or path.stat().st_size != int(canonical["byte_count"]):
            raise BindingError(f"missing canonical artifact: {path}")
        actual = sha256_file(path)
        if actual != canonical["sha256"]:
            raise BindingError(f"canonical artifact drift: {path}")
        resolved.append(
            {
                "dependency_id": canonical["dependency_id"],
                "artifact_role": role,
                "resolution_status": "RESOLVED_EXACT",
                "resolution_form": "SINGLE_CANONICAL_ARTIFACT",
                "path": str(path),
                "byte_count": path.stat().st_size,
                "sha256": actual,
                "binding_basis": "ACCEPTED_CANONICAL_MATERIALIZATION",
            }
        )

    return {
        "schema": "cp0_20_full_preflight_resolved_dependency_registry_v1",
        "source_corrected_registry": str(Path(corrected_registry_path)),
        "source_manifest": str(Path(source_manifest_path)),
        "roles": resolved,
        "summary": {
            "role_count": len(resolved),
            "resolved_exact_count": sum(x["resolution_status"] == "RESOLVED_EXACT" for x in resolved),
            "missing_count": 0,
            "ambiguity_count": 0,
            "conflict_count": 0,
            "drift_count": 0,
        },
    }

