from __future__ import annotations

import hashlib
import json
from itertools import zip_longest
from pathlib import Path
from typing import Any

from cp0_06b_core import CP0Error, canonical_json_bytes


ADAPTER_VERSION = "cp0_06b_layer1_adapter_v1_a2"
LOGICAL_KEYS = {
    "dataset_id",
    "snapshot_role",
    "layer1_occurrence_key",
    "retrievable_payload",
    "payload_sha256",
}
RGB_PHYSICAL_KEYS = {"layer1_occurrence_key", "text"}
HQA_PHYSICAL_KEYS = {"layer1_occurrence_key", "title", "sentences"}
INVENTORY_KEYS = {
    "dataset_id",
    "layer1_occurrence_key",
    "payload_byte_size",
    "payload_sha256",
    "snapshot_role",
}
RGB_LINEAGE_KEYS = {
    "dataset_id",
    "extraction_timestamp_utc",
    "layer1_occurrence_key",
    "payload_sha256",
    "raw_artifact_id",
    "raw_field_path",
    "raw_item_path",
    "raw_path",
    "raw_record_id",
    "raw_record_index",
    "snapshot_role",
}
HQA_LINEAGE_KEYS = {
    "dataset_id",
    "extraction_timestamp_utc",
    "layer1_occurrence_key",
    "payload_sha256",
    "raw_artifact_id",
    "raw_context_index",
    "raw_path",
    "raw_record_id",
    "raw_record_index",
    "snapshot_role",
}


def _blocked(code: str, space: str, stage: str, message: str) -> None:
    raise CP0Error(code, f"artifact_space={space}; stage={stage}; {message}")


def _static_identity(space: str) -> tuple[str, str]:
    if space == "rgbn":
        return "rgb", "natural_source"
    if space == "hqan":
        return "hotpotqa", "natural_source"
    if space == "rgbc":
        return "rgb", "original_benchmark_controlled_evidence"
    _blocked("BLOCKED_LAYER1_ARTIFACT_METADATA_MISMATCH", space, "static_mapping", "unknown artifact space")
    raise AssertionError("unreachable")


def _require_object_with_exact_keys(value: Any, keys: set[str], space: str, stage: str) -> dict[str, Any]:
    if not isinstance(value, dict) or set(value) != keys:
        observed = sorted(value) if isinstance(value, dict) else type(value).__name__
        _blocked(
            "BLOCKED_LAYER1_SOURCE_UNIT_SCHEMA_MISMATCH" if stage == "physical_schema" else "BLOCKED_LAYER1_OCCURRENCE_SIDECAR_JOIN_FAILURE",
            space,
            stage,
            f"expected_keys={sorted(keys)!r}; observed={observed!r}",
        )
    return value


def _require_occurrence_key(value: Any, space: str) -> str:
    if not isinstance(value, str) or value == "":
        _blocked(
            "BLOCKED_LAYER1_OCCURRENCE_KEY_TYPE_OR_VALUE",
            space,
            "physical_schema",
            f"occurrence key must already be a nonempty string; observed_type={type(value).__name__}",
        )
    return value


def _key_marker(value: str) -> bytes:
    return hashlib.sha256(value.encode("utf-8", "strict")).digest()


def _payload(space: str, physical: dict[str, Any]) -> tuple[Any, bytes]:
    if space in {"rgbn", "rgbc"}:
        if not isinstance(physical["text"], str):
            _blocked("BLOCKED_LAYER1_SOURCE_UNIT_SCHEMA_MISMATCH", space, "physical_schema", "text is not a string")
        payload = {"text": physical["text"]}
        return payload, canonical_json_bytes(payload)
    if not isinstance(physical["title"], str):
        _blocked("BLOCKED_LAYER1_SOURCE_UNIT_SCHEMA_MISMATCH", space, "physical_schema", "title is not a string")
    sentences = physical["sentences"]
    if not isinstance(sentences, list) or any(not isinstance(item, str) for item in sentences):
        _blocked("BLOCKED_LAYER1_SOURCE_UNIT_SCHEMA_MISMATCH", space, "physical_schema", "sentences is not an array of strings")
    payload = {"title": physical["title"], "sentences": list(sentences)}
    return payload, canonical_json_bytes(payload)


