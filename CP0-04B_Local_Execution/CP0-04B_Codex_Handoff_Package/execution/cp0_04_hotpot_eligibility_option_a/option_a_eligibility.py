from __future__ import annotations

import argparse
import collections
import csv
import datetime as dt
import hashlib
import json
import pathlib
import platform
import stat
import subprocess
import sys
import time
import zipfile
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq


TASK_ID = "CP0-04-HOTPOT-ELIGIBILITY-01-I1"
POLICY_ID = "CP0-04-HOTPOT-ELIGIBILITY-01"
PROJECT_PYTHON = pathlib.Path(
    r"D:\WKU_CIS\Advanced Artificial Intelligence"
    r"\CP0-04B_Local_Execution\CP0-04B_Codex_Handoff_Package"
    r"\execution\.venv\Scripts\python.exe"
)
RAW_MANIFEST_NAME = "hotpotqa_h1_raw_dataset_manifest.json"
RAW_MANIFEST_SHA256 = (
    "a767a9b7b13822cfc39028a210f5a71aa779f80ae72966ccf3e098ad5d4fc8bb"
)
RGB_MANIFEST_SHA256 = (
    "2941991c60d01c0b36d4107881817588506c9fc44b7fc1b217077154be28d8e1"
)
EXPECTED_SHARDS = {
    "train-00000-of-00002.parquet": {
        "byte_size": 165_624_177,
        "sha256": (
            "76d3bb3048a7cc73c1958107c0c5872a00d7e7d00c105b81e92f6769e7822e68"
        ),
        "record_count": 45_224,
    },
    "train-00001-of-00002.parquet": {
        "byte_size": 166_162_479,
        "sha256": (
            "713661628434fbb19fff7392e2e321e4ed107e3c7c7784d0690946e5f722763f"
        ),
        "record_count": 45_223,
    },
}
EXPECTED_RGB = {
    "en_refine.json": {
        "byte_size": 7_229_738,
        "sha256": (
            "1be6ec4b85364b5590c7683ed4df8d47535ae21bc021bbcd3f44a71579f64bcb"
        ),
    },
    "en_int.json": {
        "byte_size": 5_138_444,
        "sha256": (
            "ab824393a15bb3e0a6b2c9037c8b50f2865874fc7984091ffdec1961f9b37bdf"
        ),
    },
    "en_fact.json": {
        "byte_size": 241_320,
        "sha256": (
            "92f4b2330ee407f74fbd923197028ef5140cfbc1f4b4092efec2d4d10ae6c9e5"
        ),
    },
}
EXPECTED_COUNTS = {
    "total_record_count": 90_447,
    "preliminary_eligible_count": 67_506,
    "unresolved_reference_record_count": 22,
    "newly_excluded_by_option_a_count": 18,
    "affected_already_preliminarily_ineligible_count": 4,
    "PRE_AMBIGUITY_REVIEW_CANDIDATE_COUNT": 67_488,
}
PRELIMINARY_REASON_ORDER = [
    "REQUIRED_FIELDS_MISSING",
    "TYPE_NOT_BRIDGE_OR_COMPARISON",
    "LEVEL_NOT_MEDIUM_OR_HARD",
    "YES_NO_ANSWER",
    "SUPPORTING_FACT_STRUCTURE_NOT_MACHINE_READABLE",
]
OPTION_A_REASON_ORDER = [
    "CONTEXT_STRUCTURE_NOT_MACHINE_READABLE",
    "DUPLICATE_CONTEXT_TITLE_AMBIGUITY",
    "SUPPORTING_FACT_TITLE_NOT_FOUND",
    "SUPPORTING_FACT_SENT_ID_OUT_OF_RANGE",
]
LEDGER_FIELDS = [
    "record_id",
    "source_shard",
    "row_index_within_shard",
    "type",
    "level",
    "normalized_yes_no_status",
    "required_fields_present",
    "supporting_facts_structure_machine_readable",
    "context_structure_machine_readable",
    "all_supporting_fact_titles_resolve_exactly",
    "all_supporting_fact_sent_ids_valid",
    "supporting_fact_reference_count",
    "resolved_reference_count",
    "unresolved_reference_count",
    "preliminary_type_eligible",
    "preliminary_level_eligible",
    "preliminary_non_yes_no_eligible",
    "preliminary_structure_eligible",
    "preliminary_eligible",
    "preliminary_exclusion_reason_codes",
    "option_a_reference_eligible",
    "option_a_excluded",
    "option_a_exclusion_reason_codes",
    "newly_excluded_by_option_a",
    "affected_already_preliminarily_ineligible",
    "pre_ambiguity_review_eligible",
    "all_exclusion_reason_codes",
    "unresolved_references",
]


