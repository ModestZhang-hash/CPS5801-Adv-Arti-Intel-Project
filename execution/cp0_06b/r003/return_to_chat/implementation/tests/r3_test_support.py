from __future__ import annotations

import copy


RGB_HASH = "ef73ae6a8b47cd3601ab3fad1fb8099eec54599cd43fc1b131df61bf50438a7e"
RGB_PAYLOAD_BYTES = b'{"text":"Hello"}'
HQA_HASH = "f73e50ae8b0538d10bb7339179cc76959087bb479622866c551b11d7573af2ff"


def registry_entry(space: str) -> dict:
    dataset, role = {
        "rgbn": ("rgb", "natural_source"),
        "hqan": ("hotpotqa", "natural_source"),
        "rgbc": ("rgb", "original_benchmark_controlled_evidence"),
    }[space]
    return {
        "artifact_space": space,
        "dataset_id": dataset,
        "expected_snapshot_role": role,
        "accepted_parent_snapshot_id": f"{dataset}__{role}__benchmark_provided_global_context_pool__r001__abc123",
        "expected_source_unit_count": 1,
        "expected_logical_snapshot_content_sha256": "0" * 64,
    }


def physical_inventory_lineage(space: str) -> tuple[dict, dict, dict, dict]:
    entry = registry_entry(space)
    role = entry["expected_snapshot_role"]
    dataset = entry["dataset_id"]
    key = f"{dataset}::{role}::fixture/record_index=0"
    if space == "hqan":
        physical = {"layer1_occurrence_key": key, "title": "T", "sentences": [" A ", "B"]}
        payload_hash = HQA_HASH
        payload_size = 37
        lineage = {
            "dataset_id": dataset,
            "extraction_timestamp_utc": "2026-07-31T15:21:45Z",
            "layer1_occurrence_key": key,
            "payload_sha256": payload_hash,
            "raw_artifact_id": "fixture",
            "raw_context_index": 0,
            "raw_path": "D:/accepted/source.parquet",
            "raw_record_id": "0",
            "raw_record_index": 0,
            "snapshot_role": role,
        }
    else:
        physical = {"layer1_occurrence_key": key, "text": "Hello"}
        payload_hash = RGB_HASH
        payload_size = 16
        lineage = {
            "dataset_id": dataset,
            "extraction_timestamp_utc": "2026-07-31T15:21:45Z",
            "layer1_occurrence_key": key,
            "payload_sha256": payload_hash,
            "raw_artifact_id": "fixture",
            "raw_field_path": "text",
            "raw_item_path": [0],
            "raw_path": "D:/accepted/source.json",
            "raw_record_id": "0",
            "raw_record_index": 0,
            "snapshot_role": role,
        }
    inventory = {
        "dataset_id": dataset,
        "layer1_occurrence_key": key,
        "payload_byte_size": payload_size,
        "payload_sha256": payload_hash,
        "snapshot_role": role,
    }
    return copy.deepcopy(physical), copy.deepcopy(inventory), copy.deepcopy(lineage), copy.deepcopy(entry)
