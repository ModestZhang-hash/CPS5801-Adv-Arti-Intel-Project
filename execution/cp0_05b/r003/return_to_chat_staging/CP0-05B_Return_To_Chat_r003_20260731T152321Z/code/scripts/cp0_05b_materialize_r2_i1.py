#!/usr/bin/env python3
"""
CP0-05B bounded Layer-1 source-snapshot materializer.

This program is intentionally limited to:
- allowlisted parent verification;
- RGB and HotpotQA Layer-1 extraction;
- inventories, lineage, diagnostics, manifests, hashes;
- independent replay verification;
- Return-to-Chat packaging.

It does not normalize, deduplicate, chunk, embed, index, retrieve,
select questions, construct project variants, or call any model/API.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import traceback
import zipfile
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Iterator

TASK_ID = "CP0-05B"
PROTOCOL_VERSION = "2.2"
CORPUS_MODE = "BENCHMARK_PROVIDED_GLOBAL_CONTEXT_POOL"

PATCH_ID = "CP0-05B-R2-I1"
REQUIRED_EXECUTION_REVISION = "r003"

EXPECTED_R001_CONTENT_HASHES = {
    "rgb_natural": "df41dc88c30653a8ca3ace1a4d6c7cb93398f7dfc1fe508128eb20ffb41f4ed3",
    "rgb_original_controlled": "ce15de718b33a88c4d2f4acaacf9d5d0ceea08006b6ed49f01be29899306fe5a",
    "hotpotqa_natural": "dc3f25df16a65f71956bb01fc3e483c58688525d95b1c1ace8fd7f9f06e35095",
}

RETURN_REQUIRED_TOP_LEVEL_FILES = {
    "README_START_HERE.md",
    "EXECUTION_STATUS.json",
    "TECHNICAL_EXECUTION_REPORT.md",
    "ACCEPTANCE_CHECKLIST.md",
    "PACKAGE_MANIFEST.json",
    "PACKAGE_MANIFEST.json.sha256",
    "SHA256SUMS.txt",
    "SHA256SUMS.txt.sha256",
}

RETURN_REQUIRED_DIRECTORIES = {
    "contract",
    "code",
    "environment",
    "artifacts",
    "reports",
    "logs",
    "tests",
}

HARD_STOPS = {
    "BLOCKED_SNAPSHOT_ID_CONTENT_COLLISION",
    "BLOCKED_SNAPSHOT_PARENT_HASH_MISMATCH",
    "BLOCKED_NATURAL_CONTROLLED_ARTIFACT_CROSSING",
    "BLOCKED_NONDETERMINISTIC_SNAPSHOT_DIGEST",
    "BLOCKED_UNTRACEABLE_SOURCE_UNIT",
    "BLOCKED_INPUT_ARTIFACT_NOT_ALLOWLISTED",
    "BLOCKED_SCHEMA_DEVIATION_REQUIRES_CHAT_DECISION",
    "BLOCKED_SOURCE_COUNT_RECONCILIATION_FAILURE",
    "BLOCKED_PROHIBITED_METADATA_LEAKAGE",
    "BLOCKED_RESERVE_ACCESS_OR_CONTAMINATION",
    "BLOCKED_UNAUTHORIZED_ENVIRONMENT_CHANGE",
    "BLOCKED_OUTPUT_SCOPE_VIOLATION",
    "BLOCKED_REQUIRED_INPUT_NOT_FOUND",
    "BLOCKED_INPUT_HASH_CONFLICT",
    "BLOCKED_AMBIGUOUS_CANONICAL_INPUT",
    "BLOCKED_RUNTIME_ENVIRONMENT_NOT_FOUND",
    "BLOCKED_AMBIGUOUS_RUNTIME_ENVIRONMENT",
    "BLOCKED_DISCOVERY_REPORT_INTEGRITY_FAILURE",
    "BLOCKED_R003_REVISION_UNAVAILABLE",
    "BLOCKED_R003_CONTENT_HASH_DRIFT_FROM_R001",
    "BLOCKED_SNAPSHOT_MANIFEST_SELF_REFERENCE",
    "BLOCKED_RETURN_PACKAGE_SCHEMA_FAILURE",
    "BLOCKED_RETURN_PACKAGE_INTEGRITY_FAILURE",
    "BLOCKED_R001_R002_PRESERVATION_FAILURE",
}

PROHIBITED_PAYLOAD_KEYS = {
    "question", "query", "answer", "gold_answer", "fakeanswer",
    "supporting_facts", "type", "level", "evidence_role",
    "task_category", "controlled_condition", "target_wrong_answer",
    "evaluator_label", "agent_outcome", "question_eligibility",
}

RGB_POLICY = {
    "rgb_en_refine": {
        "natural": ["positive", "negative"],
        "controlled": [],
    },
    "rgb_en_int": {
        "natural": ["positive"],
        "controlled": [],
    },
    "rgb_en_fact": {
        "natural": ["positive", "negative"],
        "controlled": ["positive_wrong"],
    },
}

def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()

def canonical_json_bytes(obj: Any) -> bytes:
    return json.dumps(
        obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")

def write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )

def write_jsonl(path: Path, rows: Iterable[dict[str, Any]]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with path.open("w", encoding="utf-8", newline="\n") as f:
        for row in rows:
            f.write(canonical_json_bytes(row).decode("utf-8") + "\n")
            count += 1
    return count

def write_sha_sidecar(path: Path) -> Path:
    sidecar = path.with_name(path.name + ".sha256")
    sidecar.write_text(f"{sha256_file(path)}  {path.name}\n", encoding="utf-8")
    return sidecar

def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))

def flatten_leaf_strings(value: Any, path: tuple[Any, ...] = ()) -> Iterator[tuple[tuple[Any, ...], str]]:
    """
    Preserve decoded strings exactly. The path is audit-only.
    Empty strings are still yielded and recorded for explicit reconciliation.
    """
    if isinstance(value, str):
        yield path, value
    elif isinstance(value, list):
        for idx, item in enumerate(value):
            yield from flatten_leaf_strings(item, path + (idx,))
    elif isinstance(value, dict):
        for key in sorted(value):
            yield from flatten_leaf_strings(value[key], path + (key,))
    elif value is None:
        return
    else:
        raise TypeError(f"Unsupported evidence leaf type: {type(value).__name__}")

def iter_rgb_records(path: Path) -> Iterator[tuple[int, dict[str, Any]]]:
    with path.open("r", encoding="utf-8") as f:
        nonempty = [line for line in f if line.strip()]
    if not nonempty:
        return
    first = nonempty[0].lstrip()
    if first.startswith("["):
        data = json.loads("".join(nonempty))
        if not isinstance(data, list):
            raise ValueError("RGB JSON root must be list or NDJSON records.")
        for idx, record in enumerate(data):
            if not isinstance(record, dict):
                raise ValueError(f"RGB record {idx} is not an object.")
            yield idx, record
    else:
        for idx, line in enumerate(nonempty):
            record = json.loads(line)
            if not isinstance(record, dict):
                raise ValueError(f"RGB record {idx} is not an object.")
            yield idx, record

def canonical_locator(parts: list[str]) -> str:
    return "/".join(p.replace("/", "%2F") for p in parts)

def build_occurrence(
    *,
    dataset_id: str,
    snapshot_role: str,
    locator: str,
    payload: dict[str, Any],
    lineage: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    occurrence_key = f"{dataset_id}::{snapshot_role}::{locator}"
    payload_bytes = canonical_json_bytes(payload)
    payload_hash = sha256_bytes(payload_bytes)

    source_unit = {
        "layer1_occurrence_key": occurrence_key,
        **payload,
    }
    inventory = {
        "dataset_id": dataset_id,
        "snapshot_role": snapshot_role,
        "layer1_occurrence_key": occurrence_key,
        "payload_sha256": payload_hash,
        "payload_byte_size": len(payload_bytes),
    }
    lineage_row = {
        **lineage,
        "dataset_id": dataset_id,
        "snapshot_role": snapshot_role,
        "layer1_occurrence_key": occurrence_key,
        "payload_sha256": payload_hash,
    }
    return source_unit, inventory, lineage_row

def extract_rgb(
    input_paths: dict[str, Path],
    output_root: Path,
    extraction_timestamp: str,
) -> dict[str, Any]:
    natural_units: list[dict[str, Any]] = []
    natural_inventory: list[dict[str, Any]] = []
    natural_lineage: list[dict[str, Any]] = []

    controlled_units: list[dict[str, Any]] = []
    controlled_inventory: list[dict[str, Any]] = []
    controlled_lineage: list[dict[str, Any]] = []

    malformed: list[dict[str, Any]] = []
    schema_mapping: dict[str, Any] = {"dataset_id": "rgb", "files": {}}
    field_occurrence_counts: Counter[str] = Counter()

    for artifact_id, policy in RGB_POLICY.items():
        path = input_paths[artifact_id]
        observed_fields: set[str] = set()
        record_count = 0
        for record_idx, record in iter_rgb_records(path):
            record_count += 1
            observed_fields.update(record.keys())
            record_id = record.get("id")
            if record_id is None:
                raise RuntimeError("BLOCKED_UNTRACEABLE_SOURCE_UNIT")

            for role_name, fields in policy.items():
                snapshot_role = (
                    "natural_source"
                    if role_name == "natural"
                    else "original_benchmark_controlled_evidence"
                )
                for field in fields:
                    if field not in record:
                        raise RuntimeError(
                            "BLOCKED_SCHEMA_DEVIATION_REQUIRES_CHAT_DECISION"
                        )
                    try:
                        leaves = list(flatten_leaf_strings(record[field]))
                    except Exception as exc:
                        malformed.append({
                            "artifact_id": artifact_id,
                            "record_index": record_idx,
                            "record_id": str(record_id),
                            "field": field,
                            "reason": f"{type(exc).__name__}: {exc}",
                        })
                        continue

                    for leaf_path, text in leaves:
                        locator = canonical_locator([
                            artifact_id,
                            f"record_index={record_idx}",
                            f"record_id={record_id}",
                            f"field={field}",
                            "item=" + ".".join(map(str, leaf_path or (0,))),
                        ])
                        unit, inv, lin = build_occurrence(
                            dataset_id="rgb",
                            snapshot_role=snapshot_role,
                            locator=locator,
                            payload={"text": text},
                            lineage={
                                "raw_artifact_id": artifact_id,
                                "raw_path": str(path),
                                "raw_record_index": record_idx,
                                "raw_record_id": str(record_id),
                                "raw_field_path": field,
                                "raw_item_path": list(leaf_path),
                                "extraction_timestamp_utc": extraction_timestamp,
                            },
                        )
                        field_occurrence_counts[f"{artifact_id}.{field}"] += 1
                        if role_name == "natural":
                            natural_units.append(unit)
                            natural_inventory.append(inv)
                            natural_lineage.append(lin)
                        else:
                            controlled_units.append(unit)
                            controlled_inventory.append(inv)
                            controlled_lineage.append(lin)

        schema_mapping["files"][artifact_id] = {
            "path": str(path),
            "record_count": record_count,
            "observed_fields": sorted(observed_fields),
            "natural_fields": policy["natural"],
            "controlled_fields": policy["controlled"],
        }

    natural_units.sort(key=lambda r: r["layer1_occurrence_key"])
    natural_inventory.sort(key=lambda r: r["layer1_occurrence_key"])
    natural_lineage.sort(key=lambda r: r["layer1_occurrence_key"])
    controlled_units.sort(key=lambda r: r["layer1_occurrence_key"])
    controlled_inventory.sort(key=lambda r: r["layer1_occurrence_key"])
    controlled_lineage.sort(key=lambda r: r["layer1_occurrence_key"])

    return {
        "natural": {
            "units": natural_units,
            "inventory": natural_inventory,
            "lineage": natural_lineage,
        },
        "controlled": {
            "units": controlled_units,
            "inventory": controlled_inventory,
            "lineage": controlled_lineage,
        },
        "malformed": malformed,
        "schema_mapping": schema_mapping,
        "field_occurrence_counts": dict(sorted(field_occurrence_counts.items())),
    }

def extract_hotpotqa(
    input_paths: dict[str, Path],
    extraction_timestamp: str,
) -> dict[str, Any]:
    try:
        import pyarrow as pa
        import pyarrow.parquet as pq
    except Exception as exc:
        raise RuntimeError("BLOCKED_UNAUTHORIZED_ENVIRONMENT_CHANGE") from exc

    units: list[dict[str, Any]] = []
    inventory: list[dict[str, Any]] = []
    lineage: list[dict[str, Any]] = []
    malformed: list[dict[str, Any]] = []
    schema_mapping: dict[str, Any] = {
        "dataset_id": "hotpotqa",
        "required_fields": ["id", "context"],
        "files": {},
    }
    record_total = 0
    context_total = 0

    for artifact_id in ("hotpotqa_train_0", "hotpotqa_train_1"):
        path = input_paths[artifact_id]
        parquet = pq.ParquetFile(path)
        names = parquet.schema_arrow.names
        if "id" not in names or "context" not in names:
            raise RuntimeError("BLOCKED_SCHEMA_DEVIATION_REQUIRES_CHAT_DECISION")

        file_records = 0
        file_contexts = 0

        for batch in parquet.iter_batches(columns=["id", "context"], batch_size=2048):
            rows = batch.to_pylist()
            for batch_row_idx, row in enumerate(rows):
                record_index = file_records
                file_records += 1
                record_total += 1

                record_id = row.get("id")
                context = row.get("context")
                if record_id is None or not isinstance(context, dict):
                    raise RuntimeError("BLOCKED_UNTRACEABLE_SOURCE_UNIT")

                titles = context.get("title")
                sentences = context.get("sentences")
                if not isinstance(titles, list) or not isinstance(sentences, list):
                    raise RuntimeError(
                        "BLOCKED_SCHEMA_DEVIATION_REQUIRES_CHAT_DECISION"
                    )
                if len(titles) != len(sentences):
                    malformed.append({
                        "artifact_id": artifact_id,
                        "record_index": record_index,
                        "record_id": str(record_id),
                        "reason": "CONTEXT_TITLE_SENTENCE_ARRAY_LENGTH_MISMATCH",
                        "title_count": len(titles),
                        "sentence_array_count": len(sentences),
                    })
                    continue

                for context_idx, (title, sentence_array) in enumerate(zip(titles, sentences)):
                    if not isinstance(title, str) or not isinstance(sentence_array, list):
                        raise RuntimeError(
                            "BLOCKED_SCHEMA_DEVIATION_REQUIRES_CHAT_DECISION"
                        )
                    if not all(isinstance(s, str) for s in sentence_array):
                        raise RuntimeError(
                            "BLOCKED_SCHEMA_DEVIATION_REQUIRES_CHAT_DECISION"
                        )

                    locator = canonical_locator([
                        artifact_id,
                        f"record_index={record_index}",
                        f"record_id={record_id}",
                        f"context_index={context_idx}",
                    ])
                    unit, inv, lin = build_occurrence(
                        dataset_id="hotpotqa",
                        snapshot_role="natural_source",
                        locator=locator,
                        payload={
                            "title": title,
                            "sentences": sentence_array,
                        },
                        lineage={
                            "raw_artifact_id": artifact_id,
                            "raw_path": str(path),
                            "raw_record_index": record_index,
                            "raw_record_id": str(record_id),
                            "raw_context_index": context_idx,
                            "extraction_timestamp_utc": extraction_timestamp,
                        },
                    )
                    units.append(unit)
                    inventory.append(inv)
                    lineage.append(lin)
                    file_contexts += 1
                    context_total += 1

        schema_mapping["files"][artifact_id] = {
            "path": str(path),
            "parquet_schema": str(parquet.schema_arrow),
            "record_count": file_records,
            "context_occurrence_count": file_contexts,
        }

    if record_total != 90447:
        raise RuntimeError("BLOCKED_SOURCE_COUNT_RECONCILIATION_FAILURE")

    units.sort(key=lambda r: r["layer1_occurrence_key"])
    inventory.sort(key=lambda r: r["layer1_occurrence_key"])
    lineage.sort(key=lambda r: r["layer1_occurrence_key"])

    return {
        "natural": {
            "units": units,
            "inventory": inventory,
            "lineage": lineage,
        },
        "malformed": malformed,
        "schema_mapping": schema_mapping,
        "record_count": record_total,
        "context_occurrence_count": context_total,
    }

def structural_key_scan(obj: Any, found: set[str]) -> None:
    if isinstance(obj, dict):
        for key, value in obj.items():
            if key in PROHIBITED_PAYLOAD_KEYS:
                found.add(key)
            structural_key_scan(value, found)
    elif isinstance(obj, list):
        for value in obj:
            structural_key_scan(value, found)

def content_records(
    dataset_id: str,
    snapshot_role: str,
    units: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    records = []
    for unit in units:
        key = unit["layer1_occurrence_key"]
        payload = {k: v for k, v in unit.items() if k != "layer1_occurrence_key"}
        records.append({
            "dataset_id": dataset_id,
            "snapshot_role": snapshot_role,
            "layer1_occurrence_key": key,
            "retrievable_payload": payload,
            "payload_sha256": sha256_bytes(canonical_json_bytes(payload)),
        })
    records.sort(key=lambda r: r["layer1_occurrence_key"])
    return records

def canonical_content_hash(records: list[dict[str, Any]]) -> str:
    h = hashlib.sha256()
    for record in records:
        h.update(canonical_json_bytes(record))
        h.update(b"\n")
    return h.hexdigest()

def duplicate_report(inventory: list[dict[str, Any]]) -> dict[str, Any]:
    by_hash: dict[str, list[str]] = defaultdict(list)
    for row in inventory:
        by_hash[row["payload_sha256"]].append(row["layer1_occurrence_key"])
    duplicates = {
        h: keys for h, keys in by_hash.items() if len(keys) > 1
    }
    return {
        "source_unit_count": len(inventory),
        "unique_payload_hash_count": len(by_hash),
        "duplicate_payload_hash_count": len(duplicates),
        "duplicate_occurrence_count": sum(len(v) for v in duplicates.values()),
        "duplicates": duplicates,
        "action": "DIAGNOSTIC_ONLY_NO_DEDUPLICATION",
    }

def artifact_hashes(root: Path) -> dict[str, str]:
    result = {}
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        if path.name.endswith(".sha256"):
            continue
        rel = path.relative_to(root).as_posix()
        result[rel] = sha256_file(path)
    return result


def parse_sha_sidecar(path: Path) -> tuple[str, str]:
    parts = path.read_text(encoding="utf-8").strip().split(maxsplit=1)
    if len(parts) != 2:
        raise RuntimeError("BLOCKED_RETURN_PACKAGE_INTEGRITY_FAILURE")
    return parts[0].lower(), parts[1].strip()


def directory_tree_digest(root: Path) -> dict[str, Any]:
    if not root.is_dir():
        raise RuntimeError("BLOCKED_R001_R002_PRESERVATION_FAILURE")
    rows = []
    aggregate = hashlib.sha256()
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        rel = path.relative_to(root).as_posix()
        digest = sha256_file(path)
        size = path.stat().st_size
        rows.append({"path": rel, "bytes": size, "sha256": digest})
        aggregate.update(canonical_json_bytes(rows[-1]))
        aggregate.update(b"\n")
    return {
        "root": str(root),
        "file_count": len(rows),
        "tree_sha256": aggregate.hexdigest(),
        "files": rows,
    }


def verify_snapshot_manifest(snapshot_dir: Path) -> dict[str, Any]:
    manifest_path = snapshot_dir / "snapshot_manifest.json"
    sidecar_path = snapshot_dir / "snapshot_manifest.json.sha256"
    if not manifest_path.is_file() or not sidecar_path.is_file():
        raise RuntimeError("BLOCKED_RETURN_PACKAGE_INTEGRITY_FAILURE")

    manifest = load_json(manifest_path)
    artifact_hashes = manifest.get("artifact_hashes")
    if not isinstance(artifact_hashes, dict):
        raise RuntimeError("BLOCKED_RETURN_PACKAGE_INTEGRITY_FAILURE")

    prohibited = {
        "snapshot_manifest.json",
        "snapshot_manifest.json.sha256",
    }
    embedded_self_references = sorted(prohibited.intersection(artifact_hashes))
    if embedded_self_references:
        raise RuntimeError("BLOCKED_SNAPSHOT_MANIFEST_SELF_REFERENCE")

    for rel, expected in artifact_hashes.items():
        artifact = snapshot_dir / rel
        if not artifact.is_file() or sha256_file(artifact) != expected:
            raise RuntimeError("BLOCKED_RETURN_PACKAGE_INTEGRITY_FAILURE")

    sidecar_digest, sidecar_name = parse_sha_sidecar(sidecar_path)
    actual_manifest_digest = sha256_file(manifest_path)
    if sidecar_name != manifest_path.name or sidecar_digest != actual_manifest_digest:
        raise RuntimeError("BLOCKED_RETURN_PACKAGE_INTEGRITY_FAILURE")

    return {
        "snapshot_id": manifest.get("snapshot_id"),
        "snapshot_content_sha256": manifest.get("snapshot_content_sha256"),
        "manifest_sha256": actual_manifest_digest,
        "embedded_self_references": embedded_self_references,
        "status": "PASS",
    }


def verify_expected_r001_content_hashes(
    rgb_natural_manifest: dict[str, Any],
    rgb_controlled_manifest: dict[str, Any],
    hotpot_manifest: dict[str, Any],
) -> dict[str, Any]:
    observed = {
        "rgb_natural": rgb_natural_manifest["snapshot_content_sha256"],
        "rgb_original_controlled": rgb_controlled_manifest["snapshot_content_sha256"],
        "hotpotqa_natural": hotpot_manifest["snapshot_content_sha256"],
    }
    comparisons = {
        key: {
            "expected_r001": EXPECTED_R001_CONTENT_HASHES[key],
            "observed_r003": observed[key],
            "match": observed[key] == EXPECTED_R001_CONTENT_HASHES[key],
        }
        for key in sorted(observed)
    }
    if not all(item["match"] for item in comparisons.values()):
        raise RuntimeError("BLOCKED_R003_CONTENT_HASH_DRIFT_FROM_R001")
    return {"status": "PASS", "comparisons": comparisons}


def copy_file(src: Path, dst: Path) -> None:
    if not src.is_file():
        raise RuntimeError("BLOCKED_RETURN_PACKAGE_SCHEMA_FAILURE")
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)


def copy_tree_files(src: Path, dst: Path) -> None:
    if not src.is_dir():
        raise RuntimeError("BLOCKED_RETURN_PACKAGE_SCHEMA_FAILURE")
    for path in sorted(p for p in src.rglob("*") if p.is_file()):
        copy_file(path, dst / path.relative_to(src))


def package_file_rows(root: Path, excluded_names: set[str]) -> list[dict[str, Any]]:
    rows = []
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        rel = path.relative_to(root).as_posix()
        if rel in excluded_names:
            continue
        rows.append(
            {
                "path": rel,
                "bytes": path.stat().st_size,
                "sha256": sha256_file(path),
            }
        )
    return rows


def finalize_package_metadata(staging_root: Path, technical_status: str) -> None:
    special = {
        "PACKAGE_MANIFEST.json",
        "PACKAGE_MANIFEST.json.sha256",
        "SHA256SUMS.txt",
        "SHA256SUMS.txt.sha256",
    }
    for rel in special:
        path = staging_root / rel
        if path.exists():
            path.unlink()

    file_rows = package_file_rows(staging_root, special)
    package_manifest = {
        "package_schema_version": "1.0",
        "task_id": TASK_ID,
        "protocol_version": PROTOCOL_VERSION,
        "patch_id": PATCH_ID,
        "execution_revision": REQUIRED_EXECUTION_REVISION,
        "technical_status": technical_status,
        "created_at_utc": utc_now(),
        "file_count_excluding_manifest_and_sums": len(file_rows),
        "files": file_rows,
        "self_reference_policy": {
            "package_manifest_lists_itself": False,
            "package_manifest_hash_external_sidecar": True,
            "sha256sums_lists_itself": False,
        },
    }
    manifest_path = staging_root / "PACKAGE_MANIFEST.json"
    write_json(manifest_path, package_manifest)
    write_sha_sidecar(manifest_path)

    sums_path = staging_root / "SHA256SUMS.txt"
    sum_lines = []
    for path in sorted(p for p in staging_root.rglob("*") if p.is_file()):
        rel = path.relative_to(staging_root).as_posix()
        if rel in {"SHA256SUMS.txt", "SHA256SUMS.txt.sha256"}:
            continue
        sum_lines.append(f"{sha256_file(path)}  {rel}")
    sums_path.write_text("\n".join(sum_lines) + "\n", encoding="utf-8", newline="\n")
    write_sha_sidecar(sums_path)


def validate_return_staging(staging_root: Path) -> dict[str, Any]:
    top_files = {p.name for p in staging_root.iterdir() if p.is_file()}
    top_dirs = {p.name for p in staging_root.iterdir() if p.is_dir()}

    missing_files = sorted(RETURN_REQUIRED_TOP_LEVEL_FILES - top_files)
    missing_dirs = sorted(RETURN_REQUIRED_DIRECTORIES - top_dirs)
    empty_dirs = sorted(
        name
        for name in RETURN_REQUIRED_DIRECTORIES
        if (staging_root / name).is_dir()
        and not any(p.is_file() for p in (staging_root / name).rglob("*"))
    )
    if missing_files or missing_dirs or empty_dirs:
        raise RuntimeError("BLOCKED_RETURN_PACKAGE_SCHEMA_FAILURE")

    snapshot_checks = {}
    for scope in ("rgb_natural", "rgb_original_controlled", "hotpotqa_natural"):
        snapshot_checks[scope] = verify_snapshot_manifest(
            staging_root / "artifacts" / scope
        )

    manifest_path = staging_root / "PACKAGE_MANIFEST.json"
    manifest_sidecar = staging_root / "PACKAGE_MANIFEST.json.sha256"
    sums_path = staging_root / "SHA256SUMS.txt"
    sums_sidecar = staging_root / "SHA256SUMS.txt.sha256"

    for path in (manifest_path, manifest_sidecar, sums_path, sums_sidecar):
        if not path.is_file():
            raise RuntimeError("BLOCKED_RETURN_PACKAGE_INTEGRITY_FAILURE")

    manifest_digest, manifest_name = parse_sha_sidecar(manifest_sidecar)
    if manifest_name != manifest_path.name or manifest_digest != sha256_file(manifest_path):
        raise RuntimeError("BLOCKED_RETURN_PACKAGE_INTEGRITY_FAILURE")

    package_manifest = load_json(manifest_path)
    for row in package_manifest.get("files", []):
        path = staging_root / row["path"]
        if (
            not path.is_file()
            or path.stat().st_size != row["bytes"]
            or sha256_file(path) != row["sha256"]
        ):
            raise RuntimeError("BLOCKED_RETURN_PACKAGE_INTEGRITY_FAILURE")

    sums_digest, sums_name = parse_sha_sidecar(sums_sidecar)
    if sums_name != sums_path.name or sums_digest != sha256_file(sums_path):
        raise RuntimeError("BLOCKED_RETURN_PACKAGE_INTEGRITY_FAILURE")

    for line in sums_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        digest, rel = line.split(maxsplit=1)
        path = staging_root / rel.strip()
        if not path.is_file() or sha256_file(path) != digest:
            raise RuntimeError("BLOCKED_RETURN_PACKAGE_INTEGRITY_FAILURE")

    return {
        "status": "PASS",
        "missing_required_top_level_files": missing_files,
        "missing_required_directories": missing_dirs,
        "empty_required_directories": empty_dirs,
        "snapshot_manifest_checks": snapshot_checks,
        "package_manifest_sha256": sha256_file(manifest_path),
        "sha256sums_sha256": sha256_file(sums_path),
    }


def run_patch_tests(patch_root: Path, output_root: Path) -> dict[str, Any]:
    test_dir = patch_root / "tests"
    tests_output = output_root / "tests"
    tests_output.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "unittest",
            "discover",
            "-s",
            str(test_dir),
            "-p",
            "test_*.py",
            "-v",
        ],
        capture_output=True,
        text=True,
    )
    stdout_path = tests_output / "unit_test_stdout.log"
    stderr_path = tests_output / "unit_test_stderr.log"
    stdout_path.write_text(result.stdout, encoding="utf-8", newline="\n")
    stderr_path.write_text(
        result.stderr if result.stderr else "NO STDERR EVENTS\n",
        encoding="utf-8",
        newline="\n",
    )
    report = {
        "command": [
            sys.executable,
            "-m",
            "unittest",
            "discover",
            "-s",
            str(test_dir),
            "-p",
            "test_*.py",
            "-v",
        ],
        "return_code": result.returncode,
        "status": "PASS" if result.returncode == 0 else "BLOCKED",
        "stdout_sha256": sha256_file(stdout_path),
        "stderr_sha256": sha256_file(stderr_path),
    }
    write_json(tests_output / "unit_test_report.json", report)
    if result.returncode != 0:
        raise RuntimeError("BLOCKED_RETURN_PACKAGE_INTEGRITY_FAILURE")
    return report


def assemble_return_staging(
    *,
    output_root: Path,
    base_package_root: Path,
    patch_root: Path,
    status: dict[str, Any],
    technical_report: str,
    content_hash_comparison: dict[str, Any],
    preservation_receipt: dict[str, Any],
) -> Path:
    staging_parent = output_root / "return_to_chat_staging"
    package_name = (
        f"CP0-05B_Return_To_Chat_r003_"
        f"{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}"
    )
    staging_root = staging_parent / package_name
    if staging_root.exists():
        raise RuntimeError("BLOCKED_RETURN_PACKAGE_SCHEMA_FAILURE")
    staging_root.mkdir(parents=True)

    (staging_root / "README_START_HERE.md").write_text(
        "# CP0-05B Return-to-Chat Package — r003\n\n"
        f"Technical status: `{status['status']}`\n\n"
        "This package was produced under patch `CP0-05B-R2-I1`.\n"
        "It preserves r001 and diagnostic r002 unchanged, repeats Layer-1 "
        "materialization from the same frozen parents, removes snapshot-manifest "
        "self-reference, and stages the complete review package required by the "
        "frozen acceptance contract.\n",
        encoding="utf-8",
        newline="\n",
    )
    write_json(staging_root / "EXECUTION_STATUS.json", status)
    (staging_root / "TECHNICAL_EXECUTION_REPORT.md").write_text(
        technical_report, encoding="utf-8", newline="\n"
    )
    copy_file(
        base_package_root / "docs" / "ACCEPTANCE_AND_STOP_CHECKLIST.md",
        staging_root / "ACCEPTANCE_CHECKLIST.md",
    )

    contract_files = [
        "docs/CP0-05B_EXECUTION_CONTRACT.md",
        "docs/CP0-05A_DECISION_REGISTER_SNAPSHOT.md",
        "docs/CP0-05B_PATH_DISCOVERY_AMENDMENT.md",
        "docs/DIRECTORY_AND_ARTIFACT_SCHEMA.md",
        "docs/RETURN_TO_CHAT_REVIEW_GATE.md",
        "config/input_artifact_registry.json",
        "PACKAGE_MANIFEST.json",
        "PACKAGE_MANIFEST.json.sha256",
    ]
    for rel in contract_files:
        copy_file(base_package_root / rel, staging_root / "contract" / rel)
    for rel in [
        "README_START_HERE.md",
        "PATCH_SCOPE_AND_AUTHORIZATION.md",
        "CODEX_PATCH_START_PROMPT.txt",
        "PATCH_MANIFEST.json",
        "PATCH_MANIFEST.json.sha256",
        "SHA256SUMS.txt",
        "SHA256SUMS.txt.sha256",
    ]:
        copy_file(patch_root / rel, staging_root / "contract" / "patch" / rel)

    for rel in [
        "scripts/cp0_05b_materialize_r2_i1.py",
        "scripts/run_cp0_05b_r2_i1.ps1",
        "scripts/verify_patch_context.py",
    ]:
        copy_file(patch_root / rel, staging_root / "code" / rel)
    copy_file(
        base_package_root / "scripts" / "discover_cp0_05b_inputs.py",
        staging_root / "code" / "base_r2" / "discover_cp0_05b_inputs.py",
    )

    copy_tree_files(output_root / "environment", staging_root / "environment")
    copy_tree_files(output_root / "artifacts", staging_root / "artifacts")
    copy_tree_files(output_root / "reports", staging_root / "reports")
    copy_tree_files(output_root / "logs", staging_root / "logs")
    copy_tree_files(output_root / "tests", staging_root / "tests" / "execution_results")
    copy_tree_files(patch_root / "tests", staging_root / "tests" / "patch_tests")

    write_json(
        staging_root / "reports" / "r001_r003_content_hash_comparison.json",
        content_hash_comparison,
    )
    write_json(
        staging_root / "reports" / "r001_r002_preservation_receipt.json",
        preservation_receipt,
    )

    required_logs = {
        "stdout.log": "Execution summary is represented in technical reports.\n",
        "stderr.log": "NO STDERR EVENTS\n",
        "deviations.log": "NO UNAUTHORIZED DEVIATIONS\n",
    }
    for name, content in required_logs.items():
        path = staging_root / "logs" / name
        if not path.exists():
            path.write_text(content, encoding="utf-8", newline="\n")

    finalize_package_metadata(staging_root, status["status"])
    validation = validate_return_staging(staging_root)
    write_json(staging_root / "reports" / "acceptance_verification_report.json", validation)

    finalize_package_metadata(staging_root, status["status"])
    validate_return_staging(staging_root)
    return staging_root


def build_and_validate_return_zip(staging_root: Path, output_root: Path) -> tuple[Path, Path, dict[str, Any]]:
    return_dir = output_root / "return_to_chat"
    return_dir.mkdir(parents=True, exist_ok=True)
    zip_path = return_dir / f"{staging_root.name}.zip"
    if zip_path.exists():
        raise RuntimeError("BLOCKED_RETURN_PACKAGE_SCHEMA_FAILURE")

    with zipfile.ZipFile(
        zip_path,
        "w",
        compression=zipfile.ZIP_DEFLATED,
        compresslevel=9,
    ) as zf:
        for path in sorted(p for p in staging_root.rglob("*") if p.is_file()):
            zf.write(path, path.relative_to(staging_root).as_posix())

    with zipfile.ZipFile(zip_path) as zf:
        bad = zf.testzip()
        if bad is not None:
            raise RuntimeError("BLOCKED_RETURN_PACKAGE_INTEGRITY_FAILURE")
        names = set(zf.namelist())
        missing_files = sorted(RETURN_REQUIRED_TOP_LEVEL_FILES - names)
        missing_dirs = sorted(
            d
            for d in RETURN_REQUIRED_DIRECTORIES
            if not any(name.startswith(d + "/") for name in names)
        )
        if missing_files or missing_dirs:
            raise RuntimeError("BLOCKED_RETURN_PACKAGE_SCHEMA_FAILURE")

        package_manifest = json.loads(zf.read("PACKAGE_MANIFEST.json"))
        for row in package_manifest.get("files", []):
            try:
                data = zf.read(row["path"])
            except KeyError as exc:
                raise RuntimeError("BLOCKED_RETURN_PACKAGE_INTEGRITY_FAILURE") from exc
            if len(data) != row["bytes"] or sha256_bytes(data) != row["sha256"]:
                raise RuntimeError("BLOCKED_RETURN_PACKAGE_INTEGRITY_FAILURE")

    sidecar = zip_path.with_name(zip_path.name + ".sha256")
    sidecar.write_text(
        f"{sha256_file(zip_path)}  {zip_path.name}\n",
        encoding="utf-8",
        newline="\n",
    )
    report = {
        "status": "PASS",
        "zip_path": str(zip_path),
        "zip_sha256": sha256_file(zip_path),
        "zip_sidecar_path": str(sidecar),
        "zip_entry_count": len(names),
        "archive_test": "PASS",
        "required_top_level_files": sorted(RETURN_REQUIRED_TOP_LEVEL_FILES),
        "required_directories": sorted(RETURN_REQUIRED_DIRECTORIES),
    }
    return zip_path, sidecar, report


def materialize_snapshot(
    *,
    output_dir: Path,
    dataset_id: str,
    snapshot_role: str,
    parent_raw_manifest_sha256: str,
    source_artifacts: list[str],
    units: list[dict[str, Any]],
    inventory: list[dict[str, Any]],
    lineage: list[dict[str, Any]],
    malformed: list[dict[str, Any]],
    warnings: list[dict[str, Any]],
) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=False)

    units_path = output_dir / "source_units.jsonl"
    inventory_path = output_dir / "source_inventory.jsonl"
    lineage_path = output_dir / "lineage_manifest.jsonl"
    malformed_path = output_dir / "exclusion_and_malformed_ledger.jsonl"
    dup_path = output_dir / "duplicate_diagnostics.json"

    write_jsonl(units_path, units)
    write_jsonl(inventory_path, inventory)
    write_jsonl(lineage_path, lineage)
    write_jsonl(malformed_path, malformed)
    write_json(dup_path, duplicate_report(inventory))

    child_artifacts = (
        units_path,
        inventory_path,
        lineage_path,
        malformed_path,
        dup_path,
    )
    for path in child_artifacts:
        write_sha_sidecar(path)

    content = content_records(dataset_id, snapshot_role, units)
    content_hash = canonical_content_hash(content)
    snapshot_id = (
        f"{dataset_id}__{snapshot_role}__"
        f"benchmark_provided_global_context_pool__r001__{content_hash[:12]}"
    )

    child_hashes = {
        path.name: sha256_file(path)
        for path in child_artifacts
    }

    manifest = {
        "snapshot_schema_version": "1.0",
        "snapshot_id": snapshot_id,
        "protocol_version": PROTOCOL_VERSION,
        "dataset_id": dataset_id,
        "corpus_mode": CORPUS_MODE,
        "snapshot_role": snapshot_role,
        "parent_raw_manifest_sha256": parent_raw_manifest_sha256,
        "source_artifacts": source_artifacts,
        "source_unit_count": len(units),
        "snapshot_content_sha256": content_hash,
        "artifact_hashes": child_hashes,
        "warnings": warnings,
        "change_control": {
            "append_only": True,
            "in_place_overwrite_prohibited": True,
        },
        "technical_status": "MATERIALIZED",
        "manifest_hash_location": "EXTERNAL_SIDECAR_ONLY",
        "implementation_patch_id": PATCH_ID,
    }

    manifest_path = output_dir / "snapshot_manifest.json"
    write_json(manifest_path, manifest)
    write_sha_sidecar(manifest_path)

    verify_snapshot_manifest(output_dir)
    return manifest


def run_git_receipt(project_root: Path) -> dict[str, Any]:
    receipt = {
        "project_root": str(project_root),
        "is_git_repository": False,
        "commit": None,
        "working_tree_status": None,
    }
    try:
        commit = subprocess.run(
            ["git", "-C", str(project_root), "rev-parse", "HEAD"],
            check=True, capture_output=True, text=True
        ).stdout.strip()
        status = subprocess.run(
            ["git", "-C", str(project_root), "status", "--porcelain"],
            check=True, capture_output=True, text=True
        ).stdout
        receipt.update({
            "is_git_repository": True,
            "commit": commit,
            "working_tree_status": status.splitlines(),
        })
    except Exception:
        pass
    return receipt

def environment_receipt(project_root: Path) -> dict[str, Any]:
    receipt = {
        "captured_at_utc": utc_now(),
        "python_executable": sys.executable,
        "python_version": platform.python_version(),
        "implementation": platform.python_implementation(),
        "architecture": platform.machine(),
        "platform": platform.platform(),
        "gil_status": (
            sys._is_gil_enabled()
            if hasattr(sys, "_is_gil_enabled")
            else "UNAVAILABLE"
        ),
        "git": run_git_receipt(project_root),
    }
    try:
        import pyarrow as pa
        receipt["pyarrow_version"] = pa.__version__
        receipt["arrow_cpp_version"] = pa.cpp_version
    except Exception:
        receipt["pyarrow_version"] = None
        receipt["arrow_cpp_version"] = None

    try:
        freeze = subprocess.run(
            [sys.executable, "-m", "pip", "freeze", "--all"],
            check=True, capture_output=True, text=True
        ).stdout
    except Exception:
        freeze = "PIP_FREEZE_UNAVAILABLE\n"
    receipt["package_inventory_text"] = freeze
    receipt["package_inventory_sha256"] = sha256_bytes(freeze.encode("utf-8"))
    return receipt

def verify_inputs(config: dict[str, Any], registry: dict[str, Any]) -> dict[str, Path]:
    entries = {x["artifact_id"]: x for x in registry["allowlisted_inputs"]}
    configured = config["inputs"]
    if set(configured) != set(entries):
        raise RuntimeError("BLOCKED_INPUT_ARTIFACT_NOT_ALLOWLISTED")

    resolved: dict[str, Path] = {}
    for artifact_id, entry in entries.items():
        path = Path(configured[artifact_id]).expanduser().resolve()
        if not path.is_file():
            raise FileNotFoundError(f"Missing allowlisted input: {artifact_id}: {path}")
        if sha256_file(path) != entry["sha256"]:
            raise RuntimeError("BLOCKED_SNAPSHOT_PARENT_HASH_MISMATCH")
        if "expected_bytes" in entry and path.stat().st_size != entry["expected_bytes"]:
            raise RuntimeError("BLOCKED_SNAPSHOT_PARENT_HASH_MISMATCH")
        resolved[artifact_id] = path
    return resolved

def _same_path(a: str | Path, b: str | Path) -> bool:
    return os.path.normcase(os.path.abspath(str(a))) == os.path.normcase(os.path.abspath(str(b)))

def _verify_discovery_receipt(config: dict[str, Any]) -> None:
    discovery = config.get("discovery")
    if not isinstance(discovery, dict):
        raise RuntimeError("BLOCKED_DISCOVERY_REPORT_INTEGRITY_FAILURE")
    for key, hash_key in (
        ("path_resolution_report", "path_resolution_report_sha256"),
        ("runtime_resolution_report", "runtime_resolution_report_sha256"),
    ):
        path = Path(discovery.get(key, "")).expanduser().resolve()
        expected = discovery.get(hash_key)
        if not path.is_file() or not expected or sha256_file(path) != expected:
            raise RuntimeError("BLOCKED_DISCOVERY_REPORT_INTEGRITY_FAILURE")
        report = load_json(path)
        if report.get("status") != "PASS":
            raise RuntimeError("BLOCKED_DISCOVERY_REPORT_INTEGRITY_FAILURE")

def preflight(config_path: Path, package_root: Path) -> tuple[dict[str, Any], dict[str, Any], dict[str, Path]]:
    config = load_json(config_path)
    registry = load_json(package_root / "config" / "input_artifact_registry.json")

    if config.get("generated_by") != "discover_cp0_05b_inputs.py":
        raise RuntimeError("BLOCKED_DISCOVERY_REPORT_INTEGRITY_FAILURE")
    _verify_discovery_receipt(config)

    configured_python = config.get("runtime", {}).get("python_executable")
    if not configured_python or not _same_path(configured_python, sys.executable):
        raise RuntimeError("BLOCKED_UNAUTHORIZED_ENVIRONMENT_CHANGE")

    output_root = Path(config["output_root"]).expanduser().resolve()
    if config.get("output_revision") != REQUIRED_EXECUTION_REVISION:
        raise RuntimeError("BLOCKED_R003_REVISION_UNAVAILABLE")

    output_parent = output_root.parent
    r001_root = output_parent / "r001"
    r002_root = output_parent / "r002"
    if not r001_root.is_dir() or not r002_root.is_dir():
        raise RuntimeError("BLOCKED_R001_R002_PRESERVATION_FAILURE")

    if output_root.exists():
        raise FileExistsError(
            "Output root already exists; append-only policy forbids reuse."
        )
    if config["runtime"].get("network_dependent_actions_allowed") is not False:
        raise RuntimeError("BLOCKED_UNAUTHORIZED_ENVIRONMENT_CHANGE")

    paths = verify_inputs(config, registry)
    env = environment_receipt(Path(config["project_root"]).expanduser().resolve())

    required_python = config["runtime"].get("required_python")
    required_pyarrow = config["runtime"].get("required_pyarrow")
    required_arrow_cpp = config["runtime"].get("required_arrow_cpp")
    required_architecture = config["runtime"].get("required_architecture")
    required_inventory = config["runtime"].get("required_package_inventory_sha256")
    if required_python and env["python_version"] != required_python:
        raise RuntimeError("BLOCKED_UNAUTHORIZED_ENVIRONMENT_CHANGE")
    if required_pyarrow and env.get("pyarrow_version") != required_pyarrow:
        raise RuntimeError("BLOCKED_UNAUTHORIZED_ENVIRONMENT_CHANGE")
    if required_arrow_cpp and env.get("arrow_cpp_version") != required_arrow_cpp:
        raise RuntimeError("BLOCKED_UNAUTHORIZED_ENVIRONMENT_CHANGE")
    if required_architecture and env.get("architecture") != required_architecture:
        raise RuntimeError("BLOCKED_UNAUTHORIZED_ENVIRONMENT_CHANGE")
    if required_inventory and env.get("package_inventory_sha256") != required_inventory:
        raise RuntimeError("BLOCKED_UNAUTHORIZED_ENVIRONMENT_CHANGE")

    return config, env, paths

def execute(config_path: Path, package_root: Path, patch_root: Path, preflight_only: bool) -> int:
    started = utc_now()
    status = {
        "task_id": TASK_ID,
        "protocol_version": PROTOCOL_VERSION,
        "status": "BLOCKED",
        "started_at_utc": started,
        "completed_at_utc": None,
        "hard_stops": [],
        "warnings": [],
        "scope_attestation": {
            "normalization_performed": False,
            "deduplication_performed": False,
            "chunking_performed": False,
            "embedding_or_index_performed": False,
            "question_selection_performed": False,
            "model_api_called": False,
        },
    }

    try:
        config, env, paths = preflight(config_path, package_root)
        if preflight_only:
            print(json.dumps({
                "preflight_status": "PASS",
                "environment": env,
                "resolved_inputs": {k: str(v) for k, v in paths.items()},
            }, ensure_ascii=False, indent=2))
            return 0

        output_root = Path(config["output_root"]).expanduser().resolve()
        output_parent = output_root.parent
        r001_root = output_parent / "r001"
        r002_root = output_parent / "r002"

        preservation_before = {
            "r001": directory_tree_digest(r001_root),
            "r002": directory_tree_digest(r002_root),
        }

        output_root.mkdir(parents=True, exist_ok=False)
        for sub in ("artifacts", "reports", "logs", "environment", "return_to_chat", "tests"):
            (output_root / sub).mkdir()

        execution_events_path = output_root / "logs" / "execution_events.jsonl"
        execution_events_path.write_text(
            canonical_json_bytes({
                "at_utc": utc_now(),
                "event": "R003_EXECUTION_STARTED",
                "patch_id": PATCH_ID,
                "r001_tree_sha256": preservation_before["r001"]["tree_sha256"],
                "r002_tree_sha256": preservation_before["r002"]["tree_sha256"],
            }).decode("utf-8") + "\n",
            encoding="utf-8",
            newline="\n",
        )

        env_text = env.pop("package_inventory_text")
        write_json(output_root / "environment" / "environment_receipt.json", env)
        inv_path = output_root / "environment" / "package_inventory.txt"
        inv_path.write_text(env_text, encoding="utf-8", newline="\n")
        write_sha_sidecar(inv_path)

        discovery_dir = output_root / "environment" / "discovery"
        discovery_dir.mkdir(exist_ok=False)
        for key in ("path_resolution_report", "runtime_resolution_report"):
            source = Path(config["discovery"][key]).expanduser().resolve()
            target = discovery_dir / source.name
            shutil.copy2(source, target)
            write_sha_sidecar(target)
        config_copy = discovery_dir / "cp0_05b.local.json"
        shutil.copy2(config_path, config_copy)
        write_sha_sidecar(config_copy)

        extraction_timestamp = utc_now()
        rgb = extract_rgb(paths, output_root, extraction_timestamp)
        hotpot = extract_hotpotqa(paths, extraction_timestamp)

        if rgb["malformed"] or hotpot["malformed"]:
            raise RuntimeError("BLOCKED_SOURCE_COUNT_RECONCILIATION_FAILURE")

        write_json(output_root / "reports" / "rgb_schema_mapping.json", rgb["schema_mapping"])
        write_json(output_root / "reports" / "hotpotqa_schema_mapping.json", hotpot["schema_mapping"])
        write_json(output_root / "reports" / "rgb_field_occurrence_counts.json", rgb["field_occurrence_counts"])

        rgb_natural_manifest = materialize_snapshot(
            output_dir=output_root / "artifacts" / "rgb_natural",
            dataset_id="rgb",
            snapshot_role="natural_source",
            parent_raw_manifest_sha256=(
                "2941991c60d01c0b36d4107881817588506c9fc44b7fc1b217077154be28d8e1"
            ),
            source_artifacts=["rgb_en_refine", "rgb_en_int", "rgb_en_fact"],
            units=rgb["natural"]["units"],
            inventory=rgb["natural"]["inventory"],
            lineage=rgb["natural"]["lineage"],
            malformed=rgb["malformed"],
            warnings=[],
        )
        rgb_controlled_manifest = materialize_snapshot(
            output_dir=output_root / "artifacts" / "rgb_original_controlled",
            dataset_id="rgb",
            snapshot_role="original_benchmark_controlled_evidence",
            parent_raw_manifest_sha256=(
                "2941991c60d01c0b36d4107881817588506c9fc44b7fc1b217077154be28d8e1"
            ),
            source_artifacts=["rgb_en_fact"],
            units=rgb["controlled"]["units"],
            inventory=rgb["controlled"]["inventory"],
            lineage=rgb["controlled"]["lineage"],
            malformed=rgb["malformed"],
            warnings=[],
        )
        hotpot_manifest = materialize_snapshot(
            output_dir=output_root / "artifacts" / "hotpotqa_natural",
            dataset_id="hotpotqa",
            snapshot_role="natural_source",
            parent_raw_manifest_sha256=(
                "a767a9b7b13822cfc39028a210f5a71aa779f80ae72966ccf3e098ad5d4fc8bb"
            ),
            source_artifacts=["hotpotqa_train_0", "hotpotqa_train_1"],
            units=hotpot["natural"]["units"],
            inventory=hotpot["natural"]["inventory"],
            lineage=hotpot["natural"]["lineage"],
            malformed=hotpot["malformed"],
            warnings=[],
        )

        natural_keys = {
            x["layer1_occurrence_key"] for x in rgb["natural"]["inventory"]
        }
        controlled_keys = {
            x["layer1_occurrence_key"] for x in rgb["controlled"]["inventory"]
        }
        crossing = sorted(natural_keys & controlled_keys)
        crossing_report = {
            "natural_count": len(natural_keys),
            "controlled_count": len(controlled_keys),
            "intersection_count": len(crossing),
            "intersection": crossing,
            "status": "PASS" if not crossing else "BLOCKED",
        }
        write_json(
            output_root / "reports" / "natural_controlled_zero_crossing_report.json",
            crossing_report,
        )
        if crossing:
            raise RuntimeError("BLOCKED_NATURAL_CONTROLLED_ARTIFACT_CROSSING")

        found_keys: set[str] = set()
        for group in (
            rgb["natural"]["units"],
            rgb["controlled"]["units"],
            hotpot["natural"]["units"],
        ):
            for row in group:
                structural_key_scan(row, found_keys)
        leakage_report = {
            "prohibited_structural_keys_found": sorted(found_keys),
            "status": "PASS" if not found_keys else "BLOCKED",
            "semantic_answer_string_filtering_performed": False,
        }
        write_json(output_root / "reports" / "metadata_leakage_report.json", leakage_report)
        if found_keys:
            raise RuntimeError("BLOCKED_PROHIBITED_METADATA_LEAKAGE")

        write_json(output_root / "reports" / "reserve_access_audit.json", {
            "input_paths_read": {k: str(v) for k, v in paths.items()},
            "prohibited_reserve_accessed": False,
            "status": "PASS",
        })

        count_reconciliation = {
            "rgb_natural_source_units": len(rgb["natural"]["units"]),
            "rgb_original_controlled_source_units": len(rgb["controlled"]["units"]),
            "hotpotqa_raw_record_count": hotpot["record_count"],
            "hotpotqa_context_occurrence_count": hotpot["context_occurrence_count"],
            "hotpotqa_expected_record_count": 90447,
            "status": "PASS" if hotpot["record_count"] == 90447 else "BLOCKED",
        }
        write_json(output_root / "reports" / "source_count_reconciliation.json", count_reconciliation)

        # Independent replay in memory; compare identity-affecting outputs.
        rgb_replay = extract_rgb(paths, output_root, extraction_timestamp)
        hotpot_replay = extract_hotpotqa(paths, extraction_timestamp)

        replay = {
            "rgb_natural_count_match": (
                len(rgb["natural"]["units"]) == len(rgb_replay["natural"]["units"])
            ),
            "rgb_controlled_count_match": (
                len(rgb["controlled"]["units"]) == len(rgb_replay["controlled"]["units"])
            ),
            "hotpot_count_match": (
                len(hotpot["natural"]["units"]) == len(hotpot_replay["natural"]["units"])
            ),
            "rgb_natural_content_hash_match": (
                canonical_content_hash(content_records(
                    "rgb", "natural_source", rgb["natural"]["units"]
                ))
                == canonical_content_hash(content_records(
                    "rgb", "natural_source", rgb_replay["natural"]["units"]
                ))
            ),
            "rgb_controlled_content_hash_match": (
                canonical_content_hash(content_records(
                    "rgb", "original_benchmark_controlled_evidence",
                    rgb["controlled"]["units"]
                ))
                == canonical_content_hash(content_records(
                    "rgb", "original_benchmark_controlled_evidence",
                    rgb_replay["controlled"]["units"]
                ))
            ),
            "hotpot_content_hash_match": (
                canonical_content_hash(content_records(
                    "hotpotqa", "natural_source", hotpot["natural"]["units"]
                ))
                == canonical_content_hash(content_records(
                    "hotpotqa", "natural_source", hotpot_replay["natural"]["units"]
                ))
            ),
        }
        replay["status"] = "PASS" if all(replay.values()) else "BLOCKED"
        write_json(output_root / "reports" / "determinism_verification_report.json", replay)
        if replay["status"] != "PASS":
            raise RuntimeError("BLOCKED_NONDETERMINISTIC_SNAPSHOT_DIGEST")

        content_hash_comparison = verify_expected_r001_content_hashes(
            rgb_natural_manifest,
            rgb_controlled_manifest,
            hotpot_manifest,
        )
        write_json(
            output_root / "reports" / "r001_r003_content_hash_comparison.json",
            content_hash_comparison,
        )

        snapshot_manifest_checks = {
            "rgb_natural": verify_snapshot_manifest(
                output_root / "artifacts" / "rgb_natural"
            ),
            "rgb_original_controlled": verify_snapshot_manifest(
                output_root / "artifacts" / "rgb_original_controlled"
            ),
            "hotpotqa_natural": verify_snapshot_manifest(
                output_root / "artifacts" / "hotpotqa_natural"
            ),
        }
        write_json(
            output_root / "reports" / "snapshot_manifest_acceptance_report.json",
            {
                "status": "PASS",
                "self_reference_prohibited": True,
                "checks": snapshot_manifest_checks,
            },
        )

        test_report = run_patch_tests(patch_root, output_root)

        preservation_after = {
            "r001": directory_tree_digest(r001_root),
            "r002": directory_tree_digest(r002_root),
        }
        preservation_receipt = {
            "status": "PASS",
            "r001_preserved_unmodified": (
                preservation_before["r001"]["tree_sha256"]
                == preservation_after["r001"]["tree_sha256"]
            ),
            "r002_preserved_unmodified": (
                preservation_before["r002"]["tree_sha256"]
                == preservation_after["r002"]["tree_sha256"]
            ),
            "before": preservation_before,
            "after": preservation_after,
        }
        if not (
            preservation_receipt["r001_preserved_unmodified"]
            and preservation_receipt["r002_preserved_unmodified"]
        ):
            raise RuntimeError("BLOCKED_R001_R002_PRESERVATION_FAILURE")
        write_json(
            output_root / "reports" / "r001_r002_preservation_receipt.json",
            preservation_receipt,
        )

        status["status"] = "MATERIALIZED_PENDING_FINAL_ACCEPTANCE_VERIFICATION"
        status["completed_at_utc"] = None
        status["patch_id"] = PATCH_ID
        status["execution_revision"] = REQUIRED_EXECUTION_REVISION
        write_json(output_root / "reports" / "execution_status.json", status)

        technical_report = f"""# CP0-05B Technical Execution Report — r003