def adapt_physical_record(
    artifact_space: str,
    physical_record: dict[str, Any],
    inventory_record: dict[str, Any],
    lineage_record: dict[str, Any],
    registry_entry: dict[str, Any],
) -> dict[str, Any]:
    """Validate one accepted physical occurrence and construct one logical record."""
    expected_physical_keys = HQA_PHYSICAL_KEYS if artifact_space == "hqan" else RGB_PHYSICAL_KEYS
    physical = _require_object_with_exact_keys(physical_record, expected_physical_keys, artifact_space, "physical_schema")
    occurrence_key = _require_occurrence_key(physical["layer1_occurrence_key"], artifact_space)
    inventory = _require_object_with_exact_keys(inventory_record, INVENTORY_KEYS, artifact_space, "source_inventory_join")
    lineage_keys = HQA_LINEAGE_KEYS if artifact_space == "hqan" else RGB_LINEAGE_KEYS
    lineage = _require_object_with_exact_keys(lineage_record, lineage_keys, artifact_space, "lineage_join")

    dataset_id, snapshot_role = _static_identity(artifact_space)
    registry_identity = (
        registry_entry.get("artifact_space"),
        registry_entry.get("dataset_id"),
        registry_entry.get("expected_snapshot_role"),
    )
    expected_registry_identity = (artifact_space, dataset_id, snapshot_role)
    if registry_identity != expected_registry_identity:
        code = "BLOCKED_LAYER1_UNAUTHORIZED_ROLE_TRANSLATION" if artifact_space == "rgbc" else "BLOCKED_LAYER1_ARTIFACT_METADATA_MISMATCH"
        _blocked(code, artifact_space, "registry_identity", f"observed={registry_identity!r}; expected={expected_registry_identity!r}")

    if inventory["layer1_occurrence_key"] != occurrence_key or lineage["layer1_occurrence_key"] != occurrence_key:
        _blocked(
            "BLOCKED_LAYER1_OCCURRENCE_SIDECAR_JOIN_FAILURE",
            artifact_space,
            "occurrence_join",
            f"source={occurrence_key!r}; inventory={inventory['layer1_occurrence_key']!r}; lineage={lineage['layer1_occurrence_key']!r}",
        )
    for name, record in (("source_inventory", inventory), ("lineage", lineage)):
        if record["dataset_id"] != dataset_id:
            _blocked("BLOCKED_LAYER1_ARTIFACT_METADATA_MISMATCH", artifact_space, name, f"dataset={record['dataset_id']!r}; expected={dataset_id!r}")
        if record["snapshot_role"] != snapshot_role:
            _blocked("BLOCKED_LAYER1_CANONICAL_SNAPSHOT_ROLE_MISMATCH", artifact_space, name, f"role={record['snapshot_role']!r}; expected={snapshot_role!r}")

    payload, payload_bytes = _payload(artifact_space, physical)
    calculated_payload_hash = hashlib.sha256(payload_bytes).hexdigest()
    accepted_hashes = (inventory["payload_sha256"], lineage["payload_sha256"])
    if accepted_hashes != (calculated_payload_hash, calculated_payload_hash):
        _blocked(
            "BLOCKED_LAYER1_PAYLOAD_HASH_MISMATCH",
            artifact_space,
            "payload_hash_reconciliation",
            f"calculated={calculated_payload_hash}; inventory={accepted_hashes[0]}; lineage={accepted_hashes[1]}",
        )
    if inventory["payload_byte_size"] != len(payload_bytes):
        _blocked(
            "BLOCKED_LAYER1_PAYLOAD_BYTE_COUNT_MISMATCH",
            artifact_space,
            "payload_byte_size_reconciliation",
            f"calculated_bytes={len(payload_bytes)}; inventory_bytes={inventory['payload_byte_size']}",
        )

    logical = {
        "dataset_id": dataset_id,
        "snapshot_role": snapshot_role,
        "layer1_occurrence_key": occurrence_key,
        "retrievable_payload": payload,
        "payload_sha256": calculated_payload_hash,
    }
    if set(logical) != LOGICAL_KEYS:
        raise AssertionError("adapter emitted an invalid internal logical record")
    return logical


