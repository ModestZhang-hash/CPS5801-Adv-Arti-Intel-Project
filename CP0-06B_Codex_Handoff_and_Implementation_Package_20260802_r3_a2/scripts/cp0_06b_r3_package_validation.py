from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from cp0_06b_core import normalize_record
from cp0_06b_layer1_adapter import scan_artifact_space


DIRECTORY_NAMES = {
    "rgbn": "rgb_natural",
    "hqan": "hotpotqa_natural",
    "rgbc": "rgb_original_controlled",
}


def first_jsonl(path: Path) -> dict:
    with path.open("r", encoding="utf-8", errors="strict", newline="") as stream:
        line = stream.readline()
    if not line.endswith("\n"):
        raise RuntimeError(f"{path}: first record lacks LF")
    value = json.loads(line)
    if not isinstance(value, dict):
        raise RuntimeError(f"{path}: first record is not an object")
    return value


def field_mapping(space: str, directory: Path, entry: dict) -> dict:
    source = first_jsonl(directory / "source_units.jsonl")
    inventory = first_jsonl(directory / "source_inventory.jsonl")
    lineage = first_jsonl(directory / "lineage_manifest.jsonl")
    manifest = json.loads((directory / "snapshot_manifest.json").read_text(encoding="utf-8"))
    lineage_common = {"dataset_id", "extraction_timestamp_utc", "layer1_occurrence_key", "payload_sha256", "snapshot_role"}
    return {
        "artifact_space": space,
        "source_units_filename": "source_units.jsonl",
        "source_inventory_filename": "source_inventory.jsonl",
        "lineage_filename": "lineage_manifest.jsonl",
        "snapshot_manifest_filename": "snapshot_manifest.json",
        "source_units_key_set": sorted(source),
        "source_inventory_key_set": sorted(inventory),
        "lineage_key_set": sorted(lineage),
        "occurrence_key_field": {"source_units": "layer1_occurrence_key", "source_inventory": "layer1_occurrence_key", "lineage_manifest": "layer1_occurrence_key"},
        "payload_hash_field": {"source_inventory": "payload_sha256", "lineage_manifest": "payload_sha256"},
        "upstream_locator_fields": sorted(set(lineage) - lineage_common),
        "dataset_field": "dataset_id",
        "snapshot_role_field": "snapshot_role",
        "record_ordering_source": "accepted source_units.jsonl physical order verified by the accepted logical snapshot_content_sha256",
        "parent_identity_fields": ["snapshot_id", "snapshot_content_sha256", "dataset_id", "snapshot_role"],
        "count_field": "source_unit_count",
        "canonical_snapshot_role": manifest["snapshot_role"],
        "accepted_parent_snapshot_id": manifest["snapshot_id"],
        "expected_source_unit_count": entry["expected_source_unit_count"],
        "sibling_hashes": manifest["artifact_hashes"],
        "status": "PASS",
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--accepted-artifact-root", type=Path, required=True)
    parser.add_argument("--registry", type=Path, required=True)
    parser.add_argument("--result", type=Path, required=True)
    args = parser.parse_args()
    registry = json.loads(args.registry.read_text(encoding="utf-8"))
    if registry.get("registry_schema") != "cp0_06b_input_registry_v3":
        raise RuntimeError("package-construction validation requires cp0_06b_input_registry_v3")
    by_space = {entry["artifact_space"]: entry for entry in registry["entries"]}
    mappings = []
    results = []
    for space in ("rgbn", "hqan", "rgbc"):
        directory = (args.accepted_artifact_root / DIRECTORY_NAMES[space]).resolve()
        entry = by_space[space]
        print(json.dumps({"event": "FULL_READ_ONLY_SCAN_STARTED", "artifact_space": space}), flush=True)
        mappings.append(field_mapping(space, directory, entry))

        def dry_normalize(scan_space, logical, scan_entry):
            normalize_record(scan_space, logical, scan_entry["accepted_parent_snapshot_id"], scan_entry["expected_logical_snapshot_content_sha256"])

        result = scan_artifact_space(directory, entry, normalization_validator=dry_normalize)
        results.append(result)
        print(json.dumps({"event": "FULL_READ_ONLY_SCAN_COMPLETED", "artifact_space": space, "record_count": result["record_count"], "logical_snapshot_content_sha256": result["logical_snapshot_content_sha256"]}), flush=True)
    receipt = {
        "result_schema": "cp0_06b_r3_package_construction_real_input_validation_v1",
        "status": "PASS",
        "registry_schema": registry["registry_schema"],
        "registry_derivation_source": str(args.accepted_artifact_root.resolve()),
        "registry_derivation_source_identity_effect": "none",
        "field_mapping": mappings,
        "entries": results,
        "formal_discovery_run": False,
        "formal_preflight_run": False,
        "formal_execute_run": False,
        "execution_revision_created": False,
        "layer2_output_generated": False,
    }
    args.result.parent.mkdir(parents=True, exist_ok=True)
    args.result.write_text(json.dumps(receipt, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"event": "PACKAGE_CONSTRUCTION_VALIDATION_COMPLETED", "status": "PASS", "result": str(args.result.resolve())}), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
