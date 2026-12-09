#!/usr/bin/env python3
"""CP0-04B-H1 local manual-receipt and archival-Parquet verification."""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import hashlib
import importlib.metadata
import json
import os
import pathlib
import platform
import shutil
import stat
import subprocess
import sys
import zipfile
from dataclasses import asdict
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

import cp0_04b_acquire_verify as base
import cp0_04b_a1_resume as a1

AMENDMENT_ID = "CP0-04B-H1"
DEPENDENCY_AMENDMENT_ID = "CP0-04B-H1-D1"
H1_REPOSITORY = "hotpotqa/hotpot_qa"
H1_REVISION = "d3686a50a60ca0066a85478a192ded607f77be36"
H1_CONFIGURATION = "distractor"
H1_PROVENANCE = (
    "Hugging Face-maintained community archival Parquet conversion "
    "of the HotpotQA dataset"
)
ORIGINAL_CMU_ENDPOINT = (
    "https://curtis.ml.cmu.edu/datasets/hotpot/"
    "hotpot_train_v1.1.json"
)
EXPECTED_COMBINED_RECORDS = 90_447
EXPECTED_SHARDS = {
    "train-00000-of-00002.parquet": {
        "byte_size": 165_624_177,
        "sha256": (
            "76d3bb3048a7cc73c1958107c0c5872a00d7e7d00c105b81e92f6769e7822e68"
        ),
    },
    "train-00001-of-00002.parquet": {
        "byte_size": 166_162_479,
        "sha256": (
            "713661628434fbb19fff7392e2e321e4ed107e3c7c7784d0690946e5f722763f"
        ),
    },
}
RECEIPT_FILES = (
    "MANUAL_ACQUISITION_RECEIPT.txt",
    "manual_download_sha256.txt",
    "manual_download_file_metadata.txt",
)
REQUIRED_FIELDS = (
    "id",
    "question",
    "answer",
    "type",
    "level",
    "supporting_facts",
    "context",
)
PYARROW_WHEEL = "pyarrow-25.0.0-cp313-cp313-win_amd64.whl"
PYARROW_WHEEL_SHA256 = (
    "77c8d1ae46a44b4006e8db1cc977bbcc6ce4873c92f74137d68e45503b97fb18"
)
INSTALLATION_VERIFICATION_UTC = "2026-07-28T16:25:22.5732230Z"


class H1VerificationError(RuntimeError):
    def __init__(self, stage: str, message: str):
        super().__init__(message)
        self.stage = stage