def canonical_logical_record_bytes(logical_record: dict[str, Any]) -> bytes:
    if not isinstance(logical_record, dict) or set(logical_record) != LOGICAL_KEYS:
        raise CP0Error("BLOCKED_LAYER1_LOGICAL_SNAPSHOT_RECONSTRUCTION_MISMATCH", "logical record does not have the exact five-field schema")
    space = None
    if logical_record.get("dataset_id") == "hotpotqa":
        space = "hqan"
    elif logical_record.get("dataset_id") == "rgb" and logical_record.get("snapshot_role") == "natural_source":
        space = "rgbn"
    elif logical_record.get("dataset_id") == "rgb" and logical_record.get("snapshot_role") == "original_benchmark_controlled_evidence":
        space = "rgbc"
    payload = logical_record.get("retrievable_payload")
    if space in {"rgbn", "rgbc"}:
        valid_payload = isinstance(payload, dict) and set(payload) == {"text"} and isinstance(payload["text"], str)
    elif space == "hqan":
        valid_payload = (
            isinstance(payload, dict)
            and set(payload) == {"title", "sentences"}
            and isinstance(payload["title"], str)
            and isinstance(payload["sentences"], list)
            and all(isinstance(value, str) for value in payload["sentences"])
        )
    else:
        valid_payload = False
    if not valid_payload:
        raise CP0Error(
            "BLOCKED_LAYER1_LOGICAL_PAYLOAD_SCHEMA_MISMATCH",
            f"dataset={logical_record.get('dataset_id')!r}; role={logical_record.get('snapshot_role')!r}; observed_payload_type={type(payload).__name__}",
        )
    return canonical_json_bytes(logical_record) + b"\n"


def iter_adapted_records(
    artifact_space: str,
    source_units_path: Path,
    source_inventory_path: Path,
    lineage_manifest_path: Path,
    registry_entry: dict[str, Any],
):
    """Yield validated logical records from the three accepted physical streams."""
    seen_source: set[str] = set()
    seen_inventory: set[str] = set()
    seen_lineage: set[str] = set()
    count = 0
    previous_key: str | None = None
    missing = object()
    rows = zip_longest(
        _jsonl_records(source_units_path, artifact_space, "source_units"),
        _jsonl_records(source_inventory_path, artifact_space, "source_inventory"),
        _jsonl_records(lineage_manifest_path, artifact_space, "lineage_manifest"),
        fillvalue=missing,
    )
    for index, (physical, inventory, lineage) in enumerate(rows):
        if physical is missing or inventory is missing or lineage is missing:
            _blocked("BLOCKED_LAYER1_OCCURRENCE_SIDECAR_JOIN_FAILURE", artifact_space, "occurrence_closure", f"record streams differ in length at index={index}")
        physical_key = physical.get("layer1_occurrence_key") if isinstance(physical, dict) else None
        inventory_key = inventory.get("layer1_occurrence_key") if isinstance(inventory, dict) else None
        lineage_key = lineage.get("layer1_occurrence_key") if isinstance(lineage, dict) else None
        for key, seen, source_name in ((physical_key, seen_source, "source_units"), (inventory_key, seen_inventory, "source_inventory"), (lineage_key, seen_lineage, "lineage_manifest")):
            marker = _key_marker(key) if isinstance(key, str) else None
            if marker is not None and marker in seen:
                _blocked("BLOCKED_LAYER1_OCCURRENCE_KEY_DUPLICATE", artifact_space, source_name, f"occurrence_key={key!r}")
            if marker is not None:
                seen.add(marker)
        if isinstance(physical_key, str) and previous_key is not None and physical_key <= previous_key:
            _blocked("BLOCKED_LAYER1_LOGICAL_SNAPSHOT_RECONSTRUCTION_MISMATCH", artifact_space, "accepted_ordering", f"previous={previous_key!r}; observed={physical_key!r}")
        previous_key = physical_key if isinstance(physical_key, str) else previous_key
        yield adapt_physical_record(artifact_space, physical, inventory, lineage, registry_entry)
        count += 1
    expected_count = int(registry_entry.get("expected_source_unit_count", count))
    if count != expected_count or len(seen_source) != count or len(seen_inventory) != count or len(seen_lineage) != count:
        _blocked("BLOCKED_LAYER1_OCCURRENCE_SIDECAR_JOIN_FAILURE", artifact_space, "occurrence_closure", f"records={count}; expected={expected_count}; source_keys={len(seen_source)}; inventory_keys={len(seen_inventory)}; lineage_keys={len(seen_lineage)}")


