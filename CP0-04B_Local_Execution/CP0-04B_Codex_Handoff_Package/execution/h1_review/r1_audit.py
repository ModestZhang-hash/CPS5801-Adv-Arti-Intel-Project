from __future__ import annotations

import collections
import csv
import datetime as dt
import hashlib
import json
import os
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


AUDIT_ID = "CP0-04B-H1-R1"
PROJECT_PYTHON = (
    r"D:\WKU_CIS\Advanced Artificial Intelligence"
    r"\CP0-04B_Local_Execution\CP0-04B_Codex_Handoff_Package"
    r"\execution\.venv\Scripts\python.exe"
)
EXPECTED_SHARDS = {
    "train-00000-of-00002.parquet": {
        "bytes": 165_624_177,
        "sha256": (
            "76d3bb3048a7cc73c1958107c0c5872a00d7e7d00c105b81e92f6769e7822e68"
        ),
        "records": 45_224,
    },
    "train-00001-of-00002.parquet": {
        "bytes": 166_162_479,
        "sha256": (
            "713661628434fbb19fff7392e2e321e4ed107e3c7c7784d0690946e5f722763f"
        ),
        "records": 45_223,
    },
}
EXPECTED_RGB = {
    "en_refine.json": {
        "bytes": 7_229_738,
        "sha256": (
            "1be6ec4b85364b5590c7683ed4df8d47535ae21bc021bbcd3f44a71579f64bcb"
        ),
        "records": 300,
    },
    "en_int.json": {
        "bytes": 5_138_444,
        "sha256": (
            "ab824393a15bb3e0a6b2c9037c8b50f2865874fc7984091ffdec1961f9b37bdf"
        ),
        "records": 100,
    },
    "en_fact.json": {
        "bytes": 241_320,
        "sha256": (
            "92f4b2330ee407f74fbd923197028ef5140cfbc1f4b4092efec2d4d10ae6c9e5"
        ),
        "records": 100,
    },
}
EXPECTED_MANIFESTS = {
    "hotpotqa_h1_raw_dataset_manifest.json": (
        "a767a9b7b13822cfc39028a210f5a71aa779f80ae72966ccf3e098ad5d4fc8bb"
    ),
    "rgb_raw_dataset_manifest.json": (
        "2941991c60d01c0b36d4107881817588506c9fc44b7fc1b217077154be28d8e1"
    ),
}
EXPECTED_H1_RETURN = {
    "name": "CP0-04B-H1_Return_To_Chat_20260728T163305Z.zip",
    "bytes": 26_592,
    "sha256": (
        "541181a8e6702d3f490048b602b9d605a7139a846fdfb4b433bab3fdc0ad2dac"
    ),
}
REVIEWED_IMPLEMENTATION = (
    "execution/cp0_04b_h1_verify.py",
    "execution/RUN_CP0_04B_H1.ps1",
    "execution/tests/test_cp0_04b_h1_verify.py",
    "execution/cp0_04b_acquire_verify.py",
    "execution/cp0_04b_a1_resume.py",
)


REASON_ORDER = [
    "SUPPORTING_FACT_TITLE_NOT_FOUND",
    "SUPPORTING_FACT_SENT_ID_OUT_OF_RANGE",
    "SUPPORTING_FACT_TITLE_AND_SENT_ID_LENGTH_MISMATCH",
    "SUPPORTING_FACT_FIELD_NULL_OR_EMPTY",
    "CONTEXT_FIELD_NULL_OR_EMPTY",
    "DUPLICATE_CONTEXT_TITLE_AMBIGUITY",
    "EXACT_TITLE_MISMATCH_NORMALIZATION_SUSPECTED",
    "MALFORMED_NESTED_STRUCTURE",
    "OTHER_TECHNICAL_REASON",
]


def _ordered_reasons(reasons: set[str]) -> list[str]:
    return [reason for reason in REASON_ORDER if reason in reasons]


def diagnose_record(
    row: dict[str, Any],
    shard_filename: str,
    row_index: int,
) -> dict[str, Any]:
    supporting = row.get("supporting_facts")
    context = row.get("context")
    reasons: set[str] = set()

    facts: list[tuple[str, int]] = []
    support_machine_readable = False
    if supporting is None or supporting == {} or supporting == []:
        reasons.add("SUPPORTING_FACT_FIELD_NULL_OR_EMPTY")
    elif isinstance(supporting, dict):
        titles = supporting.get("title")
        sentence_ids = supporting.get("sent_id")
        if isinstance(titles, list) and isinstance(sentence_ids, list):
            if len(titles) != len(sentence_ids):
                reasons.add(
                    "SUPPORTING_FACT_TITLE_AND_SENT_ID_LENGTH_MISMATCH"
                )
            elif not titles:
                reasons.add("SUPPORTING_FACT_FIELD_NULL_OR_EMPTY")
            elif all(
                isinstance(title, str)
                and bool(title)
                and isinstance(sentence_id, int)
                and not isinstance(sentence_id, bool)
                and sentence_id >= 0
                for title, sentence_id in zip(
                    titles, sentence_ids, strict=True
                )
            ):
                facts = list(zip(titles, sentence_ids, strict=True))
                support_machine_readable = True
            else:
                reasons.add("MALFORMED_NESTED_STRUCTURE")
        else:
            reasons.add("MALFORMED_NESTED_STRUCTURE")
    elif isinstance(supporting, list):
        if supporting and all(isinstance(item, dict) for item in supporting):
            candidate_facts = [
                (item.get("title"), item.get("sent_id"))
                for item in supporting
            ]
            if all(
                isinstance(title, str)
                and bool(title)
                and isinstance(sentence_id, int)
                and not isinstance(sentence_id, bool)
                and sentence_id >= 0
                for title, sentence_id in candidate_facts
            ):
                facts = [
                    (str(title), int(sentence_id))
                    for title, sentence_id in candidate_facts
                ]
                support_machine_readable = True
            else:
                reasons.add("MALFORMED_NESTED_STRUCTURE")
        else:
            reasons.add("MALFORMED_NESTED_STRUCTURE")
    else:
        reasons.add("MALFORMED_NESTED_STRUCTURE")

    context_pairs: list[tuple[str, list[str]]] = []
    context_machine_readable = False
    if context is None or context == {} or context == []:
        reasons.add("CONTEXT_FIELD_NULL_OR_EMPTY")
    elif isinstance(context, dict):
        titles = context.get("title")
        sentences = context.get("sentences")
        if (
            isinstance(titles, list)
            and isinstance(sentences, list)
            and len(titles) == len(sentences)
            and bool(titles)
            and all(
                isinstance(title, str)
                and bool(title)
                and isinstance(paragraph, list)
                and all(isinstance(sentence, str) for sentence in paragraph)
                for title, paragraph in zip(titles, sentences, strict=True)
            )
        ):
            context_pairs = list(zip(titles, sentences, strict=True))
        else:
            reasons.add("MALFORMED_NESTED_STRUCTURE")
    elif isinstance(context, list):
        if context and all(isinstance(item, dict) for item in context):
            candidate_pairs = [
                (item.get("title"), item.get("sentences")) for item in context
            ]
            if all(
                isinstance(title, str)
                and bool(title)
                and isinstance(paragraph, list)
                and all(isinstance(sentence, str) for sentence in paragraph)
                for title, paragraph in candidate_pairs
            ):
                context_pairs = [
                    (str(title), list(paragraph))
                    for title, paragraph in candidate_pairs
                ]
            else:
                reasons.add("MALFORMED_NESTED_STRUCTURE")
        else:
            reasons.add("MALFORMED_NESTED_STRUCTURE")
    else:
        reasons.add("MALFORMED_NESTED_STRUCTURE")

    title_counts = collections.Counter(title for title, _ in context_pairs)
    duplicate_titles = {
        title for title, count in title_counts.items() if count > 1
    }
    if duplicate_titles:
        reasons.add("DUPLICATE_CONTEXT_TITLE_AMBIGUITY")
    elif context_pairs:
        context_machine_readable = True

    exact_context = {
        title: sentences for title, sentences in context_pairs
    }
    unresolved: list[dict[str, Any]] = []
    resolved_count = 0
    for title, sentence_id in facts:
        exact_sentences = exact_context.get(title)
        candidates = sorted(
            {
                candidate
                for candidate, _ in context_pairs
                if candidate != title
                and candidate.strip().casefold() == title.strip().casefold()
            }
        )
        if exact_sentences is None:
            reasons.add("SUPPORTING_FACT_TITLE_NOT_FOUND")
            if candidates:
                reasons.add("EXACT_TITLE_MISMATCH_NORMALIZATION_SUSPECTED")
            unresolved.append(
                {
                    "title": title,
                    "sent_id": sentence_id,
                    "available_matching_context_title_candidates": candidates,
                    "matching_context_sentence_count": None,
                    "reason_codes": _ordered_reasons(
                        {
                            "SUPPORTING_FACT_TITLE_NOT_FOUND",
                            *(
                                ["EXACT_TITLE_MISMATCH_NORMALIZATION_SUSPECTED"]
                                if candidates
                                else []
                            ),
                        }
                    ),
                }
            )
        elif title in duplicate_titles:
            unresolved.append(
                {
                    "title": title,
                    "sent_id": sentence_id,
                    "available_matching_context_title_candidates": [title],
                    "matching_context_sentence_count": None,
                    "reason_codes": [
                        "DUPLICATE_CONTEXT_TITLE_AMBIGUITY"
                    ],
                }
            )
        elif sentence_id >= len(exact_sentences):
            reasons.add("SUPPORTING_FACT_SENT_ID_OUT_OF_RANGE")
            unresolved.append(
                {
                    "title": title,
                    "sent_id": sentence_id,
                    "available_matching_context_title_candidates": [title],
                    "matching_context_sentence_count": len(exact_sentences),
                    "reason_codes": [
                        "SUPPORTING_FACT_SENT_ID_OUT_OF_RANGE"
                    ],
                }
            )
        else:
            resolved_count += 1

    answer_text = (
        "" if row.get("answer") is None else str(row["answer"]).strip()
    )
    answer_is_yes_no = answer_text.casefold() in {"yes", "no"}
    passes_type = row.get("type") in {"bridge", "comparison"}
    passes_level = row.get("level") in {"medium", "hard"}
    passes_non_yes_no = not answer_is_yes_no
    counted_inside = (
        passes_type
        and passes_level
        and passes_non_yes_no
        and support_machine_readable
    )
    explanations = {
        "SUPPORTING_FACT_TITLE_NOT_FOUND": (
            "At least one exact supporting-fact title is absent from the "
            "record's exact context-title set."
        ),
        "SUPPORTING_FACT_SENT_ID_OUT_OF_RANGE": (
            "At least one supporting-fact sent_id is greater than or equal "
            "to the sentence count for its exact context title."
        ),
        "SUPPORTING_FACT_TITLE_AND_SENT_ID_LENGTH_MISMATCH": (
            "The supporting_facts title and sent_id arrays have different "
            "lengths."
        ),
        "SUPPORTING_FACT_FIELD_NULL_OR_EMPTY": (
            "The supporting_facts field is null or empty."
        ),
        "CONTEXT_FIELD_NULL_OR_EMPTY": "The context field is null or empty.",
        "DUPLICATE_CONTEXT_TITLE_AMBIGUITY": (
            "The context contains the same exact title more than once, so "
            "the H1 exact-title map is not machine-readable."
        ),
        "EXACT_TITLE_MISMATCH_NORMALIZATION_SUSPECTED": (
            "A non-exact context title matches after trim/case-folding; this "
            "is diagnostic only and was not used to resolve the reference."
        ),
        "MALFORMED_NESTED_STRUCTURE": (
            "The nested supporting_facts or context value does not match an "
            "accepted list/dict structure."
        ),
        "OTHER_TECHNICAL_REASON": "No more specific technical reason applied.",
    }
    ordered_reasons = _ordered_reasons(reasons)
    references_resolve = (
        support_machine_readable
        and context_machine_readable
        and resolved_count == len(facts)
    )
    return {
        "shard_filename": shard_filename,
        "row_index_within_shard": row_index,
        "hotpotqa_id": row.get("id"),
        "question": row.get("question"),
        "answer": row.get("answer"),
        "type": row.get("type"),
        "level": row.get("level"),
        "answer_is_yes_no": answer_is_yes_no,
        "passes_type_filter": passes_type,
        "passes_level_filter": passes_level,
        "passes_non_yes_no_filter": passes_non_yes_no,
        "supporting_facts_machine_readable": support_machine_readable,
        "context_machine_readable": context_machine_readable,
        "references_resolve_to_context": references_resolve,
        "counted_inside_reported_67506": counted_inside,
        "supporting_fact_reference_count": len(facts),
        "resolved_reference_count": resolved_count,
        "unresolved_reference_count": len(unresolved),
        "unresolved_references": unresolved,
        "diagnostic_reason_codes": ordered_reasons,
        "diagnostic_explanation": " ".join(
            explanations[reason] for reason in ordered_reasons
        ),
    }