def utc_now() -> str:
    return (
        dt.datetime.now(dt.timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )


def append_jsonl(path: pathlib.Path, value: Any) -> None:
    base.append_jsonl(path, value)


def sha256_file(path: pathlib.Path) -> str:
    return base.sha256_file(path)


def normalize_supporting_facts(
    value: Any,
) -> tuple[list[tuple[str, int]], bool]:
    if value is None:
        return [], False
    facts: list[tuple[str, int]] = []
    if isinstance(value, dict):
        titles = value.get("title")
        sentence_ids = value.get("sent_id")
        if (
            not isinstance(titles, list)
            or not isinstance(sentence_ids, list)
            or len(titles) != len(sentence_ids)
            or not titles
        ):
            return [], False
        pairs = zip(titles, sentence_ids, strict=True)
    elif isinstance(value, list) and value:
        pairs = []
        for item in value:
            if not isinstance(item, dict):
                return [], False
            pairs.append((item.get("title"), item.get("sent_id")))
    else:
        return [], False
    for title, sentence_id in pairs:
        if (
            not isinstance(title, str)
            or not title
            or not isinstance(sentence_id, int)
            or isinstance(sentence_id, bool)
            or sentence_id < 0
        ):
            return [], False
        facts.append((title, sentence_id))
    return facts, bool(facts)


def normalize_context(
    value: Any,
) -> tuple[dict[str, list[str]], bool]:
    if value is None:
        return {}, False
    paragraphs: list[tuple[Any, Any]] = []
    if isinstance(value, dict):
        titles = value.get("title")
        sentences = value.get("sentences")
        if (
            not isinstance(titles, list)
            or not isinstance(sentences, list)
            or len(titles) != len(sentences)
            or not titles
        ):
            return {}, False
        paragraphs = list(zip(titles, sentences, strict=True))
    elif isinstance(value, list) and value:
        for item in value:
            if not isinstance(item, dict):
                return {}, False
            paragraphs.append((item.get("title"), item.get("sentences")))
    else:
        return {}, False
    normalized: dict[str, list[str]] = {}
    for title, sentences in paragraphs:
        if (
            not isinstance(title, str)
            or not title
            or title in normalized
            or not isinstance(sentences, list)
            or any(not isinstance(sentence, str) for sentence in sentences)
        ):
            return {}, False
        normalized[title] = sentences
    return normalized, bool(normalized)


def evaluate_supporting_structure(
    supporting_facts: Any,
    context: Any,
) -> dict[str, bool]:
    facts, facts_readable = normalize_supporting_facts(supporting_facts)
    context_map, context_readable = normalize_context(context)
    references_resolve = facts_readable and context_readable
    if references_resolve:
        for title, sentence_id in facts:
            sentences = context_map.get(title)
            if sentences is None or sentence_id >= len(sentences):
                references_resolve = False
                break
    return {
        "present_machine_readable": facts_readable,
        "context_machine_readable": context_readable,
        "references_resolve_to_context": references_resolve,
    }


def eligibility_exclusion_reasons(
    *,
    qtype: Any,
    level: Any,
    answer: Any,
    support_machine_readable: bool,
) -> list[str]:
    reasons: list[str] = []
    if qtype not in {"bridge", "comparison"}:
        reasons.append("TYPE_NOT_BRIDGE_OR_COMPARISON")
    if level not in {"medium", "hard"}:
        reasons.append("LEVEL_NOT_MEDIUM_OR_HARD")
    answer_text = "" if answer is None else str(answer).strip().casefold()
    if answer_text in {"yes", "no"}:
        reasons.append("YES_NO_ANSWER")
    if not support_machine_readable:
        reasons.append("SUPPORTING_FACT_STRUCTURE_NOT_MACHINE_READABLE")
    return reasons


def check_parquet_magic(path: pathlib.Path) -> dict[str, Any]:
    with path.open("rb") as handle:
        header = handle.read(4)
        handle.seek(-4, os.SEEK_END)
        footer = handle.read(4)
    return {
        "header_hex": header.hex(),
        "footer_hex": footer.hex(),
        "header_is_par1": header == b"PAR1",
        "footer_is_par1": footer == b"PAR1",
        "status": "PASS" if header == footer == b"PAR1" else "FAIL",
    }


def schema_summary(schema: pa.Schema) -> dict[str, Any]:
    schema_text = str(schema)
    return {
        "schema_text": schema_text,
        "schema_fingerprint_sha256": hashlib.sha256(
            schema_text.encode("utf-8")
        ).hexdigest(),
        "top_level_fields": [
            {
                "name": field.name,
                "type": str(field.type),
                "nullable": field.nullable,
            }
            for field in schema
        ],
        "schema_metadata": {
            key.decode("utf-8", errors="replace"): value.decode(
                "utf-8", errors="replace"
            )
            for key, value in (schema.metadata or {}).items()
        },
    }


def scan_parquet_shard(
    path: pathlib.Path,
    seen_ids: set[str],
    validation_log: pathlib.Path,
) -> dict[str, Any]:
    parquet_file = pq.ParquetFile(path)
    schema = parquet_file.schema_arrow
    missing_schema_fields = [
        field for field in REQUIRED_FIELDS if field not in schema.names
    ]
    if missing_schema_fields:
        raise H1VerificationError(
            "PARQUET_SCHEMA",
            f"{path.name} lacks required logical fields: {missing_schema_fields}",
        )
    metadata_rows = parquet_file.metadata.num_rows
    row_count = 0
    duplicate_ids = 0
    missing_ids = 0
    null_counts = collections.Counter[str]()
    empty_value_counts = collections.Counter[str]()
    type_counts = collections.Counter[str]()
    level_counts = collections.Counter[str]()
    yes_no_count = 0
    support_machine_readable_count = 0
    context_machine_readable_count = 0
    support_references_resolve_count = 0
    individual_filter_pass_counts = collections.Counter[str]()
    exclusion_counts = collections.Counter[str]()
    exclusion_overlap_counts = collections.Counter[str]()
    machine_eligible_count = 0
    machine_eligible_by_type_level = collections.Counter[str]()

    for batch in parquet_file.iter_batches(
        batch_size=512, columns=list(REQUIRED_FIELDS)
    ):
        values = batch.to_pydict()
        for index in range(batch.num_rows):
            row_count += 1
            row = {field: values[field][index] for field in REQUIRED_FIELDS}
            for field, value in row.items():
                if value is None:
                    null_counts[field] += 1
                elif (
                    isinstance(value, (str, list, dict))
                    and len(value) == 0
                ):
                    empty_value_counts[field] += 1

            identifier_raw = row["id"]
            identifier = (
                "" if identifier_raw is None else str(identifier_raw).strip()
            )
            if not identifier:
                missing_ids += 1
            elif identifier in seen_ids:
                duplicate_ids += 1
            else:
                seen_ids.add(identifier)

            qtype = row["type"]
            level = row["level"]
            answer = row["answer"]
            qtype_text = "" if qtype is None else str(qtype)
            level_text = "" if level is None else str(level)
            type_counts[qtype_text] += 1
            level_counts[level_text] += 1
            answer_text = (
                "" if answer is None else str(answer).strip().casefold()
            )
            is_yes_no = answer_text in {"yes", "no"}
            if is_yes_no:
                yes_no_count += 1

            support_result = evaluate_supporting_structure(
                row["supporting_facts"], row["context"]
            )
            if support_result["present_machine_readable"]:
                support_machine_readable_count += 1
            if support_result["context_machine_readable"]:
                context_machine_readable_count += 1
            if support_result["references_resolve_to_context"]:
                support_references_resolve_count += 1

            if qtype_text in {"bridge", "comparison"}:
                individual_filter_pass_counts["type_allowed"] += 1
            if level_text in {"medium", "hard"}:
                individual_filter_pass_counts["level_allowed"] += 1
            if not is_yes_no:
                individual_filter_pass_counts["answer_not_yes_no"] += 1
            if support_result["present_machine_readable"]:
                individual_filter_pass_counts[
                    "supporting_facts_machine_readable"
                ] += 1

            reasons = eligibility_exclusion_reasons(
                qtype=qtype_text,
                level=level_text,
                answer=answer,
                support_machine_readable=support_result[
                    "present_machine_readable"
                ],
            )
            if reasons:
                for reason in reasons:
                    exclusion_counts[reason] += 1
                exclusion_overlap_counts["+".join(reasons)] += 1
            else:
                machine_eligible_count += 1
                machine_eligible_by_type_level[
                    f"{qtype_text}:{level_text}"
                ] += 1

    if row_count != metadata_rows:
        raise H1VerificationError(
            "ENTIRE_H1_DATA_VALIDATION",
            f"{path.name} iterated rows {row_count} differ from metadata "
            f"rows {metadata_rows}",
        )
    result = {
        "filename": path.name,
        "record_count": row_count,
        "parquet_metadata_record_count": metadata_rows,
        "schema": schema_summary(schema),
        "missing_schema_fields": missing_schema_fields,
        "duplicate_id_count": duplicate_ids,
        "missing_id_count": missing_ids,
        "null_required_field_counts": dict(sorted(null_counts.items())),
        "empty_required_value_counts": dict(
            sorted(empty_value_counts.items())
        ),
        "type_counts": dict(sorted(type_counts.items())),
        "level_counts": dict(sorted(level_counts.items())),
        "yes_no_answer_count": yes_no_count,
        "supporting_fact_structure": {
            "machine_readable_count": support_machine_readable_count,
            "not_machine_readable_count": (
                row_count - support_machine_readable_count
            ),
            "context_machine_readable_count": (
                context_machine_readable_count
            ),
            "references_resolve_to_context_count": (
                support_references_resolve_count
            ),
            "references_not_resolved_count": (
                row_count - support_references_resolve_count
            ),
        },
        "preliminary_machine_eligibility": {
            "individual_filter_pass_counts": dict(
                sorted(individual_filter_pass_counts.items())
            ),
            "individual_exclusion_counts": dict(
                sorted(exclusion_counts.items())
            ),
            "exclusion_overlap_counts": dict(
                sorted(exclusion_overlap_counts.items())
            ),
            "combined_preliminary_machine_eligible_count": (
                machine_eligible_count
            ),
            "eligible_by_type_level": dict(
                sorted(machine_eligible_by_type_level.items())
            ),
            "irreducible_ambiguity_review": (
                "NOT_AUTOMATED_PENDING_LATER_HUMAN_REVIEW"
            ),
        },
        "status": "PASS",
    }
    append_jsonl(
        validation_log,
        {
            "event": "H1_PARQUET_SHARD_VALIDATION",
            "timestamp_utc": utc_now(),
            "result": result,
        },
    )
    return result


def combine_validation(
    shard_results: list[dict[str, Any]],
) -> dict[str, Any]:
    combined_records = sum(item["record_count"] for item in shard_results)
    combined_types: collections.Counter[str] = collections.Counter()
    combined_levels: collections.Counter[str] = collections.Counter()
    combined_nulls: collections.Counter[str] = collections.Counter()
    combined_empty: collections.Counter[str] = collections.Counter()
    combined_filter_pass: collections.Counter[str] = collections.Counter()
    combined_exclusions: collections.Counter[str] = collections.Counter()
    combined_overlaps: collections.Counter[str] = collections.Counter()
    combined_eligible_by_type_level: collections.Counter[str] = (
        collections.Counter()
    )
    for item in shard_results:
        combined_types.update(item["type_counts"])
        combined_levels.update(item["level_counts"])
        combined_nulls.update(item["null_required_field_counts"])
        combined_empty.update(item["empty_required_value_counts"])
        eligibility = item["preliminary_machine_eligibility"]
        combined_filter_pass.update(
            eligibility["individual_filter_pass_counts"]
        )
        combined_exclusions.update(
            eligibility["individual_exclusion_counts"]
        )
        combined_overlaps.update(eligibility["exclusion_overlap_counts"])
        combined_eligible_by_type_level.update(
            eligibility["eligible_by_type_level"]
        )
    return {
        "combined_record_count": combined_records,
        "expected_combined_record_count": EXPECTED_COMBINED_RECORDS,
        "combined_record_count_match": (
            combined_records == EXPECTED_COMBINED_RECORDS
        ),
        "duplicate_id_count": sum(
            item["duplicate_id_count"] for item in shard_results
        ),
        "missing_id_count": sum(
            item["missing_id_count"] for item in shard_results
        ),
        "null_required_field_counts": dict(sorted(combined_nulls.items())),
        "empty_required_value_counts": dict(sorted(combined_empty.items())),
        "type_counts": dict(sorted(combined_types.items())),
        "level_counts": dict(sorted(combined_levels.items())),
        "yes_no_answer_count": sum(
            item["yes_no_answer_count"] for item in shard_results
        ),
        "supporting_fact_structure": {
            "machine_readable_count": sum(
                item["supporting_fact_structure"][
                    "machine_readable_count"
                ]
                for item in shard_results
            ),
            "not_machine_readable_count": sum(
                item["supporting_fact_structure"][
                    "not_machine_readable_count"
                ]
                for item in shard_results
            ),
            "context_machine_readable_count": sum(
                item["supporting_fact_structure"][
                    "context_machine_readable_count"
                ]
                for item in shard_results
            ),
            "references_resolve_to_context_count": sum(
                item["supporting_fact_structure"][
                    "references_resolve_to_context_count"
                ]
                for item in shard_results
            ),
            "references_not_resolved_count": sum(
                item["supporting_fact_structure"][
                    "references_not_resolved_count"
                ]
                for item in shard_results
            ),
        },
        "preliminary_machine_eligibility": {
            "individual_filter_pass_counts": dict(
                sorted(combined_filter_pass.items())
            ),
            "individual_exclusion_counts": dict(
                sorted(combined_exclusions.items())
            ),
            "exclusion_overlap_counts": dict(
                sorted(combined_overlaps.items())
            ),
            "combined_preliminary_machine_eligible_count": sum(
                item["preliminary_machine_eligibility"][
                    "combined_preliminary_machine_eligible_count"
                ]
                for item in shard_results
            ),
            "eligible_by_type_level": dict(
                sorted(combined_eligible_by_type_level.items())
            ),
            "irreducible_ambiguity_review": (
                "NOT_AUTOMATED_PENDING_LATER_HUMAN_REVIEW"
            ),
        },
    }


def runtime_dependency_report(
    execution_root: pathlib.Path,
) -> dict[str, Any]:
    wheel_path = execution_root / "dependency_cache" / PYARROW_WHEEL
    wheel_hash = sha256_file(wheel_path) if wheel_path.is_file() else None
    pip_list_result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "list",
            "--format=json",
            "--disable-pip-version-check",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    pip_freeze_result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "freeze",
            "--disable-pip-version-check",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if pip_list_result.returncode or pip_freeze_result.returncode:
        raise H1VerificationError(
            "DEPENDENCY_IMPORT",
            "Project-local pip inventory command failed",
        )
    return {
        "amendment_id": DEPENDENCY_AMENDMENT_ID,
        "package": "pyarrow",
        "package_version": pa.__version__,
        "cpp_version": pa.cpp_version,
        "pyarrow_location": pa.__file__,
        "pyarrow_parquet_location": pq.__file__,
        "python_executable": sys.executable,
        "python_version": platform.python_version(),
        "python_implementation": platform.python_implementation(),
        "architecture": platform.machine(),
        "standard_gil_enabled": bool(sys._is_gil_enabled()),
        "wheel_filename": PYARROW_WHEEL,
        "wheel_absolute_path": str(wheel_path),
        "wheel_byte_size": (
            wheel_path.stat().st_size if wheel_path.is_file() else None
        ),
        "wheel_download_timestamp_utc": (
            dt.datetime.fromtimestamp(
                wheel_path.stat().st_mtime, tz=dt.timezone.utc
            )
            .isoformat()
            .replace("+00:00", "Z")
            if wheel_path.is_file()
            else None
        ),
        "wheel_source_index": "https://pypi.org/simple",
        "wheel_sha256": wheel_hash,
        "expected_wheel_sha256": PYARROW_WHEEL_SHA256,
        "wheel_hash_match": wheel_hash == PYARROW_WHEEL_SHA256,
        "installation_command": [
            sys.executable,
            "-m",
            "pip",
            "install",
            "--no-index",
            "--no-deps",
            str(wheel_path),
        ],
        "installation_target": str(
            execution_root / ".venv" / "Lib" / "site-packages"
        ),
        "installation_verification_utc": INSTALLATION_VERIFICATION_UTC,
        "pip_list": json.loads(pip_list_result.stdout),
        "pip_freeze": pip_freeze_result.stdout.splitlines(),
        "additional_dependencies_installed": [],
        "status": "PASS",
    }


def fingerprint_files(paths: list[pathlib.Path]) -> list[dict[str, Any]]:
    records = []
    for path in sorted(paths, key=lambda item: str(item).casefold()):
        if path.is_file():
            records.append(
                {
                    "path": str(path),
                    "byte_size": path.stat().st_size,
                    "sha256": sha256_file(path),
                }
            )
    return records


def revalidate_rgb(
    execution_root: pathlib.Path,
    validation_log: pathlib.Path,
    hash_log: pathlib.Path,
) -> list[dict[str, Any]]:
    prior_entries = a1._load_prior_rgb_entries(execution_root)
    entries = []
    for spec in base.SOURCES:
        if spec.dataset_id != "rgb":
            continue
        entry = a1.revalidate_existing_rgb(
            execution_root, spec, prior_entries[spec.relative_filename]
        )
        entry["validation_status"] = "VERIFIED_REUSED_H1"
        entries.append(entry)
        append_jsonl(
            validation_log,
            {
                "event": "H1_RGB_REVALIDATION",
                "timestamp_utc": utc_now(),
                "relative_filename": spec.relative_filename,
                "schema_validation": entry["schema_validation"],
                "raw_rewritten": False,
                "sidecar_rewritten": False,
            },
        )
        append_jsonl(
            hash_log,
            {
                "event": "H1_RGB_HASH_REVALIDATION",
                "timestamp_utc": utc_now(),
                "relative_filename": spec.relative_filename,
                "first_pass_sha256": entry["sha256"],
                "second_pass_sha256": entry["second_pass_sha256"],
                "all_match": entry["sha256"] == entry["second_pass_sha256"],
                "byte_size": entry["byte_size"],
            },
        )
    return entries


def copy_verified_shard(
    source: pathlib.Path,
    destination: pathlib.Path,
    expected_hash: str,
) -> dict[str, Any]:
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        raise H1VerificationError(
            "FINAL_RAW_COPY",
            f"Final H1 raw destination already exists: {destination}",
        )
    part = destination.with_suffix(destination.suffix + ".part")
    if part.exists():
        raise H1VerificationError(
            "FINAL_RAW_COPY",
            f"Unexpected pre-existing H1 copy .part: {part}",
        )
    shutil.copyfile(source, part)
    copied_hash = sha256_file(part)
    if copied_hash != expected_hash:
        raise H1VerificationError(
            "FINAL_RAW_COPY",
            f"Copied .part hash mismatch for {source.name}",
        )
    os.replace(part, destination)
    base.write_sha256_sidecar(destination, copied_hash)
    base.make_read_only(destination)
    if not base.is_read_only(destination):
        raise H1VerificationError(
            "FINAL_RAW_COPY",
            f"Final H1 raw shard is not read-only: {destination}",
        )
    post_read_only_hash = sha256_file(destination)
    if post_read_only_hash != expected_hash:
        raise H1VerificationError(
            "FINAL_RAW_COPY",
            f"Post-copy/read-only hash mismatch for {source.name}",
        )
    return {
        "destination": str(destination),
        "byte_size": destination.stat().st_size,
        "copy_sha256": copied_hash,
        "post_read_only_sha256": post_read_only_hash,
        "read_only_verified": True,
        "sidecar_path": str(
            destination.with_suffix(destination.suffix + ".sha256")
        ),
    }


def canonicalization_metadata() -> dict[str, str]:
    return {
        "encoding": "UTF-8",
        "object_keys": "lexicographically sorted",
        "file_entries": "sorted by relative_filename",
        "whitespace": "compact JSON",
        "line_ending": "LF",
        "final_newline": "exactly one LF",
        "hash_algorithm": "SHA-256",
    }


def write_manifest(
    path: pathlib.Path,
    manifest: dict[str, Any],
    hash_log: pathlib.Path,
) -> dict[str, Any]:
    first_hash = base.write_canonical_json(path, manifest)
    sidecar = base.write_sha256_sidecar(path, first_hash)
    second_hash = sha256_file(path)
    if first_hash != second_hash:
        raise H1VerificationError(
            "MANIFEST_GENERATION",
            f"Manifest hash mismatch: {path}",
        )
    record = {
        "manifest_path": str(path),
        "manifest_sidecar_path": str(sidecar),
        "manifest_sha256": first_hash,
        "second_pass_manifest_sha256": second_hash,
        "status": "VERIFIED",
    }
    append_jsonl(
        hash_log,
        {
            "event": "H1_MANIFEST_HASH_VERIFICATION",
            "timestamp_utc": utc_now(),
            **record,
        },
    )
    return record


def build_return_archive(
    package_root: pathlib.Path,
    execution_root: pathlib.Path,
    h1_root: pathlib.Path,
    return_paths: list[pathlib.Path],
) -> dict[str, Any]:
    return_root = package_root / "return_to_chat"
    return_root.mkdir(parents=True, exist_ok=True)
    timestamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    archive = return_root / f"CP0-04B-H1_Return_To_Chat_{timestamp}.zip"
    if archive.exists():
        raise H1VerificationError(
            "RETURN_PACKAGE", f"Return archive already exists: {archive}"
        )
    with zipfile.ZipFile(
        archive, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9
    ) as handle:
        for path in sorted(
            {item.resolve() for item in return_paths},
            key=lambda item: str(item).casefold(),
        ):
            if not path.is_file():
                raise H1VerificationError(
                    "RETURN_PACKAGE",
                    f"Required return artifact missing: {path}",
                )
            if path.suffix.casefold() in {".parquet", ".jsonl.part"}:
                raise H1VerificationError(
                    "RETURN_PACKAGE",
                    f"Raw/temporary artifact cannot enter return archive: {path}",
                )
            if path.is_relative_to(h1_root):
                arcname = pathlib.Path("h1") / path.relative_to(h1_root)
            elif path.is_relative_to(execution_root):
                arcname = pathlib.Path("execution") / path.relative_to(
                    execution_root
                )
            else:
                arcname = path.name
            handle.write(path, arcname.as_posix())
    return {
        "archive_path": str(archive),
        "archive_byte_size": archive.stat().st_size,
        "archive_sha256": sha256_file(archive),
    }


def execute(package_root: pathlib.Path) -> int:
    package_root = package_root.resolve()
    execution_root = package_root / "execution"
    input_root = (
        package_root / "source_materials" / "hotpotqa_h1_manual_input"
    )
    h1_root = execution_root / "h1"
    reports = h1_root / "reports"
    logs = h1_root / "logs"
    manifests = h1_root / "manifests"
    reports.mkdir(parents=True, exist_ok=True)
    logs.mkdir(parents=True, exist_ok=True)
    manifests.mkdir(parents=True, exist_ok=True)
    validation_log = logs / "h1_validation.jsonl"
    hash_log = logs / "h1_hash_verification.jsonl"
    validation_log.write_text("", encoding="utf-8", newline="\n")
    hash_log.write_text("", encoding="utf-8", newline="\n")
    status_path = reports / "cp0_04b_h1_execution_status.json"
    report_path = reports / "CP0-04B-H1_execution_report.md"
    run_started = utc_now()
    stage = "H1_PREFLIGHT"
    source_fingerprints_before: list[dict[str, Any]] = []

    try:
        dependency = runtime_dependency_report(execution_root)
        if (
            dependency["package_version"] != "25.0.0"
            or dependency["cpp_version"] != "25.0.0"
            or dependency["wheel_hash_match"] is not True
            or dependency["python_version"] != "3.13.14"
            or dependency["architecture"] != "AMD64"
            or dependency["standard_gil_enabled"] is not True
            or pathlib.Path(sys.executable).resolve()
            != (
                execution_root
                / ".venv"
                / "Scripts"
                / "python.exe"
            ).resolve()
        ):
            raise H1VerificationError(
                "DEPENDENCY_IMPORT",
                "D1 dependency/runtime identity differs from frozen values",
            )
        base.write_canonical_json(
            reports / "dependency_report.json", dependency
        )

        allowed_input_names = set(EXPECTED_SHARDS) | set(RECEIPT_FILES)
        actual_input_files = {
            path.name: path for path in input_root.iterdir() if path.is_file()
        }
        validation_candidates = [
            name
            for name in actual_input_files
            if "validation" in name.casefold()
            or (
                name.endswith(".parquet")
                and name not in EXPECTED_SHARDS
            )
        ]
        if validation_candidates:
            raise H1VerificationError(
                "H1_PREFLIGHT",
                f"Unexpected validation or Parquet artifact present: "
                f"{validation_candidates}",
            )
        missing_inputs = [
            name for name in allowed_input_names if name not in actual_input_files
        ]
        if missing_inputs:
            raise H1VerificationError(
                "H1_PREFLIGHT",
                f"Required H1 receipt artifacts missing: {missing_inputs}",
            )

        historical_paths = [
            execution_root / "RUN_CP0_04B.ps1",
            execution_root / "preflight_check.py",
            execution_root / "verify_handoff_integrity.py",
            execution_root / "cp0_04b_acquire_verify.py",
            execution_root / "RUN_CP0_04B_A1.ps1",
            execution_root / "cp0_04b_a1_resume.py",
        ]
        historical_paths.extend(
            path
            for path in (execution_root / "reports").iterdir()
            if path.is_file()
        )
        historical_paths.extend(
            path
            for path in (execution_root / "logs").iterdir()
            if path.is_file()
        )
        source_fingerprints_before = fingerprint_files(historical_paths)
        append_jsonl(
            validation_log,
            {
                "event": "H1_PREFLIGHT",
                "timestamp_utc": utc_now(),
                "input_files": [
                    {
                        "name": path.name,
                        "byte_size": path.stat().st_size,
                        "path": str(path),
                    }
                    for path in sorted(actual_input_files.values())
                ],
                "validation_artifacts_present": False,
                "network_access_authorized": False,
                "historical_evidence_fingerprints": (
                    source_fingerprints_before
                ),
                "status": "PASS",
            },
        )

        stage = "FIRST_PASS_HASH_AND_RECEIPT"
        first_pass_records: dict[str, dict[str, Any]] = {}
        for filename, expected in EXPECTED_SHARDS.items():
            path = actual_input_files[filename]
            size = path.stat().st_size
            first_hash = sha256_file(path)
            magic = check_parquet_magic(path)
            record = {
                "filename": filename,
                "local_source_path": str(path),
                "byte_size": size,
                "expected_byte_size": expected["byte_size"],
                "first_pass_sha256": first_hash,
                "expected_sha256": expected["sha256"],
                "size_match": size == expected["byte_size"],
                "first_pass_hash_match": first_hash == expected["sha256"],
                "parquet_magic": magic,
            }
            append_jsonl(
                hash_log,
                {
                    "event": "H1_FIRST_PASS_RECEIPT_HASH",
                    "timestamp_utc": utc_now(),
                    **record,
                },
            )
            if (
                not record["size_match"]
                or not record["first_pass_hash_match"]
                or magic["status"] != "PASS"
            ):
                raise H1VerificationError(
                    "FIRST_PASS_HASH_AND_RECEIPT",
                    f"Frozen receipt/hash/magic mismatch for {filename}",
                )
            first_pass_records[filename] = record

        stage = "ENTIRE_H1_DATA_VALIDATION"
        seen_ids: set[str] = set()
        shard_validations = []
        for filename in EXPECTED_SHARDS:
            shard_validations.append(
                scan_parquet_shard(
                    actual_input_files[filename],
                    seen_ids,
                    validation_log,
                )
            )
        combined = combine_validation(shard_validations)
        if not combined["combined_record_count_match"]:
            raise H1VerificationError(
                stage,
                f"Combined record count is "
                f"{combined['combined_record_count']}, expected "
                f"{EXPECTED_COMBINED_RECORDS}",
            )
        if combined["duplicate_id_count"]:
            raise H1VerificationError(
                stage,
                f"Duplicate identifiers detected: "
                f"{combined['duplicate_id_count']}",
            )
        if combined["missing_id_count"]:
            raise H1VerificationError(
                stage,
                f"Missing identifiers detected: "
                f"{combined['missing_id_count']}",
            )
        if any(combined["null_required_field_counts"].values()):
            raise H1VerificationError(
                stage,
                "Null required-field values were detected",
            )
        append_jsonl(
            validation_log,
            {
                "event": "H1_COMBINED_VALIDATION",
                "timestamp_utc": utc_now(),
                "result": combined,
                "status": "PASS",
            },
        )

        stage = "SECOND_PASS_HASH"
        second_pass_records: dict[str, dict[str, Any]] = {}
        for filename, expected in EXPECTED_SHARDS.items():
            path = actual_input_files[filename]
            second_hash = sha256_file(path)
            size_after = path.stat().st_size
            first_record = first_pass_records[filename]
            match = (
                second_hash
                == first_record["first_pass_sha256"]
                == expected["sha256"]
                and size_after
                == first_record["byte_size"]
                == expected["byte_size"]
            )
            record = {
                "filename": filename,
                "first_pass_sha256": first_record["first_pass_sha256"],
                "second_pass_sha256": second_hash,
                "expected_sha256": expected["sha256"],
                "byte_size_after_validation": size_after,
                "all_hashes_and_sizes_match": match,
            }
            append_jsonl(
                hash_log,
                {
                    "event": "H1_SECOND_PASS_HASH",
                    "timestamp_utc": utc_now(),
                    **record,
                },
            )
            if not match:
                raise H1VerificationError(
                    stage, f"Second-pass mismatch for {filename}"
                )
            second_pass_records[filename] = record

        stage = "FINAL_RAW_COPY"
        final_raw_root = execution_root / "raw" / "hotpotqa_h1"
        final_copy_records: dict[str, dict[str, Any]] = {}
        for filename, expected in EXPECTED_SHARDS.items():
            final_copy_records[filename] = copy_verified_shard(
                actual_input_files[filename],
                final_raw_root / filename,
                expected["sha256"],
            )
            append_jsonl(
                hash_log,
                {
                    "event": "H1_FINAL_COPY_HASH",
                    "timestamp_utc": utc_now(),
                    "filename": filename,
                    **final_copy_records[filename],
                },
            )

        stage = "RGB_REVALIDATION"
        rgb_entries = revalidate_rgb(
            execution_root, validation_log, hash_log
        )

        stage = "MANIFEST_GENERATION"
        hotpot_entries = []
        for filename, shard_validation in zip(
            EXPECTED_SHARDS, shard_validations, strict=True
        ):
            source_path = actual_input_files[filename]
            final_path = final_raw_root / filename
            expected = EXPECTED_SHARDS[filename]
            hotpot_entries.append(
                {
                    "dataset_id": "hotpotqa",
                    "authoritative_source": H1_REPOSITORY,
                    "requested_url": None,
                    "final_url": None,
                    "repository_commit_or_file_version": H1_REVISION,
                    "source_split_or_task_partition": (
                        "train split; distractor configuration"
                    ),
                    "language": "English",
                    "relative_filename": filename,
                    "local_raw_path": final_path.relative_to(
                        execution_root
                    ).as_posix(),
                    "manual_receipt_source_path": source_path.relative_to(
                        package_root
                    ).as_posix(),
                    "byte_size": expected["byte_size"],
                    "sha256": first_pass_records[filename][
                        "first_pass_sha256"
                    ],
                    "second_pass_sha256": second_pass_records[filename][
                        "second_pass_sha256"
                    ],
                    "post_copy_sha256": final_copy_records[filename][
                        "post_read_only_sha256"
                    ],
                    "record_count": shard_validation["record_count"],
                    "acquisition_timestamp_utc": (
                        dt.datetime.fromtimestamp(
                            actual_input_files[filename].stat().st_mtime,
                            tz=dt.timezone.utc,
                        )
                        .isoformat()
                        .replace("+00:00", "Z")
                    ),
                    "license": "CC BY-SA 4.0",
                    "raw_immutable_status": "READ_ONLY",
                    "raw_immutable_verified": True,
                    "validation_status": "VERIFIED_H1",
                    "transport_metadata": {
                        "acquisition_method": (
                            "manual browser acquisition followed by "
                            "local Codex verification"
                        ),
                        "network_access_during_h1_execution": False,
                        "source_index": "Hugging Face Hub manual browser",
                        "provenance_classification": H1_PROVENANCE,
                    },
                    "schema_validation": shard_validation,
                }
            )
        hotpot_manifest = {
            "manifest_schema_version": "1.0",
            "dataset_decision_id": base.DECISION_ID,
            "protocol_version": base.PROTOCOL_VERSION,
            "amendment_id": AMENDMENT_ID,
            "dataset_id": "hotpotqa",
            "repository": H1_REPOSITORY,
            "frozen_revision": H1_REVISION,
            "configuration": H1_CONFIGURATION,
            "provenance_classification": H1_PROVENANCE,
            "original_cmu_endpoint": {
                "url": ORIGINAL_CMU_ENDPOINT,
                "status": "OPERATIONALLY_UNAVAILABLE",
            },
            "included_files": sorted(
                hotpot_entries,
                key=lambda item: item["relative_filename"],
            ),
            "excluded_sources": [
                "validation split and all validation artifacts",
                "hotpot_dev_distractor_v1.json confirmatory reserve",
                "test split and all test artifacts",
                "unverified mirrors and substitute sources",
            ],
            "eligibility_policy": {
                "type": ["bridge", "comparison"],
                "level": ["medium", "hard"],
                "exclude_yes_no": True,
                "exclude_unusable_supporting_fact_structure": True,
                "irreducible_ambiguity": (
                    "manual review during later question selection"
                ),
            },
            "blocked_uses": [
                "validation or reserve artifact access",
                "manual or outcome-driven question selection",
                "selection seed 5801 during CP0-04B-H1",
                "conversion or reserialization of raw Parquet",
            ],
            "combined_validation": combined,
            "validation_timestamp_utc": utc_now(),
            "validator_process": "cp0_04b_h1_verify.py",
            "canonicalization": canonicalization_metadata(),
        }
        rgb_manifest = {
            "manifest_schema_version": "1.0",
            "dataset_decision_id": base.DECISION_ID,
            "protocol_version": base.PROTOCOL_VERSION,
            "amendment_id": AMENDMENT_ID,
            "dataset_id": "rgb",
            "included_files": sorted(
                rgb_entries, key=lambda item: item["relative_filename"]
            ),
            "excluded_sources": [
                "data/en.json",
                "all Chinese-language files",
                "rolling master/HEAD",
                "unverified third-party mirrors",
            ],
            "eligibility_policy": (
                "Source-role and later seeded eligibility rules; no "
                "outcome-driven selection."
            ),
            "blocked_uses": [
                "gold labels or target wrong answers in generator input",
                "outcome-driven question selection",
            ],
            "validation_timestamp_utc": utc_now(),
            "validator_process": "cp0_04b_h1_verify.py",
            "canonicalization": canonicalization_metadata(),
        }
        hotpot_manifest_result = write_manifest(
            manifests / "hotpotqa_h1_raw_dataset_manifest.json",
            hotpot_manifest,
            hash_log,
        )
        rgb_manifest_result = write_manifest(
            manifests / "rgb_raw_dataset_manifest.json",
            rgb_manifest,
            hash_log,
        )

        stage = "REPORT_GENERATION"
        receipt_inventory = fingerprint_files(
            [actual_input_files[name] for name in RECEIPT_FILES]
        )
        candidate_inventory = [
            {
                "filename": filename,
                "source_path": str(actual_input_files[filename]),
                "source_byte_size": actual_input_files[filename].stat().st_size,
                "source_sha256": first_pass_records[filename][
                    "first_pass_sha256"
                ],
                "final_path": str(final_raw_root / filename),
                "final_byte_size": (final_raw_root / filename).stat().st_size,
                "final_sha256": final_copy_records[filename][
                    "post_read_only_sha256"
                ],
            }
            for filename in EXPECTED_SHARDS
        ]
        inventory = {
            "generated_utc": utc_now(),
            "manual_receipt_files": receipt_inventory,
            "parquet_shards": candidate_inventory,
            "rgb_files": [
                {
                    "relative_filename": entry["relative_filename"],
                    "local_raw_path": entry["local_raw_path"],
                    "byte_size": entry["byte_size"],
                    "sha256": entry["sha256"],
                }
                for entry in rgb_entries
            ],
            "validation_artifacts_present_or_accessed": False,
            "network_access_during_h1_execution": False,
        }
        source_fingerprints_after = fingerprint_files(historical_paths)
        if source_fingerprints_after != source_fingerprints_before:
            raise H1VerificationError(
                "REPORT_GENERATION",
                "Original/A1 scripts, reports, or logs changed during H1",
            )
        inventory["historical_evidence_fingerprints_before"] = (
            source_fingerprints_before
        )
        inventory["historical_evidence_fingerprints_after"] = (
            source_fingerprints_after
        )
        inventory["historical_evidence_unchanged"] = True
        inventory_path = reports / "file_inventory.json"
        base.write_canonical_json(inventory_path, inventory)
        dependency_path = reports / "dependency_report.json"
        review_template = reports / "CHAT_REVIEW_TEMPLATE_H1.md"
        review_template.write_text(
            "# CP0-04B-H1 Chat Review\n\n"
            "- [ ] Review D1 wheel identity and SHA-256.\n"
            "- [ ] Review two H1 shard hashes and record counts.\n"
            "- [ ] Review schema and supporting-fact structural results.\n"
            "- [ ] Review preliminary machine-eligible counts.\n"
            "- [ ] Review RGB revalidation and both manifest hashes.\n"
            "- [ ] Confirm CP0-04 status; do not infer formal freeze.\n",
            encoding="utf-8",
            newline="\n",
        )
        status = {
            "amendment_id": AMENDMENT_ID,
            "dependency_amendment_id": DEPENDENCY_AMENDMENT_ID,
            "run_started_utc": run_started,
            "run_finished_utc": utc_now(),
            "overall_status": "TECHNICAL_EXECUTION_PASSED",
            "maximum_authorized_status": (
                "CP0-04B-H1 TECHNICAL EXECUTION PASSED"
            ),
            "cp0_04_overall": "OPEN_PENDING_CHAT_ARTIFACT_REVIEW",
            "cp0_05_status": "BLOCKED_PENDING_CHAT_REVIEW",
            "research_configuration_changed_by_execution": False,
            "network_access_during_h1_execution": False,
            "validation_artifact_accessed": False,
            "dependency": dependency,
            "hotpotqa": {
                "shards": hotpot_entries,
                "combined_validation": combined,
                "manifest": hotpot_manifest_result,
            },
            "rgb": {
                "files": rgb_entries,
                "manifest": rgb_manifest_result,
            },
            "stoppage_stage": None,
            "failure_count": 0,
            "failures": [],
        }
        base.write_canonical_json(status_path, status)
        report_lines = [
            "# CP0-04B-H1 Execution Report",
            "",
            "## Result",
            "",
            "**CP0-04B-H1 TECHNICAL EXECUTION PASSED**",
            "",
            "- CP0-04 overall: `OPEN_PENDING_CHAT_ARTIFACT_REVIEW`",
            "- CP0-05: `BLOCKED_PENDING_CHAT_REVIEW`",
            "- Formal CP0-04 freeze was not declared.",
            "",
            "## Dependency",
            "",
            f"- PyArrow: `{pa.__version__}`",
            f"- PyArrow C++: `{pa.cpp_version}`",
            f"- Wheel SHA-256: `{PYARROW_WHEEL_SHA256}`",
            "",
            "## HotpotQA H1",
            "",
            f"- Combined records: `{combined['combined_record_count']}`",
            f"- Duplicate IDs: `{combined['duplicate_id_count']}`",
            f"- Missing IDs: `{combined['missing_id_count']}`",
            f"- Yes/no answers: `{combined['yes_no_answer_count']}`",
            "- Preliminary machine-eligible: "
            f"`{combined['preliminary_machine_eligibility']['combined_preliminary_machine_eligible_count']}`",
            "- Validation/reserve artifacts accessed: `False`",
            "",
            "## Manifests",
            "",
            f"- HotpotQA H1: `{hotpot_manifest_result['manifest_path']}`",
            f"- HotpotQA SHA-256: `{hotpot_manifest_result['manifest_sha256']}`",
            f"- RGB: `{rgb_manifest_result['manifest_path']}`",
            f"- RGB SHA-256: `{rgb_manifest_result['manifest_sha256']}`",
            "",
        ]
        report_path.write_text(
            "\n".join(report_lines), encoding="utf-8", newline="\n"
        )

        stage = "RETURN_PACKAGE"
        stdout_log = logs / "h1_stdout.log"
        stderr_log = logs / "h1_stderr.log"
        stdout_log.write_text(
            json.dumps(status, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        stderr_log.write_text("", encoding="utf-8", newline="\n")
        return_paths = [
            report_path,
            status_path,
            dependency_path,
            inventory_path,
            review_template,
            validation_log,
            hash_log,
            hotpot_manifest_result["manifest_path"],
            hotpot_manifest_result["manifest_sidecar_path"],
            rgb_manifest_result["manifest_path"],
            rgb_manifest_result["manifest_sidecar_path"],
            execution_root / "reports" / "implementation_change_log.md",
        ]
        return_paths.extend(
            final_raw_root
            / f"{filename}.sha256"
            for filename in EXPECTED_SHARDS
        )
        return_paths.extend(
            execution_root
            / "raw"
            / "rgb"
            / f"{pathlib.Path(spec.relative_filename).name}.sha256"
            for spec in base.SOURCES
            if spec.dataset_id == "rgb"
        )
        return_paths.extend([stdout_log, stderr_log])
        return_result = build_return_archive(
            package_root,
            execution_root,
            h1_root,
            [pathlib.Path(path) for path in return_paths],
        )
        status["return_package"] = return_result
        base.write_canonical_json(status_path, status)
        report_path.write_text(
            report_path.read_text(encoding="utf-8")
            + "## Return package\n\n"
            + f"- Path: `{return_result['archive_path']}`\n"
            + f"- SHA-256: `{return_result['archive_sha256']}`\n",
            encoding="utf-8",
            newline="\n",
        )
        print(json.dumps(status, ensure_ascii=False, indent=2))
        return 0
    except Exception as exc:
        error_stage = (
            exc.stage if isinstance(exc, H1VerificationError) else stage
        )
        failure_status = {
            "amendment_id": AMENDMENT_ID,
            "dependency_amendment_id": DEPENDENCY_AMENDMENT_ID,
            "run_started_utc": run_started,
            "run_finished_utc": utc_now(),
            "overall_status": "BLOCKED_REQUIRES_CHAT_DECISION",
            "cp0_04_overall": "OPEN_NOT_FROZEN",
            "cp0_05_status": "BLOCKED",
            "stoppage_stage": error_stage,
            "error_type": type(exc).__name__,
            "error": str(exc),
            "network_access_during_h1_execution": False,
            "validation_artifact_accessed": False,
        }
        base.write_canonical_json(status_path, failure_status)
        report_path.write_text(
            "# CP0-04B-H1 Execution Report\n\n"
            "**BLOCKED_REQUIRES_CHAT_DECISION**\n\n"
            f"- Stoppage stage: `{error_stage}`\n"
            f"- Error type: `{type(exc).__name__}`\n"
            f"- Error: `{exc}`\n"
            "- CP0-04 overall: `OPEN_NOT_FROZEN`\n"
            "- CP0-05: `BLOCKED`\n",
            encoding="utf-8",
            newline="\n",
        )
        print(json.dumps(failure_status, ensure_ascii=False, indent=2))
        return 2


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--package-root",
        type=pathlib.Path,
        default=pathlib.Path(__file__).resolve().parents[1],
    )
    args = parser.parse_args()
    return execute(args.package_root)


if __name__ == "__main__":
    raise SystemExit(main())