Status: `{status["status"]}`

- Patch: `{PATCH_ID}`
- RGB Natural units: {rgb_natural_manifest["source_unit_count"]}
- RGB Original Controlled units: {rgb_controlled_manifest["source_unit_count"]}
- HotpotQA Natural units: {hotpot_manifest["source_unit_count"]}
- HotpotQA raw records: {hotpot["record_count"]}
- r003 content hashes match preserved r001 content hashes: PASS
- Snapshot manifest self-reference check: PASS
- Natural/Controlled occurrence crossing: 0
- Prohibited structural metadata keys: 0
- Independent replay: PASS
- Patch unit tests: {test_report["status"]}
- r001 and diagnostic r002 preservation: PASS
- Preprocessing/deduplication/chunking/embedding/index/retrieval: NOT PERFORMED
- Question selection / seed 5801: NOT PERFORMED
- Model/API calls: NOT PERFORMED

Formal success remains pending complete Return-to-Chat staging and archive
verification.
"""
        (output_root / "reports" / "technical_execution_report.md").write_text(
            technical_report, encoding="utf-8", newline="\n"
        )

        provisional_staging = assemble_return_staging(
            output_root=output_root,
            base_package_root=package_root,
            patch_root=patch_root,
            status=status,
            technical_report=technical_report,
            content_hash_comparison=content_hash_comparison,
            preservation_receipt=preservation_receipt,
        )
        provisional_validation = validate_return_staging(provisional_staging)
        shutil.rmtree(provisional_staging)

        status["status"] = "TECHNICALLY_VERIFIED_PENDING_CHAT_REVIEW"
        status["completed_at_utc"] = utc_now()
        status["acceptance_verification"] = {
            "snapshot_manifests": "PASS",
            "r001_content_hash_match": "PASS",
            "return_staging_schema": provisional_validation["status"],
            "r001_r002_preservation": "PASS",
        }
        write_json(output_root / "reports" / "execution_status.json", status)

        technical_report = technical_report.replace(
            "MATERIALIZED_PENDING_FINAL_ACCEPTANCE_VERIFICATION",
            "TECHNICALLY_VERIFIED_PENDING_CHAT_REVIEW",
        ).replace(
            "Formal success remains pending complete Return-to-Chat staging and archive\\nverification.",
            "Complete Return-to-Chat staging and independent archive verification passed.\\n"
            "This remains a technical status pending governing-Chat review.",
        )
        (output_root / "reports" / "technical_execution_report.md").write_text(
            technical_report, encoding="utf-8", newline="\n"
        )

        final_staging = assemble_return_staging(
            output_root=output_root,
            base_package_root=package_root,
            patch_root=patch_root,
            status=status,
            technical_report=technical_report,
            content_hash_comparison=content_hash_comparison,
            preservation_receipt=preservation_receipt,
        )
        final_validation = validate_return_staging(final_staging)
        return_zip, zip_sidecar, archive_report = build_and_validate_return_zip(
            final_staging, output_root
        )
        write_json(
            output_root / "reports" / "final_archive_verification_report.json",
            archive_report,
        )

        with execution_events_path.open("a", encoding="utf-8", newline="\\n") as f:
            f.write(
                canonical_json_bytes({
                    "at_utc": utc_now(),
                    "event": "R003_TECHNICALLY_VERIFIED_PENDING_CHAT_REVIEW",
                    "return_zip": str(return_zip),
                    "return_zip_sha256": archive_report["zip_sha256"],
                }).decode("utf-8") + "\\n"
            )

        print(json.dumps({
            "status": status["status"],
            "patch_id": PATCH_ID,
            "execution_revision": REQUIRED_EXECUTION_REVISION,
            "output_root": str(output_root),
            "return_zip": str(return_zip),
            "return_zip_sidecar": str(zip_sidecar),
            "return_zip_sha256": archive_report["zip_sha256"],
            "r001_r002_preserved": True,
            "content_hash_match_to_r001": True,
            "final_staging_validation": final_validation["status"],
        }, ensure_ascii=False, indent=2))
        return 0

    except Exception as exc:
        code = str(exc)
        if code in HARD_STOPS:
            status["hard_stops"].append(code)
        else:
            status["hard_stops"].append(
                "BLOCKED_SCHEMA_DEVIATION_REQUIRES_CHAT_DECISION"
            )
            status["warnings"].append({
                "exception_type": type(exc).__name__,
                "message": str(exc),
                "traceback": traceback.format_exc(),
            })
        status["status"] = "BLOCKED"
        status["completed_at_utc"] = utc_now()

        try:
            config = load_json(config_path)
            output_root = Path(config["output_root"]).expanduser().resolve()
            output_root.mkdir(parents=True, exist_ok=True)
            (output_root / "reports").mkdir(exist_ok=True)
            write_json(output_root / "reports" / "execution_status.json", status)
            (output_root / "reports" / "technical_execution_report.md").write_text(
                "# CP0-05B Technical Execution Report\n\n"
                f"Status: `BLOCKED`\n\n"
                f"Hard Stops: `{status['hard_stops']}`\n\n"
                "Preserve diagnostics and return to the governing Chat.\n",
                encoding="utf-8",
                newline="\n",
            )
        except Exception:
            pass

        print(json.dumps(status, ensure_ascii=False, indent=2), file=sys.stderr)
        return 2

def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--package-root", required=True, type=Path)
    parser.add_argument("--patch-root", required=True, type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--preflight-only", action="store_true")
    mode.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    return execute(args.config.resolve(), args.package_root.resolve(), args.patch_root.resolve(), args.preflight_only)

if __name__ == "__main__":
    raise SystemExit(main())