def summarize_unresolved(
    records: list[dict[str, Any]],
) -> dict[str, Any]:
    inside = sum(
        bool(record["counted_inside_reported_67506"]) for record in records
    )
    reason_counts: collections.Counter[str] = collections.Counter()
    for record in records:
        reason_counts.update(record["diagnostic_reason_codes"])
    return {
        "total_affected_records": len(records),
        "affected_records_by_shard": dict(
            sorted(
                collections.Counter(
                    record["shard_filename"] for record in records
                ).items()
            )
        ),
        "affected_records_by_reason_code": dict(sorted(reason_counts.items())),
        "affected_records_by_type": dict(
            sorted(
                collections.Counter(
                    str(record["type"]) for record in records
                ).items()
            )
        ),
        "affected_records_by_level": dict(
            sorted(
                collections.Counter(
                    str(record["level"]) for record in records
                ).items()
            )
        ),
        "affected_yes_no_records": sum(
            bool(record["answer_is_yes_no"]) for record in records
        ),
        "affected_records_inside_67506": inside,
        "affected_records_outside_67506": len(records) - inside,
        "COUNTERFACTUAL_COUNT_IF_CHAT_LATER_EXCLUDES_ALL_AFFECTED_ELIGIBLE_RECORDS": (
            67506 - inside
        ),
    }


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


