"""Fail-closed r001-to-r002 continuation controls."""

from __future__ import annotations

import hashlib
import io
import json
import re
import zipfile
from pathlib import Path
from typing import Any, Mapping


SECRET_KEYS = {
    "api_key", "authorization", "proxy_authorization", "cookie",
    "set_cookie", "access_token", "bearer_token",
}


def inspect_r001_return(path: Path, expected_zip_sha256: str) -> dict[str, Any]:
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected_zip_sha256:
        raise ValueError("r001 ZIP hash mismatch")
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        if archive.testzip() is not None:
            raise ValueError("r001 ZIP CRC mismatch")
        sums = archive.read("SHA256SUMS.txt").decode("utf-8").splitlines()
        mismatches = []
        for line in sums:
            expected, member = line.split("  ", 1)
            if hashlib.sha256(archive.read(member)).hexdigest() != expected:
                mismatches.append(member)
        if mismatches:
            raise ValueError("r001 internal SHA256 mismatch")
        question = json.loads(archive.read("QUESTION_RECORD_PUBLIC.json"))
        selection = json.loads(archive.read("SELECTION_MANIFEST.json"))
        packages = []
        for run_id in ("run_1", "run_2", "run_3"):
            member = f"evidence_packages/{run_id}.json"
            package_data = archive.read(member)
            package = json.loads(package_data)
            packages.append(
                {
                    "run_id": run_id,
                    "package_id": package["package_id"],
                    "package_record_id": package["package_record_id"],
                    "member": member,
                    "member_sha256": hashlib.sha256(package_data).hexdigest(),
                }
            )
    if selection["selected_count"] != 1 or selection["selected_question_id"] != question["question_id"]:
        raise ValueError("r001 locked question identity mismatch")
    return {
        "r001_zip_path": str(path),
        "r001_zip_sha256": expected_zip_sha256,
        "cluster_id": question["question_cluster_id"],
        "question_id": question["question_id"],
        "question_text": question["question_text"],
        "selection_digest": selection["selection_digest"],
        "evidence_packages": packages,
        "internal_sha256s_pass": True,
    }


def credential_gate(environment: Mapping[str, str]) -> dict[str, Any]:
    present = "OPENAI_API_KEY" in environment
    return {
        "status": "READY_FOR_PROVIDER_EXECUTION" if present else "BLOCKED_PROVIDER_CREDENTIAL_OR_BILLING",
        "credential_name": "OPENAI_API_KEY",
        "credential_name_present": present,
        "credential_value_accessed": False,
        "provider_attempt_count": 0,
        "network_attempt_count": 0,
    }


def build_blocker_records(inherited: dict[str, Any], credential: dict[str, Any]) -> dict[str, Any]:
    if credential.get("status") != "BLOCKED_PROVIDER_CREDENTIAL_OR_BILLING":
        raise ValueError("blocker records require missing credential")
    packages = inherited.get("evidence_packages")
    if not isinstance(packages, list) or len(packages) != 3:
        raise ValueError("exactly three inherited evidence packages required")
    return {
        "execution_status": {
            "terminal_status": "BLOCKED_PROVIDER_CREDENTIAL_OR_BILLING",
            "continuation_revision": "r002",
            "inherited_cluster_id": inherited["cluster_id"],
            "inherited_question_id": inherited["question_id"],
            "inherited_selection_digest": inherited["selection_digest"],
            "question_selection_count": 1,
            "retrieval_repeated": False,
            "evidence_package_count": 3,
            "provider_attempt_count": 0,
            "network_attempt_count": 0,
            "credential_value_accessed": False,
            "formal_cluster_execution_complete": False,
            "cost_settlement_complete": True,
        },
        "call_plan": {
            "generator_calls": 3,
            "evidence_support_calls": 3,
            "answer_equivalence_calls": "0_TO_3_AS_NEEDED",
            "logical_call_count_range": [6, 9],
            "attempt_limit_per_logical_call": 2,
            "cluster_attempt_limit": 18,
            "executed_logical_call_count": 0,
            "executed_provider_attempt_count": 0,
        },
    }


def scan_secret_free(value: Any) -> bool:
    if isinstance(value, dict):
        for key, child in value.items():
            if str(key).casefold().replace("-", "_") in SECRET_KEYS:
                raise ValueError("secret field prohibited")
            scan_secret_free(child)
    elif isinstance(value, list):
        for child in value:
            scan_secret_free(child)
    elif isinstance(value, str) and re.search(r"(?i)\bbearer\s+\S+|\bsk-[A-Za-z0-9_-]{8,}", value):
        raise ValueError("secret-shaped value prohibited")
    return True


def deterministic_zip_bytes(root: Path) -> tuple[bytes, list[str]]:
    files = sorted((path for path in root.rglob("*") if path.is_file()), key=lambda path: path.relative_to(root).as_posix())
    members = [path.relative_to(root).as_posix() for path in files]
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path, member in zip(files, members, strict=True):
            info = zipfile.ZipInfo(member, date_time=(1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, path.read_bytes(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    return buffer.getvalue(), members
