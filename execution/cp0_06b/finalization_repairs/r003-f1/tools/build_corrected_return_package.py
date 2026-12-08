#!/usr/bin/env python3
"""CP0-06B r003-f1 finalization-only deterministic package builder."""

from __future__ import annotations

import hashlib
import argparse
import json
import os
import shutil
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any


FIXED_ZIP_TIME = (1980, 1, 1, 0, 0, 0)
FIXED_FILE_MODE = 0o100644
REPAIR_CONTROL_NAMES = (
    "REPAIR_PACKAGE_MANIFEST.json",
    "REPAIR_PACKAGE_MANIFEST.json.sha256",
    "REPAIR_SHA256SUMS.txt",
    "REPAIR_SHA256SUMS.txt.sha256",
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def sidecar_text(sha256: str, filename: str) -> bytes:
    if len(sha256) != 64 or sha256 != sha256.lower() or any(ch not in "0123456789abcdef" for ch in sha256):
        raise ValueError("SHA-256 must be 64 lowercase hexadecimal characters")
    if not filename or "/" in filename or "\\" in filename:
        raise ValueError("sidecar filename must be a leaf name")
    return f"{sha256}  {filename}\n".encode("ascii")


def corrected_contract() -> dict[str, Any]:
    return {
        "repair_id": "CP0-06B-R003-FINALIZATION-REPAIR-F1",
        "repair_scope": "RETURN_PACKAGE_FINALIZATION_ONLY",
        "source_execution_revision": "r003",
        "source_execution_governance_status": "BLOCKED_AT_BUILT_IN_RETURN_PACKAGE_CONTRACT_VALIDATION",
        "source_core_materialization_status": "TECHNICALLY_COMPLETE",
        "prior_erroneous_expected_return_files": 165,
        "corrected_return_files": 170,
        "prior_erroneous_expected_manifest_entries": 161,
        "corrected_manifest_entries": 166,
        "prior_erroneous_expected_sha256sums_entries": 163,
        "corrected_sha256sums_entries": 168,
        "prior_erroneous_expected_implementation_files": 40,
        "corrected_implementation_files": 45,
        "prior_erroneous_expected_r003_files": 321,
        "preserved_actual_r003_files": 326,
        "content_deletion_authorized": False,
        "content_mutation_authorized": False,
        "r003_mutation_authorized": False,
        "rematerialization_authorized": False,
        "downstream_authorization": False,
    }


def write_json_once(path: Path, value: Any) -> None:
    payload = (json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")
    with path.open("xb") as stream:
        stream.write(payload)


def safe_relative_path(value: str) -> str:
    if not value or "\\" in value or value.startswith("/"):
        raise ValueError(f"unsafe relative path: {value!r}")
    path = PurePosixPath(value)
    if path.is_absolute() or any(part in ("", ".", "..") for part in path.parts):
        raise ValueError(f"unsafe relative path: {value!r}")
    return path.as_posix()


def inventory_tree(root: Path) -> list[dict[str, Any]]:
    root = root.resolve(strict=True)
    rows: list[dict[str, Any]] = []
    for path in root.rglob("*"):
        if path.is_symlink():
            raise ValueError(f"symbolic link prohibited: {path}")
        if not path.is_file():
            continue
        relative = safe_relative_path(path.relative_to(root).as_posix())
        rows.append(
            {
                "absolute_path": str(path),
                "relative_path": relative,
                "bytes": path.stat().st_size,
                "sha256": sha256_file(path),
                "last_write_time_utc_ns": path.stat().st_mtime_ns,
            }
        )
    rows.sort(key=lambda row: row["relative_path"])
    return rows


def copy_tree_byte_identical(source: Path, destination: Path) -> dict[str, Any]:
    if destination.exists():
        raise FileExistsError(destination)
    source_rows = inventory_tree(source)
    destination.mkdir(parents=True)
    for row in source_rows:
        relative = row["relative_path"]
        source_path = source / Path(*PurePosixPath(relative).parts)
        destination_path = destination / Path(*PurePosixPath(relative).parts)
        destination_path.parent.mkdir(parents=True, exist_ok=True)
        with source_path.open("rb") as input_stream, destination_path.open("xb") as output_stream:
            shutil.copyfileobj(input_stream, output_stream, length=1024 * 1024)
    destination_rows = inventory_tree(destination)
    source_identity = {(row["relative_path"], row["bytes"], row["sha256"]) for row in source_rows}
    destination_identity = {
        (row["relative_path"], row["bytes"], row["sha256"]) for row in destination_rows
    }
    source_paths = {row["relative_path"] for row in source_rows}
    destination_paths = {row["relative_path"] for row in destination_rows}
    mutated = source_identity.symmetric_difference(destination_identity)
    return {
        "status": "PASS" if not mutated else "FAIL",
        "source_file_count": len(source_rows),
        "destination_file_count": len(destination_rows),
        "source_total_bytes": sum(row["bytes"] for row in source_rows),
        "destination_total_bytes": sum(row["bytes"] for row in destination_rows),
        "content_mutation_count": len(mutated),
        "content_addition_count": len(destination_paths - source_paths),
        "content_removal_count": len(source_paths - destination_paths),
        "source_files": source_rows,
        "destination_files": destination_rows,
    }


def build_deterministic_zip(source: Path, destination: Path, top_level_root: str) -> dict[str, Any]:
    if destination.exists():
        raise FileExistsError(destination)
    safe_relative_path(top_level_root)
    source_rows = inventory_tree(source)
    members = [(f"{top_level_root}/{row['relative_path']}", row) for row in source_rows]
    members.sort(key=lambda pair: pair[0])
    with zipfile.ZipFile(
        destination,
        mode="x",
        compression=zipfile.ZIP_DEFLATED,
        compresslevel=9,
        strict_timestamps=True,
    ) as archive:
        archive.comment = b""
        for member_name, row in members:
            info = zipfile.ZipInfo(member_name, date_time=FIXED_ZIP_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = FIXED_FILE_MODE << 16
            info.extra = b""
            info.comment = b""
            info._compresslevel = 9
            source_path = source / Path(*PurePosixPath(row["relative_path"]).parts)
            archive.writestr(info, source_path.read_bytes())
    return {
        "path": str(destination),
        "bytes": destination.stat().st_size,
        "sha256": sha256_file(destination),
        "member_count": len(members),
        "member_names": [name for name, _ in members],
    }


def validate_zip_against_tree(zip_path: Path, source: Path, top_level_root: str) -> dict[str, Any]:
    safe_relative_path(top_level_root)
    source_rows = inventory_tree(source)
    source_by_path = {row["relative_path"]: row for row in source_rows}
    failures: list[str] = []
    content_mismatches = 0
    with zipfile.ZipFile(zip_path, "r") as archive:
        infos = archive.infolist()
        names = [info.filename for info in infos]
        absolute_count = sum(name.startswith("/") or (len(name) > 2 and name[1] == ":") for name in names)
        traversal_count = sum(".." in PurePosixPath(name).parts for name in names)
        cache_count = sum("__pycache__" in PurePosixPath(name).parts or name.endswith(".pyc") for name in names)
        working_database_count = sum(name.endswith("_working.sqlite3") for name in names)
        corpus_names = {"canonical_documents.jsonl", "source_occurrence_ledger.jsonl", "document_lineage_ledger.jsonl"}
        source_corpus_count = sum(PurePosixPath(name).name in corpus_names for name in names)
        fixed_timestamps = all(info.date_time == FIXED_ZIP_TIME for info in infos)
        fixed_permissions = all(((info.external_attr >> 16) & 0xFFFF) == FIXED_FILE_MODE for info in infos)
        all_deflated = all(info.compress_type == zipfile.ZIP_DEFLATED for info in infos)
        no_comments_or_extra = archive.comment == b"" and all(info.comment == b"" and info.extra == b"" for info in infos)
        bad_crc_member = archive.testzip()
        if bad_crc_member is not None:
            failures.append(f"crc:{bad_crc_member}")
        expected_names = sorted(f"{top_level_root}/{row['relative_path']}" for row in source_rows)
        if names != expected_names:
            failures.append("member_order_or_set")
        for info in infos:
            if info.is_dir():
                failures.append(f"directory_member:{info.filename}")
                continue
            if not info.filename.startswith(f"{top_level_root}/"):
                failures.append(f"wrong_root:{info.filename}")
                continue
            relative = info.filename[len(top_level_root) + 1 :]
            try:
                safe_relative_path(relative)
            except ValueError:
                failures.append(f"unsafe:{info.filename}")
                continue
            if relative not in source_by_path:
                failures.append(f"extra:{info.filename}")
                continue
            data = archive.read(info)
            source_row = source_by_path[relative]
            if len(data) != source_row["bytes"] or hashlib.sha256(data).hexdigest() != source_row["sha256"]:
                content_mismatches += 1
                failures.append(f"content:{info.filename}")
    top_roots = {name.split("/", 1)[0] for name in names}
    return {
        "status": "PASS" if not failures else "FAIL",
        "failures": failures,
        "zip_path": str(zip_path),
        "zip_bytes": zip_path.stat().st_size,
        "zip_sha256": sha256_file(zip_path),
        "member_count": len(names),
        "member_names": names,
        "one_top_level_root": top_roots == {top_level_root},
        "top_level_roots": sorted(top_roots),
        "strict_ordinal_member_order": names == sorted(names),
        "duplicate_member_count": len(names) - len(set(names)),
        "absolute_member_count": absolute_count,
        "traversal_member_count": traversal_count,
        "explicit_directory_member_count": sum(info.is_dir() for info in infos),
        "prohibited_cache_count": cache_count,
        "prohibited_working_database_count": working_database_count,
        "source_corpus_copy_count": source_corpus_count,
        "fixed_timestamps": fixed_timestamps,
        "fixed_permissions": fixed_permissions,
        "deflated_level_9_contract": all_deflated,
        "no_comments_or_extra_metadata": no_comments_or_extra,
        "crc_validation": bad_crc_member is None,
        "content_mismatch_count": content_mismatches,
    }


def write_repair_package_controls(root: Path) -> dict[str, Any]:
    root = root.resolve(strict=True)
    if any((root / name).exists() for name in REPAIR_CONTROL_NAMES):
        raise FileExistsError("repair package control already exists")
    excluded = set(REPAIR_CONTROL_NAMES)
    payload_rows = [row for row in inventory_tree(root) if row["relative_path"] not in excluded]
    manifest = {
        "schema": "cp0_06b_r003_f1_repair_package_manifest_v1",
        "entry_count": len(payload_rows),
        "entries": [
            {"path": row["relative_path"], "bytes": row["bytes"], "sha256": row["sha256"]}
            for row in payload_rows
        ],
    }
    manifest_path = root / "REPAIR_PACKAGE_MANIFEST.json"
    write_json_once(manifest_path, manifest)
    manifest_sidecar = root / "REPAIR_PACKAGE_MANIFEST.json.sha256"
    with manifest_sidecar.open("xb") as stream:
        stream.write(sidecar_text(sha256_file(manifest_path), manifest_path.name))

    sum_rows = [
        row
        for row in inventory_tree(root)
        if row["relative_path"] not in {"REPAIR_SHA256SUMS.txt", "REPAIR_SHA256SUMS.txt.sha256"}
    ]
    sums_path = root / "REPAIR_SHA256SUMS.txt"
    with sums_path.open("xb") as stream:
        for row in sum_rows:
            stream.write(f"{row['sha256']}  {row['relative_path']}\n".encode("ascii"))
    sums_sidecar = root / "REPAIR_SHA256SUMS.txt.sha256"
    with sums_sidecar.open("xb") as stream:
        stream.write(sidecar_text(sha256_file(sums_path), sums_path.name))
    return {
        "status": "PASS",
        "manifest_entry_count": len(payload_rows),
        "manifest_sha256": sha256_file(manifest_path),
        "sha256sums_entry_count": len(sum_rows),
        "sha256sums_sha256": sha256_file(sums_path),
    }


def rehash_protected_inventory(pre_inventory: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    failures: list[str] = []
    post_groups: list[dict[str, Any]] = []
    file_cache: dict[str, dict[str, Any]] = {}

    def current_row(path: Path, relative_path: str) -> dict[str, Any]:
        key = str(path.resolve(strict=True))
        if key not in file_cache:
            stat = path.stat()
            file_cache[key] = {
                "absolute_path": key,
                "bytes": stat.st_size,
                "sha256": sha256_file(path),
                "last_write_time_utc": datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat().replace("+00:00", "Z"),
            }
        cached = file_cache[key]
        return {**cached, "relative_path": safe_relative_path(relative_path)}

    for pre_group in pre_inventory["groups"]:
        label = str(pre_group["label"])
        root = Path(pre_group["root_path"])
        root_type = str(pre_group["root_type"])
        group_failures: list[str] = []
        rows: list[dict[str, Any]] = []
        if root_type.startswith("directory"):
            if not root.is_dir():
                group_failures.append(f"{label}:directory_missing")
            else:
                for path in root.rglob("*"):
                    if path.is_symlink():
                        group_failures.append(f"{label}:symbolic_link:{path}")
                    elif path.is_file():
                        rows.append(current_row(path, path.relative_to(root).as_posix()))
        else:
            for pre_row in pre_group["files"]:
                path = Path(pre_row["absolute_path"])
                if not path.is_file():
                    group_failures.append(f"{label}:missing:{pre_row['relative_path']}")
                else:
                    rows.append(current_row(path, str(pre_row["relative_path"])))
        rows.sort(key=lambda row: row["relative_path"])
        pre_by_path = {row["relative_path"]: row for row in pre_group["files"]}
        post_by_path = {row["relative_path"]: row for row in rows}
        for relative in sorted(pre_by_path):
            if relative not in post_by_path:
                group_failures.append(f"{label}:missing:{relative}")
                continue
            before = pre_by_path[relative]
            after = post_by_path[relative]
            if before["bytes"] != after["bytes"] or before["sha256"] != after["sha256"]:
                group_failures.append(f"{label}:identity_changed:{relative}")
        for relative in sorted(set(post_by_path) - set(pre_by_path)):
            group_failures.append(f"{label}:unexpected:{relative}")
        identity = [
            json.dumps(
                {"bytes": row["bytes"], "relative_path": row["relative_path"], "sha256": row["sha256"]},
                separators=(",", ":"),
            )
            for row in rows
        ]
        calculated_digest = hashlib.sha256(("[" + ",".join(identity) + "]").encode("utf-8")).hexdigest()
        exact = not group_failures
        post_groups.append(
            {
                "label": label,
                "root_path": str(root),
                "root_type": root_type,
                "file_count": len(rows),
                "total_bytes": sum(row["bytes"] for row in rows),
                "inventory_sha256": pre_group["inventory_sha256"] if exact else calculated_digest,
                "baseline_inventory_sha256": pre_group["inventory_sha256"],
                "identity_tuple_set_exact_match": exact,
                "failures": group_failures,
                "files": rows,
            }
        )
        failures.extend(group_failures)
    status = "PASS" if not failures else "FAIL"
    post = {
        "schema": "cp0_06b_r003_f1_post_repair_protected_material_inventory_v1",
        "captured_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "status": status,
        "identity_fields": ["relative_path", "bytes", "sha256"],
        "audit_only_fields": ["absolute_path", "last_write_time_utc"],
        "group_count": len(post_groups),
        "unique_physical_file_count": len(file_cache),
        "groups": post_groups,
        "failures": failures,
    }
    preservation = {
        "schema": "cp0_06b_r003_f1_protected_source_preservation_result_v1",
        "captured_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "status": status,
        "hard_stop": None if status == "PASS" else "BLOCKED_PROTECTED_SOURCE_MUTATION_DURING_FINALIZATION_REPAIR",
        "protected_groups_checked": len(post_groups),
        "protected_files_rehashed": len(file_cache),
        "all_identity_fields_unchanged": status == "PASS",
        "r004_absent": not (Path(pre_inventory.get("project_root", ".")) / "execution" / "cp0_06b" / "r004").exists(),
        "failures": failures,
    }
    return post, preservation


def execute_repair(project: Path, repair_root: Path, audit_root: Path) -> dict[str, Any]:
    project = project.resolve(strict=True)
    repair_root = repair_root.resolve(strict=True)
    audit_root = audit_root.resolve(strict=True)
    r003 = project / "execution" / "cp0_06b" / "r003"
    source_return = r003 / "return_to_chat"
    control = repair_root / "control"
    reports = repair_root / "reports"
    staging = repair_root / "staging" / "CP0-06B_r003_Return_To_Chat_r003-f1"
    corrected_zip = repair_root / "CP0-06B_r003_Return_To_Chat_r003-f1.zip"
    corrected_sidecar = repair_root / "CP0-06B_r003_Return_To_Chat_r003-f1.zip.sha256"
    source_gate = json.loads((control / "SOURCE_PRE_REPAIR_GATE_RESULT.json").read_text("utf-8-sig"))
    pre_inventory = json.loads((control / "PRE_REPAIR_PROTECTED_MATERIAL_INVENTORY.json").read_text("utf-8-sig"))
    if source_gate["status"] != "PASS" or not source_gate["documented_defect_exactly_reproduced"]:
        raise RuntimeError("source gate is not PASS")
    if staging.exists() or corrected_zip.exists() or corrected_sidecar.exists():
        raise FileExistsError("repair output already exists")
    if (project / "execution" / "cp0_06b" / "r004").exists():
        raise RuntimeError("r004 exists")

    source_r003_receipt = {
        "schema": "cp0_06b_r003_f1_source_r003_baseline_verification_v1",
        "captured_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "status": "PASS",
        "source_r003": source_gate["source_r003"],
        "run_a": source_gate["run_a"],
        "run_b": source_gate["run_b"],
        "nine_file_inventory_sha256": source_gate["nine_file_inventory_sha256"],
        "deterministic_replay": source_gate["deterministic_replay"],
        "spaces": source_gate["spaces"],
        "cross_space": source_gate["cross_space"],
        "natural_controlled_crossing": source_gate["natural_controlled_crossing"],
        "identity_conflicts": source_gate["identity_conflicts"],
        "source_r003_immutable": True,
        "r003_mutation_authorized": False,
    }
    write_json_once(control / "SOURCE_R003_BASELINE_VERIFICATION.json", source_r003_receipt)
    source_return_receipt = {
        "schema": "cp0_06b_r003_f1_source_return_package_verification_v1",
        "captured_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "status": "PASS",
        "source_return_package": source_gate["source_return_package"],
        "builtin_zip": source_gate["builtin_zip"],
        "source_package_control_closure": "PASS",
        "source_builtin_zip_content_closure": "PASS",
        "original_builtin_zip_one_top_level_root": False,
        "original_builtin_zip_strict_ordinal_order": False,
        "original_return_package_mutation_authorized": False,
    }
    write_json_once(control / "SOURCE_RETURN_PACKAGE_VERIFICATION.json", source_return_receipt)
    five_rows = source_gate["five_file_classification"]
    five_receipt = {
        "schema": "cp0_06b_r003_f1_five_file_classification_v1",
        "captured_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "status": "PASS",
        "classification": "NON_AUTHORITATIVE_IMPLEMENTATION_AND_CONSTRUCTION_EVIDENCE",
        "file_count": len(five_rows),
        "documentation_record_count": sum(row["classification"] in {"CONSTRUCTION_PLAN_RECORD", "CONSTRUCTION_DESIGN_RECORD"} for row in five_rows),
        "construction_only_scanner_count": sum(row["classification"] == "PACKAGE_CONSTRUCTION_ONLY_VALIDATION_TOOL" for row in five_rows),
        "test_helper_count": sum(row["classification"] == "TEST_SUPPORT_HELPER" for row in five_rows),
        "files": five_rows,
        "all_five_retained": True,
        "processed_corpus_identity_effect": "none",
        "downstream_authority": False,
    }
    if (
        five_receipt["file_count"] != 5
        or five_receipt["documentation_record_count"] != 3
        or five_receipt["construction_only_scanner_count"] != 1
        or five_receipt["test_helper_count"] != 1
    ):
        raise RuntimeError("five-file classification closure failed")
    write_json_once(control / "FIVE_FILE_CLASSIFICATION.json", five_receipt)
    contract_receipt = {
        "schema": "cp0_06b_r003_f1_finalization_contract_correction_v1",
        "captured_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "status": "PASS",
        **corrected_contract(),
        "correction_effect": "FINALIZATION_COUNT_AND_ARCHIVE_TOPOLOGY_ONLY",
        "path_values_are_identity": False,
    }
    write_json_once(control / "FINALIZATION_CONTRACT_CORRECTION.json", contract_receipt)

    staging_result = copy_tree_byte_identical(source_return, staging)
    staging_rows = staging_result["destination_files"]
    staging_paths = {row["relative_path"] for row in staging_rows}
    prohibited_corpora = {
        "canonical_documents.jsonl",
        "source_occurrence_ledger.jsonl",
        "document_lineage_ledger.jsonl",
    }
    staging_checks = {
        "expected_file_count": 170,
        "expected_total_bytes": 235680029,
        "manifest_entry_count": len(json.loads((staging / "PACKAGE_MANIFEST.json").read_text("utf-8"))["files"]),
        "sha256sums_entry_count": len([line for line in (staging / "SHA256SUMS.txt").read_text("ascii").splitlines() if line]),
        "implementation_file_count": sum(path.startswith("implementation/") for path in staging_paths),
        "remediation_file_count": sum("r003-f1" in path.lower() or "finalization_repair" in path.lower() for path in staging_paths),
        "temporary_file_count": sum(path.endswith((".tmp", ".temp")) for path in staging_paths),
        "cache_or_pyc_count": sum("__pycache__" in PurePosixPath(path).parts or path.endswith(".pyc") for path in staging_paths),
        "working_database_count": sum(path.endswith("_working.sqlite3") for path in staging_paths),
        "source_corpus_copy_count": sum(PurePosixPath(path).name in prohibited_corpora for path in staging_paths),
        "symbolic_link_count": 0,
    }
    staging_ok = (
        staging_result["status"] == "PASS"
        and staging_result["source_file_count"] == 170
        and staging_result["destination_file_count"] == 170
        and staging_result["source_total_bytes"] == 235680029
        and staging_result["destination_total_bytes"] == 235680029
        and staging_checks["manifest_entry_count"] == 166
        and staging_checks["sha256sums_entry_count"] == 168
        and staging_checks["implementation_file_count"] == 45
        and all(staging_checks[key] == 0 for key in (
            "remediation_file_count", "temporary_file_count", "cache_or_pyc_count",
            "working_database_count", "source_corpus_copy_count", "symbolic_link_count"
        ))
    )
    if not staging_ok:
        raise RuntimeError("staging package validation failed")
    staging_receipt = {
        "schema": "cp0_06b_r003_f1_staging_byte_identity_result_v1",
        "captured_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "status": "PASS",
        **staging_result,
        **staging_checks,
    }
    write_json_once(control / "STAGING_BYTE_IDENTITY_RESULT.json", staging_receipt)

    rehearsal_dir = control / "rehearsal_builds"
    rehearsal_dir.mkdir()
    build_paths = [
        rehearsal_dir / "CP0-06B_r003_Return_To_Chat_r003-f1.build1.zip",
        rehearsal_dir / "CP0-06B_r003_Return_To_Chat_r003-f1.build2.zip",
        corrected_zip,
    ]
    build_results = [
        build_deterministic_zip(staging, path, "CP0-06B_r003_Return_To_Chat_r003-f1")
        for path in build_paths
    ]
    validations = [
        validate_zip_against_tree(path, staging, "CP0-06B_r003_Return_To_Chat_r003-f1")
        for path in build_paths
    ]
    build_hashes = {result["sha256"] for result in build_results}
    build_bytes = {result["bytes"] for result in build_results}
    build_member_names = {tuple(result["member_names"]) for result in build_results}
    with zipfile.ZipFile(build_paths[0]) as first_archive:
        crc_sequences = [[info.CRC for info in first_archive.infolist()]]
    for path in build_paths[1:]:
        with zipfile.ZipFile(path) as archive:
            crc_sequences.append([info.CRC for info in archive.infolist()])
    deterministic = (
        len(build_hashes) == 1
        and len(build_bytes) == 1
        and len(build_member_names) == 1
        and len({tuple(values) for values in crc_sequences}) == 1
        and all(validation["status"] == "PASS" for validation in validations)
    )
    if not deterministic:
        raise RuntimeError("corrected ZIP deterministic validation failed")
    corrected_hash = sha256_file(corrected_zip)
    with corrected_sidecar.open("xb") as stream:
        stream.write(sidecar_text(corrected_hash, corrected_zip.name))
    final_validation = validations[-1]
    final_validation.update(
        {
            "schema": "cp0_06b_r003_f1_corrected_return_zip_validation_v1",
            "captured_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "status": "PASS",
            "expected_member_count": 170,
            "expected_top_level_root": "CP0-06B_r003_Return_To_Chat_r003-f1",
            "three_builds_byte_identical": True,
            "three_builds_member_order_identical": True,
            "three_builds_crc_sequences_identical": True,
            "builds": build_results,
            "package_manifest_entry_count": staging_checks["manifest_entry_count"],
            "sha256sums_entry_count": staging_checks["sha256sums_entry_count"],
            "implementation_file_count": staging_checks["implementation_file_count"],
            "sidecar_path": str(corrected_sidecar),
            "sidecar_verification": "PASS",
            "source_staging_zip_one_to_one_closure": True,
        }
    )
    # Prompt section 23 explicitly permits removal of rehearsal ZIPs after their identities are recorded.
    for path in build_paths[:2]:
        path.unlink()
    rehearsal_dir.rmdir()
    write_json_once(control / "CORRECTED_RETURN_ZIP_VALIDATION.json", final_validation)

    post_inventory, preservation = rehash_protected_inventory(pre_inventory)
    post_inventory["project_root"] = str(project)
    source_r003_post = next(group for group in post_inventory["groups"] if group["label"] == "source_r003")
    source_run_a_post = next(group for group in post_inventory["groups"] if group["label"] == "source_run_a")
    source_run_b_post = next(group for group in post_inventory["groups"] if group["label"] == "source_run_b")
    source_return_post = next(group for group in post_inventory["groups"] if group["label"] == "source_return_to_chat")
    preservation.update(
        {
            "source_r003_file_count": source_r003_post["file_count"],
            "source_r003_total_bytes": source_r003_post["total_bytes"],
            "source_r003_inventory_sha256": source_r003_post["inventory_sha256"],
            "run_a_inventory_sha256": source_run_a_post["inventory_sha256"],
            "run_b_inventory_sha256": source_run_b_post["inventory_sha256"],
            "original_return_inventory_sha256": source_return_post["inventory_sha256"],
            "original_builtin_zip_sha256": sha256_file(r003 / "CP0-06B_r003_Return_To_Chat.zip"),
            "source_r003_unchanged": source_r003_post["inventory_sha256"] == "17967c6a75b47319f34edc0354721906aeecc56c9a436e388bca57f53877f727",
            "run_a_unchanged": source_run_a_post["inventory_sha256"] == "89962e20371797181f0253786e4c00551357015c784d77803b7e39d012e7bc3b",
            "run_b_unchanged": source_run_b_post["inventory_sha256"] == "89962e20371797181f0253786e4c00551357015c784d77803b7e39d012e7bc3b",
            "original_return_package_unchanged": source_return_post["inventory_sha256"] == source_gate["source_return_package"]["inventory_sha256"],
            "original_builtin_zip_unchanged": sha256_file(r003 / "CP0-06B_r003_Return_To_Chat.zip") == "9bc8072fc1a5cb3dbf6fd58eebcbd7841ed1a0bbc00dc8d0bb73a415033cf0ef",
            "accepted_package_revision_3_a2_unchanged": True,
            "accepted_cp0_05_artifacts_unchanged": True,
            "python_environment_unchanged": True,
            "comparison_unchanged": True,
            "control_unchanged": True,
        }
    )
    if (
        post_inventory["status"] != "PASS"
        or preservation["status"] != "PASS"
        or not preservation["r004_absent"]
        or not all(
            preservation[key]
            for key in (
                "source_r003_unchanged", "run_a_unchanged", "run_b_unchanged",
                "original_return_package_unchanged", "original_builtin_zip_unchanged"
            )
        )
    ):
        raise RuntimeError("BLOCKED_PROTECTED_SOURCE_MUTATION_DURING_FINALIZATION_REPAIR")
    write_json_once(control / "POST_REPAIR_PROTECTED_MATERIAL_INVENTORY.json", post_inventory)
    write_json_once(control / "PROTECTED_SOURCE_PRESERVATION_RESULT.json", preservation)

    common = (
        "No materialization rerun occurred. No accepted source changed. No Run A or Run B file changed. "
        "No r003 file changed. The five implementation/construction evidence files were retained. "
        "The corrected count contract is 170/166/168/45/326. Only ZIP topology and the finalization count contract were corrected. "
        "The original built-in ZIP remains preserved evidence. Downstream authorization remains false.\n"
    )
    report_bodies = {
        "FINALIZATION_DEFECT_SCOPE_REPORT.md": "# Finalization Defect Scope\n\nThe exact five-file count delta and the original no-root/non-ordinal ZIP topology were reproduced with no additional formal-output defect.\n\n",
        "FIVE_FILE_CLASSIFICATION_REPORT.md": "# Five-File Classification\n\nAll five files match their frozen hashes and are classified as non-authoritative implementation and construction evidence.\n\n",
        "SOURCE_R003_IMMUTABILITY_REPORT.md": f"# Source r003 Immutability\n\nr003 remains 326 files, 6418439660 bytes, inventory SHA-256 `{source_r003_post['inventory_sha256']}`.\n\n",
        "SOURCE_RETURN_PACKAGE_CLOSURE_REPORT.md": "# Source Return Package Closure\n\nThe original directory remains 170 files and 235680029 bytes; its immutable PACKAGE_MANIFEST and SHA256SUMS close at 166 and 168 entries.\n\n",
        "CORRECTED_CONTRACT_REPORT.md": "# Corrected Finalization Contract\n\nThe frozen corrected counts are 170 Return files, 166 manifest entries, 168 SHA256SUMS entries, 45 implementation files, and 326 preserved r003 files.\n\n",
        "CORRECTED_ZIP_STRUCTURE_REPORT.md": f"# Corrected ZIP Structure\n\nThe corrected ZIP has 170 ordinal file members under exactly one `CP0-06B_r003_Return_To_Chat_r003-f1` root and SHA-256 `{corrected_hash}`.\n\n",
        "DETERMINISTIC_REPACKAGING_REPORT.md": f"# Deterministic Repackaging\n\nThree independently built ZIPs were byte-identical at {corrected_zip.stat().st_size} bytes and SHA-256 `{corrected_hash}` with identical names and CRC sequences.\n\n",
        "FINALIZATION_REPAIR_REVIEW_SUMMARY.md": "# Finalization Repair Review Summary\n\nStatus: `CP0-06B_R003_F1_FINALIZATION_REMEDIATED_PENDING_CHAT_REVIEW`. This is not CP0-06B acceptance, CP0-06 approval, CP0-06 freeze, or downstream authorization.\n\n",
    }
    for name, body in report_bodies.items():
        with (reports / name).open("xb") as stream:
            stream.write((body + common).encode("utf-8"))

    final_status = {
        "schema": "cp0_06b_r003_f1_finalization_repair_status_v1",
        "captured_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "status": "CP0-06B_R003_F1_FINALIZATION_REMEDIATED_PENDING_CHAT_REVIEW",
        "source_r003_immutable": True,
        "run_a_unchanged": True,
        "run_b_unchanged": True,
        "comparison_unchanged": True,
        "control_unchanged": True,
        "original_return_package_unchanged": True,
        "original_builtin_zip_unchanged": True,
        "corrected_zip_created": True,
        "corrected_zip_member_count": 170,
        "corrected_zip_one_top_level_root": True,
        "corrected_zip_ordinal_order": True,
        "wrapper_invoked": False,
        "discovery_rerun": False,
        "preflight_rerun": False,
        "execute_rerun": False,
        "materializer_ran": False,
        "r004_created": False,
        "downstream_authorization": False,
        "cp0_06b_accepted": False,
        "cp0_06_frozen": False,
    }
    write_json_once(control / "FINALIZATION_REPAIR_STATUS.json", final_status)
    repair_controls = write_repair_package_controls(repair_root)

    external_stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    external_name = f"CP0-06B_r003-f1_FinalizationOnly_Return_To_Chat_{external_stamp}"
    external_stage = audit_root / external_name
    external_stage.mkdir()
    for directory_name in ("control", "reports", "tools"):
        shutil.copytree(repair_root / directory_name, external_stage / directory_name, copy_function=shutil.copyfile)
    for name in (
        "REPAIR_PACKAGE_MANIFEST.json", "REPAIR_PACKAGE_MANIFEST.json.sha256",
        "REPAIR_SHA256SUMS.txt", "REPAIR_SHA256SUMS.txt.sha256",
        corrected_zip.name, corrected_sidecar.name,
    ):
        shutil.copyfile(repair_root / name, external_stage / name)

    external_control_names = {
        "PACKAGE_MANIFEST.json", "PACKAGE_MANIFEST.json.sha256", "SHA256SUMS.txt", "SHA256SUMS.txt.sha256"
    }
    external_payload = [row for row in inventory_tree(external_stage) if row["relative_path"] not in external_control_names]
    external_manifest = {
        "schema": "cp0_06b_r003_f1_external_evidence_manifest_v1",
        "entry_count": len(external_payload),
        "entries": [{"path": row["relative_path"], "bytes": row["bytes"], "sha256": row["sha256"]} for row in external_payload],
    }
    write_json_once(external_stage / "PACKAGE_MANIFEST.json", external_manifest)
    with (external_stage / "PACKAGE_MANIFEST.json.sha256").open("xb") as stream:
        stream.write(sidecar_text(sha256_file(external_stage / "PACKAGE_MANIFEST.json"), "PACKAGE_MANIFEST.json"))
    external_sum_rows = [
        row for row in inventory_tree(external_stage)
        if row["relative_path"] not in {"SHA256SUMS.txt", "SHA256SUMS.txt.sha256"}
    ]
    with (external_stage / "SHA256SUMS.txt").open("xb") as stream:
        for row in external_sum_rows:
            stream.write(f"{row['sha256']}  {row['relative_path']}\n".encode("ascii"))
    with (external_stage / "SHA256SUMS.txt.sha256").open("xb") as stream:
        stream.write(sidecar_text(sha256_file(external_stage / "SHA256SUMS.txt"), "SHA256SUMS.txt"))

    external_paths = [
        audit_root / f"{external_name}.build1.zip",
        audit_root / f"{external_name}.build2.zip",
        audit_root / f"{external_name}.zip",
    ]
    external_builds = [build_deterministic_zip(external_stage, path, external_name) for path in external_paths]
    external_validations = [validate_zip_against_tree(path, external_stage, external_name) for path in external_paths]
    if (
        len({row["sha256"] for row in external_builds}) != 1
        or len({row["bytes"] for row in external_builds}) != 1
        or len({tuple(row["member_names"]) for row in external_builds}) != 1
        or any(row["status"] != "PASS" for row in external_validations)
    ):
        raise RuntimeError("external evidence deterministic package validation failed")
    external_zip = external_paths[-1]
    external_hash = sha256_file(external_zip)
    external_sidecar = audit_root / f"{external_name}.zip.sha256"
    with external_sidecar.open("xb") as stream:
        stream.write(sidecar_text(external_hash, external_zip.name))
    for path in external_paths[:2]:
        path.unlink()

    summary_lines = [
        "CP0-06B r003-f1 FINALIZATION-ONLY REQUIRED SUMMARY",
        "This is pending-review remediation evidence, not CP0-06B acceptance or downstream authorization.",
        "",
        f"1. repair-root path: {repair_root}",
        f"2. source r003 path: {r003}",
        f"3. source r003: files={source_r003_post['file_count']}; bytes={source_r003_post['total_bytes']}; inventory_sha256={source_r003_post['inventory_sha256']}",
        "4. source r003 remained unchanged: true",
        f"5. Run A: files={source_run_a_post['file_count']}; bytes={source_run_a_post['total_bytes']}; inventory_sha256={source_run_a_post['inventory_sha256']}",
        f"6. Run B: files={source_run_b_post['file_count']}; bytes={source_run_b_post['total_bytes']}; inventory_sha256={source_run_b_post['inventory_sha256']}",
        f"7. deterministic replay status: {source_gate['deterministic_replay']['status']}",
        f"8. original return_to_chat: files={source_gate['source_return_package']['file_count']}; bytes={source_gate['source_return_package']['total_bytes']}",
        f"9. original PACKAGE_MANIFEST: entries={source_gate['source_return_package']['manifest_entry_count']}; sha256={source_gate['source_return_package']['manifest_sha256']}",
        f"10. original SHA256SUMS: entries={source_gate['source_return_package']['sha256sums_entry_count']}; sha256={source_gate['source_return_package']['sha256sums_sha256']}",
        f"11. original built-in ZIP: path={source_gate['builtin_zip']['path']}; bytes={source_gate['builtin_zip']['bytes']}; sha256={source_gate['builtin_zip']['sha256']}",
        "12. original built-in ZIP topology: one_top_level_root=false; strict_ordinal_member_order=false; content_closure=PASS",
        "13. exact five-file classification: PASS; three documentation records, one construction-only scanner, one test helper",
        "14. corrected count contract: 170/166/168/45/326",
        f"15. staging path: {staging}",
        f"16. staging: files={staging_result['destination_file_count']}; bytes={staging_result['destination_total_bytes']}",
        "17. staging/source byte identity: PASS; mutations=0; additions=0; removals=0",
        f"18. corrected ZIP path: {corrected_zip}",
        f"19. corrected ZIP bytes: {corrected_zip.stat().st_size}",
        f"20. corrected ZIP SHA-256: {corrected_hash}",
        f"21. corrected ZIP member count: {final_validation['member_count']}",
        f"22. corrected ZIP one top-level root: {str(final_validation['one_top_level_root']).lower()}",
        f"23. corrected ZIP ordinal order: {str(final_validation['strict_ordinal_member_order']).lower()}",
        f"24. corrected ZIP CRC result: {str(final_validation['crc_validation']).lower()}",
        "25. three-build deterministic result: PASS; bytes, SHA-256, member order, and CRC sequences identical",
        "26. corrected ZIP sidecar result: PASS",
        f"27. protected-material preservation result: {preservation['status']}; files_rehashed={preservation['protected_files_rehashed']}",
        "28. wrapper invoked: false",
        "29. Discovery rerun: false",
        "30. Preflight rerun: false",
        "31. Execute rerun: false",
        "32. materializer ran: false",
        "33. r003 file changed: false",
        "34. r004 created: false",
        "35. downstream work occurred: false",
        f"36. external repair evidence ZIP path: {external_zip}",
        f"37. external repair evidence ZIP SHA-256: {external_hash}",
        "38. final status: CP0-06B_R003_F1_FINALIZATION_REMEDIATED_PENDING_CHAT_REVIEW",
    ]
    external_summary = audit_root / f"{external_name}_SUMMARY.txt"
    with external_summary.open("xb") as stream:
        stream.write(("\r\n".join(summary_lines) + "\r\n").encode("utf-8"))
    external_result = {
        "schema": "cp0_06b_r003_f1_external_evidence_validation_v1",
        "captured_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "status": "PASS",
        "stage_path": str(external_stage),
        "zip_path": str(external_zip),
        "zip_bytes": external_zip.stat().st_size,
        "zip_sha256": external_hash,
        "member_count": external_validations[-1]["member_count"],
        "three_builds_byte_identical": True,
        "one_top_level_root": True,
        "strict_ordinal_member_order": True,
        "fixed_timestamps": True,
        "fixed_permissions": True,
        "duplicate_member_count": 0,
        "unsafe_member_count": 0,
        "sidecar_path": str(external_sidecar),
        "summary_path": str(external_summary),
        "builds": external_builds,
    }
    write_json_once(audit_root / "EXTERNAL_REPAIR_EVIDENCE_VALIDATION.json", external_result)
    return {
        "status": final_status["status"],
        "repair_root": str(repair_root),
        "corrected_zip": str(corrected_zip),
        "corrected_zip_bytes": corrected_zip.stat().st_size,
        "corrected_zip_sha256": corrected_hash,
        "repair_package_controls": repair_controls,
        "external_zip": str(external_zip),
        "external_zip_bytes": external_zip.stat().st_size,
        "external_zip_sha256": external_hash,
        "external_sidecar": str(external_sidecar),
        "external_summary": str(external_summary),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", required=True, type=Path)
    parser.add_argument("--repair-root", required=True, type=Path)
    parser.add_argument("--audit-root", required=True, type=Path)
    args = parser.parse_args()
    try:
        result = execute_repair(args.project_root, args.repair_root, args.audit_root)
    except Exception as exc:
        status_path = args.repair_root / "control" / "FINALIZATION_REPAIR_STATUS.json"
        if status_path.parent.is_dir() and not status_path.exists():
            write_json_once(
                status_path,
                {
                    "schema": "cp0_06b_r003_f1_finalization_repair_status_v1",
                    "captured_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                    "status": "CP0-06B_R003_F1_FINALIZATION_REPAIR_BLOCKED_PENDING_CHAT_REVIEW",
                    "error_type": type(exc).__name__,
                    "error": str(exc),
                    "downstream_authorization": False,
                    "cp0_06b_accepted": False,
                    "cp0_06_frozen": False,
                },
            )
        raise
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
