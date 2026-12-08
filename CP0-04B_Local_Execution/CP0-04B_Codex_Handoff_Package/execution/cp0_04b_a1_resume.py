#!/usr/bin/env python3
"""Authorized CP0-04B-A1 transport-only resume path.

This amendment:
- revalidates and reuses the three already verified RGB raw files without
  rewriting either the raw bytes or their SHA-256 sidecars;
- acquires only the missing official HotpotQA train file with audited,
  resumable Windows curl transport;
- applies the original frozen parsing, validation, hashing, immutable-file,
  canonical-manifest, and governance rules.
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import platform
import shutil
import socket
import subprocess
import sys
import time
import urllib.parse
from dataclasses import asdict
from datetime import datetime, timezone
from typing import Any, Callable

import cp0_04b_acquire_verify as base

AMENDMENT_ID = "CP0-04B-A1"
HOTPOT_URL = (
    "https://curtis.ml.cmu.edu/datasets/hotpot/"
    "hotpot_train_v1.1.json"
)
HOTPOT_HOST = "curtis.ml.cmu.edu"
MAX_ATTEMPTS = 3
CONNECT_TIMEOUT_SECONDS = 60
MAX_TRANSFER_SECONDS = 1800
INACTIVITY_SECONDS = 300
MINIMUM_ACTIVE_BYTES_PER_SECOND = 1024
CURL_WRITE_OUT = (
    '{"http_code":"%{http_code}","content_type":"%{content_type}",'
    '"url_effective":"%{url_effective}","size_download":%{size_download},'
    '"time_total":%{time_total},"remote_ip":"%{remote_ip}"}'
)

Runner = Callable[[list[str]], subprocess.CompletedProcess[str]]


def utc_now() -> str:
    return (
        datetime.now(timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )


def build_curl_command(
    curl_path: pathlib.Path,
    part_path: pathlib.Path,
) -> list[str]:
    return [
        str(curl_path),
        "--silent",
        "--show-error",
        "--fail",
        "--proto",
        "=https",
        "--proto-redir",
        "=https",
        "--connect-timeout",
        str(CONNECT_TIMEOUT_SECONDS),
        "--max-time",
        str(MAX_TRANSFER_SECONDS),
        "--speed-time",
        str(INACTIVITY_SECONDS),
        "--speed-limit",
        str(MINIMUM_ACTIVE_BYTES_PER_SECOND),
        "--retry",
        "0",
        "--continue-at",
        "-",
        "--output",
        str(part_path),
        "--write-out",
        CURL_WRITE_OUT,
        HOTPOT_URL,
    ]


def validate_effective_url(effective_url: str) -> None:
    parsed = urllib.parse.urlparse(effective_url)
    if (
        effective_url != HOTPOT_URL
        or parsed.scheme.casefold() != "https"
        or parsed.hostname is None
        or parsed.hostname.casefold() != HOTPOT_HOST
        or parsed.port not in {None, 443}
    ):
        raise base.VerificationError(
            "Effective HotpotQA URL changed from the exact frozen official "
            f"HTTPS URL: {effective_url!r}"
        )


def parse_sha256_sidecar(
    sidecar_path: pathlib.Path,
    expected_filename: str,
) -> str:
    raw_text = sidecar_path.read_text(encoding="utf-8")
    lines = raw_text.splitlines()
    if len(lines) != 1:
        raise base.VerificationError(
            f"Unexpected SHA-256 sidecar format: {sidecar_path}"
        )
    fields = lines[0].split()
    if (
        len(fields) != 2
        or len(fields[0]) != 64
        or fields[1] != expected_filename
        or any(character not in "0123456789abcdef" for character in fields[0])
    ):
        raise base.VerificationError(
            f"Unexpected SHA-256 sidecar content: {sidecar_path}"
        )
    return fields[0]


def revalidate_existing_rgb(
    root: pathlib.Path,
    spec: base.SourceSpec,
    previous_entry: dict[str, Any],
) -> dict[str, Any]:
    if spec.dataset_id != "rgb":
        raise base.VerificationError(
            "Existing-file reuse is authorized only for the three RGB files"
        )
    destination = (
        root / "raw" / "rgb" / pathlib.Path(spec.relative_filename).name
    )
    sidecar = destination.with_suffix(destination.suffix + ".sha256")
    if not destination.is_file() or not sidecar.is_file():
        raise base.VerificationError(
            f"Missing verified RGB raw file or sidecar: {destination}"
        )

    size_before = destination.stat().st_size
    sidecar_digest = parse_sha256_sidecar(sidecar, destination.name)
    first_hash = base.sha256_file(destination)
    validation = base.validate_rgb(destination, spec)
    second_hash = base.sha256_file(destination)
    size_after = destination.stat().st_size
    previous_hash = previous_entry.get("sha256")
    previous_second_hash = previous_entry.get("second_pass_sha256")
    transport = dict(previous_entry.get("transport_metadata") or {})
    requested_url = str(transport.get("requested_url", ""))
    final_url = str(transport.get("final_url", ""))

    if requested_url != spec.official_url:
        raise base.VerificationError(
            f"Prior RGB requested URL does not match frozen source: {destination}"
        )
    if final_url != spec.official_url or not base.accepted_final_host(
        spec, final_url
    ):
        raise base.VerificationError(
            f"Prior RGB final URL does not match frozen source: {destination}"
        )
    if not (
        first_hash
        == second_hash
        == sidecar_digest
        == previous_hash
        == previous_second_hash
    ):
        raise base.VerificationError(
            f"RGB revalidation hash mismatch: {destination}"
        )
    if size_before != size_after or size_before != previous_entry.get(
        "byte_size"
    ):
        raise base.VerificationError(
            f"RGB revalidation byte-size mismatch: {destination}"
        )
    if not base.is_read_only(destination):
        raise base.VerificationError(
            f"RGB raw file is no longer read-only: {destination}"
        )

    transport["reuse_amendment"] = AMENDMENT_ID
    transport["reuse_method"] = (
        "EXISTING_VERIFIED_RAW_REVALIDATED_WITHOUT_REWRITE"
    )
    transport["revalidation_timestamp_utc"] = utc_now()
    return {
        "dataset_id": spec.dataset_id,
        "authoritative_source": spec.official_url,
        "requested_url": requested_url,
        "final_url": final_url,
        "repository_commit_or_file_version": (
            spec.repository_commit_or_file_version
        ),
        "source_split_or_task_partition": (
            spec.source_split_or_partition
        ),
        "language": spec.language,
        "relative_filename": spec.relative_filename,
        "local_raw_path": destination.relative_to(root).as_posix(),
        "byte_size": size_after,
        "sha256": first_hash,
        "second_pass_sha256": second_hash,
        "record_count": validation["record_count"],
        "acquisition_timestamp_utc": previous_entry[
            "acquisition_timestamp_utc"
        ],
        "license": spec.license,
        "raw_immutable_status": "READ_ONLY",
        "raw_immutable_verified": True,
        "validation_status": "VERIFIED_REUSED_A1",
        "transport_metadata": transport,
        "schema_validation": validation,
    }


def _default_runner(command: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def _parse_curl_metadata(stdout: str) -> dict[str, Any]:
    text = stdout.strip()
    if not text:
        return {}
    try:
        value = json.loads(text)
    except json.JSONDecodeError as exc:
        raise base.VerificationError(
            f"curl audit metadata was not valid JSON: {text!r}"
        ) from exc
    if not isinstance(value, dict):
        raise base.VerificationError(
            "curl audit metadata was not a JSON object"
        )
    return value


def acquire_hotpot_with_curl(
    destination: pathlib.Path,
    acquisition_log: pathlib.Path,
    *,
    curl_path: pathlib.Path,
    runner: Runner | None = None,
) -> dict[str, Any]:
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        raise base.VerificationError(
            f"HotpotQA final raw path already exists: {destination}"
        )
    part_path = destination.with_suffix(destination.suffix + ".part")
    if runner is None:
        if not curl_path.is_file():
            raise base.VerificationError(
                f"Authorized Windows curl.exe was not found: {curl_path}"
            )
        runner = _default_runner

    last_error = "no attempt executed"
    for attempt in range(1, MAX_ATTEMPTS + 1):
        attempt_started_utc = utc_now()
        started = time.monotonic()
        bytes_before = part_path.stat().st_size if part_path.exists() else 0
        command = build_curl_command(curl_path, part_path)
        result = runner(command)
        elapsed_seconds = round(time.monotonic() - started, 3)
        bytes_after = part_path.stat().st_size if part_path.exists() else 0
        try:
            metadata = _parse_curl_metadata(result.stdout)
        except base.VerificationError as exc:
            metadata = {}
            last_error = str(exc)
        effective_url = str(metadata.get("url_effective", ""))
        http_code_text = str(metadata.get("http_code", "000"))
        try:
            http_code = int(http_code_text)
        except ValueError:
            http_code = 0

        attempt_record = {
            "event": "HOTPotQA_CURL_ACQUISITION_ATTEMPT",
            "amendment_id": AMENDMENT_ID,
            "attempt": attempt,
            "maximum_attempts": MAX_ATTEMPTS,
            "attempt_started_utc": attempt_started_utc,
            "attempt_finished_utc": utc_now(),
            "elapsed_seconds": elapsed_seconds,
            "transport_method": "WINDOWS_CURL_EXE_RESUMABLE_STREAM",
            "requested_url": HOTPOT_URL,
            "effective_final_url": effective_url or None,
            "command": command,
            "settings": {
                "follow_redirects": False,
                "https_only": True,
                "connect_timeout_seconds": CONNECT_TIMEOUT_SECONDS,
                "maximum_transfer_seconds": MAX_TRANSFER_SECONDS,
                "inactivity_seconds": INACTIVITY_SECONDS,
                "minimum_active_bytes_per_second": (
                    MINIMUM_ACTIVE_BYTES_PER_SECOND
                ),
                "curl_internal_retries": 0,
                "resume_part_transfer": True,
            },
            "return_code": result.returncode,
            "http_status": http_code,
            "content_type": metadata.get("content_type"),
            "remote_ip": metadata.get("remote_ip"),
            "curl_size_download": metadata.get("size_download"),
            "curl_time_total": metadata.get("time_total"),
            "part_byte_size_before": bytes_before,
            "part_byte_size_after": bytes_after,
            "stderr": result.stderr.strip() or None,
        }

        hard_failure: base.VerificationError | None = None
        if effective_url:
            try:
                validate_effective_url(effective_url)
            except base.VerificationError as exc:
                hard_failure = exc
        if result.returncode == 0 and hard_failure is None:
            if http_code not in {200, 206}:
                hard_failure = base.VerificationError(
                    f"Unexpected HotpotQA HTTP status {http_code}"
                )
            elif bytes_after <= 0:
                hard_failure = base.VerificationError(
                    "HotpotQA curl transfer produced an empty .part file"
                )
            else:
                try:
                    base.assert_not_html(part_path)
                except base.VerificationError as exc:
                    hard_failure = exc

        if result.returncode == 0 and hard_failure is None:
            os.replace(part_path, destination)
            final_size = destination.stat().st_size
            attempt_record["result"] = "SUCCESS"
            attempt_record["final_byte_size"] = final_size
            base.append_jsonl(acquisition_log, attempt_record)
            return {
                "status": "DOWNLOADED_A1",
                "amendment_id": AMENDMENT_ID,
                "transport_method": "WINDOWS_CURL_EXE_RESUMABLE_STREAM",
                "attempt": attempt,
                "requested_url": HOTPOT_URL,
                "final_url": effective_url,
                "http_status": http_code,
                "content_type": metadata.get("content_type"),
                "byte_size": final_size,
                "sha256_during_download": None,
                "sha256_during_download_status": (
                    "NOT_AVAILABLE_FOR_RESUMABLE_CURL_TRANSPORT"
                ),
                "elapsed_seconds": elapsed_seconds,
                "acquisition_timestamp_utc": utc_now(),
                "command": command,
                "settings": attempt_record["settings"],
                "remote_ip": metadata.get("remote_ip"),
            }

        if hard_failure is not None:
            last_error = str(hard_failure)
            attempt_record["result"] = "HARD_FAILURE"
            attempt_record["error"] = last_error
            base.append_jsonl(acquisition_log, attempt_record)
            raise hard_failure

        last_error = (
            f"curl exit {result.returncode}: "
            f"{result.stderr.strip() or 'no stderr'}"
        )
        attempt_record["result"] = "RETRYABLE_FAILURE"
        attempt_record["error"] = last_error
        base.append_jsonl(acquisition_log, attempt_record)
        if attempt < MAX_ATTEMPTS:
            time.sleep(2 ** (attempt - 1))

    raise base.VerificationError(
        f"HotpotQA acquisition failed after {MAX_ATTEMPTS} total A1 "
        f"attempts: {last_error}"
    )


def _load_prior_rgb_entries(root: pathlib.Path) -> dict[str, dict[str, Any]]:
    status_path = root / "reports" / "cp0_04b_execution_status.json"
    if not status_path.is_file():
        raise base.VerificationError(
            f"Prior CP0-04B status report is missing: {status_path}"
        )
    status = json.loads(status_path.read_text(encoding="utf-8"))
    entries: dict[str, dict[str, Any]] = {}
    for attempt in status.get("source_attempts", []):
        source = attempt.get("source") or {}
        if (
            attempt.get("result") == "SUCCESS"
            and source.get("dataset_id") == "rgb"
            and isinstance(attempt.get("entry"), dict)
        ):
            entries[str(source["relative_filename"])] = attempt["entry"]
    expected = {
        spec.relative_filename
        for spec in base.SOURCES
        if spec.dataset_id == "rgb"
    }
    if set(entries) != expected:
        raise base.VerificationError(
            "Prior status does not contain exactly the three verified RGB "
            f"success entries; observed={sorted(entries)}"
        )
    return entries


def _a1_preflight(root: pathlib.Path) -> dict[str, Any]:
    reserve = list(root.rglob("hotpot_dev_distractor_v1.json"))
    hotpot_destination = (
        root / "raw" / "hotpotqa" / "hotpot_train_v1.1.json"
    )
    curl_text = shutil.which("curl.exe")
    try:
        addresses = sorted(
            {
                item[4][0]
                for item in socket.getaddrinfo(
                    HOTPOT_HOST, 443, type=socket.SOCK_STREAM
                )
            }
        )
        dns_status = "PASS"
        dns_error = None
    except Exception as exc:
        addresses = []
        dns_status = "FAIL"
        dns_error = f"{type(exc).__name__}: {exc}"

    gil_enabled = bool(
        getattr(sys, "_is_gil_enabled", lambda: True)()
    )
    checks = {
        "native_windows_x64": (
            platform.system().casefold() == "windows"
            and platform.machine().casefold() in {"amd64", "x86_64"}
        ),
        "python_exact_3_13_14": platform.python_version() == "3.13.14",
        "standard_gil_build": gil_enabled,
        "reserve_file_absent": not reserve,
        "hotpot_final_file_absent": not hotpot_destination.exists(),
        "curl_exe_available": curl_text is not None,
        "official_hotpot_host_dns": dns_status == "PASS",
    }
    report = {
        "timestamp_utc": utc_now(),
        "amendment_id": AMENDMENT_ID,
        "overall_status": "PASS" if all(checks.values()) else "BLOCKED",
        "checks": checks,
        "host": {
            "system": platform.system(),
            "architecture": platform.machine(),
            "python_version": platform.python_version(),
            "python_implementation": platform.python_implementation(),
            "gil_enabled": gil_enabled,
            "executable": sys.executable,
        },
        "curl_exe": curl_text,
        "dns": {
            "host": HOTPOT_HOST,
            "status": dns_status,
            "addresses": addresses,
            "error": dns_error,
        },
        "reserve_candidates": [str(path) for path in reserve],
        "hotpot_final_path": str(hotpot_destination),
    }
    return report


def _manifest_document(
    dataset_id: str,
    entries: list[dict[str, Any]],
) -> dict[str, Any]:
    excluded_sources: dict[str, list[str]] = {
        "rgb": [
            "data/en.json",
            "all Chinese-language files",
            "rolling master/HEAD",
            "unverified third-party mirrors",
        ],
        "hotpotqa": [
            "hotpot_dev_distractor_v1.json",
            "hotpot_dev_fullwiki_v1.json",
            "hotpot_test_fullwiki_v1.json",
            "third-party mirrors as authoritative raw source",
        ],
    }
    eligibility_policy: dict[str, Any] = {
        "rgb": (
            "Source-role and later seeded eligibility rules; no "
            "outcome-driven selection."
        ),
        "hotpotqa": {
            "type": ["bridge", "comparison"],
            "level": ["medium", "hard"],
            "exclude_yes_no": True,
            "exclude_unusable_supporting_facts": True,
            "irreducible_ambiguity": (
                "manual review during question selection"
            ),
        },
    }
    return {
        "manifest_schema_version": "1.0",
        "dataset_decision_id": base.DECISION_ID,
        "protocol_version": base.PROTOCOL_VERSION,
        "dataset_id": dataset_id,
        "included_files": sorted(
            entries, key=lambda item: item["relative_filename"]
        ),
        "excluded_sources": excluded_sources[dataset_id],
        "eligibility_policy": eligibility_policy[dataset_id],
        "blocked_uses": [
            (
                "gold answers or supporting facts in natural retrieval "
                "ranking or sampling"
            ),
            "gold labels or target wrong answers in generator input",
            "controlled-condition labels in generator input",
            "outcome-driven question selection",
        ],
        "validation_timestamp_utc": utc_now(),
        "validator_process": "cp0_04b_a1_resume.py",
        "canonicalization": {
            "encoding": "UTF-8",
            "object_keys": "lexicographically sorted",
            "file_entries": "sorted by relative_filename",
            "whitespace": "compact JSON",
            "line_ending": "LF",
            "final_newline": "exactly one LF",
            "hash_algorithm": "SHA-256",
        },
    }


def execute(root: pathlib.Path) -> int:
    root = root.resolve()
    reports = root / "reports"
    logs = root / "logs"
    manifests = root / "manifests"
    reports.mkdir(parents=True, exist_ok=True)
    logs.mkdir(parents=True, exist_ok=True)
    manifests.mkdir(parents=True, exist_ok=True)
    acquisition_log = logs / "acquisition.jsonl"
    validation_log = logs / "validation.jsonl"
    hash_log = logs / "hash_verification.jsonl"

    preflight = _a1_preflight(root)
    base.write_canonical_json(
        reports / "preflight_report_a1.json", preflight
    )
    print(json.dumps(preflight, ensure_ascii=False, indent=2))
    if preflight["overall_status"] != "PASS":
        raise base.VerificationError(
            "CP0-04B-A1 preflight did not pass"
        )

    prior_status = json.loads(
        (reports / "cp0_04b_execution_status.json").read_text(
            encoding="utf-8"
        )
    )
    prior_entries = _load_prior_rgb_entries(root)
    run_started = utc_now()
    source_attempts: list[dict[str, Any]] = []
    entries_by_dataset: dict[str, list[dict[str, Any]]] = {
        "rgb": [],
        "hotpotqa": [],
    }
    failure: dict[str, Any] | None = None

    base.append_jsonl(
        acquisition_log,
        {
            "event": "AMENDMENT_EXECUTION_STARTED",
            "amendment_id": AMENDMENT_ID,
            "timestamp_utc": run_started,
            "scope": (
                "REVALIDATE_EXISTING_RGB_AND_ACQUIRE_ONLY_MISSING_HOTPOTQA"
            ),
        },
    )

    for spec in base.SOURCES:
        if spec.dataset_id != "rgb":
            continue
        entry = revalidate_existing_rgb(
            root, spec, prior_entries[spec.relative_filename]
        )
        entries_by_dataset["rgb"].append(entry)
        source_attempts.append(
            {
                "source": asdict(spec),
                "result": "SUCCESS",
                "reuse_status": "REVALIDATED_WITHOUT_REWRITE",
                "entry": entry,
            }
        )
        base.append_jsonl(
            acquisition_log,
            {
                "event": "RGB_EXISTING_FILE_REUSED",
                "amendment_id": AMENDMENT_ID,
                "source": asdict(spec),
                "transport": entry["transport_metadata"],
                "raw_path": entry["local_raw_path"],
                "timestamp_utc": utc_now(),
            },
        )
        base.append_jsonl(
            validation_log,
            {
                "event": "RGB_REVALIDATION_A1",
                "amendment_id": AMENDMENT_ID,
                "source": asdict(spec),
                "validation": entry["schema_validation"],
            },
        )
        base.append_jsonl(
            hash_log,
            {
                "event": "RGB_HASH_REVALIDATION_A1",
                "amendment_id": AMENDMENT_ID,
                "relative_filename": spec.relative_filename,
                "sidecar_sha256": entry["sha256"],
                "first_pass_sha256": entry["sha256"],
                "second_pass_sha256": entry["second_pass_sha256"],
                "all_match": True,
                "byte_size": entry["byte_size"],
                "raw_rewritten": False,
                "sidecar_rewritten": False,
            },
        )

    hotpot_spec = next(
        spec for spec in base.SOURCES if spec.dataset_id == "hotpotqa"
    )
    hotpot_destination = (
        root / "raw" / "hotpotqa" / "hotpot_train_v1.1.json"
    )
    try:
        curl_path = pathlib.Path(str(preflight["curl_exe"]))
        transport = acquire_hotpot_with_curl(
            hotpot_destination,
            acquisition_log,
            curl_path=curl_path,
        )
        first_hash = base.sha256_file(hotpot_destination)
        validation = base.validate_hotpot(
            hotpot_destination, hotpot_spec
        )
        second_hash = base.sha256_file(hotpot_destination)
        byte_size_second = hotpot_destination.stat().st_size
        if first_hash != second_hash:
            raise base.VerificationError(
                "HotpotQA first-pass and second-pass SHA-256 differ"
            )
        if byte_size_second != transport["byte_size"]:
            raise base.VerificationError(
                "HotpotQA byte size changed after acquisition"
            )
        base.append_jsonl(
            validation_log,
            {
                "event": "HOTPOTQA_VALIDATION_A1",
                "amendment_id": AMENDMENT_ID,
                "source": asdict(hotpot_spec),
                "validation": validation,
            },
        )
        base.append_jsonl(
            hash_log,
            {
                "event": "HOTPOTQA_HASH_VERIFICATION_A1",
                "amendment_id": AMENDMENT_ID,
                "relative_filename": hotpot_spec.relative_filename,
                "sha256_during_download": None,
                "first_pass_sha256": first_hash,
                "second_pass_sha256": second_hash,
                "all_available_passes_match": True,
                "byte_size": byte_size_second,
            },
        )
        base.write_sha256_sidecar(hotpot_destination, first_hash)
        base.make_read_only(hotpot_destination)
        if not base.is_read_only(hotpot_destination):
            raise base.VerificationError(
                "HotpotQA raw file could not be verified as read-only"
            )
        entry = {
            "dataset_id": hotpot_spec.dataset_id,
            "authoritative_source": hotpot_spec.official_url,
            "requested_url": transport["requested_url"],
            "final_url": transport["final_url"],
            "repository_commit_or_file_version": (
                hotpot_spec.repository_commit_or_file_version
            ),
            "source_split_or_task_partition": (
                hotpot_spec.source_split_or_partition
            ),
            "language": hotpot_spec.language,
            "relative_filename": hotpot_spec.relative_filename,
            "local_raw_path": (
                hotpot_destination.relative_to(root).as_posix()
            ),
            "byte_size": byte_size_second,
            "sha256": first_hash,
            "second_pass_sha256": second_hash,
            "record_count": validation["record_count"],
            "acquisition_timestamp_utc": transport[
                "acquisition_timestamp_utc"
            ],
            "license": hotpot_spec.license,
            "raw_immutable_status": "READ_ONLY",
            "raw_immutable_verified": True,
            "validation_status": "VERIFIED",
            "transport_metadata": transport,
            "schema_validation": validation,
        }
        entries_by_dataset["hotpotqa"].append(entry)
        source_attempts.append(
            {
                "source": asdict(hotpot_spec),
                "result": "SUCCESS",
                "entry": entry,
            }
        )
    except Exception as exc:
        failure = {
            "source": asdict(hotpot_spec),
            "result": "FAILED",
            "error_type": type(exc).__name__,
            "error": str(exc),
            "timestamp_utc": utc_now(),
            "amendment_id": AMENDMENT_ID,
        }
        source_attempts.append(failure)
        base.append_jsonl(acquisition_log, failure)

    manifest_results: dict[str, Any] = {}
    if failure is None:
        for dataset_id in ("rgb", "hotpotqa"):
            document = _manifest_document(
                dataset_id, entries_by_dataset[dataset_id]
            )
            manifest_path = (
                manifests / f"{dataset_id}_raw_dataset_manifest.json"
            )
            manifest_hash = base.write_canonical_json(
                manifest_path, document
            )
            base.write_sha256_sidecar(manifest_path, manifest_hash)
            second_manifest_hash = base.sha256_file(manifest_path)
            if second_manifest_hash != manifest_hash:
                raise base.VerificationError(
                    f"Manifest second-pass hash mismatch: {manifest_path}"
                )
            manifest_results[dataset_id] = {
                "manifest_path": manifest_path.relative_to(root).as_posix(),
                "manifest_sha256": manifest_hash,
                "second_pass_manifest_sha256": second_manifest_hash,
                "status": "VERIFIED",
            }
            base.append_jsonl(
                hash_log,
                {
                    "event": "MANIFEST_HASH_VERIFICATION_A1",
                    "amendment_id": AMENDMENT_ID,
                    "dataset_id": dataset_id,
                    "manifest_path": (
                        manifest_path.relative_to(root).as_posix()
                    ),
                    "first_pass_sha256": manifest_hash,
                    "second_pass_sha256": second_manifest_hash,
                    "all_match": True,
                },
            )

    passed = failure is None
    status_report = {
        "decision_id": base.DECISION_ID,
        "protocol_version": base.PROTOCOL_VERSION,
        "amendment_id": AMENDMENT_ID,
        "amendment_scope": (
            "TRANSPORT_ONLY_LARGE_FILE_ACQUISITION_AND_EXISTING_FILE_REUSE"
        ),
        "research_configuration_changed": False,
        "run_started_utc": run_started,
        "run_finished_utc": utc_now(),
        "overall_status": (
            "PASSED_PENDING_CHAT_REVIEW" if passed else "BLOCKED"
        ),
        "cp0_04b_technical_execution": (
            "PASSED_PENDING_CHAT_REVIEW" if passed else "BLOCKED"
        ),
        "cp0_04_overall": (
            "OPEN_PENDING_CHAT_REVIEW"
            if passed
            else "OPEN_NOT_FROZEN"
        ),
        "cp0_05_status": (
            "BLOCKED_PENDING_CHAT_REVIEW" if passed else "BLOCKED"
        ),
        "formal_freeze_authority": (
            "AUTHORITATIVE_CHATGPT_PROJECT_CONVERSATION"
        ),
        "prior_blocked_run": {
            "run_started_utc": prior_status.get("run_started_utc"),
            "run_finished_utc": prior_status.get("run_finished_utc"),
            "overall_status": prior_status.get("overall_status"),
            "failure_count": prior_status.get("failure_count"),
            "failures": prior_status.get("failures", []),
        },
        "source_attempts": source_attempts,
        "manifest_results": manifest_results,
        "failure_count": 0 if passed else 1,
        "failures": [] if passed else [failure],
    }
    base.write_canonical_json(
        reports / "cp0_04b_execution_status.json", status_report
    )
    report = base.render_execution_report(status_report)
    amendment_lines = [
        "",
        "## CP0-04B-A1 amendment audit",
        "",
        "- Amendment: `CP0-04B-A1`",
        "- Scope: transport-only large-file acquisition and "
        "existing-file reuse.",
        "- Existing RGB raw files rewritten: `False`",
        "- Existing RGB SHA-256 sidecars rewritten: `False`",
        "- Research configuration changed: `False`",
        "- HotpotQA transport: `WINDOWS_CURL_EXE_RESUMABLE_STREAM`",
        "- Maximum HotpotQA acquisition attempts: `3`",
        "- Redirect following: `False`",
        f"- Effective final host required: `{HOTPOT_HOST}`",
        "",
    ]
    (reports / "CP0-04B_execution_report.md").write_text(
        report + "\n".join(amendment_lines),
        encoding="utf-8",
        newline="\n",
    )
    print(json.dumps(status_report, ensure_ascii=False, indent=2))
    return 0 if passed else 2


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--root",
        type=pathlib.Path,
        default=pathlib.Path(__file__).resolve().parent,
    )
    args = parser.parse_args()
    try:
        return execute(args.root)
    except base.VerificationError as exc:
        print(
            json.dumps(
                {
                    "amendment_id": AMENDMENT_ID,
                    "overall_status": "BLOCKED",
                    "error_type": type(exc).__name__,
                    "error": str(exc),
                    "cp0_04_overall": "OPEN_NOT_FROZEN",
                    "cp0_05_status": "BLOCKED",
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
