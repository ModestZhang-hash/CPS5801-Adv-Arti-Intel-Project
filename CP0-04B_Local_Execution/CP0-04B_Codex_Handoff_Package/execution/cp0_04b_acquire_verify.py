#!/usr/bin/env python3
"""CP0-04B official raw-file acquisition and verification.

Protocol scope:
- RGB: chen700564/RGB at commit dd2d759edec3e085eeb097ed43196e03f07fcefc
  data/en_refine.json, data/en_int.json, data/en_fact.json
- HotpotQA: official hotpot_train_v1.1.json

The script preserves downloaded bytes, computes SHA-256, validates JSON structure,
generates canonical manifests, recomputes all hashes in a second pass, and marks
raw files read-only after successful verification.
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import hashlib
import json
import os
import pathlib
import shutil
import stat
import sys
import time
import urllib.error
import urllib.request
import urllib.parse
from dataclasses import asdict, dataclass
from typing import Any, Iterable, Iterator

PROTOCOL_VERSION = "2.2"
DECISION_ID = "CP0-04"
RGB_COMMIT = "dd2d759edec3e085eeb097ed43196e03f07fcefc"
USER_AGENT = "CP0-04B-dataset-freeze/1.0 (+academic-research)"
BUFFER_SIZE = 1024 * 1024


@dataclass(frozen=True)
class SourceSpec:
    dataset_id: str
    relative_filename: str
    source_split_or_partition: str
    language: str
    license: str
    official_url: str
    repository_commit_or_file_version: str
    format_hint: str


SOURCES: tuple[SourceSpec, ...] = (
    SourceSpec(
        dataset_id="rgb",
        relative_filename="data/en_refine.json",
        source_split_or_partition="refined English robustness source pool",
        language="English",
        license="CC BY-NC-SA 4.0",
        official_url=(
            "https://raw.githubusercontent.com/chen700564/RGB/"
            f"{RGB_COMMIT}/data/en_refine.json"
        ),
        repository_commit_or_file_version=RGB_COMMIT,
        format_hint="auto",
    ),
    SourceSpec(
        dataset_id="rgb",
        relative_filename="data/en_int.json",
        source_split_or_partition="English information-integration source pool",
        language="English",
        license="CC BY-NC-SA 4.0",
        official_url=(
            "https://raw.githubusercontent.com/chen700564/RGB/"
            f"{RGB_COMMIT}/data/en_int.json"
        ),
        repository_commit_or_file_version=RGB_COMMIT,
        format_hint="auto",
    ),
    SourceSpec(
        dataset_id="rgb",
        relative_filename="data/en_fact.json",
        source_split_or_partition="English counterfactual/conflict source pool",
        language="English",
        license="CC BY-NC-SA 4.0",
        official_url=(
            "https://raw.githubusercontent.com/chen700564/RGB/"
            f"{RGB_COMMIT}/data/en_fact.json"
        ),
        repository_commit_or_file_version=RGB_COMMIT,
        format_hint="ndjson",
    ),
    SourceSpec(
        dataset_id="hotpotqa",
        relative_filename="hotpot_train_v1.1.json",
        source_split_or_partition="official train split",
        language="English",
        license="CC BY-SA 4.0",
        official_url=(
            "https://curtis.ml.cmu.edu/datasets/hotpot/"
            "hotpot_train_v1.1.json"
        ),
        repository_commit_or_file_version="hotpot_train_v1.1.json",
        format_hint="json_array",
    ),
)


class VerificationError(RuntimeError):
    pass


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def sha256_file(path: pathlib.Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(BUFFER_SIZE), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical_json_bytes(value: Any) -> bytes:
    text = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    return (text + "\n").encode("utf-8")


def write_canonical_json(path: pathlib.Path, value: Any) -> str:
    payload = canonical_json_bytes(value)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(payload)
    return hashlib.sha256(payload).hexdigest()


def append_jsonl(path: pathlib.Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False))
        handle.write("\n")


def write_sha256_sidecar(path: pathlib.Path, digest: str) -> pathlib.Path:
    sidecar = path.with_suffix(path.suffix + ".sha256")
    sidecar.write_text(f"{digest}  {path.name}\n", encoding="utf-8", newline="\n")
    return sidecar


def accepted_final_host(spec: SourceSpec, final_url: str) -> bool:
    requested = urllib.parse.urlparse(spec.official_url)
    final = urllib.parse.urlparse(final_url)
    return (
        final.scheme.lower() == "https"
        and final.hostname is not None
        and requested.hostname is not None
        and final.hostname.casefold() == requested.hostname.casefold()
    )


def inspect_prefix(path: pathlib.Path, length: int = 1024) -> bytes:
    with path.open("rb") as handle:
        return handle.read(length)


def assert_not_html(path: pathlib.Path) -> None:
    prefix = inspect_prefix(path).lstrip().lower()
    if prefix.startswith(b"<!doctype html") or prefix.startswith(b"<html"):
        raise VerificationError(f"Downloaded content is HTML, not a raw dataset: {path}")
    if not prefix:
        raise VerificationError(f"Downloaded file is empty: {path}")


def download_atomic(spec: SourceSpec, destination: pathlib.Path, attempts: int = 3, timeout_seconds: int = 180) -> dict[str, Any]:
    destination.parent.mkdir(parents=True, exist_ok=True)
    part = destination.with_suffix(destination.suffix + ".part")
    if part.exists():
        part.unlink()

    last_error: Exception | None = None
    for attempt in range(1, attempts + 1):
        started = time.monotonic()
        try:
            request = urllib.request.Request(
                spec.official_url,
                headers={"User-Agent": USER_AGENT, "Accept": "application/octet-stream,*/*"},
                method="GET",
            )
            digest = hashlib.sha256()
            total = 0
            with urllib.request.urlopen(request, timeout=timeout_seconds) as response, part.open("wb") as out:
                status = getattr(response, "status", None)
                final_url = response.geturl()
                content_type = response.headers.get("Content-Type")
                if status is not None and status != 200:
                    raise VerificationError(f"HTTP status {status}")
                if not accepted_final_host(spec, final_url):
                    raise VerificationError(
                        f"Final URL host differs from frozen official host: {final_url}"
                    )
                while True:
                    block = response.read(BUFFER_SIZE)
                    if not block:
                        break
                    out.write(block)
                    digest.update(block)
                    total += len(block)
                out.flush()
                os.fsync(out.fileno())
            if total == 0:
                raise VerificationError("zero-byte download")
            assert_not_html(part)
            os.replace(part, destination)
            return {
                "status": "DOWNLOADED",
                "attempt": attempt,
                "requested_url": spec.official_url,
                "final_url": final_url,
                "http_status": status,
                "content_type": content_type,
                "byte_size": total,
                "sha256_during_download": digest.hexdigest(),
                "elapsed_seconds": round(time.monotonic() - started, 3),
                "acquisition_timestamp_utc": utc_now(),
            }
        except Exception as exc:  # record exact transport failure
            last_error = exc
            if part.exists():
                part.unlink()
            if attempt < attempts:
                time.sleep(2 ** (attempt - 1))
    assert last_error is not None
    raise VerificationError(f"Acquisition failed after {attempts} attempts: {last_error}")


def first_non_whitespace_byte(path: pathlib.Path) -> int | None:
    with path.open("rb") as handle:
        while True:
            block = handle.read(8192)
            if not block:
                return None
            for value in block:
                if value not in b" \t\r\n":
                    return value


def iter_ndjson(path: pathlib.Path) -> Iterator[dict[str, Any]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        for line_no, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                value = json.loads(line)
            except json.JSONDecodeError as exc:
                raise VerificationError(f"Invalid NDJSON at {path}:{line_no}: {exc}") from exc
            if not isinstance(value, dict):
                raise VerificationError(f"Record at {path}:{line_no} is not an object")
            yield value


def iter_json_array(path: pathlib.Path) -> Iterator[dict[str, Any]]:
    """Stream a top-level JSON array using the standard library.

    This avoids loading the ~540 MB HotpotQA training file into memory.
    """
    decoder = json.JSONDecoder()
    with path.open("r", encoding="utf-8", newline="") as handle:
        buffer = ""
        position = 0
        eof = False

        def refill() -> bool:
            nonlocal buffer, position, eof
            if eof:
                return False
            chunk = handle.read(1024 * 1024)
            if chunk == "":
                eof = True
                return False
            buffer = buffer[position:] + chunk
            position = 0
            return True

        while not buffer and refill():
            pass
        while True:
            while position >= len(buffer) and refill():
                pass
            while position < len(buffer) and buffer[position].isspace():
                position += 1
            if position < len(buffer):
                break
            if eof:
                raise VerificationError(f"Empty JSON file: {path}")
        if buffer[position] != "[":
            raise VerificationError(f"Expected a top-level JSON array: {path}")
        position += 1

        expect_value = True
        while True:
            while True:
                while position < len(buffer) and buffer[position].isspace():
                    position += 1
                if position < len(buffer):
                    break
                if not refill():
                    raise VerificationError(f"Truncated JSON array: {path}")

            if buffer[position] == "]":
                position += 1
                break
            if not expect_value:
                if buffer[position] != ",":
                    raise VerificationError(f"Expected comma in JSON array: {path}")
                position += 1
                while True:
                    while position < len(buffer) and buffer[position].isspace():
                        position += 1
                    if position < len(buffer):
                        break
                    if not refill():
                        raise VerificationError(f"Truncated JSON array: {path}")

            while True:
                try:
                    value, end = decoder.raw_decode(buffer, position)
                    position = end
                    break
                except json.JSONDecodeError as exc:
                    if eof:
                        raise VerificationError(f"Invalid JSON array in {path}: {exc}") from exc
                    if not refill():
                        raise VerificationError(f"Invalid JSON array in {path}: {exc}") from exc
            if not isinstance(value, dict):
                raise VerificationError("Top-level HotpotQA record is not an object")
            yield value
            expect_value = False

        while True:
            while position < len(buffer) and buffer[position].isspace():
                position += 1
            if position < len(buffer):
                raise VerificationError(f"Trailing non-whitespace content after JSON array: {path}")
            if not refill():
                break


def record_iterator(path: pathlib.Path, hint: str) -> tuple[str, Iterable[dict[str, Any]]]:
    if hint == "ndjson":
        return "ndjson", iter_ndjson(path)
    if hint == "json_array":
        return "json_array", iter_json_array(path)
    first = first_non_whitespace_byte(path)
    if first == ord("["):
        return "json_array", iter_json_array(path)
    return "ndjson", iter_ndjson(path)


def validate_rgb(path: pathlib.Path, spec: SourceSpec) -> dict[str, Any]:
    detected_format, records = record_iterator(path, spec.format_hint)
    question_candidates = {"query", "question"}
    answer_field = "answer"
    evidence_candidates = ("positive", "negative", "positive_wrong", "context", "documents", "passages")
    key_intersection: set[str] | None = None
    key_union: set[str] = set()
    field_presence: collections.Counter[str] = collections.Counter()
    missing_question = 0
    missing_answer = 0
    record_count = 0
    ids: set[str] = set()
    duplicate_ids = 0
    records_without_identifier = 0
    records_without_nonempty_evidence = 0

    for record in records:
        record_count += 1
        keys = set(record)
        key_union.update(keys)
        key_intersection = keys if key_intersection is None else key_intersection & keys
        for key in keys:
            field_presence[key] += 1
        if not question_candidates.intersection(keys):
            missing_question += 1
        if answer_field not in keys:
            missing_answer += 1
        identifier = record.get("id", record.get("_id"))
        if identifier is None:
            records_without_identifier += 1
        else:
            normalized = str(identifier)
            if normalized in ids:
                duplicate_ids += 1
            ids.add(normalized)
        evidence_keys = [key for key in evidence_candidates if key in record]
        has_nonempty_evidence = False
        for key in evidence_keys:
            value = record[key]
            if isinstance(value, (list, dict, str)) and len(value) > 0:
                has_nonempty_evidence = True
                break
        if not has_nonempty_evidence:
            records_without_nonempty_evidence += 1

    if record_count == 0:
        raise VerificationError(f"No RGB records found: {path}")
    if missing_question:
        raise VerificationError(
            f"{path.name}: {missing_question} records have neither 'query' nor 'question'"
        )
    if missing_answer:
        raise VerificationError(f"{path.name}: {missing_answer} records lack 'answer'")
    if duplicate_ids:
        raise VerificationError(f"{path.name}: {duplicate_ids} duplicate IDs among records that expose an ID")
    if records_without_nonempty_evidence:
        raise VerificationError(
            f"{path.name}: {records_without_nonempty_evidence} records expose no non-empty recognized evidence field"
        )

    return {
        "detected_format": detected_format,
        "record_count": record_count,
        "structural_expectations": {
            "question_field": "query or question",
            "answer_field": answer_field,
            "recognized_evidence_fields": list(evidence_candidates),
            "exact_schema_policy": "OBSERVED_AND_RECORDED_NOT_PREASSUMED",
        },
        "key_intersection": sorted(key_intersection or []),
        "key_union": sorted(key_union),
        "field_presence_count": dict(sorted(field_presence.items())),
        "duplicate_identifier_count": duplicate_ids,
        "records_without_identifier": records_without_identifier,
        "records_without_nonempty_evidence": records_without_nonempty_evidence,
        "schema_status": "PASS",
    }


def hotpot_supporting_facts_usable(record: dict[str, Any]) -> bool:
    supporting = record.get("supporting_facts")
    context = record.get("context")
    if not isinstance(supporting, list) or not supporting:
        return False
    if not isinstance(context, list):
        return False
    title_to_sentences: dict[str, list[Any]] = {}
    for paragraph in context:
        if (
            isinstance(paragraph, list)
            and len(paragraph) == 2
            and isinstance(paragraph[0], str)
            and isinstance(paragraph[1], list)
        ):
            title_to_sentences[paragraph[0]] = paragraph[1]
    for fact in supporting:
        if not (isinstance(fact, list) and len(fact) == 2):
            return False
        title, sentence_id = fact
        if not isinstance(title, str) or not isinstance(sentence_id, int):
            return False
        sentences = title_to_sentences.get(title)
        if sentences is None or sentence_id < 0 or sentence_id >= len(sentences):
            return False
    return True


def validate_hotpot(path: pathlib.Path, spec: SourceSpec) -> dict[str, Any]:
    detected_format, records = record_iterator(path, spec.format_hint)
    required = {"_id", "question", "answer", "supporting_facts", "context", "type", "level"}
    record_count = 0
    missing_required = 0
    ids: set[str] = set()
    duplicate_ids = 0
    type_counts: collections.Counter[str] = collections.Counter()
    level_counts: collections.Counter[str] = collections.Counter()
    yes_no_count = 0
    unusable_supporting_facts = 0
    eligible_structural_count = 0
    eligible_by_type_level: collections.Counter[str] = collections.Counter()

    for record in records:
        record_count += 1
        if not required.issubset(record):
            missing_required += 1
            continue
        identifier = str(record["_id"])
        if identifier in ids:
            duplicate_ids += 1
        ids.add(identifier)
        qtype = str(record["type"])
        level = str(record["level"])
        type_counts[qtype] += 1
        level_counts[level] += 1
        answer = str(record["answer"]).strip().casefold()
        is_yes_no = answer in {"yes", "no"}
        if is_yes_no:
            yes_no_count += 1
        support_usable = hotpot_supporting_facts_usable(record)
        if not support_usable:
            unusable_supporting_facts += 1
        structurally_eligible = (
            qtype in {"bridge", "comparison"}
            and level in {"medium", "hard"}
            and not is_yes_no
            and support_usable
        )
        if structurally_eligible:
            eligible_structural_count += 1
            eligible_by_type_level[f"{qtype}:{level}"] += 1

    if record_count == 0:
        raise VerificationError("No HotpotQA records found")
    if missing_required:
        raise VerificationError(f"HotpotQA: {missing_required} records lack required fields")
    if duplicate_ids:
        raise VerificationError(f"HotpotQA: {duplicate_ids} duplicate _id values")
    if not {"bridge", "comparison"}.issubset(type_counts):
        raise VerificationError("HotpotQA does not contain both bridge and comparison records")
    if not {"medium", "hard"}.issubset(level_counts):
        raise VerificationError("HotpotQA does not contain both medium and hard records")
    if eligible_structural_count == 0:
        raise VerificationError("HotpotQA structural eligible pool is empty")

    return {
        "detected_format": detected_format,
        "record_count": record_count,
        "required_fields": sorted(required),
        "duplicate_identifier_count": duplicate_ids,
        "type_counts": dict(sorted(type_counts.items())),
        "level_counts": dict(sorted(level_counts.items())),
        "yes_no_answer_count": yes_no_count,
        "unusable_supporting_fact_record_count": unusable_supporting_facts,
        "structurally_eligible_count": eligible_structural_count,
        "structurally_eligible_by_type_level": dict(sorted(eligible_by_type_level.items())),
        "manual_ambiguity_review_status": "DEFERRED_TO_QUESTION_SELECTION",
        "schema_status": "PASS",
    }


def make_read_only(path: pathlib.Path) -> None:
    mode = path.stat().st_mode
    path.chmod(mode & ~(stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH))


def is_read_only(path: pathlib.Path) -> bool:
    mode = path.stat().st_mode
    return not bool(mode & (stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH))


def render_execution_report(status_report: dict[str, Any]) -> str:
    lines = [
        "# CP0-04B Execution Report",
        "",
        "## Governance status",
        "",
        f"- Technical execution: `{status_report['overall_status']}`",
        f"- CP0-04 overall: `{status_report['cp0_04_overall']}`",
        f"- CP0-05: `{status_report['cp0_05_status']}`",
        "- Formal freeze authority remains with the authoritative ChatGPT project conversation.",
        "",
        "## Run identity",
        "",
        f"- Protocol: `{status_report['protocol_version']}`",
        f"- Decision: `{status_report['decision_id']}`",
        f"- Started UTC: `{status_report['run_started_utc']}`",
        f"- Finished UTC: `{status_report['run_finished_utc']}`",
        "",
        "## Source results",
        "",
    ]
    for item in status_report.get("source_attempts", []):
        source = item.get("source", {})
        filename = source.get("relative_filename", "unknown")
        result = item.get("result", "UNKNOWN")
        lines.append(f"### `{filename}` — {result}")
        lines.append("")
        if result == "SUCCESS":
            entry = item["entry"]
            lines.extend([
                f"- Requested URL: `{entry['transport_metadata']['requested_url']}`",
                f"- Final URL: `{entry['transport_metadata']['final_url']}`",
                f"- Bytes: `{entry['byte_size']}`",
                f"- Records: `{entry['record_count']}`",
                f"- SHA-256: `{entry['sha256']}`",
                f"- Second-pass SHA-256: `{entry['second_pass_sha256']}`",
                f"- Read-only verified: `{entry['raw_immutable_verified']}`",
                f"- Validation: `{entry['validation_status']}`",
            ])
        else:
            lines.extend([
                f"- Error type: `{item.get('error_type', 'unknown')}`",
                f"- Error: `{item.get('error', 'unknown')}`",
            ])
        lines.append("")
    lines.extend(["## Manifests", ""])
    if status_report.get("manifest_results"):
        for dataset_id, result in sorted(status_report["manifest_results"].items()):
            lines.extend([
                f"- `{dataset_id}` manifest: `{result['manifest_path']}`",
                f"  - SHA-256: `{result['manifest_sha256']}`",
                f"  - Second-pass: `{result['second_pass_manifest_sha256']}`",
                f"  - Status: `{result['status']}`",
            ])
    else:
        lines.append("- No canonical manifest was generated because the technical execution did not pass all sources.")
    lines.extend(["", "## Required conclusion", ""])
    if status_report["overall_status"] == "PASSED_PENDING_CHAT_REVIEW":
        lines.append("**CP0-04B TECHNICAL EXECUTION PASSED — PENDING CHAT REVIEW AND FORMAL FREEZE**")
    else:
        lines.append("**CP0-04B did not pass. CP0-04 remains open and CP0-05 remains blocked.**")
    lines.append("")
    return "\n".join(lines)


def execute(root: pathlib.Path, download_attempts: int = 3, timeout_seconds: int = 180) -> int:
    raw_root = root / "raw"
    manifest_root = root / "manifests"
    report_root = root / "reports"
    log_root = root / "logs"
    manifest_root.mkdir(parents=True, exist_ok=True)
    report_root.mkdir(parents=True, exist_ok=True)
    log_root.mkdir(parents=True, exist_ok=True)

    acquisition_log = log_root / "acquisition.jsonl"
    validation_log = log_root / "validation.jsonl"
    hash_log = log_root / "hash_verification.jsonl"
    for log_path in (acquisition_log, validation_log, hash_log):
        log_path.write_text("", encoding="utf-8", newline="\n")

    run_started = utc_now()
    source_attempt_records: list[dict[str, Any]] = []
    file_entries_by_dataset: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    failures: list[dict[str, Any]] = []

    for spec in SOURCES:
        destination = raw_root / spec.dataset_id / pathlib.Path(spec.relative_filename).name
        try:
            acquisition = download_atomic(spec, destination, attempts=download_attempts, timeout_seconds=timeout_seconds)
            first_hash = sha256_file(destination)
            if first_hash != acquisition["sha256_during_download"]:
                raise VerificationError("download-stream hash differs from first-pass file hash")
            assert_not_html(destination)
            append_jsonl(acquisition_log, {"source": asdict(spec), "transport": acquisition})
            validation = (
                validate_hotpot(destination, spec)
                if spec.dataset_id == "hotpotqa"
                else validate_rgb(destination, spec)
            )
            append_jsonl(validation_log, {"source": asdict(spec), "validation": validation})
            second_hash = sha256_file(destination)
            if second_hash != first_hash:
                raise VerificationError("first-pass and second-pass SHA-256 differ")
            byte_size_second = destination.stat().st_size
            if byte_size_second != acquisition["byte_size"]:
                raise VerificationError("byte size changed between acquisition and verification")
            append_jsonl(hash_log, {
                "relative_filename": spec.relative_filename,
                "sha256_during_download": acquisition["sha256_during_download"],
                "first_pass_sha256": first_hash,
                "second_pass_sha256": second_hash,
                "all_match": acquisition["sha256_during_download"] == first_hash == second_hash,
                "byte_size": byte_size_second,
            })
            write_sha256_sidecar(destination, first_hash)
            make_read_only(destination)
            read_only_verified = is_read_only(destination)
            if not read_only_verified:
                raise VerificationError("raw file could not be verified as read-only")
            entry = {
                "dataset_id": spec.dataset_id,
                "authoritative_source": spec.official_url,
                "repository_commit_or_file_version": spec.repository_commit_or_file_version,
                "source_split_or_task_partition": spec.source_split_or_partition,
                "language": spec.language,
                "relative_filename": spec.relative_filename,
                "local_raw_path": destination.relative_to(root).as_posix(),
                "byte_size": byte_size_second,
                "sha256": first_hash,
                "second_pass_sha256": second_hash,
                "record_count": validation["record_count"],
                "acquisition_timestamp_utc": acquisition["acquisition_timestamp_utc"],
                "license": spec.license,
                "raw_immutable_status": "READ_ONLY",
                "raw_immutable_verified": read_only_verified,
                "validation_status": "VERIFIED",
                "transport_metadata": acquisition,
                "schema_validation": validation,
            }
            file_entries_by_dataset[spec.dataset_id].append(entry)
            source_attempt_records.append({"source": asdict(spec), "result": "SUCCESS", "entry": entry})
        except Exception as exc:
            failure = {
                "source": asdict(spec),
                "result": "FAILED",
                "error_type": type(exc).__name__,
                "error": str(exc),
                "timestamp_utc": utc_now(),
            }
            source_attempt_records.append(failure)
            failures.append(failure)
            append_jsonl(acquisition_log, failure)

    manifest_results: dict[str, Any] = {}
    if not failures:
        excluded_sources = {
            "rgb": [
                "data/en.json",
                "all Chinese-language files",
                "rolling master/HEAD",
                "unverified third-party mirrors",
            ],
            "hotpotqa": [
                "hotpot_dev_fullwiki_v1.json",
                "hotpot_test_fullwiki_v1.json",
                "third-party mirrors as authoritative raw source",
            ],
        }
        eligibility_policy = {
            "rgb": "Source-role and later seeded eligibility rules; no outcome-driven selection.",
            "hotpotqa": {
                "type": ["bridge", "comparison"],
                "level": ["medium", "hard"],
                "exclude_yes_no": True,
                "exclude_unusable_supporting_facts": True,
                "irreducible_ambiguity": "manual review during question selection",
            },
        }
        blocked_uses = [
            "gold answers or supporting facts in natural retrieval ranking or sampling",
            "gold labels or target wrong answers in generator input",
            "controlled-condition labels in generator input",
            "outcome-driven question selection",
        ]
        for dataset_id, entries in sorted(file_entries_by_dataset.items()):
            entries = sorted(entries, key=lambda item: item["relative_filename"])
            manifest = {
                "manifest_schema_version": "1.0",
                "dataset_decision_id": DECISION_ID,
                "protocol_version": PROTOCOL_VERSION,
                "dataset_id": dataset_id,
                "included_files": entries,
                "excluded_sources": excluded_sources[dataset_id],
                "eligibility_policy": eligibility_policy[dataset_id],
                "blocked_uses": blocked_uses,
                "validation_timestamp_utc": utc_now(),
                "validator_process": "cp0_04b_acquire_verify.py",
                "canonicalization": {
                    "encoding": "UTF-8",
                    "object_keys": "lexicographically sorted",
                    "file_entries": "sorted by relative_filename",
                    "whitespace": "compact JSON",
                    "line_ending": "LF",
                    "hash_algorithm": "SHA-256",
                },
            }
            manifest_path = manifest_root / f"{dataset_id}_raw_dataset_manifest.json"
            manifest_hash = write_canonical_json(manifest_path, manifest)
            sidecar_path = write_sha256_sidecar(manifest_path, manifest_hash)
            manifest_hash_second = sha256_file(manifest_path)
            if manifest_hash_second != manifest_hash:
                raise VerificationError(f"Manifest second-pass hash mismatch: {manifest_path}")
            manifest_results[dataset_id] = {
                "manifest_path": manifest_path.relative_to(root).as_posix(),
                "manifest_sha256": manifest_hash,
                "second_pass_manifest_sha256": manifest_hash_second,
                "status": "VERIFIED",
            }

    overall_status = "PASSED_PENDING_CHAT_REVIEW" if not failures else "BLOCKED"
    status_report = {
        "decision_id": DECISION_ID,
        "protocol_version": PROTOCOL_VERSION,
        "run_started_utc": run_started,
        "run_finished_utc": utc_now(),
        "overall_status": overall_status,
        "cp0_04b_technical_execution": overall_status,
        "cp0_04_overall": "OPEN_PENDING_CHAT_REVIEW" if not failures else "OPEN_NOT_FROZEN",
        "cp0_05_status": "BLOCKED_PENDING_CHAT_REVIEW" if not failures else "BLOCKED",
        "formal_freeze_authority": "AUTHORITATIVE_CHATGPT_PROJECT_CONVERSATION",
        "source_attempts": source_attempt_records,
        "manifest_results": manifest_results,
        "failure_count": len(failures),
        "failures": failures,
    }
    status_path = report_root / "cp0_04b_execution_status.json"
    write_canonical_json(status_path, status_report)
    report_path = report_root / "CP0-04B_execution_report.md"
    report_path.write_text(render_execution_report(status_report), encoding="utf-8", newline="\n")
    print(json.dumps(status_report, ensure_ascii=False, indent=2))
    return 0 if not failures else 2


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--root",
        type=pathlib.Path,
        default=pathlib.Path(__file__).resolve().parent,
        help="CP0-04B artifact root",
    )
    parser.add_argument("--attempts", type=int, default=3, help="download attempts per source")
    parser.add_argument("--timeout-seconds", type=int, default=180, help="per-attempt network timeout")
    args = parser.parse_args()
    return execute(args.root.resolve(), download_attempts=args.attempts, timeout_seconds=args.timeout_seconds)


if __name__ == "__main__":
    raise SystemExit(main())