def _sha256_file(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(block)
    return hasher.hexdigest()


def _jsonl_records(path: Path, space: str, stage: str):
    with path.open("rb") as stream:
        for line_number, line in enumerate(stream, 1):
            if not line.endswith(b"\n") or line.endswith(b"\r\n"):
                _blocked("BLOCKED_LAYER1_SOURCE_UNIT_SCHEMA_MISMATCH", space, stage, f"line={line_number}; expected exact LF terminator")
            try:
                yield json.loads(line[:-1].decode("utf-8", "strict"))
            except (UnicodeError, json.JSONDecodeError) as exc:
                _blocked("BLOCKED_LAYER1_SOURCE_UNIT_SCHEMA_MISMATCH", space, stage, f"line={line_number}; {exc}")


def _verify_sidecar(path: Path, target: Path, identity: dict[str, Any], space: str) -> dict[str, Any]:
    if not path.is_file():
        _blocked("BLOCKED_LAYER1_ARTIFACT_METADATA_MISMATCH", space, "sidecar_closure", f"missing={path.name}")
    actual_hash = _sha256_file(path)
    actual_bytes = path.stat().st_size
    target_hash = _sha256_file(target)
    if actual_hash != identity.get("expected_physical_sha256") or actual_bytes != identity.get("expected_byte_count"):
        _blocked("BLOCKED_LAYER1_ARTIFACT_METADATA_MISMATCH", space, "sidecar_closure", f"sidecar={path.name}; bytes={actual_bytes}; sha256={actual_hash}")
    try:
        parts = path.read_text(encoding="ascii").strip().split()
    except (OSError, UnicodeError) as exc:
        _blocked("BLOCKED_LAYER1_ARTIFACT_METADATA_MISMATCH", space, "sidecar_closure", f"sidecar={path.name}; {exc}")
    if len(parts) != 2 or parts[1] != target.name or parts[0] != target_hash or parts[0] != identity.get("expected_declared_target_sha256"):
        _blocked("BLOCKED_LAYER1_ARTIFACT_METADATA_MISMATCH", space, "sidecar_closure", f"sidecar={path.name}; declaration mismatch")
    return {"path": str(path.resolve()), "bytes": actual_bytes, "sha256": actual_hash, "declared_target_sha256": target_hash, "status": "VERIFIED"}


def _verify_artifact_closure(directory: Path, entry: dict[str, Any]) -> tuple[dict[str, str], dict[str, Any]]:
    space = str(entry.get("artifact_space"))
    expected_files = {
        "source_units.jsonl": (entry.get("expected_source_units_byte_count"), entry.get("expected_physical_source_units_sha256")),
        "source_inventory.jsonl": (entry.get("expected_source_inventory_byte_count"), entry.get("expected_source_inventory_sha256")),
        "lineage_manifest.jsonl": (entry.get("expected_lineage_manifest_byte_count"), entry.get("expected_lineage_manifest_sha256")),
        "snapshot_manifest.json": (entry.get("expected_snapshot_manifest_byte_count"), entry.get("expected_snapshot_manifest_sha256")),
    }
    siblings = entry.get("required_sibling_physical_sha256_values")
    if not isinstance(siblings, dict):
        _blocked("BLOCKED_LAYER1_ARTIFACT_METADATA_MISMATCH", space, "registry", "missing sibling identities")
    for filename, identity in siblings.items():
        expected_files.setdefault(filename, (identity.get("expected_byte_count"), identity.get("expected_physical_sha256")))
    hashes: dict[str, str] = {}
    for filename, (expected_bytes, expected_hash) in expected_files.items():
        path = directory / filename
        if not path.is_file():
            _blocked("BLOCKED_LAYER1_ARTIFACT_METADATA_MISMATCH", space, "artifact_closure", f"missing={filename}")
        actual_hash = _sha256_file(path)
        actual_bytes = path.stat().st_size
        if actual_hash != expected_hash or actual_bytes != expected_bytes:
            _blocked("BLOCKED_LAYER1_ARTIFACT_METADATA_MISMATCH", space, "artifact_closure", f"file={filename}; bytes={actual_bytes}; sha256={actual_hash}; expected_bytes={expected_bytes}; expected_sha256={expected_hash}")
        hashes[filename] = actual_hash
    sidecar_results: dict[str, Any] = {}
    sidecars = entry.get("required_external_sidecar_identities")
    if not isinstance(sidecars, dict):
        _blocked("BLOCKED_LAYER1_ARTIFACT_METADATA_MISMATCH", space, "registry", "missing sidecar identities")
    for sidecar_name, identity in sidecars.items():
        target = directory / str(identity.get("target_filename"))
        sidecar_results[sidecar_name] = _verify_sidecar(directory / sidecar_name, target, identity, space)
    return hashes, sidecar_results


def scan_artifact_space(
    artifact_directory: Path,
    registry_entry: dict[str, Any],
    normalization_validator=None,
) -> dict[str, Any]:
    """Read-only full occurrence scan and logical snapshot reconstruction."""
    directory = artifact_directory.resolve()
    space = str(registry_entry.get("artifact_space"))
    dataset_id, snapshot_role = _static_identity(space)
    pre_hashes, sidecar_results = _verify_artifact_closure(directory, registry_entry)

    manifest_path = directory / "snapshot_manifest.json"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        _blocked("BLOCKED_LAYER1_ARTIFACT_METADATA_MISMATCH", space, "snapshot_manifest", str(exc))
    manifest_identity = (
        manifest.get("dataset_id"),
        manifest.get("snapshot_role"),
        manifest.get("snapshot_id"),
        manifest.get("source_unit_count"),
    )
    expected_manifest_identity = (
        dataset_id,
        snapshot_role,
        registry_entry.get("accepted_parent_snapshot_id"),
        registry_entry.get("expected_source_unit_count"),
    )
    if manifest_identity != expected_manifest_identity:
        code = "BLOCKED_LAYER1_CANONICAL_SNAPSHOT_ROLE_MISMATCH" if manifest.get("snapshot_role") != snapshot_role else "BLOCKED_LAYER1_ARTIFACT_METADATA_MISMATCH"
        _blocked(code, space, "snapshot_manifest", f"observed={manifest_identity!r}; expected={expected_manifest_identity!r}")
    artifact_hashes = manifest.get("artifact_hashes")
    if not isinstance(artifact_hashes, dict) or any(artifact_hashes.get(name) != value for name, value in pre_hashes.items() if name != "snapshot_manifest.json"):
        _blocked("BLOCKED_LAYER1_ARTIFACT_METADATA_MISMATCH", space, "snapshot_manifest", "manifest artifact hashes do not match recalculated physical hashes")

    expected_count = int(registry_entry["expected_source_unit_count"])
    sample_indexes = sorted({0, expected_count // 2, expected_count - 1})
    samples: list[dict[str, Any]] = []
    seen_source: set[str] = set()
    seen_inventory: set[str] = set()
    seen_lineage: set[str] = set()
    logical_hasher = hashlib.sha256()
    count = 0
    previous_key: str | None = None
    missing = object()
    rows = zip_longest(
        _jsonl_records(directory / "source_units.jsonl", space, "source_units"),
        _jsonl_records(directory / "source_inventory.jsonl", space, "source_inventory"),
        _jsonl_records(directory / "lineage_manifest.jsonl", space, "lineage_manifest"),
        fillvalue=missing,
    )
    for index, (physical, inventory, lineage) in enumerate(rows):
        if physical is missing or inventory is missing or lineage is missing:
            _blocked("BLOCKED_LAYER1_OCCURRENCE_SIDECAR_JOIN_FAILURE", space, "occurrence_closure", f"record streams differ in length at index={index}")
        physical_key = physical.get("layer1_occurrence_key") if isinstance(physical, dict) else None
        inventory_key = inventory.get("layer1_occurrence_key") if isinstance(inventory, dict) else None
        lineage_key = lineage.get("layer1_occurrence_key") if isinstance(lineage, dict) else None
        for key, seen, source_name in ((physical_key, seen_source, "source_units"), (inventory_key, seen_inventory, "source_inventory"), (lineage_key, seen_lineage, "lineage_manifest")):
            marker = _key_marker(key) if isinstance(key, str) else None
            if marker is not None and marker in seen:
                _blocked("BLOCKED_LAYER1_OCCURRENCE_KEY_DUPLICATE", space, source_name, f"occurrence_key={key!r}")
            if marker is not None:
                seen.add(marker)
        if isinstance(physical_key, str) and previous_key is not None and physical_key <= previous_key:
            _blocked("BLOCKED_LAYER1_LOGICAL_SNAPSHOT_RECONSTRUCTION_MISMATCH", space, "accepted_ordering", f"previous={previous_key!r}; observed={physical_key!r}")
        previous_key = physical_key if isinstance(physical_key, str) else previous_key
        logical = adapt_physical_record(space, physical, inventory, lineage, registry_entry)
        repeated = adapt_physical_record(space, physical, inventory, lineage, registry_entry)
        if logical != repeated:
            _blocked("BLOCKED_LAYER1_ADAPTER_NONDETERMINISM", space, "adapter_determinism", f"index={index}")
        canonical = canonical_logical_record_bytes(logical)
        logical_hasher.update(canonical)
        if index in sample_indexes:
            if normalization_validator is not None:
                normalization_validator(space, logical, registry_entry)
            payload_bytes = canonical_json_bytes(logical["retrievable_payload"])
            samples.append({"index": index, "layer1_occurrence_key": logical["layer1_occurrence_key"], "logical_payload_schema": sorted(logical["retrievable_payload"]), "payload_byte_count": len(payload_bytes), "payload_sha256": logical["payload_sha256"], "logical_record_sha256": hashlib.sha256(canonical).hexdigest(), "normalization_dry_validation": "PASS" if normalization_validator is not None else "NOT_REQUESTED"})
        count += 1

    if count != expected_count or len(seen_source) != count or len(seen_inventory) != count or len(seen_lineage) != count:
        _blocked("BLOCKED_LAYER1_OCCURRENCE_SIDECAR_JOIN_FAILURE", space, "occurrence_closure", f"records={count}; expected={expected_count}; source_keys={len(seen_source)}; inventory_keys={len(seen_inventory)}; lineage_keys={len(seen_lineage)}")
    reconstructed_hash = logical_hasher.hexdigest()
    expected_logical_hash = str(registry_entry["expected_logical_snapshot_content_sha256"])
    manifest_logical_hash = str(manifest.get("snapshot_content_sha256", ""))
    if reconstructed_hash != expected_logical_hash or reconstructed_hash != manifest_logical_hash:
        _blocked("BLOCKED_LAYER1_LOGICAL_SNAPSHOT_RECONSTRUCTION_MISMATCH", space, "logical_reconstruction", f"calculated={reconstructed_hash}; manifest={manifest_logical_hash}; registry={expected_logical_hash}")

    post_hashes = {filename: _sha256_file(directory / filename) for filename in pre_hashes}
    if post_hashes != pre_hashes:
        _blocked("BLOCKED_LAYER1_ADAPTER_MUTATION_ATTEMPT", space, "non_mutation", "accepted artifact bytes changed during scan")
    return {
        "adapter_version": ADAPTER_VERSION,
        "artifact_space": space,
        "dataset_id": dataset_id,
        "snapshot_role": snapshot_role,
        "record_count": count,
        "expected_record_count": expected_count,
        "logical_snapshot_content_sha256": reconstructed_hash,
        "expected_logical_snapshot_content_sha256": expected_logical_hash,
        "physical_file_hashes": pre_hashes,
        "sidecar_verification": sidecar_results,
        "sample_results": samples,
        "duplicate_key_result": "PASS",
        "inventory_join_result": "PASS",
        "lineage_join_result": "PASS",
        "payload_hash_result": "PASS",
        "metadata_result": "PASS",
        "adapter_determinism": "PASS",
        "no_mutation": True,
        "no_layer2_output": True,
        "ordering_rule": "accepted source_units physical order verified by complete logical snapshot reconstruction",
        "status": "PASS",
    }
