from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from pathlib import Path
from typing import Any

from cp0_06b_core import CP0Error, assert_manifest_no_self_reference


HEX64 = re.compile(r"^[0-9a-f]{64}$")
SOURCE_FILENAME = "source_units.jsonl"
MANIFEST_FILENAME = "snapshot_manifest.json"


class CandidateRejected(RuntimeError):
    def __init__(
        self,
        code: str,
        reason: str,
        path: Path | None = None,
        details: dict[str, Any] | None = None,
    ):
        super().__init__(f"{code}: {reason}")
        self.code = code
        self.reason = reason
        self.path = str(path.resolve()) if path is not None else None
        self.details = details

    def as_record(self) -> dict[str, Any]:
        record = {"code": self.code, "reason": self.reason, "path": self.path}
        if self.details is not None:
            record["details"] = self.details
        return record


def sha256_file(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(block)
    return hasher.hexdigest()


def source_unit_record_count(path: Path) -> int:
    with path.open("rb") as stream:
        return sum(1 for _ in stream)


def normalized_windows_path(value: str | Path) -> dict[str, str]:
    absolute = str(Path(value).resolve(strict=False))
    normalized = unicodedata.normalize("NFC", absolute.replace("\\", "/"))
    return {
        "absolute_path": absolute,
        "normalized_path": normalized,
        "comparison_key": normalized.casefold(),
    }


def windows_path_sort_key(value: str | Path) -> tuple[str, str]:
    normalized = normalized_windows_path(value)
    return normalized["comparison_key"], normalized["normalized_path"]


def _require_hex64(value: Any, field: str) -> str:
    normalized = str(value).lower()
    if not HEX64.fullmatch(normalized):
        raise CandidateRejected("REGISTRY_SCHEMA_INVALID", f"{field} is not lowercase SHA-256")
    return normalized


def validate_registry_contract(registry: dict[str, Any]) -> None:
    top_level_fields = {
        "entries",
        "identity_effect_of_paths",
        "registry_derivation_source",
        "registry_derivation_source_identity_effect",
        "registry_schema",
        "resolution",
        "runtime_candidate_scope",
        "runtime_locator_selection",
    }
    if set(registry) != top_level_fields:
        raise CandidateRejected("REGISTRY_SCHEMA_INVALID", "top-level fields")
    if registry.get("registry_schema") != "cp0_06b_input_registry_v3":
        raise CandidateRejected("REGISTRY_SCHEMA_INVALID", "registry_schema")
    if registry.get("identity_effect_of_paths") != "none":
        raise CandidateRejected("REGISTRY_SCHEMA_INVALID", "identity_effect_of_paths")
    if not isinstance(registry.get("registry_derivation_source"), str) or not registry["registry_derivation_source"]:
        raise CandidateRejected("REGISTRY_SCHEMA_INVALID", "registry_derivation_source")
    if registry.get("registry_derivation_source_identity_effect") != "none":
        raise CandidateRejected("REGISTRY_SCHEMA_INVALID", "registry_derivation_source_identity_effect")
    if registry.get("resolution") != "separate_physical_source_and_logical_snapshot_identity_then_full_parent_closure":
        raise CandidateRejected("REGISTRY_SCHEMA_INVALID", "resolution")
    if registry.get("runtime_candidate_scope") != "all_fully_conforming_copies_under_authorized_project_root":
        raise CandidateRejected("REGISTRY_SCHEMA_INVALID", "runtime_candidate_scope")
    if registry.get("runtime_locator_selection") != "lexicographically_smallest_normalized_absolute_path":
        raise CandidateRejected("REGISTRY_SCHEMA_INVALID", "runtime_locator_selection")
    entries = registry.get("entries")
    if not isinstance(entries, list) or not entries:
        raise CandidateRejected("REGISTRY_SCHEMA_INVALID", "entries")
    spaces: set[str] = set()
    required = {
        "artifact_space",
        "expected_filename",
        "expected_physical_schema",
        "expected_logical_payload_schema",
        "expected_payload_serialization",
        "registry_derivation_source",
        "non_identity_metadata",
        "dataset_id",
        "accepted_parent_snapshot_id",
        "expected_snapshot_role",
        "expected_logical_snapshot_content_sha256",
        "expected_physical_source_units_sha256",
        "expected_source_units_byte_count",
        "expected_source_unit_count",
        "expected_snapshot_manifest_sha256",
        "expected_snapshot_manifest_byte_count",
        "expected_source_inventory_sha256",
        "expected_source_inventory_byte_count",
        "expected_lineage_manifest_sha256",
        "expected_lineage_manifest_byte_count",
        "required_sibling_artifact_identities",
        "required_sibling_physical_sha256_values",
        "required_external_sidecar_identities",
    }
    for entry in entries:
        if not isinstance(entry, dict) or set(entry) != required:
            raise CandidateRejected("REGISTRY_SCHEMA_INVALID", "entry required fields")
        space = str(entry["artifact_space"])
        if space not in {"rgbn", "hqan", "rgbc"} or space in spaces:
            raise CandidateRejected("REGISTRY_SCHEMA_INVALID", f"duplicate artifact_space {space}")
        spaces.add(space)
        if entry["expected_filename"] != SOURCE_FILENAME:
            raise CandidateRejected("REGISTRY_SCHEMA_INVALID", "expected_filename")
        expected_contract = {
            "rgbn": (
                "rgb",
                "natural_source",
                {"additional_properties": False, "exact_keys": ["layer1_occurrence_key", "text"], "types": {"layer1_occurrence_key": "string", "text": "string"}},
                {"additional_properties": False, "exact_keys": ["text"], "types": {"text": "string"}},
            ),
            "hqan": (
                "hotpotqa",
                "natural_source",
                {"additional_properties": False, "exact_keys": ["layer1_occurrence_key", "sentences", "title"], "types": {"layer1_occurrence_key": "string", "sentences": "array[string]", "title": "string"}},
                {"additional_properties": False, "exact_keys": ["sentences", "title"], "types": {"sentences": "array[string]", "title": "string"}},
            ),
            "rgbc": (
                "rgb",
                "original_benchmark_controlled_evidence",
                {"additional_properties": False, "exact_keys": ["layer1_occurrence_key", "text"], "types": {"layer1_occurrence_key": "string", "text": "string"}},
                {"additional_properties": False, "exact_keys": ["text"], "types": {"text": "string"}},
            ),
        }[space]
        dataset, role, physical_schema, logical_schema = expected_contract
        if entry["dataset_id"] != dataset or entry["expected_snapshot_role"] != role:
            raise CandidateRejected("REGISTRY_SCHEMA_INVALID", f"canonical identity {space}")
        if entry["expected_physical_schema"] != physical_schema:
            raise CandidateRejected("REGISTRY_SCHEMA_INVALID", f"physical schema {space}")
        if entry["expected_logical_payload_schema"] != logical_schema:
            raise CandidateRejected("REGISTRY_SCHEMA_INVALID", f"logical payload schema {space}")
        expected_serialization = {"allow_nan": False, "bom": False, "encoding": "utf-8", "ensure_ascii": False, "indentation": False, "separators": [",", ":"], "sort_keys": True, "trailing_lf": False}
        if entry["expected_payload_serialization"] != expected_serialization:
            raise CandidateRejected("REGISTRY_SCHEMA_INVALID", f"payload serialization {space}")
        if not isinstance(entry["registry_derivation_source"], str) or not entry["registry_derivation_source"]:
            raise CandidateRejected("REGISTRY_SCHEMA_INVALID", f"registry derivation source {space}")
        if entry["non_identity_metadata"] != {"path_values_identity_effect": "none"}:
            raise CandidateRejected("REGISTRY_SCHEMA_INVALID", f"non-identity metadata {space}")
        _require_hex64(entry["expected_logical_snapshot_content_sha256"], "logical hash")
        _require_hex64(entry["expected_physical_source_units_sha256"], "physical source hash")
        _require_hex64(entry["expected_snapshot_manifest_sha256"], "manifest hash")
        _require_hex64(entry["expected_source_inventory_sha256"], "source inventory hash")
        _require_hex64(entry["expected_lineage_manifest_sha256"], "lineage manifest hash")
        for field in (
            "expected_source_units_byte_count",
            "expected_source_unit_count",
            "expected_snapshot_manifest_byte_count",
            "expected_source_inventory_byte_count",
            "expected_lineage_manifest_byte_count",
        ):
            if type(entry[field]) is not int or entry[field] < 1:
                raise CandidateRejected("REGISTRY_SCHEMA_INVALID", field)
        roles = entry["required_sibling_artifact_identities"]
        physical = entry["required_sibling_physical_sha256_values"]
        sidecars = entry["required_external_sidecar_identities"]
        if not isinstance(roles, dict) or len(roles) < 4:
            raise CandidateRejected("REGISTRY_SCHEMA_INVALID", "sibling roles")
        if not isinstance(physical, dict) or set(physical) != set(roles.values()):
            raise CandidateRejected("REGISTRY_SCHEMA_INVALID", "sibling physical identities")
        for filename, identity in physical.items():
            if not isinstance(identity, dict) or set(identity) != {
                "expected_byte_count",
                "expected_physical_sha256",
            }:
                raise CandidateRejected("REGISTRY_SCHEMA_INVALID", f"sibling identity {filename}")
            if type(identity["expected_byte_count"]) is not int or identity["expected_byte_count"] < 0:
                raise CandidateRejected("REGISTRY_SCHEMA_INVALID", f"sibling byte count {filename}")
            _require_hex64(identity["expected_physical_sha256"], f"sibling hash {filename}")
        expected_targets = {SOURCE_FILENAME, MANIFEST_FILENAME, *map(str, roles.values())}
        if not isinstance(sidecars, dict) or len(sidecars) != len(expected_targets):
            raise CandidateRejected("REGISTRY_SCHEMA_INVALID", "sidecar identities")
        observed_targets = set()
        for sidecar_name, identity in sidecars.items():
            if not isinstance(identity, dict) or set(identity) != {
                "expected_byte_count",
                "expected_declared_target_sha256",
                "expected_physical_sha256",
                "target_filename",
            }:
                raise CandidateRejected("REGISTRY_SCHEMA_INVALID", f"sidecar identity {sidecar_name}")
            target = str(identity["target_filename"])
            if sidecar_name != f"{target}.sha256":
                raise CandidateRejected("REGISTRY_SCHEMA_INVALID", f"sidecar target {sidecar_name}")
            if type(identity["expected_byte_count"]) is not int or identity["expected_byte_count"] < 1:
                raise CandidateRejected("REGISTRY_SCHEMA_INVALID", f"sidecar byte count {sidecar_name}")
            _require_hex64(identity["expected_declared_target_sha256"], f"sidecar declared hash {sidecar_name}")
            _require_hex64(identity["expected_physical_sha256"], f"sidecar physical hash {sidecar_name}")
            observed_targets.add(target)
        if observed_targets != expected_targets:
            raise CandidateRejected("REGISTRY_SCHEMA_INVALID", "sidecar target closure")
    if spaces != {"rgbn", "hqan", "rgbc"}:
        raise CandidateRejected("REGISTRY_SCHEMA_INVALID", "artifact spaces")


def verify_physical_source_file(source_path: Path, entry: dict[str, Any]) -> str:
    if not source_path.is_file():
        raise CandidateRejected("REQUIRED_SOURCE_FILE_MISSING", str(source_path), source_path)
    actual = sha256_file(source_path)
    expected = _require_hex64(entry["expected_physical_source_units_sha256"], "physical source hash")
    if actual != expected:
        raise CandidateRejected(
            "PHYSICAL_SOURCE_SHA256_MISMATCH",
            f"calculated={actual} expected={expected}",
            source_path,
        )
    return actual


def verify_source_units_byte_count(source_path: Path, entry: dict[str, Any]) -> int:
    actual = source_path.stat().st_size
    expected = int(entry["expected_source_units_byte_count"])
    if actual != expected:
        raise CandidateRejected(
            "SOURCE_UNITS_BYTE_COUNT_MISMATCH", f"observed={actual} expected={expected}", source_path
        )
    return actual


def verify_source_unit_record_count(source_path: Path, entry: dict[str, Any]) -> int:
    actual = source_unit_record_count(source_path)
    expected = int(entry["expected_source_unit_count"])
    if actual != expected:
        raise CandidateRejected(
            "SOURCE_UNIT_COUNT_MISMATCH", f"observed={actual} expected={expected}", source_path
        )
    return actual


def verify_canonical_manifest_physical_hash(manifest_path: Path, entry: dict[str, Any]) -> str:
    if not manifest_path.is_file():
        raise CandidateRejected("PARENT_MANIFEST_MISSING", str(manifest_path), manifest_path)
    observed_bytes = manifest_path.stat().st_size
    expected_bytes = int(entry["expected_snapshot_manifest_byte_count"])
    if observed_bytes != expected_bytes:
        raise CandidateRejected(
            "PARENT_MANIFEST_BYTE_COUNT_MISMATCH",
            f"observed={observed_bytes} expected={expected_bytes}",
            manifest_path,
        )
    actual = sha256_file(manifest_path)
    expected = _require_hex64(entry["expected_snapshot_manifest_sha256"], "manifest hash")
    if actual != expected:
        raise CandidateRejected(
            "PARENT_MANIFEST_SHA256_MISMATCH",
            f"calculated={actual} expected={expected}",
            manifest_path,
        )
    return actual


def _read_sidecar(sidecar_path: Path, expected_target_filename: str) -> str:
    if not sidecar_path.is_file():
        raise CandidateRejected("REQUIRED_SIDECAR_MISSING", str(sidecar_path), sidecar_path)
    try:
        parts = sidecar_path.read_text(encoding="ascii").strip().split()
    except (UnicodeError, OSError) as exc:
        raise CandidateRejected("SIDECAR_FORMAT_INVALID", str(exc), sidecar_path) from exc
    if not parts or not HEX64.fullmatch(parts[0].lower()):
        raise CandidateRejected("SIDECAR_FORMAT_INVALID", "missing SHA-256", sidecar_path)
    if len(parts) > 1 and Path(parts[-1]).name != expected_target_filename:
        raise CandidateRejected(
            "SIDECAR_TARGET_FILENAME_MISMATCH",
            f"declared={parts[-1]} expected={expected_target_filename}",
            sidecar_path,
        )
    return parts[0].lower()


def verify_external_sidecar(
    directory: Path,
    sidecar_name: str,
    identity: dict[str, Any],
    target_actual_sha256: str,
) -> dict[str, Any]:
    sidecar_path = directory / sidecar_name
    if not sidecar_path.is_file():
        raise CandidateRejected("REQUIRED_SIDECAR_MISSING", sidecar_name, sidecar_path)
    observed_bytes = sidecar_path.stat().st_size
    expected_bytes = int(identity["expected_byte_count"])
    if observed_bytes != expected_bytes:
        raise CandidateRejected(
            "SIDECAR_BYTE_COUNT_MISMATCH",
            f"{sidecar_name}: observed={observed_bytes} expected={expected_bytes}",
            sidecar_path,
        )
    actual_sidecar_hash = sha256_file(sidecar_path)
    expected_sidecar_hash = _require_hex64(
        identity["expected_physical_sha256"], f"{sidecar_name} physical hash"
    )
    if actual_sidecar_hash != expected_sidecar_hash:
        raise CandidateRejected(
            "SIDECAR_PHYSICAL_SHA256_MISMATCH",
            f"{sidecar_name}: calculated={actual_sidecar_hash} expected={expected_sidecar_hash}",
            sidecar_path,
        )
    target_filename = str(identity["target_filename"])
    declared = _read_sidecar(sidecar_path, target_filename)
    registry_declared = _require_hex64(
        identity["expected_declared_target_sha256"], f"{sidecar_name} declared target hash"
    )
    if declared != registry_declared or declared != target_actual_sha256:
        raise CandidateRejected(
            "SIDECAR_DECLARED_TARGET_SHA256_MISMATCH",
            f"{sidecar_name}: declared={declared} registry={registry_declared} actual={target_actual_sha256}",
            sidecar_path,
        )
    return {
        "sidecar_path": str(sidecar_path.resolve()),
        "sidecar_byte_count": observed_bytes,
        "sidecar_file_sha256": actual_sidecar_hash,
        "declared_target_sha256": declared,
        "verification_status": "VERIFIED",
    }


def verify_manifest_self_reference(manifest: dict[str, Any], manifest_path: Path) -> None:
    try:
        assert_manifest_no_self_reference(manifest)
    except CP0Error as exc:
        raise CandidateRejected("MANIFEST_SELF_REFERENCE_PROHIBITED", str(exc), manifest_path) from exc


def verify_logical_snapshot_identity(
    manifest: dict[str, Any], entry: dict[str, Any], manifest_path: Path
) -> str:
    actual = str(manifest.get("snapshot_content_sha256", "")).lower()
    expected = _require_hex64(
        entry["expected_logical_snapshot_content_sha256"], "logical snapshot hash"
    )
    if actual != expected:
        raise CandidateRejected(
            "LOGICAL_SNAPSHOT_SHA256_MISMATCH",
            f"manifest={actual} expected={expected}",
            manifest_path,
        )
    return actual


def verify_artifact_space_assignment(
    manifest: dict[str, Any], entry: dict[str, Any], manifest_path: Path
) -> None:
    expected = (
        str(entry["dataset_id"]),
        str(entry["expected_snapshot_role"]),
        str(entry["accepted_parent_snapshot_id"]),
    )
    actual = (
        str(manifest.get("dataset_id", "")),
        str(manifest.get("snapshot_role", "")),
        str(manifest.get("snapshot_id", "")),
    )
    if actual != expected:
        raise CandidateRejected(
            "ARTIFACT_SPACE_ASSIGNMENT_MISMATCH",
            f"observed={actual!r} expected={expected!r}",
            manifest_path,
        )


def reconcile_manifest_source_units_hash(
    manifest: dict[str, Any], source_hash: str, entry: dict[str, Any], manifest_path: Path
) -> None:
    artifact_hashes = manifest.get("artifact_hashes")
    if not isinstance(artifact_hashes, dict):
        raise CandidateRejected("PARENT_MANIFEST_STRUCTURE_INVALID", "artifact_hashes", manifest_path)
    declared = str(artifact_hashes.get(SOURCE_FILENAME, "")).lower()
    expected = str(entry["expected_physical_source_units_sha256"]).lower()
    if declared != source_hash or declared != expected:
        raise CandidateRejected(
            "MANIFEST_SOURCE_UNITS_SHA256_MISMATCH",
            f"manifest={declared} calculated={source_hash} registry={expected}",
            manifest_path,
        )


def verify_required_sibling_artifacts(
    directory: Path, manifest: dict[str, Any], entry: dict[str, Any]
) -> tuple[dict[str, Any], dict[str, str]]:
    roles = entry["required_sibling_artifact_identities"]
    physical = entry["required_sibling_physical_sha256_values"]
    if not isinstance(roles, dict) or not isinstance(physical, dict):
        raise CandidateRejected("REGISTRY_SCHEMA_INVALID", "sibling identities")
    artifact_hashes = manifest.get("artifact_hashes")
    if not isinstance(artifact_hashes, dict):
        raise CandidateRejected("PARENT_MANIFEST_STRUCTURE_INVALID", "artifact_hashes", directory)
    results: dict[str, Any] = {}
    actual_hashes: dict[str, str] = {}
    for role, filename_value in sorted(roles.items()):
        filename = str(filename_value)
        identity = physical.get(filename)
        if not isinstance(identity, dict):
            raise CandidateRejected("REGISTRY_SCHEMA_INVALID", f"missing sibling identity {filename}")
        path = directory / filename
        if not path.is_file():
            raise CandidateRejected("REQUIRED_SIBLING_MISSING", filename, path)
        actual_bytes = path.stat().st_size
        expected_bytes = int(identity["expected_byte_count"])
        if actual_bytes != expected_bytes:
            raise CandidateRejected(
                "SIBLING_BYTE_COUNT_MISMATCH",
                f"{filename}: observed={actual_bytes} expected={expected_bytes}",
                path,
            )
        actual_hash = sha256_file(path)
        expected_hash = _require_hex64(
            identity["expected_physical_sha256"], f"{filename} physical hash"
        )
        if actual_hash != expected_hash:
            raise CandidateRejected(
                "SIBLING_PHYSICAL_SHA256_MISMATCH",
                f"{filename}: calculated={actual_hash} expected={expected_hash}",
                path,
            )
        manifest_hash = str(artifact_hashes.get(filename, "")).lower()
        if manifest_hash != actual_hash:
            raise CandidateRejected(
                "MANIFEST_SIBLING_SHA256_MISMATCH",
                f"{filename}: manifest={manifest_hash} actual={actual_hash}",
                path,
            )
        actual_hashes[filename] = actual_hash
        results[role] = {
            "path": str(path.resolve()),
            "filename": filename,
            "byte_count": actual_bytes,
            "physical_sha256": actual_hash,
            "verification_status": "VERIFIED",
        }
    return results, actual_hashes


def verify_required_sibling_sidecars(
    directory: Path,
    entry: dict[str, Any],
    target_hashes: dict[str, str],
) -> dict[str, Any]:
    identities = entry["required_external_sidecar_identities"]
    if not isinstance(identities, dict):
        raise CandidateRejected("REGISTRY_SCHEMA_INVALID", "sidecar identities")
    results: dict[str, Any] = {}
    for sidecar_name, identity in sorted(identities.items()):
        if not isinstance(identity, dict):
            raise CandidateRejected("REGISTRY_SCHEMA_INVALID", f"sidecar {sidecar_name}")
        target_filename = str(identity["target_filename"])
        target_hash = target_hashes.get(target_filename)
        if target_hash is None:
            raise CandidateRejected(
                "REGISTRY_SCHEMA_INVALID", f"sidecar target absent {target_filename}"
            )
        results[sidecar_name] = verify_external_sidecar(
            directory, sidecar_name, identity, target_hash
        )
    return results


def validate_candidate(source_path: Path, entry: dict[str, Any]) -> dict[str, Any]:
    source_path = source_path.resolve()
    directory = source_path.parent
    source_hash = verify_physical_source_file(source_path, entry)
    source_bytes = verify_source_units_byte_count(source_path, entry)
    source_count = verify_source_unit_record_count(source_path, entry)

    manifest_path = directory / MANIFEST_FILENAME
    manifest_hash = verify_canonical_manifest_physical_hash(manifest_path, entry)
    identities = entry["required_external_sidecar_identities"]
    if not isinstance(identities, dict) or "snapshot_manifest.json.sha256" not in identities:
        raise CandidateRejected("REGISTRY_SCHEMA_INVALID", "manifest sidecar identity")
    manifest_sidecar = verify_external_sidecar(
        directory,
        "snapshot_manifest.json.sha256",
        identities["snapshot_manifest.json.sha256"],
        manifest_hash,
    )

    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise CandidateRejected("PARENT_MANIFEST_STRUCTURE_INVALID", str(exc), manifest_path) from exc
    if not isinstance(manifest, dict):
        raise CandidateRejected("PARENT_MANIFEST_STRUCTURE_INVALID", "root is not object", manifest_path)
    logical_hash = verify_logical_snapshot_identity(manifest, entry, manifest_path)
    if manifest.get("source_unit_count") != source_count:
        raise CandidateRejected(
            "MANIFEST_SOURCE_UNIT_COUNT_MISMATCH",
            f"manifest={manifest.get('source_unit_count')} observed={source_count}",
            manifest_path,
        )
    reconcile_manifest_source_units_hash(manifest, source_hash, entry, manifest_path)

    sibling_results, sibling_hashes = verify_required_sibling_artifacts(
        directory, manifest, entry
    )
    target_hashes = {
        SOURCE_FILENAME: source_hash,
        MANIFEST_FILENAME: manifest_hash,
        **sibling_hashes,
    }
    sidecar_results = verify_required_sibling_sidecars(directory, entry, target_hashes)
    sidecar_results["snapshot_manifest.json.sha256"] = manifest_sidecar
    verify_artifact_space_assignment(manifest, entry, manifest_path)
    verify_manifest_self_reference(manifest, manifest_path)

    artifact_records = {
        SOURCE_FILENAME: {
            "logical_role": "source_units",
            "path": str(source_path),
            "byte_count": source_bytes,
            "sha256": source_hash,
        },
        MANIFEST_FILENAME: {
            "logical_role": "snapshot_manifest",
            "path": str(manifest_path.resolve()),
            "byte_count": manifest_path.stat().st_size,
            "sha256": manifest_hash,
        },
    }
    for role, result in sibling_results.items():
        artifact_records[result["filename"]] = {
            "logical_role": role,
            "path": result["path"],
            "byte_count": result["byte_count"],
            "sha256": result["physical_sha256"],
        }
    protected_files = []
    for filename, record in sorted(artifact_records.items()):
        sidecar = sidecar_results[f"{filename}.sha256"]
        protected_files.append(
            {
                **record,
                "sidecar_path": sidecar["sidecar_path"],
                "sidecar_byte_count": sidecar["sidecar_byte_count"],
                "sidecar_sha256": sidecar["sidecar_file_sha256"],
            }
        )

    normalized = normalized_windows_path(source_path)
    return {
        "artifact_space": str(entry["artifact_space"]),
        "candidate_status": "CONFORMING",
        "original_absolute_path": normalized["absolute_path"],
        "normalized_absolute_path": normalized["normalized_path"],
        "physical_source_units_file_sha256": source_hash,
        "logical_snapshot_content_sha256": logical_hash,
        "source_units_record_count": source_count,
        "source_units_byte_count": source_bytes,
        "accepted_parent_snapshot_id": str(entry["accepted_parent_snapshot_id"]),
        "snapshot_role": str(entry["expected_snapshot_role"]),
        "canonical_manifest_path": str(manifest_path.resolve()),
        "canonical_manifest_file_sha256": manifest_hash,
        "canonical_manifest_byte_count": manifest_path.stat().st_size,
        "manifest_sidecar_verification": manifest_sidecar,
        "required_sibling_artifact_identities": sibling_results,
        "sidecar_verification_results": sidecar_results,
        "sibling_verification_result": "VERIFIED",
        "protected_files": protected_files,
        "identity_effect_of_paths": "none",
    }


def enumerate_candidates(project_root: Path, entry: dict[str, Any]) -> dict[str, Any]:
    filename = str(entry["expected_filename"])
    conforming: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    for source_path in project_root.rglob(filename):
        if not source_path.is_file():
            continue
        try:
            conforming.append(validate_candidate(source_path, entry))
        except CandidateRejected as exc:
            rejected.append(exc.as_record())
        except OSError as exc:
            rejected.append(
                CandidateRejected("CANDIDATE_IO_ERROR", str(exc), source_path).as_record()
            )
    conforming.sort(key=lambda item: windows_path_sort_key(item["original_absolute_path"]))
    rejected.sort(key=lambda item: windows_path_sort_key(str(item.get("path") or "")))
    return {
        "scanned_candidate_count": len(conforming) + len(rejected),
        "conforming_candidates": conforming,
        "rejected_candidates": rejected,
    }


def classify_conforming_candidates(
    entry: dict[str, Any], enumeration: dict[str, Any]
) -> dict[str, Any]:
    candidates = list(enumeration["conforming_candidates"])
    if not candidates:
        raise CandidateRejected(
            "REQUIRED_INPUT_NOT_FOUND",
            f"no fully conforming candidate for {entry['artifact_space']}",
            details={
                "artifact_space": entry["artifact_space"],
                "scanned_candidate_count": enumeration["scanned_candidate_count"],
                "rejected_candidates": enumeration["rejected_candidates"],
            },
        )
    identity_fields = (
        "artifact_space",
        "physical_source_units_file_sha256",
        "logical_snapshot_content_sha256",
        "source_units_record_count",
        "source_units_byte_count",
        "accepted_parent_snapshot_id",
        "snapshot_role",
        "canonical_manifest_file_sha256",
        "canonical_manifest_byte_count",
        "sibling_verification_result",
    )
    baseline = tuple(candidates[0][field] for field in identity_fields)
    for candidate in candidates[1:]:
        if tuple(candidate[field] for field in identity_fields) != baseline:
            raise CandidateRejected(
                "AMBIGUOUS_CONFORMING_CANDIDATES",
                f"identity mismatch for {entry['artifact_space']}",
            )
    selected = candidates[0]
    selected["candidate_status"] = "SELECTED_RUNTIME_LOCATOR"
    alternates = []
    for candidate in candidates[1:]:
        candidate["candidate_status"] = "VERIFIED_IDENTICAL_ALTERNATE_COPY"
        alternates.append(candidate)
    return {
        "artifact_space": selected["artifact_space"],
        "accepted_parent_snapshot_id": selected["accepted_parent_snapshot_id"],
        "snapshot_role": selected["snapshot_role"],
        "logical_snapshot_content_sha256": selected["logical_snapshot_content_sha256"],
        "physical_source_units_file_sha256": selected["physical_source_units_file_sha256"],
        "source_units_record_count": selected["source_units_record_count"],
        "source_units_byte_count": selected["source_units_byte_count"],
        "canonical_manifest_file_sha256": selected["canonical_manifest_file_sha256"],
        "canonical_manifest_path": selected["canonical_manifest_path"],
        "selected_source_units_path": selected["original_absolute_path"],
        "selected_source_inventory_path": selected["required_sibling_artifact_identities"]["source_inventory"]["path"],
        "selected_lineage_manifest_path": selected["required_sibling_artifact_identities"]["lineage_manifest"]["path"],
        "selected_snapshot_manifest_path": selected["canonical_manifest_path"],
        "expected_physical_source_units_sha256": entry["expected_physical_source_units_sha256"],
        "expected_logical_snapshot_content_sha256": entry["expected_logical_snapshot_content_sha256"],
        "selected_runtime_locator": selected["original_absolute_path"],
        "all_conforming_candidate_paths": [
            candidate["original_absolute_path"] for candidate in candidates
        ],
        "all_conforming_candidates": candidates,
        "verified_identical_alternate_copies": alternates,
        "rejected_candidates": enumeration["rejected_candidates"],
        "required_sibling_artifact_identities": selected[
            "required_sibling_artifact_identities"
        ],
        "sidecar_verification_results": selected["sidecar_verification_results"],
        "protected_files": selected["protected_files"],
        "candidate_selection_rule": "lexicographically_smallest_normalized_absolute_path",
        "path_normalization_rule": "absolute_forward_slash_unicode_nfc_casefold_then_ordinal",
        "identity_effect_of_paths": "none",
    }


def build_resolved_registry(
    project_root: Path, registry: dict[str, Any]
) -> dict[str, Any]:
    validate_registry_contract(registry)
    resolved_entries = []
    for entry in registry["entries"]:
        enumeration = enumerate_candidates(project_root.resolve(), entry)
        resolved_entries.append(classify_conforming_candidates(entry, enumeration))
    return {
        "registry_schema": "cp0_06b_resolved_input_registry_v3",
        "source_registry_schema": "cp0_06b_input_registry_v3",
        "entries": resolved_entries,
        "runtime_candidate_scope": "all_fully_conforming_copies_under_authorized_project_root",
        "runtime_locator_selection": "lexicographically_smallest_normalized_absolute_path",
        "alternate_candidate_classification": "VERIFIED_IDENTICAL_ALTERNATE_COPY",
        "identity_effect_of_paths": "none",
    }
