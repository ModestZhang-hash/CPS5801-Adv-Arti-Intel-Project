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

    content = content_records(dataset_id, snapshot_role, units)
    content_hash = canonical_content_hash(content)
    snapshot_id = (
        f"{dataset_id}__{snapshot_role}__"
        f"benchmark_provided_global_context_pool__r001__{content_hash[:12]}"
    )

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
        "artifact_hashes": {},
        "warnings": warnings,
        "change_control": {
            "append_only": True,
            "in_place_overwrite_prohibited": True,
        },
        "technical_status": "MATERIALIZED",
    }
    manifest_path = output_dir / "snapshot_manifest.json"
    write_json(manifest_path, manifest)

    for path in (units_path, inventory_path, lineage_path, malformed_path, dup_path):
        write_sha_sidecar(path)

    hashes = artifact_hashes(output_dir)
    manifest["artifact_hashes"] = hashes
    write_json(manifest_path, manifest)
    write_sha_sidecar(manifest_path)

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

def execute(config_path: Path, package_root: Path, preflight_only: bool) -> int:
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
        output_root.mkdir(parents=True, exist_ok=False)
        for sub in ("artifacts", "reports", "logs", "environment", "return_to_chat"):
            (output_root / sub).mkdir()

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

        status["status"] = "TECHNICALLY_VERIFIED_PENDING_CHAT_REVIEW"
        status["completed_at_utc"] = utc_now()
        write_json(output_root / "reports" / "execution_status.json", status)

        technical_report = f"""# CP0-05B Technical Execution Report

Status: `{status["status"]}`

- RGB Natural units: {rgb_natural_manifest["source_unit_count"]}
- RGB Original Controlled units: {rgb_controlled_manifest["source_unit_count"]}
- HotpotQA Natural units: {hotpot_manifest["source_unit_count"]}
- HotpotQA raw records: {hotpot["record_count"]}
- Natural/Controlled occurrence crossing: 0
- Prohibited structural metadata keys: 0
- Independent replay: PASS
- Preprocessing/deduplication/chunking/embedding/index/retrieval: NOT PERFORMED
- Question selection / seed 5801: NOT PERFORMED
- Model/API calls: NOT PERFORMED

This status is technical only and remains pending governing-Chat review.
"""
        (output_root / "reports" / "technical_execution_report.md").write_text(
            technical_report, encoding="utf-8", newline="\n"
        )

        # Final artifact inventory and rehash.
        all_hashes = artifact_hashes(output_root)
        sums = output_root / "SHA256SUMS.txt"
        sums.write_text(
            "".join(f"{digest}  {rel}\n" for rel, digest in sorted(all_hashes.items())),
            encoding="utf-8",
            newline="\n",
        )
        write_sha_sidecar(sums)

        package_manifest = {
            "package_schema_version": "1.0",
            "task_id": TASK_ID,
            "protocol_version": PROTOCOL_VERSION,
            "technical_status": status["status"],
            "created_at_utc": utc_now(),
            "files": [
                {"path": rel, "sha256": digest}
                for rel, digest in sorted(artifact_hashes(output_root).items())
            ],
        }
        write_json(output_root / "PACKAGE_MANIFEST.json", package_manifest)
        write_sha_sidecar(output_root / "PACKAGE_MANIFEST.json")

        # Build external Return-to-Chat ZIP.
        return_dir = output_root / "return_to_chat"
        return_zip = return_dir / f"CP0-05B_Return_To_Chat_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}.zip"
        with zipfile.ZipFile(return_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
            for path in sorted(p for p in output_root.rglob("*") if p.is_file()):
                if path == return_zip or path.name.endswith(".zip.sha256"):
                    continue
                zf.write(path, path.relative_to(output_root).as_posix())
        zip_sidecar = return_zip.with_name(return_zip.name + ".sha256")
        zip_sidecar.write_text(
            f"{sha256_file(return_zip)}  {return_zip.name}\n",
            encoding="utf-8",
            newline="\n",
        )

        print(json.dumps({
            "status": status["status"],
            "output_root": str(output_root),
            "return_zip": str(return_zip),
            "return_zip_sha256": sha256_file(return_zip),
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
    parser.add_argument("--package-root", type=Path, default=Path(__file__).resolve().parents[1])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--preflight-only", action="store_true")
    mode.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    return execute(args.config.resolve(), args.package_root.resolve(), args.preflight_only)

if __name__ == "__main__":
    raise SystemExit(main())