def utc_now() -> str:
    return (
        dt.datetime.now(dt.timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )


def sha256_file(path: pathlib.Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical_json_bytes(value: Any) -> bytes:
    return (
        json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
        + "\n"
    ).encode("utf-8")


def is_read_only(path: pathlib.Path) -> bool:
    return not bool(path.stat().st_mode & stat.S_IWRITE)


def _supporting_facts(
    value: Any,
) -> tuple[bool, list[tuple[str, int]]]:
    if not isinstance(value, dict):
        return False, []
    titles = value.get("title")
    sent_ids = value.get("sent_id")
    if (
        not isinstance(titles, list)
        or not isinstance(sent_ids, list)
        or not titles
        or len(titles) != len(sent_ids)
    ):
        return False, []
    if not all(
        isinstance(title, str)
        and bool(title)
        and isinstance(sent_id, int)
        and not isinstance(sent_id, bool)
        for title, sent_id in zip(titles, sent_ids, strict=True)
    ):
        return False, []
    return True, list(zip(titles, sent_ids, strict=True))


def _context(
    value: Any,
) -> tuple[bool, list[tuple[str, list[str]]]]:
    if not isinstance(value, dict):
        return False, []
    titles = value.get("title")
    sentences = value.get("sentences")
    if (
        not isinstance(titles, list)
        or not isinstance(sentences, list)
        or not titles
        or len(titles) != len(sentences)
    ):
        return False, []
    if not all(
        isinstance(title, str)
        and bool(title)
        and isinstance(paragraph, list)
        and all(isinstance(sentence, str) for sentence in paragraph)
        for title, paragraph in zip(titles, sentences, strict=True)
    ):
        return False, []
    return True, list(zip(titles, sentences, strict=True))


def evaluate_record(
    row: dict[str, Any],
    shard_filename: str,
    row_index: int,
) -> dict[str, Any]:
    required_fields = (
        "id",
        "question",
        "answer",
        "type",
        "level",
        "supporting_facts",
        "context",
    )
    required_present = all(
        field in row
        and row[field] is not None
        and not (
            isinstance(row[field], str)
            and not row[field]
        )
        for field in required_fields
    )
    support_machine_readable, facts = _supporting_facts(
        row.get("supporting_facts")
    )
    context_machine_readable, context_pairs = _context(row.get("context"))
    context_by_title: dict[str, list[list[str]]] = collections.defaultdict(list)
    for title, sentences in context_pairs:
        context_by_title[title].append(sentences)

    option_reasons: set[str] = set()
    if not context_machine_readable:
        option_reasons.add("CONTEXT_STRUCTURE_NOT_MACHINE_READABLE")
    duplicate_titles = {
        title for title, values in context_by_title.items() if len(values) > 1
    }
    if duplicate_titles:
        option_reasons.add("DUPLICATE_CONTEXT_TITLE_AMBIGUITY")

    unresolved: list[dict[str, Any]] = []
    resolved_count = 0
    all_titles_exact = support_machine_readable and context_machine_readable
    all_sent_ids_valid = support_machine_readable and context_machine_readable
    if support_machine_readable:
        for title, sent_id in facts:
            exact_matches = context_by_title.get(title, [])
            reference_reasons: list[str] = []
            sentence_count: int | None = None
            if len(exact_matches) != 1:
                all_titles_exact = False
                all_sent_ids_valid = False
                if len(exact_matches) == 0:
                    reference_reasons.append("SUPPORTING_FACT_TITLE_NOT_FOUND")
                    option_reasons.add("SUPPORTING_FACT_TITLE_NOT_FOUND")
                else:
                    reference_reasons.append(
                        "DUPLICATE_CONTEXT_TITLE_AMBIGUITY"
                    )
                    option_reasons.add(
                        "DUPLICATE_CONTEXT_TITLE_AMBIGUITY"
                    )
            else:
                sentence_count = len(exact_matches[0])
                if not (0 <= sent_id < sentence_count):
                    all_sent_ids_valid = False
                    reference_reasons.append(
                        "SUPPORTING_FACT_SENT_ID_OUT_OF_RANGE"
                    )
                    option_reasons.add(
                        "SUPPORTING_FACT_SENT_ID_OUT_OF_RANGE"
                    )
                else:
                    resolved_count += 1
            if reference_reasons:
                unresolved.append(
                    {
                        "title": title,
                        "sent_id": sent_id,
                        "exact_title_match_count": len(exact_matches),
                        "matching_context_sentence_count": sentence_count,
                        "reason_codes": reference_reasons,
                    }
                )
    else:
        all_titles_exact = False
        all_sent_ids_valid = False

    answer_text = (
        "" if row.get("answer") is None else str(row["answer"]).strip()
    )
    answer_is_yes_no = answer_text.casefold() in {"yes", "no"}
    type_eligible = row.get("type") in {"bridge", "comparison"}
    level_eligible = row.get("level") in {"medium", "hard"}
    non_yes_no_eligible = not answer_is_yes_no
    structure_eligible = support_machine_readable

    preliminary_reasons: list[str] = []
    if not required_present:
        preliminary_reasons.append("REQUIRED_FIELDS_MISSING")
    if not type_eligible:
        preliminary_reasons.append("TYPE_NOT_BRIDGE_OR_COMPARISON")
    if not level_eligible:
        preliminary_reasons.append("LEVEL_NOT_MEDIUM_OR_HARD")
    if not non_yes_no_eligible:
        preliminary_reasons.append("YES_NO_ANSWER")
    if not structure_eligible:
        preliminary_reasons.append(
            "SUPPORTING_FACT_STRUCTURE_NOT_MACHINE_READABLE"
        )
    preliminary_eligible = not preliminary_reasons

    option_reason_list = [
        reason for reason in OPTION_A_REASON_ORDER if reason in option_reasons
    ]
    option_a_reference_eligible = (
        support_machine_readable
        and context_machine_readable
        and not duplicate_titles
        and all_titles_exact
        and all_sent_ids_valid
        and resolved_count == len(facts)
    )
    option_a_excluded = not option_a_reference_eligible
    newly_excluded = preliminary_eligible and option_a_excluded
    already_ineligible = (not preliminary_eligible) and option_a_excluded
    final_eligible = preliminary_eligible and option_a_reference_eligible
    all_reasons = [
        *[
            reason
            for reason in PRELIMINARY_REASON_ORDER
            if reason in preliminary_reasons
        ],
        *option_reason_list,
    ]
    return {
        "record_id": row.get("id"),
        "source_shard": shard_filename,
        "row_index_within_shard": row_index,
        "type": row.get("type"),
        "level": row.get("level"),
        "normalized_yes_no_status": answer_is_yes_no,
        "required_fields_present": required_present,
        "supporting_facts_structure_machine_readable": (
            support_machine_readable
        ),
        "context_structure_machine_readable": context_machine_readable,
        "all_supporting_fact_titles_resolve_exactly": all_titles_exact,
        "all_supporting_fact_sent_ids_valid": all_sent_ids_valid,
        "supporting_fact_reference_count": len(facts),
        "resolved_reference_count": resolved_count,
        "unresolved_reference_count": len(unresolved),
        "preliminary_type_eligible": type_eligible,
        "preliminary_level_eligible": level_eligible,
        "preliminary_non_yes_no_eligible": non_yes_no_eligible,
        "preliminary_structure_eligible": structure_eligible,
        "preliminary_eligible": preliminary_eligible,
        "preliminary_exclusion_reason_codes": preliminary_reasons,
        "option_a_reference_eligible": option_a_reference_eligible,
        "option_a_excluded": option_a_excluded,
        "option_a_exclusion_reason_codes": option_reason_list,
        "newly_excluded_by_option_a": newly_excluded,
        "affected_already_preliminarily_ineligible": already_ineligible,
        "pre_ambiguity_review_eligible": final_eligible,
        "all_exclusion_reason_codes": all_reasons,
        "unresolved_references": unresolved,
    }


def scan_shards(shard_paths: list[pathlib.Path]) -> dict[str, Any]:
    fields = [
        "id",
        "question",
        "answer",
        "type",
        "level",
        "supporting_facts",
        "context",
    ]
    records: list[dict[str, Any]] = []
    per_shard_counts: dict[str, int] = {}
    seen_ids: set[str] = set()
    duplicate_ids = 0
    missing_ids = 0
    type_counts: collections.Counter[str] = collections.Counter()
    level_counts: collections.Counter[str] = collections.Counter()

    for shard_path in sorted(shard_paths, key=lambda path: path.name):
        parquet_file = pq.ParquetFile(shard_path)
        row_index = 0
        for batch in parquet_file.iter_batches(
            batch_size=512,
            columns=fields,
        ):
            values = batch.to_pydict()
            for index in range(batch.num_rows):
                row = {field: values[field][index] for field in fields}
                evaluated = evaluate_record(row, shard_path.name, row_index)
                records.append(evaluated)
                identifier = evaluated["record_id"]
                if identifier is None or not str(identifier):
                    missing_ids += 1
                elif str(identifier) in seen_ids:
                    duplicate_ids += 1
                else:
                    seen_ids.add(str(identifier))
                type_counts[str(evaluated["type"])] += 1
                level_counts[str(evaluated["level"])] += 1
                row_index += 1
        if row_index != parquet_file.metadata.num_rows:
            raise RuntimeError(
                f"Iterated row count differs from metadata: {shard_path.name}"
            )
        per_shard_counts[shard_path.name] = row_index

    def count(field: str) -> int:
        return sum(bool(record[field]) for record in records)

    sequential = records
    filter_counts: list[dict[str, Any]] = []
    ordered_filters = [
        (
            "REQUIRED_FIELDS_PRESENT",
            "All required source fields are present and non-null.",
            "required_fields_present",
        ),
        (
            "TYPE_ALLOWED",
            "type is exactly bridge or comparison.",
            "preliminary_type_eligible",
        ),
        (
            "LEVEL_ALLOWED",
            "level is exactly medium or hard.",
            "preliminary_level_eligible",
        ),
        (
            "ANSWER_NOT_YES_NO",
            "Normalized answer is neither yes nor no.",
            "preliminary_non_yes_no_eligible",
        ),
        (
            "SUPPORTING_FACT_STRUCTURE_MACHINE_READABLE",
            "supporting_facts is a non-empty aligned title/sent_id structure.",
            "preliminary_structure_eligible",
        ),
        (
            "OPTION_A_EXACT_REFERENCE_RESOLUTION",
            (
                "Every supporting-fact title matches exactly once and every "
                "sent_id satisfies 0 <= sent_id < sentence count."
            ),
            "option_a_reference_eligible",
        ),
    ]
    for filter_id, definition, field in ordered_filters:
        sequential = [record for record in sequential if record[field]]
        filter_counts.append(
            {
                "filter_id": filter_id,
                "definition": definition,
                "count_after_filter": len(sequential),
            }
        )

    summary = {
        "total_record_count": len(records),
        "per_shard_record_counts": per_shard_counts,
        "duplicate_id_count": duplicate_ids,
        "missing_id_count": missing_ids,
        "type_counts": dict(sorted(type_counts.items())),
        "level_counts": dict(sorted(level_counts.items())),
        "required_fields_present_count": count("required_fields_present"),
        "supporting_facts_structure_machine_readable_count": count(
            "supporting_facts_structure_machine_readable"
        ),
        "context_structure_machine_readable_count": count(
            "context_structure_machine_readable"
        ),
        "preliminary_eligible_count": count("preliminary_eligible"),
        "unresolved_reference_record_count": sum(
            record["unresolved_reference_count"] > 0 for record in records
        ),
        "newly_excluded_by_option_a_count": count(
            "newly_excluded_by_option_a"
        ),
        "affected_already_preliminarily_ineligible_count": count(
            "affected_already_preliminarily_ineligible"
        ),
        "PRE_AMBIGUITY_REVIEW_CANDIDATE_COUNT": count(
            "pre_ambiguity_review_eligible"
        ),
        "ordered_filter_counts": filter_counts,
    }
    return {
        "records": records,
        "eligible_ids": [
            str(record["record_id"])
            for record in records
            if record["pre_ambiguity_review_eligible"]
        ],
        "option_a_exclusions": [
            record
            for record in records
            if record["unresolved_reference_count"] > 0
        ],
        "summary": summary,
    }


def build_processed_manifest(
    *,
    scan_summary: dict[str, Any],
    raw_manifest_filename: str,
    raw_manifest_sha256: str,
    raw_shards: list[dict[str, Any]],
    runtime_identity: dict[str, Any],
    implementation_identity: dict[str, Any],
    generated_utc: str,
) -> dict[str, Any]:
    return {
        "artifact_boundary": (
            "Protocol v2.x processed question-selection eligibility artifact "
            "derived from the frozen HotpotQA archival train shards."
        ),
        "artifact_type": "DERIVED_PROCESSED_ELIGIBILITY_MANIFEST",
        "canonicalization": {
            "encoding": "UTF-8",
            "final_newline": "exactly one LF",
            "hash_algorithm": "SHA-256",
            "json_object_keys": "lexicographically sorted",
            "json_whitespace": "compact",
            "raw_shard_entries": "sorted by filename",
        },
        "counts": {
            "raw_record_count": scan_summary["total_record_count"],
            "previous_preliminary_machine_readable_eligible_count": (
                scan_summary["preliminary_eligible_count"]
            ),
            "unresolved_reference_record_count": scan_summary[
                "unresolved_reference_record_count"
            ],
            "option_a_additional_exclusion_count": scan_summary[
                "newly_excluded_by_option_a_count"
            ],
            "affected_already_preliminarily_ineligible_count": scan_summary[
                "affected_already_preliminarily_ineligible_count"
            ],
            "PRE_AMBIGUITY_REVIEW_CANDIDATE_COUNT": scan_summary[
                "PRE_AMBIGUITY_REVIEW_CANDIDATE_COUNT"
            ],
        },
        "generated_utc": generated_utc,
        "implementation": implementation_identity,
        "input": {
            "configuration": "distractor",
            "raw_manifest": {
                "filename": raw_manifest_filename,
                "sha256": raw_manifest_sha256,
            },
            "raw_shards": sorted(raw_shards, key=lambda item: item["filename"]),
            "repository": "hotpotqa/hotpot_qa",
            "revision": "d3686a50a60ca0066a85478a192ded607f77be36",
        },
        "ordered_eligibility_filters": scan_summary[
            "ordered_filter_counts"
        ],
        "policy": {
            "decision_id": POLICY_ID,
            "decision_status": "FROZEN",
            "primary_exclusion_reason_code": (
                "SUPPORTING_FACT_SENT_ID_OUT_OF_RANGE"
            ),
            "scope": (
                "Protocol v2.x HotpotQA processed question-selection "
                "eligibility"
            ),
        },
        "protocol_version": "2.2",
        "runtime": runtime_identity,
        "selection_boundaries": {
            "ambiguity_review_has_occurred": False,
            "final_12_questions_selected": False,
            "seed_5801_used": False,
        },
    }


def _write_bytes_exclusive(path: pathlib.Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as handle:
        handle.write(data)


def _write_text_exclusive(path: pathlib.Path, text: str) -> None:
    _write_bytes_exclusive(path, text.encode("utf-8"))


def _write_json_exclusive(path: pathlib.Path, value: Any) -> None:
    _write_bytes_exclusive(path, canonical_json_bytes(value))


def _write_jsonl_exclusive(
    path: pathlib.Path,
    rows: list[dict[str, Any]],
) -> None:
    data = b"".join(canonical_json_bytes(row) for row in rows)
    _write_bytes_exclusive(path, data)


def _csv_value(value: Any) -> Any:
    if isinstance(value, (list, dict)):
        return json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
    if isinstance(value, bool):
        return str(value).lower()
    return value


def _write_csv_exclusive(
    path: pathlib.Path,
    rows: list[dict[str, Any]],
    fieldnames: list[str],
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=fieldnames,
            extrasaction="ignore",
            lineterminator="\n",
        )
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {field: _csv_value(row.get(field)) for field in fieldnames}
            )


def _write_sidecar(path: pathlib.Path) -> pathlib.Path:
    sidecar = path.with_suffix(path.suffix + ".sha256")
    _write_text_exclusive(
        sidecar,
        f"{sha256_file(path)}  {path.name}\n",
    )
    return sidecar


def _historical_paths(package_root: pathlib.Path) -> list[pathlib.Path]:
    paths: set[pathlib.Path] = set()
    recursive_roots = [
        package_root / "execution" / "raw",
        package_root / "execution" / "h1",
        package_root / "execution" / "h1_review",
        package_root / "execution" / "reports",
        package_root / "execution" / "logs",
        package_root / "source_materials" / "hotpotqa_h1_manual_input",
        package_root / "return_to_chat",
    ]
    for root in recursive_roots:
        if root.is_dir():
            paths.update(path for path in root.rglob("*") if path.is_file())
    execution_root = package_root / "execution"
    for pattern in ("*.py", "*.ps1"):
        paths.update(execution_root.glob(pattern))
    existing_tests = execution_root / "tests"
    if existing_tests.is_dir():
        paths.update(
            path for path in existing_tests.rglob("*") if path.is_file()
        )
    return sorted(paths)


def _fingerprints(
    package_root: pathlib.Path,
    paths: list[pathlib.Path],
) -> dict[str, dict[str, Any]]:
    return {
        path.relative_to(package_root).as_posix(): {
            "byte_size": path.stat().st_size,
            "sha256": sha256_file(path),
        }
        for path in paths
    }


def _environment_and_input_preflight(
    package_root: pathlib.Path,
) -> dict[str, Any]:
    pip_result = subprocess.run(
        [
            sys.executable,
            "-B",
            "-m",
            "pip",
            "list",
            "--format=json",
            "--disable-pip-version-check",
        ],
        cwd=package_root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if pip_result.returncode:
        raise RuntimeError(
            "BLOCKED_REQUIRES_CHAT_DECISION: pip inventory failed"
        )
    packages = json.loads(pip_result.stdout)
    package_map = {
        item["name"].casefold(): item["version"] for item in packages
    }
    raw_root = package_root / "execution" / "raw"
    shard_results = []
    for filename, expected in EXPECTED_SHARDS.items():
        path = raw_root / "hotpotqa_h1" / filename
        shard_results.append(
            {
                "filename": filename,
                "path": str(path),
                "byte_size": path.stat().st_size if path.is_file() else None,
                "sha256": sha256_file(path) if path.is_file() else None,
                "read_only": is_read_only(path) if path.is_file() else False,
                "expected": expected,
            }
        )
    rgb_results = []
    for filename, expected in EXPECTED_RGB.items():
        path = raw_root / "rgb" / filename
        rgb_results.append(
            {
                "filename": filename,
                "path": str(path),
                "byte_size": path.stat().st_size if path.is_file() else None,
                "sha256": sha256_file(path) if path.is_file() else None,
                "read_only": is_read_only(path) if path.is_file() else False,
                "expected": expected,
            }
        )
    hotpot_manifest = (
        package_root / "execution" / "h1" / "manifests" / RAW_MANIFEST_NAME
    )
    rgb_manifest = hotpot_manifest.with_name("rgb_raw_dataset_manifest.json")
    forbidden_names = {
        "hotpot_dev_distractor_v1.json",
        "validation-00000-of-00001.parquet",
        "validation.parquet",
    }
    forbidden = [
        path.relative_to(package_root).as_posix()
        for path in package_root.rglob("*")
        if path.is_file() and path.name in forbidden_names
    ]
    checks = {
        "project_python_exists": PROJECT_PYTHON.is_file(),
        "project_python_exact": (
            pathlib.Path(sys.executable).resolve()
            == PROJECT_PYTHON.resolve()
        ),
        "python_version_exact": platform.python_version() == "3.13.14",
        "implementation_cpython": (
            platform.python_implementation() == "CPython"
        ),
        "architecture_amd64": platform.machine() == "AMD64",
        "standard_gil_enabled": bool(sys._is_gil_enabled()),
        "pyarrow_exact": pa.__version__ == "25.0.0",
        "arrow_cpp_exact": pa.cpp_version == "25.0.0",
        "package_inventory_exact": set(package_map) == {"pip", "pyarrow"},
        "hotpot_raw_manifest_hash_exact": (
            sha256_file(hotpot_manifest) == RAW_MANIFEST_SHA256
        ),
        "rgb_raw_manifest_hash_exact": (
            sha256_file(rgb_manifest) == RGB_MANIFEST_SHA256
        ),
        "all_shards_exact": all(
            item["byte_size"] == item["expected"]["byte_size"]
            and item["sha256"] == item["expected"]["sha256"]
            and item["read_only"]
            for item in shard_results
        ),
        "all_rgb_exact": all(
            item["byte_size"] == item["expected"]["byte_size"]
            and item["sha256"] == item["expected"]["sha256"]
            and item["read_only"]
            for item in rgb_results
        ),
        "validation_reserve_absent": not forbidden,
        "network_not_required": True,
    }
    return {
        "status": "PASS" if all(checks.values()) else "FAIL",
        "timestamp_utc": utc_now(),
        "checks": checks,
        "python_executable": sys.executable,
        "python_version": platform.python_version(),
        "python_implementation": platform.python_implementation(),
        "architecture": platform.machine(),
        "standard_gil_enabled": bool(sys._is_gil_enabled()),
        "pyarrow_version": pa.__version__,
        "arrow_cpp_version": pa.cpp_version,
        "pyarrow_path": pa.__file__,
        "pyarrow_parquet_path": pq.__file__,
        "package_inventory": packages,
        "package_changes": "none",
        "network_access": False,
        "hotpot_raw_manifest": {
            "path": str(hotpot_manifest),
            "sha256": sha256_file(hotpot_manifest),
        },
        "rgb_raw_manifest": {
            "path": str(rgb_manifest),
            "sha256": sha256_file(rgb_manifest),
        },
        "hotpot_shards": shard_results,
        "rgb_files": rgb_results,
        "forbidden_artifacts_present": forbidden,
    }


def _run_tests(
    package_root: pathlib.Path,
    implementation_root: pathlib.Path,
) -> dict[str, Any]:
    command = [
        sys.executable,
        "-B",
        "-m",
        "unittest",
        "discover",
        "-s",
        str(implementation_root),
        "-p",
        "test_option_a_eligibility.py",
        "-v",
    ]
    started = time.perf_counter()
    result = subprocess.run(
        command,
        cwd=package_root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    duration = time.perf_counter() - started
    combined = result.stdout + result.stderr
    passed = combined.count(" ... ok")
    failed = combined.count(" ... FAIL") + combined.count(" ... ERROR")
    skipped = combined.count(" ... skipped")
    return {
        "command": command,
        "command_display": (
            "& $ProjectPython -B -m unittest discover -s "
            f'"{implementation_root}" -p test_option_a_eligibility.py -v'
        ),
        "exit_code": result.returncode,
        "duration_seconds": round(duration, 6),
        "passed": passed,
        "failed": failed,
        "skipped": skipped,
        "stdout": result.stdout,
        "stderr": result.stderr,
        "status": "PASS" if result.returncode == 0 else "FAIL",
    }


def _report_markdown(
    preflight: dict[str, Any],
    summary: dict[str, Any],
    tests: dict[str, Any],
    manifest_hash: str,
    started_utc: str,
    finished_utc: str,
) -> str:
    return f"""# CP0-04 HotpotQA Eligibility Option A Implementation Report

## Result

`{TASK_ID} = TECHNICAL IMPLEMENTATION PASSED`

`CP0-04 OVERALL = OPEN_PENDING_CHAT_FINAL_REVIEW`

`CP0-05 = BLOCKED_PENDING_CHAT_FINAL_REVIEW`

## Frozen policy implemented

Decision `{POLICY_ID}` is `FROZEN`. A record passes the added Protocol v2.x
question-selection filter only when every gold supporting-fact title resolves
by exact string equality and every `sent_id` satisfies
`0 <= sent_id < len(context_sentences_for_title)`.

No title normalization, index repair, semantic adjudication, question
selection, seed use, or raw-data change was performed.

## Reconciliation

- Raw train records: `{summary['total_record_count']}`
- Prior preliminary eligible count: `{summary['preliminary_eligible_count']}`
- Records with unresolved references: `{summary['unresolved_reference_record_count']}`
- Newly excluded by Option A: `{summary['newly_excluded_by_option_a_count']}`
- Affected and already preliminarily ineligible: `{summary['affected_already_preliminarily_ineligible_count']}`
- `PRE_AMBIGUITY_REVIEW_CANDIDATE_COUNT`: `{summary['PRE_AMBIGUITY_REVIEW_CANDIDATE_COUNT']}`
- Processed manifest SHA-256: `{manifest_hash}`

## Runtime and preflight

- Preflight: `{preflight['status']}`
- Python: `{preflight['python_version']}`
- Executable: `{preflight['python_executable']}`
- Architecture: `{preflight['architecture']}`
- Standard GIL enabled: `{str(preflight['standard_gil_enabled']).lower()}`
- PyArrow / Arrow C++: `{preflight['pyarrow_version']}` / `{preflight['arrow_cpp_version']}`
- Network access: `false`
- Package changes: `none`

## Tests

- Command: `{tests['command_display']}`
- Passed: `{tests['passed']}`
- Failed: `{tests['failed']}`
- Skipped: `{tests['skipped']}`
- Duration seconds: `{tests['duration_seconds']}`

## Execution interval

- Started UTC: `{started_utc}`
- Finished UTC: `{finished_utc}`

## Boundaries

The 67,488 records are candidates before ambiguity review. They are not a
final selected pool or final pilot sample. Ambiguity review has not occurred,
seed 5801 has not been used, and the final 12 questions have not been selected.
CP0-04 remains open for Chat final review and CP0-05 remains blocked.
"""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--package-root", required=True)
    arguments = parser.parse_args(argv)
    package_root = pathlib.Path(arguments.package_root).resolve()
    implementation_root = pathlib.Path(__file__).resolve().parent
    if pathlib.Path.cwd().resolve() != package_root:
        raise RuntimeError(
            "BLOCKED_REQUIRES_CHAT_DECISION: cwd is not package root"
        )
    if implementation_root != (
        package_root / "execution" / "cp0_04_hotpot_eligibility_option_a"
    ):
        raise RuntimeError(
            "BLOCKED_REQUIRES_CHAT_DECISION: additive directory mismatch"
        )

    output_names = {
        "hotpotqa_v22_processed_eligibility_manifest_v1.json",
        "hotpotqa_v22_processed_eligibility_ledger_v1.csv",
        "hotpotqa_v22_processed_eligibility_ledger_v1.jsonl",
        "hotpotqa_v22_option_a_exclusions_v1.csv",
        "hotpotqa_v22_option_a_exclusions_v1.jsonl",
        "hotpotqa_v22_eligible_ids_pre_ambiguity_v1.txt",
        "CP0_04_HOTPOT_ELIGIBILITY_01_IMPLEMENTATION_REPORT.md",
        "CP0_04_HOTPOT_ELIGIBILITY_01_STATUS.json",
        "CP0_04_HOTPOT_ELIGIBILITY_01_DECISION_ENTRY.md",
        "HOTPOTQA_RAW_MANIFEST_ADDITIVE_CLARIFICATION_OPTION_A.md",
        "CP0_04_FINAL_RECONCILIATION.md",
        "implementation_stdout.log",
        "implementation_stderr.log",
        "test_stdout.log",
        "test_stderr.log",
        "file_inventory.json",
        "package_manifest.json",
        "CHAT_REVIEW_TEMPLATE_CP0_04_OPTION_A.md",
        "RETURN_PACKAGE_HASH_NOTE.md",
    }
    existing_outputs = [
        name for name in output_names if (implementation_root / name).exists()
    ]
    if existing_outputs:
        raise RuntimeError(
            "BLOCKED_REQUIRES_CHAT_DECISION: refusing to overwrite outputs: "
            + ", ".join(sorted(existing_outputs))
        )

    started_utc = utc_now()
    historical_paths = _historical_paths(package_root)
    historical_before = _fingerprints(package_root, historical_paths)
    preflight = _environment_and_input_preflight(package_root)
    if preflight["status"] != "PASS":
        raise RuntimeError(
            "BLOCKED_REQUIRES_CHAT_DECISION: frozen preflight mismatch"
        )

    shard_root = package_root / "execution" / "raw" / "hotpotqa_h1"
    shard_paths = [shard_root / name for name in EXPECTED_SHARDS]
    scan = scan_shards(shard_paths)
    summary = scan["summary"]
    count_mismatches = {
        key: {"expected": expected, "actual": summary.get(key)}
        for key, expected in EXPECTED_COUNTS.items()
        if summary.get(key) != expected
    }
    if count_mismatches:
        raise RuntimeError(
            "BLOCKED_REQUIRES_CHAT_DECISION: frozen count mismatch "
            + json.dumps(count_mismatches, sort_keys=True)
        )
    if summary["duplicate_id_count"] or summary["missing_id_count"]:
        raise RuntimeError(
            "BLOCKED_REQUIRES_CHAT_DECISION: identifier mismatch"
        )

    tests = _run_tests(package_root, implementation_root)
    if tests["status"] != "PASS":
        raise RuntimeError(
            "BLOCKED_REQUIRES_CHAT_DECISION: additive tests failed"
        )

    implementation_path = pathlib.Path(__file__).resolve()
    implementation_identity = {
        "filename": implementation_path.name,
        "sha256": sha256_file(implementation_path),
    }
    runtime_identity = {
        "python_executable": preflight["python_executable"],
        "python_version": preflight["python_version"],
        "architecture": preflight["architecture"],
        "standard_gil_enabled": preflight["standard_gil_enabled"],
        "pyarrow_version": preflight["pyarrow_version"],
        "arrow_cpp_version": preflight["arrow_cpp_version"],
    }
    raw_shards = [
        {
            "filename": item["filename"],
            "byte_size": item["byte_size"],
            "sha256": item["sha256"],
        }
        for item in preflight["hotpot_shards"]
    ]
    generated_utc = utc_now()
    manifest = build_processed_manifest(
        scan_summary=summary,
        raw_manifest_filename=RAW_MANIFEST_NAME,
        raw_manifest_sha256=RAW_MANIFEST_SHA256,
        raw_shards=raw_shards,
        runtime_identity=runtime_identity,
        implementation_identity=implementation_identity,
        generated_utc=generated_utc,
    )
    manifest_path = (
        implementation_root
        / "hotpotqa_v22_processed_eligibility_manifest_v1.json"
    )
    _write_bytes_exclusive(manifest_path, canonical_json_bytes(manifest))
    manifest_hash = sha256_file(manifest_path)

    ledger_csv = (
        implementation_root
        / "hotpotqa_v22_processed_eligibility_ledger_v1.csv"
    )
    ledger_jsonl = ledger_csv.with_suffix(".jsonl")
    _write_csv_exclusive(ledger_csv, scan["records"], LEDGER_FIELDS)
    _write_jsonl_exclusive(ledger_jsonl, scan["records"])

    exclusion_csv = (
        implementation_root / "hotpotqa_v22_option_a_exclusions_v1.csv"
    )
    exclusion_jsonl = exclusion_csv.with_suffix(".jsonl")
    _write_csv_exclusive(
        exclusion_csv,
        scan["option_a_exclusions"],
        LEDGER_FIELDS,
    )
    _write_jsonl_exclusive(
        exclusion_jsonl,
        scan["option_a_exclusions"],
    )
    eligible_ids_path = (
        implementation_root
        / "hotpotqa_v22_eligible_ids_pre_ambiguity_v1.txt"
    )
    _write_text_exclusive(
        eligible_ids_path,
        "".join(f"{identifier}\n" for identifier in scan["eligible_ids"]),
    )

    _write_text_exclusive(
        implementation_root / "test_stdout.log",
        tests["stdout"],
    )
    _write_text_exclusive(
        implementation_root / "test_stderr.log",
        tests["stderr"],
    )
    _write_text_exclusive(
        implementation_root / "implementation_stderr.log",
        "",
    )
    decision_entry = f"""# Confirmed Decision Entry: {POLICY_ID}

- Decision status: `FROZEN`
- Implementation task: `{TASK_ID}`
- Applicable scope: Protocol v2.x HotpotQA processed question-selection eligibility
- Rule: every gold supporting-fact title must match a context title exactly,
  and every `sent_id` must satisfy
  `0 <= sent_id < len(context_sentences_for_title)`.
- Primary exclusion reason: `SUPPORTING_FACT_SENT_ID_OUT_OF_RANGE`
- Raw records changed: `none`
- Newly excluded records: `18`
- Already preliminarily ineligible affected records: `4`
- `PRE_AMBIGUITY_REVIEW_CANDIDATE_COUNT`: `67,488`

This additive entry is for Chat review. It does not modify the authoritative
master Decision Register and does not declare CP0-04 frozen overall.
"""
    _write_text_exclusive(
        implementation_root
        / "CP0_04_HOTPOT_ELIGIBILITY_01_DECISION_ENTRY.md",
        decision_entry,
    )
    clarification = """# HotpotQA Raw Manifest Additive Clarification — Option A

The existing HotpotQA raw manifest remains valid and unchanged for
raw-artifact identity and provenance. Its preliminary count of 67,506 used
machine-readable supporting-fact structure but did not apply exact-reference
resolvability as an exclusion.

The new processed eligibility manifest is the authoritative downstream
derived artifact for Protocol v2.x question selection. It does not overwrite
or supersede the raw manifest for raw-data provenance. Neither archival
Parquet shard nor any raw SHA-256 value changed.
"""
    _write_text_exclusive(
        implementation_root
        / "HOTPOTQA_RAW_MANIFEST_ADDITIVE_CLARIFICATION_OPTION_A.md",
        clarification,
    )
    finished_utc = utc_now()
    reconciliation = f"""# CP0-04 Final Reconciliation

- Frozen raw train records: `{summary['total_record_count']}`
- Preliminary machine-readable eligible: `{summary['preliminary_eligible_count']}`
- Exact-reference affected records: `{summary['unresolved_reference_record_count']}`
- Newly excluded by Option A: `{summary['newly_excluded_by_option_a_count']}`
- Already preliminarily ineligible affected records: `{summary['affected_already_preliminarily_ineligible_count']}`
- `PRE_AMBIGUITY_REVIEW_CANDIDATE_COUNT`: `{summary['PRE_AMBIGUITY_REVIEW_CANDIDATE_COUNT']}`
- Raw manifest SHA-256: `{RAW_MANIFEST_SHA256}`
- Processed manifest SHA-256: `{manifest_hash}`
- Ambiguity review: `NOT_PERFORMED`
- Seed 5801: `NOT_USED`
- Final 12 questions: `NOT_SELECTED`
- CP0-04 overall: `OPEN_PENDING_CHAT_FINAL_REVIEW`
- CP0-05: `BLOCKED_PENDING_CHAT_FINAL_REVIEW`
"""
    _write_text_exclusive(
        implementation_root / "CP0_04_FINAL_RECONCILIATION.md",
        reconciliation,
    )
    report = _report_markdown(
        preflight,
        summary,
        tests,
        manifest_hash,
        started_utc,
        finished_utc,
    )
    _write_text_exclusive(
        implementation_root
        / "CP0_04_HOTPOT_ELIGIBILITY_01_IMPLEMENTATION_REPORT.md",
        report,
    )
    status = {
        "task_id": TASK_ID,
        "policy_id": POLICY_ID,
        "policy_status": "FROZEN",
        "technical_implementation_status": "TECHNICAL IMPLEMENTATION PASSED",
        "cp0_04_overall": "OPEN_PENDING_CHAT_FINAL_REVIEW",
        "cp0_05": "BLOCKED_PENDING_CHAT_FINAL_REVIEW",
        "started_utc": started_utc,
        "finished_utc": finished_utc,
        "preflight": preflight,
        "count_reconciliation": summary,
        "tests": {
            key: value
            for key, value in tests.items()
            if key not in {"stdout", "stderr"}
        },
        "processed_manifest": {
            "path": str(manifest_path),
            "sha256": manifest_hash,
        },
        "network_access": False,
        "package_changes": "none",
        "raw_file_changes": "none",
        "raw_manifest_changes": "none",
        "research_configuration_changes": "none",
        "ambiguity_review_performed": False,
        "seed_5801_used": False,
        "final_12_questions_selected": False,
    }
    _write_json_exclusive(
        implementation_root / "CP0_04_HOTPOT_ELIGIBILITY_01_STATUS.json",
        status,
    )
    _write_text_exclusive(
        implementation_root / "CHAT_REVIEW_TEMPLATE_CP0_04_OPTION_A.md",
        """# CP0-04 HotpotQA Option A Chat Review

- [ ] Verify frozen input hashes and read-only status.
- [ ] Review the 90,447-row eligibility ledger.
- [ ] Confirm the 22 / 18 / 4 reconciliation.
- [ ] Confirm `PRE_AMBIGUITY_REVIEW_CANDIDATE_COUNT = 67,488`.
- [ ] Review the processed manifest and additive raw-manifest clarification.
- [ ] Review tests and historical-artifact preservation evidence.
- [ ] Make the separate final CP0-04 gate decision.
- [ ] Keep CP0-05 blocked unless CP0-04 is formally frozen in Chat.
""",
    )
    _write_text_exclusive(
        implementation_root / "RETURN_PACKAGE_HASH_NOTE.md",
        """# Return Package Hash Recording

The final ZIP SHA-256 is recorded in an external `.zip.sha256` sidecar and an
external receipt JSON because a ZIP cannot contain its own final hash without
self-reference.
""",
    )
    stdout_record = {
        "task_id": TASK_ID,
        "status": "TECHNICAL IMPLEMENTATION PASSED",
        "preflight_status": preflight["status"],
        "counts": summary,
        "test_result": {
            "passed": tests["passed"],
            "failed": tests["failed"],
            "skipped": tests["skipped"],
            "duration_seconds": tests["duration_seconds"],
        },
        "processed_manifest_path": str(manifest_path),
        "processed_manifest_sha256": manifest_hash,
        "network_access": False,
        "package_changes": "none",
    }
    _write_text_exclusive(
        implementation_root / "implementation_stdout.log",
        json.dumps(stdout_record, ensure_ascii=False, indent=2) + "\n",
    )

    historical_after = _fingerprints(package_root, historical_paths)
    historical_mismatches = {
        path: {
            "before": historical_before[path],
            "after": historical_after.get(path),
        }
        for path in historical_before
        if historical_after.get(path) != historical_before[path]
    }
    if historical_mismatches:
        raise RuntimeError(
            "BLOCKED_REQUIRES_CHAT_DECISION: historical artifact changed "
            + json.dumps(historical_mismatches, sort_keys=True)
        )

    primary_files = sorted(
        [
            path
            for path in implementation_root.iterdir()
            if path.is_file() and not path.name.endswith(".sha256")
        ],
        key=lambda path: path.name,
    )
    for path in primary_files:
        _write_sidecar(path)

    inventory_exclusions = {
        "file_inventory.json",
        "file_inventory.json.sha256",
        "package_manifest.json",
        "package_manifest.json.sha256",
    }
    inventory_entries = [
        {
            "filename": path.name,
            "byte_size": path.stat().st_size,
            "sha256": sha256_file(path),
        }
        for path in sorted(implementation_root.iterdir(), key=lambda item: item.name)
        if path.is_file() and path.name not in inventory_exclusions
    ]
    inventory_path = implementation_root / "file_inventory.json"
    _write_json_exclusive(
        inventory_path,
        {
            "task_id": TASK_ID,
            "generated_utc": utc_now(),
            "scope_note": (
                "Lists generated package files except this inventory, its "
                "sidecar, the later package manifest, and its sidecar."
            ),
            "files": inventory_entries,
            "historical_artifact_count_preserved": len(historical_before),
            "historical_artifact_mismatch_count": 0,
        },
    )
    _write_sidecar(inventory_path)

    package_sources = sorted(
        [
            path
            for path in implementation_root.iterdir()
            if path.is_file()
            and path.name
            not in {"package_manifest.json", "package_manifest.json.sha256"}
        ],
        key=lambda path: path.name,
    )
    package_manifest_path = implementation_root / "package_manifest.json"
    _write_json_exclusive(
        package_manifest_path,
        {
            "task_id": TASK_ID,
            "generated_utc": utc_now(),
            "planned_entries_excluding_this_manifest_and_its_sidecar": [
                {
                    "archive_path": f"option_a/{path.name}",
                    "byte_size": path.stat().st_size,
                    "sha256": sha256_file(path),
                }
                for path in package_sources
            ],
            "excluded": [
                "HotpotQA Parquet shards",
                "RGB raw files",
                "PyArrow wheel",
                "validation/reserve data",
                "secrets",
                "unrelated project files",
            ],
            "zip_hash_recording": (
                "External .zip.sha256 sidecar and receipt JSON."
            ),
        },
    )
    _write_sidecar(package_manifest_path)

    return_root = package_root / "return_to_chat"
    timestamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    archive = (
        return_root
        / f"CP0-04_HotpotQA_Eligibility_Option_A_Return_To_Chat_{timestamp}.zip"
    )
    if archive.exists():
        raise RuntimeError(
            "BLOCKED_REQUIRES_CHAT_DECISION: return archive already exists"
        )
    archive_files = sorted(
        [path for path in implementation_root.iterdir() if path.is_file()],
        key=lambda path: path.name,
    )
    with zipfile.ZipFile(
        archive,
        "x",
        compression=zipfile.ZIP_DEFLATED,
        compresslevel=9,
    ) as handle:
        for path in archive_files:
            handle.write(path, f"option_a/{path.name}")
    with zipfile.ZipFile(archive) as handle:
        corrupt_entry = handle.testzip()
        archive_names = [item.filename for item in handle.infolist()]
    forbidden_entries = [
        name
        for name in archive_names
        if pathlib.PurePosixPath(name).suffix.casefold()
        in {".parquet", ".whl"}
        or "/raw/" in name.casefold()
        or "hotpot_dev_distractor" in name.casefold()
        or "validation" in pathlib.PurePosixPath(name).name.casefold()
    ]
    if corrupt_entry or forbidden_entries:
        raise RuntimeError(
            "BLOCKED_REQUIRES_CHAT_DECISION: return ZIP verification failed"
        )
    archive_hash = sha256_file(archive)
    archive_sidecar = archive.with_suffix(".zip.sha256")
    _write_text_exclusive(
        archive_sidecar,
        f"{archive_hash}  {archive.name}\n",
    )
    receipt_path = return_root / f"{archive.stem}_RECEIPT.json"
    _write_json_exclusive(
        receipt_path,
        {
            "task_id": TASK_ID,
            "archive_path": str(archive),
            "archive_byte_size": archive.stat().st_size,
            "archive_sha256": archive_hash,
            "file_count": len(archive_names),
            "zip_integrity": "PASS",
            "forbidden_entries": forbidden_entries,
            "raw_files_included": False,
            "validation_or_reserve_included": False,
        },
    )
    _write_sidecar(receipt_path)

    final_result = {
        "task_id": TASK_ID,
        "technical_implementation_status": (
            "TECHNICAL IMPLEMENTATION PASSED"
        ),
        "cp0_04_overall": "OPEN_PENDING_CHAT_FINAL_REVIEW",
        "cp0_05": "BLOCKED_PENDING_CHAT_FINAL_REVIEW",
        "counts": summary,
        "processed_manifest": {
            "path": str(manifest_path),
            "sha256": manifest_hash,
        },
        "return_archive": {
            "path": str(archive),
            "byte_size": archive.stat().st_size,
            "sha256": archive_hash,
            "file_count": len(archive_names),
        },
    }
    print(json.dumps(final_result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