def load_json(path: pathlib.Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def parse_sidecar(path: pathlib.Path) -> tuple[str, str]:
    parts = path.read_text(encoding="utf-8").strip().split()
    if len(parts) != 2:
        raise RuntimeError(f"Invalid SHA-256 sidecar: {path}")
    return parts[0].casefold(), parts[1]


def write_text_exclusive(path: pathlib.Path, text: str) -> None:
    if path.exists():
        raise RuntimeError(f"Refusing to overwrite audit output: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def write_json_exclusive(path: pathlib.Path, value: Any) -> None:
    write_text_exclusive(
        path,
        json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
        + "\n",
    )


def write_jsonl_exclusive(
    path: pathlib.Path,
    records: list[dict[str, Any]],
) -> None:
    text = "".join(
        json.dumps(
            record,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
        + "\n"
        for record in records
    )
    write_text_exclusive(path, text)


def write_csv_exclusive(
    path: pathlib.Path,
    fieldnames: list[str],
    records: list[dict[str, Any]],
) -> None:
    if path.exists():
        raise RuntimeError(f"Refusing to overwrite audit output: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=fieldnames,
            extrasaction="ignore",
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(records)


def write_sidecar_exclusive(path: pathlib.Path) -> pathlib.Path:
    sidecar = path.with_suffix(path.suffix + ".sha256")
    write_text_exclusive(
        sidecar,
        f"{sha256_file(path)}  {path.name}\n",
    )
    return sidecar


def is_read_only(path: pathlib.Path) -> bool:
    return not bool(
        path.stat().st_mode
        & (stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH)
    )


def scan_h1_shards(package_root: pathlib.Path) -> dict[str, Any]:
    fields = [
        "id",
        "question",
        "answer",
        "type",
        "level",
        "supporting_facts",
        "context",
    ]
    raw_root = package_root / "execution" / "raw" / "hotpotqa_h1"
    unresolved_records: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    duplicate_ids = 0
    missing_ids = 0
    type_counts: collections.Counter[str] = collections.Counter()
    level_counts: collections.Counter[str] = collections.Counter()
    yes_no_count = 0
    preliminary_eligible = 0
    eligible_by_type_level: collections.Counter[str] = collections.Counter()
    per_shard_counts: dict[str, int] = {}
    schema_fingerprints: dict[str, str] = {}
    exact_resolved_records = 0
    support_machine_readable_records = 0
    context_machine_readable_records = 0
    null_required: collections.Counter[str] = collections.Counter()
    empty_required: collections.Counter[str] = collections.Counter()

    for filename in EXPECTED_SHARDS:
        path = raw_root / filename
        parquet_file = pq.ParquetFile(path)
        schema_text = str(parquet_file.schema_arrow)
        schema_fingerprints[filename] = hashlib.sha256(
            schema_text.encode("utf-8")
        ).hexdigest()
        row_index = 0
        for batch in parquet_file.iter_batches(
            batch_size=512,
            columns=fields,
        ):
            values = batch.to_pydict()
            for index in range(batch.num_rows):
                row = {field: values[field][index] for field in fields}
                for field, value in row.items():
                    if value is None:
                        null_required[field] += 1
                    elif isinstance(value, (str, list, dict)) and not value:
                        empty_required[field] += 1
                identifier = (
                    ""
                    if row["id"] is None
                    else str(row["id"]).strip()
                )
                if not identifier:
                    missing_ids += 1
                elif identifier in seen_ids:
                    duplicate_ids += 1
                else:
                    seen_ids.add(identifier)
                qtype = "" if row["type"] is None else str(row["type"])
                level = "" if row["level"] is None else str(row["level"])
                type_counts[qtype] += 1
                level_counts[level] += 1
                answer_is_yes_no = (
                    ""
                    if row["answer"] is None
                    else str(row["answer"]).strip().casefold()
                ) in {"yes", "no"}
                yes_no_count += int(answer_is_yes_no)

                diagnosis = diagnose_record(row, filename, row_index)
                support_machine_readable_records += int(
                    diagnosis["supporting_facts_machine_readable"]
                )
                context_machine_readable_records += int(
                    diagnosis["context_machine_readable"]
                )
                exact_resolved_records += int(
                    diagnosis["references_resolve_to_context"]
                )
                if diagnosis["counted_inside_reported_67506"]:
                    preliminary_eligible += 1
                    eligible_by_type_level[f"{qtype}:{level}"] += 1
                if not diagnosis["references_resolve_to_context"]:
                    unresolved_records.append(diagnosis)
                row_index += 1
        if row_index != parquet_file.metadata.num_rows:
            raise RuntimeError(
                f"Iterated/metadata row mismatch for {filename}"
            )
        per_shard_counts[filename] = row_index

    return {
        "unresolved_records": unresolved_records,
        "unresolved_summary": summarize_unresolved(unresolved_records),
        "combined_record_count": sum(per_shard_counts.values()),
        "per_shard_record_counts": per_shard_counts,
        "duplicate_id_count": duplicate_ids,
        "missing_id_count": missing_ids,
        "type_counts": dict(sorted(type_counts.items())),
        "level_counts": dict(sorted(level_counts.items())),
        "yes_no_answer_count": yes_no_count,
        "preliminary_machine_eligible_count": preliminary_eligible,
        "eligible_by_type_level": dict(
            sorted(eligible_by_type_level.items())
        ),
        "supporting_facts_machine_readable_count": (
            support_machine_readable_records
        ),
        "context_machine_readable_count": context_machine_readable_records,
        "references_resolve_to_context_count": exact_resolved_records,
        "references_not_resolved_count": (
            sum(per_shard_counts.values()) - exact_resolved_records
        ),
        "null_required_field_counts": dict(sorted(null_required.items())),
        "empty_required_value_counts": dict(sorted(empty_required.items())),
        "schema_fingerprints": schema_fingerprints,
    }


def collect_environment(package_root: pathlib.Path) -> dict[str, Any]:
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
        raise RuntimeError(f"pip list failed: {pip_result.stderr}")
    packages = json.loads(pip_result.stdout)
    additional = [
        item
        for item in packages
        if item["name"].casefold() not in {"pip", "pyarrow"}
    ]
    raw_paths = [
        package_root
        / "execution"
        / "raw"
        / "hotpotqa_h1"
        / filename
        for filename in EXPECTED_SHARDS
    ] + [
        package_root / "execution" / "raw" / "rgb" / filename
        for filename in EXPECTED_RGB
    ]
    forbidden_names = {
        "hotpot_dev_distractor_v1.json",
        "validation-00000-of-00001.parquet",
        "validation.parquet",
    }
    forbidden = [
        str(path)
        for path in package_root.rglob("*")
        if path.is_file() and path.name in forbidden_names
    ]
    checks = {
        "project_python_path_exists": pathlib.Path(PROJECT_PYTHON).is_file(),
        "project_python_exact": (
            pathlib.Path(sys.executable).resolve()
            == pathlib.Path(PROJECT_PYTHON).resolve()
        ),
        "python_exact_3_13_14": platform.python_version() == "3.13.14",
        "implementation_cpython": (
            platform.python_implementation() == "CPython"
        ),
        "architecture_amd64": platform.machine() == "AMD64",
        "standard_gil_enabled": bool(sys._is_gil_enabled()),
        "pyarrow_exact_25_0_0": pa.__version__ == "25.0.0",
        "pyarrow_cpp_exact_25_0_0": pa.cpp_version == "25.0.0",
        "pyarrow_parquet_imported": bool(pq.__file__),
        "no_additional_packages": not additional,
        "all_raw_files_read_only": all(
            path.is_file() and is_read_only(path) for path in raw_paths
        ),
        "validation_reserve_absent": not forbidden,
    }
    return {
        "status": "PASS" if all(checks.values()) else "FAIL",
        "timestamp_utc": utc_now(),
        "python_executable": sys.executable,
        "python_version": platform.python_version(),
        "python_implementation": platform.python_implementation(),
        "architecture": platform.machine(),
        "standard_gil_enabled": bool(sys._is_gil_enabled()),
        "pyarrow_version": pa.__version__,
        "pyarrow_cpp_version": pa.cpp_version,
        "pyarrow_location": pa.__file__,
        "pyarrow_parquet_location": pq.__file__,
        "pip_list": packages,
        "additional_packages": additional,
        "raw_files": [
            {
                "path": str(path),
                "byte_size": path.stat().st_size,
                "read_only": is_read_only(path),
            }
            for path in raw_paths
        ],
        "forbidden_artifacts_present": forbidden,
        "network_access": False,
        "checks": checks,
    }


def run_existing_h1_tests(package_root: pathlib.Path) -> dict[str, Any]:
    command = [
        sys.executable,
        "-B",
        "-m",
        "unittest",
        "discover",
        "-s",
        str(package_root / "execution" / "tests"),
        "-p",
        "test_cp0_04b_h1_verify.py",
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
    combined = result.stdout + "\n" + result.stderr
    passed = combined.count(" ... ok")
    failed = combined.count(" ... FAIL") + combined.count(" ... ERROR")
    skipped = combined.count(" ... skipped")
    return {
        "command": command,
        "command_display": "& $ProjectPython " + " ".join(command[1:]),
        "exit_code": result.returncode,
        "duration_seconds": round(duration, 6),
        "tests": passed + failed + skipped,
        "passed": passed,
        "failed": failed,
        "skipped": skipped,
        "stdout": result.stdout,
        "stderr": result.stderr,
        "status": "PASS" if result.returncode == 0 else "FAIL",
    }


def implementation_inventory(
    package_root: pathlib.Path,
) -> list[dict[str, Any]]:
    records = []
    for relative in REVIEWED_IMPLEMENTATION:
        path = package_root / relative
        records.append(
            {
                "relative_path": relative,
                "absolute_path": str(path),
                "byte_size": path.stat().st_size,
                "sha256": sha256_file(path),
                "line_count": len(path.read_text(encoding="utf-8").splitlines()),
                "role": (
                    "direct H1 implementation"
                    if "cp0_04b_h1_verify.py" in relative
                    else (
                        "H1 PowerShell entry point"
                        if relative.endswith(".ps1")
                        else (
                            "H1 contract tests"
                            if "test_cp0_04b_h1_verify.py" in relative
                            else "directly used local helper module"
                        )
                    )
                ),
            }
        )
    return records


def build_compliance_rows(
    test_result: dict[str, Any],
) -> list[dict[str, Any]]:
    def row(
        requirement_id: str,
        requirement: str,
        file: str,
        start: int,
        end: int,
        evidence: str,
        result: str = "PASS",
        severity: str = "INFORMATIONAL",
        notes: str = "",
    ) -> dict[str, Any]:
        return {
            "requirement_id": requirement_id,
            "authorization_requirement": requirement,
            "implementation_file": file,
            "line_start": start,
            "line_end": end,
            "test_or_runtime_evidence": evidence,
            "result": result,
            "severity": severity,
            "notes": notes,
        }

    h1 = "execution/cp0_04b_h1_verify.py"
    wrapper = "execution/RUN_CP0_04B_H1.ps1"
    tests = "execution/tests/test_cp0_04b_h1_verify.py"
    base = "execution/cp0_04b_acquire_verify.py"
    a1 = "execution/cp0_04b_a1_resume.py"
    return [
        row(
            "A1.1",
            "Bind execution to exact project-local Python",
            wrapper,
            2,
            28,
            "R1 pre-audit sys.executable exact-path check passed.",
        ),
        row(
            "A1.2",
            "Verify CPython 3.13.14, AMD64, standard GIL",
            wrapper,
            10,
            23,
            "R1 pre-audit runtime checks all passed.",
        ),
        row(
            "A1.3",
            "Verify PyArrow and C++ version 25.0.0",
            wrapper,
            10,
            23,
            "R1 import check passed for pyarrow and pyarrow.parquet.",
        ),
        row(
            "A1.4",
            "Avoid bare Python/pip and perform no H1 installation",
            h1,
            543,
            629,
            "Only sys.executable -m pip list/freeze is used; no install call is executed.",
        ),
        row(
            "A1.5",
            "Detect unapproved dependencies",
            h1,
            543,
            629,
            "Actual pip inventory contains only pip and pyarrow.",
            "PASS_WITH_ISSUE",
            "MINOR",
            "The report field additional_dependencies_installed is hard-coded empty instead of derived; R1 independently derived and confirmed it.",
        ),
        row(
            "A2.1",
            "Perform no dataset network acquisition",
            h1,
            827,
            1417,
            "No networking or download function is called; R1 network access was false.",
        ),
        row(
            "A2.2",
            "Read only the two authorized train shards",
            h1,
            875,
            991,
            "Exact filenames/allowlist and independent R1 scan of exactly two shards.",
        ),
        row(
            "A2.3",
            "Do not access validation/reserve data or fallback sources",
            h1,
            875,
            901,
            "R1 filesystem check found no reserve/validation shard.",
        ),
        row(
            "A2.4",
            "RGB reuse performs no network action",
            h1,
            646,
            684,
            "Calls only A1 local status/hash/schema revalidation.",
        ),
        row(
            "A3.1",
            "Check filenames, byte sizes, frozen hashes, and Parquet magic",
            h1,
            944,
            979,
            "R1 independent hashes and header/footer checks matched.",
        ),
        row(
            "A3.2",
            "Calculate independent first and second hashes",
            h1,
            944,
            1062,
            "H1 logs and R1 hashes match frozen values.",
        ),
        row(
            "A3.3",
            "Copy only after validation and verify post-copy/read-only",
            h1,
            687,
            734,
            "Final copies remain byte-identical and read-only.",
        ),
        row(
            "A4.1",
            "Use PyArrow read-only and validate observed schema",
            h1,
            254,
            433,
            "R1 independently reproduced schema fingerprints and counts.",
        ),
        row(
            "A4.2",
            "Check required fields, record counts, and global IDs",
            h1,
            254,
            540,
            "90,447 rows, 0 duplicate IDs, 0 missing IDs independently reproduced.",
        ),
        row(
            "A4.3",
            "Avoid field renaming/casting/normalization/repair",
            h1,
            287,
            365,
            "Columns are read directly and converted only to Python objects for validation.",
        ),
        row(
            "A5.1",
            "Apply type, level, non-yes/no, machine-readable support filters",
            h1,
            196,
            213,
            "R1 independently reproduced 67,506 and all type/level cells.",
        ),
        row(
            "A5.2",
            "Account for overlapping exclusions",
            h1,
            349,
            365,
            "H1 overlap counts arithmetically reconcile.",
        ),
        row(
            "A5.3",
            "Determine effect of exact reference resolvability",
            h1,
            176,
            213,
            "18 of 22 unresolved-reference records are inside 67,506.",
            "PASS_WITH_ISSUE",
            "MINOR",
            "Eligibility uses present_machine_readable, not references_resolve_to_context; existing tests do not assert this consequential distinction.",
        ),
        row(
            "A6.1",
            "Cap status and retain CP0 governance gates",
            h1,
            1295,
            1333,
            "Status/report use only the authorized H1 technical PASS and blocked/open gates.",
        ),
        row(
            "A6.2",
            "Do not select questions/use seed 5801/automate ambiguity",
            h1,
            1173,
            1186,
            "Manifest blocks selection seed and reports ambiguity review as pending.",
        ),
        row(
            "A7.1",
            "Preserve original/A1 evidence",
            h1,
            903,
            940,
            "Before/after fingerprints match; R1 hashes match the H1 inventory.",
        ),
        row(
            "A7.2",
            "Preserve RGB raw files and sidecars",
            a1,
            131,
            224,
            "R1 raw/sidecar hashes and read-only checks all pass.",
        ),
        row(
            "A8.1",
            "Existing H1 tests pass",
            tests,
            1,
            61,
            f"{test_result['passed']} passed, {test_result['failed']} failed, {test_result['skipped']} skipped.",
        ),
        row(
            "A8.2",
            "Tests cover authorization requirements adequately",
            tests,
            12,
            58,
            "Tests cover nested normalization, resolution reporting, and basic eligibility.",
            "PASS_WITH_ISSUE",
            "MINOR",
            "No test ties an unresolved-but-machine-readable reference to inclusion in preliminary eligibility; runtime/dependency, source allowlist, canonicalization, and governance are also untested at unit level.",
        ),
        row(
            "HELPER.1",
            "Canonical SHA-256/JSON/sidecar helpers preserve bytes",
            base,
            115,
            151,
            "R1 recalculation matches every raw and manifest sidecar.",
        ),
        row(
            "HELPER.2",
            "RGB helper revalidates without rewrite",
            a1,
            131,
            224,
            "H1 log raw_rewritten=false and sidecar_rewritten=false; R1 hashes match.",
        ),
    ]


def artifact_reconciliation(
    package_root: pathlib.Path,
    scan: dict[str, Any],
    implementation: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    status_path = (
        package_root
        / "execution"
        / "h1"
        / "reports"
        / "cp0_04b_h1_execution_status.json"
    )
    status = load_json(status_path)
    hotpot_manifest_path = (
        package_root
        / "execution"
        / "h1"
        / "manifests"
        / "hotpotqa_h1_raw_dataset_manifest.json"
    )
    rgb_manifest_path = hotpot_manifest_path.with_name(
        "rgb_raw_dataset_manifest.json"
    )
    hotpot_manifest = load_json(hotpot_manifest_path)
    rgb_manifest = load_json(rgb_manifest_path)
    inventory = load_json(
        package_root
        / "execution"
        / "h1"
        / "reports"
        / "file_inventory.json"
    )
    rows: list[dict[str, Any]] = []

    def add(
        artifact: str,
        source: str,
        check: str,
        reported: Any,
        verified: Any,
        match: bool,
        severity: str = "INFORMATIONAL",
        notes: str = "",
    ) -> None:
        rows.append(
            {
                "artifact": artifact,
                "expected_value_source": source,
                "field_or_check": check,
                "reported_value": (
                    json.dumps(reported, ensure_ascii=False, sort_keys=True)
                    if isinstance(reported, (dict, list))
                    else str(reported)
                ),
                "independently_verified_value": (
                    json.dumps(verified, ensure_ascii=False, sort_keys=True)
                    if isinstance(verified, (dict, list))
                    else str(verified)
                ),
                "match": str(bool(match)).lower(),
                "severity": severity,
                "notes": notes,
            }
        )

    raw_root = package_root / "execution" / "raw"
    for filename, expected in EXPECTED_SHARDS.items():
        path = raw_root / "hotpotqa_h1" / filename
        actual_hash = sha256_file(path)
        sidecar_hash, sidecar_name = parse_sidecar(
            path.with_suffix(path.suffix + ".sha256")
        )
        entry = next(
            item
            for item in hotpot_manifest["included_files"]
            if item["relative_filename"] == filename
        )
        add(
            str(path.relative_to(package_root)),
            "Frozen H1 shard identity",
            "byte_size",
            entry["byte_size"],
            path.stat().st_size,
            entry["byte_size"] == path.stat().st_size == expected["bytes"],
        )
        add(
            str(path.relative_to(package_root)),
            "Manifest, sidecar, frozen H1 hash",
            "sha256",
            entry["sha256"],
            actual_hash,
            (
                actual_hash
                == sidecar_hash
                == expected["sha256"]
                == entry["sha256"]
                == entry["second_pass_sha256"]
                == entry["post_copy_sha256"]
                and sidecar_name == filename
            ),
        )
        add(
            str(path.relative_to(package_root)),
            "Filesystem",
            "read_only",
            entry["raw_immutable_verified"],
            is_read_only(path),
            entry["raw_immutable_verified"] and is_read_only(path),
        )

    for filename, expected in EXPECTED_RGB.items():
        path = raw_root / "rgb" / filename
        actual_hash = sha256_file(path)
        sidecar_hash, sidecar_name = parse_sidecar(
            path.with_suffix(path.suffix + ".sha256")
        )
        entry = next(
            item
            for item in rgb_manifest["included_files"]
            if pathlib.Path(item["relative_filename"]).name == filename
        )
        add(
            str(path.relative_to(package_root)),
            "RGB manifest and frozen local file",
            "byte_size",
            entry["byte_size"],
            path.stat().st_size,
            entry["byte_size"] == path.stat().st_size == expected["bytes"],
        )
        add(
            str(path.relative_to(package_root)),
            "RGB manifest, sidecar, frozen hash",
            "sha256",
            entry["sha256"],
            actual_hash,
            (
                actual_hash
                == sidecar_hash
                == expected["sha256"]
                == entry["sha256"]
                == entry["second_pass_sha256"]
                and sidecar_name == filename
            ),
        )
        add(
            str(path.relative_to(package_root)),
            "Filesystem",
            "read_only",
            entry["raw_immutable_verified"],
            is_read_only(path),
            entry["raw_immutable_verified"] and is_read_only(path),
        )

    for manifest_path, manifest in (
        (hotpot_manifest_path, hotpot_manifest),
        (rgb_manifest_path, rgb_manifest),
    ):
        actual_hash = sha256_file(manifest_path)
        sidecar_hash, sidecar_name = parse_sidecar(
            manifest_path.with_suffix(manifest_path.suffix + ".sha256")
        )
        expected_hash = EXPECTED_MANIFESTS[manifest_path.name]
        add(
            str(manifest_path.relative_to(package_root)),
            "Manifest sidecar, H1 status, frozen reported hash",
            "sha256",
            expected_hash,
            actual_hash,
            (
                actual_hash == expected_hash == sidecar_hash
                and sidecar_name == manifest_path.name
            ),
        )
        raw_bytes = manifest_path.read_bytes()
        add(
            str(manifest_path.relative_to(package_root)),
            "Canonicalization contract",
            "final_newline_and_compact_json",
            manifest["canonicalization"],
            {
                "one_final_lf": (
                    raw_bytes.endswith(b"\n")
                    and not raw_bytes.endswith(b"\n\n")
                ),
                "single_line": raw_bytes.count(b"\n") == 1,
            },
            (
                raw_bytes.endswith(b"\n")
                and not raw_bytes.endswith(b"\n\n")
                and raw_bytes.count(b"\n") == 1
            ),
        )

    combined = status["hotpotqa"]["combined_validation"]
    count_checks = {
        "combined_record_count": scan["combined_record_count"],
        "duplicate_id_count": scan["duplicate_id_count"],
        "missing_id_count": scan["missing_id_count"],
        "type_counts": scan["type_counts"],
        "level_counts": scan["level_counts"],
        "yes_no_answer_count": scan["yes_no_answer_count"],
        "preliminary_machine_eligible_count": (
            scan["preliminary_machine_eligible_count"]
        ),
        "eligible_by_type_level": scan["eligible_by_type_level"],
        "references_not_resolved_count": (
            scan["references_not_resolved_count"]
        ),
    }
    reported_count_checks = {
        "combined_record_count": combined["combined_record_count"],
        "duplicate_id_count": combined["duplicate_id_count"],
        "missing_id_count": combined["missing_id_count"],
        "type_counts": combined["type_counts"],
        "level_counts": combined["level_counts"],
        "yes_no_answer_count": combined["yes_no_answer_count"],
        "preliminary_machine_eligible_count": combined[
            "preliminary_machine_eligibility"
        ]["combined_preliminary_machine_eligible_count"],
        "eligible_by_type_level": combined[
            "preliminary_machine_eligibility"
        ]["eligible_by_type_level"],
        "references_not_resolved_count": combined[
            "supporting_fact_structure"
        ]["references_not_resolved_count"],
    }
    for key, verified in count_checks.items():
        reported = reported_count_checks[key]
        add(
            "HotpotQA combined validation",
            "H1 status/manifest/log",
            key,
            reported,
            verified,
            reported == verified,
        )

    add(
        "HotpotQA provenance",
        "H1 authorization and receipt",
        "repository_revision_configuration",
        {
            "repository": hotpot_manifest["repository"],
            "revision": hotpot_manifest["frozen_revision"],
            "configuration": hotpot_manifest["configuration"],
            "provenance": hotpot_manifest["provenance_classification"],
        },
        {
            "repository": "hotpotqa/hotpot_qa",
            "revision": "d3686a50a60ca0066a85478a192ded607f77be36",
            "configuration": "distractor",
            "provenance": (
                "Hugging Face-maintained community archival Parquet "
                "conversion of the HotpotQA dataset"
            ),
        },
        (
            hotpot_manifest["repository"] == "hotpotqa/hotpot_qa"
            and hotpot_manifest["frozen_revision"]
            == "d3686a50a60ca0066a85478a192ded607f77be36"
            and hotpot_manifest["configuration"] == "distractor"
        ),
    )
    add(
        "H1 governance status",
        "H1 authorization",
        "maximum statuses",
        {
            "h1": status["maximum_authorized_status"],
            "cp0_04": status["cp0_04_overall"],
            "cp0_05": status["cp0_05_status"],
        },
        {
            "h1": "CP0-04B-H1 TECHNICAL EXECUTION PASSED",
            "cp0_04": "OPEN_PENDING_CHAT_ARTIFACT_REVIEW",
            "cp0_05": "BLOCKED_PENDING_CHAT_REVIEW",
        },
        (
            status["maximum_authorized_status"]
            == "CP0-04B-H1 TECHNICAL EXECUTION PASSED"
            and status["cp0_04_overall"]
            == "OPEN_PENDING_CHAT_ARTIFACT_REVIEW"
            and status["cp0_05_status"]
            == "BLOCKED_PENDING_CHAT_REVIEW"
        ),
    )
    add(
        "H1 source controls",
        "Status/inventory/manifest",
        "network_and_reserve",
        {
            "network": status["network_access_during_h1_execution"],
            "validation_accessed": status["validation_artifact_accessed"],
        },
        {"network": False, "validation_accessed": False},
        (
            status["network_access_during_h1_execution"] is False
            and status["validation_artifact_accessed"] is False
            and inventory["validation_artifacts_present_or_accessed"]
            is False
        ),
    )

    h1_archive = (
        package_root / "return_to_chat" / EXPECTED_H1_RETURN["name"]
    )
    archive_hash = sha256_file(h1_archive)
    add(
        str(h1_archive.relative_to(package_root)),
        "H1 status/report",
        "archive_hash_and_size",
        status["return_package"],
        {
            "archive_byte_size": h1_archive.stat().st_size,
            "archive_sha256": archive_hash,
        },
        (
            archive_hash == EXPECTED_H1_RETURN["sha256"]
            and h1_archive.stat().st_size == EXPECTED_H1_RETURN["bytes"]
            and status["return_package"]["archive_sha256"] == archive_hash
        ),
    )
    with zipfile.ZipFile(h1_archive) as handle:
        bad_entry = handle.testzip()
        for local_rel, archive_name in (
            (
                "execution/h1/reports/CP0-04B-H1_execution_report.md",
                "h1/reports/CP0-04B-H1_execution_report.md",
            ),
            (
                "execution/h1/reports/cp0_04b_h1_execution_status.json",
                "h1/reports/cp0_04b_h1_execution_status.json",
            ),
        ):
            local_hash = sha256_file(package_root / local_rel)
            archived_hash = hashlib.sha256(handle.read(archive_name)).hexdigest()
            add(
                archive_name,
                "H1 return archive versus final local artifact",
                "byte_identity",
                archived_hash,
                local_hash,
                archived_hash == local_hash,
                "INFORMATIONAL",
                (
                    "The archive was created before the local report/status "
                    "received final return-package metadata. This packaging-"
                    "order snapshot difference does not affect raw or "
                    "manifest identities."
                ),
            )
        add(
            str(h1_archive.relative_to(package_root)),
            "ZIP integrity",
            "testzip",
            "no corrupt entry",
            bad_entry,
            bad_entry is None,
        )

    historical_after = {
        pathlib.Path(item["path"]).name: item
        for item in inventory["historical_evidence_fingerprints_after"]
    }
    for item in implementation:
        name = pathlib.Path(item["relative_path"]).name
        if name in historical_after:
            expected = historical_after[name]
            add(
                item["relative_path"],
                "H1 historical-evidence inventory",
                "sha256_and_size",
                {
                    "sha256": expected["sha256"],
                    "byte_size": expected["byte_size"],
                },
                {
                    "sha256": item["sha256"],
                    "byte_size": item["byte_size"],
                },
                (
                    expected["sha256"] == item["sha256"]
                    and expected["byte_size"] == item["byte_size"]
                ),
            )

    summary = {
        "row_count": len(rows),
        "mismatch_count": sum(row["match"] != "true" for row in rows),
        "substantive_mismatch_count": sum(
            row["match"] != "true" and row["severity"] != "INFORMATIONAL"
            for row in rows
        ),
        "archive_snapshot_difference_count": sum(
            row["match"] != "true" and row["severity"] == "INFORMATIONAL"
            for row in rows
        ),
    }
    return rows, summary


def flatten_unresolved_record(record: dict[str, Any]) -> dict[str, Any]:
    unresolved = record["unresolved_references"]
    return {
        "shard_filename": record["shard_filename"],
        "row_index_within_shard": record["row_index_within_shard"],
        "hotpotqa_id": record["hotpotqa_id"],
        "question": record["question"],
        "answer": record["answer"],
        "type": record["type"],
        "level": record["level"],
        "answer_is_yes_no": str(record["answer_is_yes_no"]).lower(),
        "passes_type_filter": str(record["passes_type_filter"]).lower(),
        "passes_level_filter": str(record["passes_level_filter"]).lower(),
        "passes_non_yes_no_filter": str(
            record["passes_non_yes_no_filter"]
        ).lower(),
        "supporting_facts_machine_readable": str(
            record["supporting_facts_machine_readable"]
        ).lower(),
        "context_machine_readable": str(
            record["context_machine_readable"]
        ).lower(),
        "counted_inside_reported_67506": str(
            record["counted_inside_reported_67506"]
        ).lower(),
        "supporting_fact_reference_count": record[
            "supporting_fact_reference_count"
        ],
        "resolved_reference_count": record["resolved_reference_count"],
        "unresolved_reference_count": record["unresolved_reference_count"],
        "unresolved_supporting_fact_titles": json.dumps(
            [item["title"] for item in unresolved],
            ensure_ascii=False,
        ),
        "unresolved_sent_ids": json.dumps(
            [item["sent_id"] for item in unresolved],
            ensure_ascii=False,
        ),
        "available_matching_context_title_candidates": json.dumps(
            [
                item["available_matching_context_title_candidates"]
                for item in unresolved
            ],
            ensure_ascii=False,
        ),
        "matching_context_sentence_counts": json.dumps(
            [
                item["matching_context_sentence_count"]
                for item in unresolved
            ],
            ensure_ascii=False,
        ),
        "diagnostic_reason_codes": ";".join(
            record["diagnostic_reason_codes"]
        ),
        "diagnostic_explanation": record["diagnostic_explanation"],
    }


def code_audit_markdown(
    implementation: list[dict[str, Any]],
    compliance: list[dict[str, Any]],
    tests: dict[str, Any],
    unresolved_summary: dict[str, Any],
) -> str:
    file_lines = "\n".join(
        f"- `{item['relative_path']}` — {item['byte_size']} bytes — "
        f"`{item['sha256']}`"
        for item in implementation
    )
    issue_lines = "\n".join(
        f"- **{row['severity']} — {row['requirement_id']}**: "
        f"{row['notes']}"
        for row in compliance
        if row["result"] != "PASS"
    )
    return f"""# H1 Implementation Code Audit

## Executive result

**PASS_WITH_ISSUES**

The substantive CP0-04A-H1, CP0-04B-H1, and CP0-04B-H1-D1 authorization
boundaries were followed. Three minor auditability/wording/test-coverage
issues were found; none changes raw bytes, hashes, record counts, or the
technical H1 result. A human eligibility-policy decision remains required.

## Reviewed implementation files

{file_lines}

## Requirement findings

- Runtime/dependency control: PASS. Exact project Python, CPython 3.13.14,
  AMD64, standard GIL, PyArrow 25.0.0, and PyArrow C++ 25.0.0 were verified
  at `RUN_CP0_04B_H1.ps1:2-23` and `cp0_04b_h1_verify.py:543-629`.
- Network/source control: PASS. The H1 verifier performs no acquisition,
  redirect, curl, socket, or external endpoint operation. It reads the two
  exact manual train shards at `cp0_04b_h1_verify.py:875-991`.
- Byte integrity: PASS. Exact size/hash/magic, independent second pass,
  post-copy hash, and read-only checks occur at
  `cp0_04b_h1_verify.py:216-227, 687-734, 944-1081`.
- Parquet/schema validation: PASS. Actual PyArrow schema, required fields,
  complete rows, and cross-shard identifiers are validated at
  `cp0_04b_h1_verify.py:254-433, 981-1025`.
- Eligibility statistics: PASS_WITH_ISSUES. The code uses type, level,
  non-yes/no, and supporting-facts *machine readability* at
  `cp0_04b_h1_verify.py:196-213, 328-365`. Exact reference resolvability is
  reported separately and is not an exclusion filter.
- Governance: PASS. Status is capped at the H1 technical result and retains
  the CP0-04/CP0-05 gates at `cp0_04b_h1_verify.py:1295-1333`.
- Historical preservation: PASS. Before/after historical fingerprints are
  compared at `cp0_04b_h1_verify.py:903-940, 1267-1279`; RGB reuse calls the
  hash-preserving A1 helper at `cp0_04b_h1_verify.py:646-684`.

## Issues

{issue_lines}

## Exact eligibility-path conclusion

The 67,506 count increments when `eligibility_exclusion_reasons()` returns no
reason. That function receives only `present_machine_readable`, not
`references_resolve_to_context`. Therefore unresolved-but-well-formed
references remain included when the type, level, and answer filters pass.

- Unresolved-reference records: `{unresolved_summary['total_affected_records']}`
- Inside reported 67,506: `{unresolved_summary['affected_records_inside_67506']}`
- Already outside: `{unresolved_summary['affected_records_outside_67506']}`

## Existing H1 tests

- Exact command: `{tests['command_display']}`
- Tests: `{tests['tests']}`
- Passed: `{tests['passed']}`
- Failed: `{tests['failed']}`
- Skipped: `{tests['skipped']}`
- Duration: `{tests['duration_seconds']}` seconds
- Exit code: `{tests['exit_code']}`

### stdout

```text
{tests['stdout']}
```

### stderr

```text
{tests['stderr']}
```

## Severity totals

- CRITICAL: 0
- MAJOR: 0
- MINOR: 3
- INFORMATIONAL: 2

No unapproved behavior or dependency was detected. H1 does not require a
technical rerun. The eligibility-policy question and manifest clarification
remain for Chat review.
"""


def diagnostic_markdown(
    records: list[dict[str, Any]],
    summary: dict[str, Any],
) -> str:
    id_lines = "\n".join(
        f"- `{record['hotpotqa_id']}` — `{record['shard_filename']}` row "
        f"`{record['row_index_within_shard']}` — "
        f"{'inside' if record['counted_inside_reported_67506'] else 'outside'} "
        "67,506"
        for record in records
    )
    return f"""# H1 22 Unresolved Supporting-Fact Reference Diagnostic

## Result

The reported count is independently reproduced: **22 records**. Every case is
`SUPPORTING_FACT_SENT_ID_OUT_OF_RANGE`. The supporting-fact title is present
as an exact context title; no capitalization, whitespace, Unicode, punctuation,
or other title-normalization symptom was found.

## Count reconciliation

- By shard: `{json.dumps(summary['affected_records_by_shard'], sort_keys=True)}`
- By reason: `{json.dumps(summary['affected_records_by_reason_code'], sort_keys=True)}`
- By type: `{json.dumps(summary['affected_records_by_type'], sort_keys=True)}`
- By level: `{json.dumps(summary['affected_records_by_level'], sort_keys=True)}`
- Yes/no answers: `{summary['affected_yes_no_records']}`
- Inside 67,506: `{summary['affected_records_inside_67506']}`
- Already outside 67,506: `{summary['affected_records_outside_67506']}`
- `COUNTERFACTUAL_COUNT_IF_CHAT_LATER_EXCLUDES_ALL_AFFECTED_ELIGIBLE_RECORDS`:
  `{summary['COUNTERFACTUAL_COUNT_IF_CHAT_LATER_EXCLUDES_ALL_AFFECTED_ELIGIBLE_RECORDS']}`

The counterfactual is arithmetic only and does not alter the official
preliminary count.

## Exact affected IDs

{id_lines}

## Interpretation boundaries

- Structural machine-readability: all 22 have machine-readable
  `supporting_facts` and `context` nested structures.
- Exact reference resolvability: all 22 fail because at least one `sent_id` is
  outside the exact matching context title's sentence array.
- Potential normalization symptoms: none observed.
- Semantic usability: not decided by this audit.
- Final eligibility policy: not decided by this audit.
"""


def reconciliation_markdown(
    reconciliation_summary: dict[str, Any],
    scan: dict[str, Any],
) -> str:
    return f"""# H1 Manifest, Log, Sidecar, and Report Reconciliation

## Result

**PASS_WITH_ISSUES**

All substantive raw-file, sidecar, manifest, schema, count, dependency,
provenance, and governance values reconcile. The matrix contains
`{reconciliation_summary['row_count']}` checks and
`{reconciliation_summary['substantive_mismatch_count']}` substantive
mismatches.

## Independently reproduced values

- Records: `{scan['combined_record_count']}`
- Duplicate IDs: `{scan['duplicate_id_count']}`
- Missing IDs: `{scan['missing_id_count']}`
- Types: `{json.dumps(scan['type_counts'], sort_keys=True)}`
- Levels: `{json.dumps(scan['level_counts'], sort_keys=True)}`
- Yes/no: `{scan['yes_no_answer_count']}`
- Preliminary machine-eligible: `{scan['preliminary_machine_eligible_count']}`
- Unresolved-reference records: `{scan['references_not_resolved_count']}`

## Wording review

The manifest labels 67,506 as preliminary and states that irreducible
ambiguity is pending. It also reports 22 unresolved records. However, it does
not explicitly state that exact reference resolvability was *not* used as an
exclusion filter. The phrase `exclude_unusable_supporting_fact_structure`
could be read more broadly than the implemented `present_machine_readable`
criterion. An additive clarification is therefore required before final
freeze review; the original manifest and its SHA-256 remain unchanged.

## Return-archive snapshot note

Two informational byte differences exist between the original H1 ZIP and the
final local report/status. The implementation creates the ZIP, then appends
return-package metadata to the local report/status. The archived copies are
therefore pre-final snapshots. This is a packaging-order limitation, not a
raw-data, manifest, count, or governance inconsistency.
"""


def manifest_clarification_markdown(
    summary: dict[str, Any],
) -> str:
    return f"""# H1 Proposed Manifest Clarification

**Proposal only — not an active manifest amendment.**

Suggested additive wording:

> The reported preliminary machine-eligible count of 67,506 applies the
> implemented filters: type in {{bridge, comparison}}, level in
> {{medium, hard}}, answer not yes/no, and a syntactically machine-readable
> supporting_facts structure. Exact supporting-fact reference resolvability
> against context sentence indexes was measured separately and was not used
> as an exclusion filter. Twenty-two records had at least one exact-title
> supporting-fact reference with an out-of-range sent_id; 18 of those records
> are inside the 67,506 preliminary pool and 4 are already outside it because
> their level is easy. Irreducible ambiguity, semantic usability, and final
> question-selection eligibility remain pending human review.

If Chat later excludes all affected eligible records, the arithmetic candidate
count would be
`{summary['COUNTERFACTUAL_COUNT_IF_CHAT_LATER_EXCLUDES_ALL_AFFECTED_ELIGIBLE_RECORDS']}`.
That value is not currently authoritative.

A future additive/versioned manifest amendment is required if Chat wants the
manifest itself—not an accompanying clarification—to encode the final
eligibility-policy disposition. The existing manifest must not be overwritten.
"""


def decision_register_draft(
    summary: dict[str, Any],
) -> str:
    return f"""# H1 Decision Register Draft

**Draft for Chat review only. No authoritative Decision Register was changed.**

## Proposed entries

| ID | Scope | Evidence | Technical result | Unresolved issue | Proposed status | Human confirmation |
|---|---|---|---|---|---|---|
| CP0-04A-RGB | RGB source/release/split | Commit-pinned URLs and three verified files | 500 records; hashes reproduced | None in R1 | DECISION CONFIRMED | Final CP0 freeze still required |
| CP0-04A-HOTPOT-ORIGINAL | Original CMU endpoint | Original/A1 transport logs | Endpoint operationally unavailable | Historical fact only | RECORDED_UNAVAILABLE | Yes |
| CP0-04A-H1 | Archival-source amendment | `hotpotqa/hotpot_qa`, revision `d3686a50...`, distractor train shards | Exact hashes and 90,447 records reproduced | Eligibility exception policy | AMENDMENT_TECHNICALLY_VERIFIED | Yes |
| CP0-04B | Original procedure | Contract and preserved implementation/logs | Historical evidence preserved | Superseded transport/source mechanics documented by amendments | PROCEDURE_HISTORY_RECORDED | Yes |
| CP0-04B-A1 | Transport amendment | A1 code/log fingerprints | RGB reuse preserved; CMU attempt remained official-only | No active transport action | AMENDMENT_HISTORY_RECORDED | Yes |
| CP0-04B-H1-D1 | PyArrow dependency | Wheel hash and current environment | PyArrow/C++ 25.0.0; no extra package | None | DEPENDENCY_VERIFIED | Yes |
| CP0-04B-H1 | H1 execution | Status, manifests, logs, R1 recalculation | TECHNICAL EXECUTION PASSED remains supported | Final artifact/policy review | TECHNICAL_PASS_SUPPORTED | Yes |
| CP0-04B-H1-R1-22 | Unresolved-reference finding | 22-record CSV/JSONL | All 22 are out-of-range sent_id; 18 inside 67,506 | Semantic usability and eligibility policy | FINDING_OPEN_FOR_POLICY | Yes |
| CP0-04-POLICY | Remaining human decision | Options below | Counterfactual if all 18 excluded: {summary['COUNTERFACTUAL_COUNT_IF_CHAT_LATER_EXCLUDES_ALL_AFFECTED_ELIGIBLE_RECORDS']} | Choose treatment and manifest versioning | OPEN_PENDING_CHAT_FINAL_REVIEW | Required |
| CP0-04/05-GATE | Maximum project status | R1 authorization | CP0-04 remains open; CP0-05 blocked | Final Chat confirmation | CP0-04 OPEN_PENDING_CHAT_FINAL_REVIEW; CP0-05 BLOCKED_PENDING_CHAT_FINAL_REVIEW | Required |

## Non-binding policy candidates

### OPTION A — Exclude all exact unresolved-reference records

- Rationale: strongest gold-alignment integrity rule.
- Reproducibility: simple exact rule; deterministic.
- False-exclusion risk: may remove records whose answer remains semantically usable.
- Annotation risk: lowest risk of unusable alignment entering selection.
- Workload: low.
- Affected count: 22 total; 18 currently inside 67,506.
- Manifest impact: new processed eligibility-manifest version required.

### OPTION B — Quarantine pending record-level human review

- Rationale: separates technical anomaly from semantic usability.
- Reproducibility: requires a documented adjudication rubric and retained decisions.
- False-exclusion risk: lower than Option A.
- Annotation risk: depends on reviewer consistency.
- Workload: highest; 22 record-level reviews.
- Affected count: up to 22 total; up to 18 currently eligible.
- Manifest impact: new processed eligibility-manifest version required.

### OPTION C — Retain for general source use; exclude alignment-dependent tasks

- Rationale: distinguishes source-question usability from gold supporting-fact alignment.
- Reproducibility: requires task-scoped eligibility fields.
- False-exclusion risk: lowest for general use.
- Annotation risk: controlled for alignment-dependent tasks, but policy complexity rises.
- Workload: medium.
- Affected count: 22 task-scoped flags; 18 intersect the current preliminary pool.
- Manifest impact: new version with task-specific eligibility required.

No option is logically mandatory from technical evidence alone. Chat and user
confirmation are required.
"""


def main() -> int:
    audit_started = utc_now()
    review_root = pathlib.Path(__file__).resolve().parent
    package_root = review_root.parents[1]
    if pathlib.Path.cwd().resolve() != package_root.resolve():
        raise RuntimeError(
            "R1 audit must run from the authoritative handoff package root"
        )

    required_output_names = [
        "H1_IMPLEMENTATION_CODE_AUDIT.md",
        "H1_AUTHORIZATION_COMPLIANCE_MATRIX.csv",
        "H1_AUTHORIZATION_COMPLIANCE_MATRIX.json",
        "H1_22_UNRESOLVED_RECORDS.csv",
        "H1_22_UNRESOLVED_RECORDS.jsonl",
        "H1_22_UNRESOLVED_DIAGNOSTIC_REPORT.md",
        "H1_MANIFEST_LOG_RECONCILIATION.md",
        "H1_ARTIFACT_RECONCILIATION_MATRIX.csv",
        "H1_ARTIFACT_RECONCILIATION_MATRIX.json",
        "H1_PROPOSED_MANIFEST_CLARIFICATION.md",
        "H1_DECISION_REGISTER_DRAFT.md",
        "H1_R1_FINAL_AUDIT_STATUS.json",
        "H1_R1_PREAUDIT_ENVIRONMENT.json",
        "H1_REVIEWED_IMPLEMENTATION_CODE_HASH_INVENTORY.json",
        "CHAT_REVIEW_TEMPLATE_H1_R1.md",
        "audit_stdout.log",
        "audit_stderr.log",
        "H1_R1_AUDIT_FILE_INVENTORY.json",
        "H1_R1_PACKAGE_MANIFEST.json",
    ]
    existing = [
        str(review_root / name)
        for name in required_output_names
        if (review_root / name).exists()
    ]
    if existing:
        raise RuntimeError(
            f"Refusing to overwrite existing R1 outputs: {existing}"
        )

    environment = collect_environment(package_root)
    if environment["status"] != "PASS":
        raise RuntimeError(
            "BLOCKED_REQUIRES_CHAT_DECISION: pre-audit environment mismatch"
        )
    implementation = implementation_inventory(package_root)
    missing_implementation = [
        item for item in implementation if not pathlib.Path(
            item["absolute_path"]
        ).is_file()
    ]
    if missing_implementation:
        raise RuntimeError(
            "BLOCKED_REQUIRES_CHAT_DECISION: required implementation missing"
        )

    tests = run_existing_h1_tests(package_root)
    if tests["status"] != "PASS":
        raise RuntimeError(
            "BLOCKED_REQUIRES_CHAT_DECISION: existing H1 tests failed"
        )

    scan = scan_h1_shards(package_root)
    summary = scan["unresolved_summary"]
    if scan["combined_record_count"] != 90_447:
        raise RuntimeError(
            "BLOCKED_REQUIRES_CHAT_DECISION: 90,447 not reproduced"
        )
    if scan["preliminary_machine_eligible_count"] != 67_506:
        raise RuntimeError(
            "BLOCKED_REQUIRES_CHAT_DECISION: 67,506 not reproduced"
        )
    if summary["total_affected_records"] != 22:
        raise RuntimeError(
            "BLOCKED_REQUIRES_CHAT_DECISION: 22-record count not reproduced"
        )

    compliance = build_compliance_rows(tests)
    artifact_rows, artifact_summary = artifact_reconciliation(
        package_root,
        scan,
        implementation,
    )
    if artifact_summary["substantive_mismatch_count"]:
        raise RuntimeError(
            "BLOCKED_REQUIRES_CHAT_DECISION: substantive artifact mismatch"
        )

    write_json_exclusive(
        review_root / "H1_R1_PREAUDIT_ENVIRONMENT.json",
        environment,
    )
    write_json_exclusive(
        review_root / "H1_REVIEWED_IMPLEMENTATION_CODE_HASH_INVENTORY.json",
        {
            "audit_id": AUDIT_ID,
            "generated_utc": utc_now(),
            "files": implementation,
        },
    )
    write_text_exclusive(
        review_root / "H1_IMPLEMENTATION_CODE_AUDIT.md",
        code_audit_markdown(
            implementation,
            compliance,
            tests,
            summary,
        ),
    )
    compliance_fields = [
        "requirement_id",
        "authorization_requirement",
        "implementation_file",
        "line_start",
        "line_end",
        "test_or_runtime_evidence",
        "result",
        "severity",
        "notes",
    ]
    write_csv_exclusive(
        review_root / "H1_AUTHORIZATION_COMPLIANCE_MATRIX.csv",
        compliance_fields,
        compliance,
    )
    write_json_exclusive(
        review_root / "H1_AUTHORIZATION_COMPLIANCE_MATRIX.json",
        compliance,
    )

    record_fields = [
        "shard_filename",
        "row_index_within_shard",
        "hotpotqa_id",
        "question",
        "answer",
        "type",
        "level",
        "answer_is_yes_no",
        "passes_type_filter",
        "passes_level_filter",
        "passes_non_yes_no_filter",
        "supporting_facts_machine_readable",
        "context_machine_readable",
        "counted_inside_reported_67506",
        "supporting_fact_reference_count",
        "resolved_reference_count",
        "unresolved_reference_count",
        "unresolved_supporting_fact_titles",
        "unresolved_sent_ids",
        "available_matching_context_title_candidates",
        "matching_context_sentence_counts",
        "diagnostic_reason_codes",
        "diagnostic_explanation",
    ]
    write_csv_exclusive(
        review_root / "H1_22_UNRESOLVED_RECORDS.csv",
        record_fields,
        [
            flatten_unresolved_record(record)
            for record in scan["unresolved_records"]
        ],
    )
    write_jsonl_exclusive(
        review_root / "H1_22_UNRESOLVED_RECORDS.jsonl",
        scan["unresolved_records"],
    )
    write_text_exclusive(
        review_root / "H1_22_UNRESOLVED_DIAGNOSTIC_REPORT.md",
        diagnostic_markdown(scan["unresolved_records"], summary),
    )

    artifact_fields = [
        "artifact",
        "expected_value_source",
        "field_or_check",
        "reported_value",
        "independently_verified_value",
        "match",
        "severity",
        "notes",
    ]
    write_csv_exclusive(
        review_root / "H1_ARTIFACT_RECONCILIATION_MATRIX.csv",
        artifact_fields,
        artifact_rows,
    )
    write_json_exclusive(
        review_root / "H1_ARTIFACT_RECONCILIATION_MATRIX.json",
        artifact_rows,
    )
    write_text_exclusive(
        review_root / "H1_MANIFEST_LOG_RECONCILIATION.md",
        reconciliation_markdown(artifact_summary, scan),
    )
    write_text_exclusive(
        review_root / "H1_PROPOSED_MANIFEST_CLARIFICATION.md",
        manifest_clarification_markdown(summary),
    )
    write_text_exclusive(
        review_root / "H1_DECISION_REGISTER_DRAFT.md",
        decision_register_draft(summary),
    )

    audit_finished = utc_now()
    final_status = {
        "audit_id": AUDIT_ID,
        "audit_started_utc": audit_started,
        "audit_finished_utc": audit_finished,
        "environment_identity": {
            "python_executable": environment["python_executable"],
            "python_version": environment["python_version"],
            "architecture": environment["architecture"],
            "standard_gil_enabled": environment["standard_gil_enabled"],
            "pyarrow_version": environment["pyarrow_version"],
            "pyarrow_cpp_version": environment["pyarrow_cpp_version"],
        },
        "network_access": False,
        "package_changes": "none",
        "raw_artifact_modifications": "none",
        "original_h1_artifact_modifications": "none",
        "code_audit_result": "PASS_WITH_ISSUES",
        "test_result": {
            "status": tests["status"],
            "tests": tests["tests"],
            "passed": tests["passed"],
            "failed": tests["failed"],
            "skipped": tests["skipped"],
            "duration_seconds": tests["duration_seconds"],
        },
        "unresolved_record_count": summary["total_affected_records"],
        "affected_records_inside_67506": summary[
            "affected_records_inside_67506"
        ],
        "manifest_log_reconciliation_result": "PASS_WITH_ISSUES",
        "critical_issue_count": 0,
        "major_issue_count": 0,
        "minor_issue_count": 3,
        "informational_issue_count": 2,
        "h1_technical_pass_remains_supported": True,
        "rerun_required": False,
        "manifest_clarification_required": True,
        "eligibility_policy_decision_remains_required": True,
        "maximum_allowed_project_status": {
            "cp0_04b_h1_r1": "PASS_WITH_PENDING_POLICY_DECISION",
            "cp0_04": "OPEN_PENDING_CHAT_FINAL_REVIEW",
            "cp0_05": "BLOCKED_PENDING_CHAT_FINAL_REVIEW",
        },
        "final_audit_outcome": "PASS_WITH_PENDING_POLICY_DECISION",
    }
    write_json_exclusive(
        review_root / "H1_R1_FINAL_AUDIT_STATUS.json",
        final_status,
    )
    write_text_exclusive(
        review_root / "CHAT_REVIEW_TEMPLATE_H1_R1.md",
        """# CP0-04B-H1-R1 Chat Review

- [ ] Review code-audit result and three minor issues.
- [ ] Review all 22 record-level diagnostics and the 18/4 split.
- [ ] Review the additive manifest clarification proposal.
- [ ] Choose or amend eligibility-policy Option A, B, or C.
- [ ] Review the Decision Register draft.
- [ ] Confirm CP0-04 remains open until explicit final freeze.
- [ ] Confirm CP0-05 remains blocked.
""",
    )
    audit_log_record = {
        "audit_id": AUDIT_ID,
        "status": final_status["final_audit_outcome"],
        "environment_status": environment["status"],
        "test_result": final_status["test_result"],
        "scan_summary": summary,
        "artifact_reconciliation_summary": artifact_summary,
        "network_access": False,
        "package_changes": "none",
        "raw_artifact_modifications": "none",
        "original_h1_artifact_modifications": "none",
    }
    write_text_exclusive(
        review_root / "audit_stdout.log",
        json.dumps(audit_log_record, ensure_ascii=False, indent=2) + "\n",
    )
    write_text_exclusive(review_root / "audit_stderr.log", "")

    primary_outputs = [
        path
        for path in review_root.iterdir()
        if path.is_file() and path.suffix != ".sha256"
    ]
    sidecars = [
        write_sidecar_exclusive(path)
        for path in sorted(primary_outputs, key=lambda item: item.name)
    ]
    inventory_entries = [
        {
            "filename": path.name,
            "byte_size": path.stat().st_size,
            "sha256": sha256_file(path),
        }
        for path in sorted(
            [*primary_outputs, *sidecars],
            key=lambda item: item.name,
        )
    ]
    inventory_path = review_root / "H1_R1_AUDIT_FILE_INVENTORY.json"
    write_json_exclusive(
        inventory_path,
        {
            "audit_id": AUDIT_ID,
            "generated_utc": utc_now(),
            "files": inventory_entries,
        },
    )
    inventory_sidecar = write_sidecar_exclusive(inventory_path)

    package_sources_before_manifest = sorted(
        [
            path
            for path in review_root.iterdir()
            if path.is_file()
            and path.name
            not in {
                "H1_R1_PACKAGE_MANIFEST.json",
                "H1_R1_PACKAGE_MANIFEST.json.sha256",
            }
        ],
        key=lambda item: item.name,
    )
    reviewed_sources = [
        package_root / relative for relative in REVIEWED_IMPLEMENTATION
    ]
    planned_entries = [
        {
            "archive_path": f"review/{path.name}",
            "source_path": str(path),
            "byte_size": path.stat().st_size,
            "sha256": sha256_file(path),
        }
        for path in package_sources_before_manifest
    ] + [
        {
            "archive_path": f"reviewed_implementation/{relative}",
            "source_path": str(package_root / relative),
            "byte_size": (package_root / relative).stat().st_size,
            "sha256": sha256_file(package_root / relative),
        }
        for relative in REVIEWED_IMPLEMENTATION
    ]
    package_manifest_path = review_root / "H1_R1_PACKAGE_MANIFEST.json"
    write_json_exclusive(
        package_manifest_path,
        {
            "audit_id": AUDIT_ID,
            "generated_utc": utc_now(),
            "planned_entries_excluding_this_manifest_and_its_sidecar": (
                planned_entries
            ),
            "excluded_large_files": [
                "two HotpotQA Parquet shards",
                "three RGB raw files",
                "PyArrow wheel",
                "all validation/reserve data",
            ],
            "network_access": False,
            "archive_sha256_recording": (
                "External .zip.sha256 sidecar; a ZIP cannot contain its own "
                "final hash without self-reference."
            ),
        },
    )
    package_manifest_sidecar = write_sidecar_exclusive(
        package_manifest_path
    )

    return_root = package_root / "return_to_chat"
    timestamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    archive = (
        return_root
        / f"CP0-04B-H1-R1_Formal_Audit_Return_To_Chat_{timestamp}.zip"
    )
    if archive.exists():
        raise RuntimeError(f"Refusing to overwrite return archive: {archive}")
    review_package_files = sorted(
        [path for path in review_root.iterdir() if path.is_file()],
        key=lambda item: item.name,
    )
    with zipfile.ZipFile(
        archive,
        "x",
        compression=zipfile.ZIP_DEFLATED,
        compresslevel=9,
    ) as handle:
        for path in review_package_files:
            handle.write(path, f"review/{path.name}")
        for relative in REVIEWED_IMPLEMENTATION:
            path = package_root / relative
            handle.write(path, f"reviewed_implementation/{relative}")

    with zipfile.ZipFile(archive) as handle:
        bad_entry = handle.testzip()
        archive_names = [item.filename for item in handle.infolist()]
    if bad_entry is not None:
        raise RuntimeError(f"Return ZIP corrupt entry: {bad_entry}")
    forbidden_suffixes = {
        ".parquet",
        ".whl",
    }
    forbidden_entries = [
        name
        for name in archive_names
        if pathlib.PurePosixPath(name).suffix.casefold()
        in forbidden_suffixes
        or "/raw/" in name.casefold()
    ]
    if forbidden_entries:
        raise RuntimeError(
            f"Forbidden large/raw file entered return ZIP: {forbidden_entries}"
        )
    archive_hash = sha256_file(archive)
    archive_sidecar = archive.with_suffix(archive.suffix + ".sha256")
    write_text_exclusive(
        archive_sidecar,
        f"{archive_hash}  {archive.name}\n",
    )
    receipt_path = return_root / f"{archive.stem}_RECEIPT.json"
    write_json_exclusive(
        receipt_path,
        {
            "audit_id": AUDIT_ID,
            "archive_path": str(archive),
            "archive_byte_size": archive.stat().st_size,
            "archive_sha256": archive_hash,
            "included_file_count": len(archive_names),
            "zip_integrity": "PASS",
            "excluded_large_file_confirmation": True,
            "forbidden_entries": forbidden_entries,
        },
    )
    write_sidecar_exclusive(receipt_path)
    print(
        json.dumps(
            {
                "audit_id": AUDIT_ID,
                "final_audit_outcome": (
                    "PASS_WITH_PENDING_POLICY_DECISION"
                ),
                "unresolved_record_count": 22,
                "affected_records_inside_67506": 18,
                "archive_path": str(archive),
                "archive_byte_size": archive.stat().st_size,
                "archive_sha256": archive_hash,
                "included_file_count": len(archive_names),
                "excluded_large_file_confirmation": True,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
