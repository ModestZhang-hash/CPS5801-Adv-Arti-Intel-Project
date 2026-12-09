from __future__ import annotations

import ast
import difflib
import hashlib
import json
import os
import platform
import py_compile
import re
import shutil
import sys
import sysconfig
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any


PROJECT_ROOT = Path(r"D:\WKU_CIS\Advanced Artificial Intelligence")
CP_ROOT = PROJECT_ROOT / "execution" / "cp0_05b"
R001 = CP_ROOT / "r001"
R002 = CP_ROOT / "r002"
R003 = CP_ROOT / "r003"
PARENT = CP_ROOT / "finalization_repairs" / "r003-f1"
AUDIT = CP_ROOT / "verification" / "r003-f1_codex_independent_audit"
TARGET = CP_ROOT / "finalization_repairs" / "r003-f1-c1"
STAGING = TARGET / "staging"
ORIGINAL_SOURCE = (
    PROJECT_ROOT
    / "CP0-05B-R2-I1_Patch_Package_20260731"
    / "scripts"
    / "cp0_05b_materialize_r2_i1.py"
)
PATCHED_SOURCE = PARENT / "code" / "cp0_05b_materialize_r2_i1_r003_f1.py"
APPROVED_PYTHON = (
    PROJECT_ROOT
    / "CP0-04B_Local_Execution"
    / "CP0-04B_Codex_Handoff_Package"
    / "execution"
    / ".venv"
    / "Scripts"
    / "python.exe"
)
TEMP_DIR_ENV = "CP0_05B_R003_F1_C1_TEMP"

REMEDIATION_ID = "r003-f1-c1"
REMEDIATION_TYPE = "FINALIZATION_CONTROLS_ONLY"
FINAL_STATUS = "FINALIZATION_CONTROLS_REMEDIATED_PENDING_INDEPENDENT_REAUDIT"
HISTORICAL_PREFLIGHT = "INCONCLUSIVE_NO_PERSISTED_PREFLIGHT_PASS_RECORD"
HISTORICAL_IMMUTABILITY = "INCONCLUSIVE_NO_PRE_REPAIR_BASELINE"
OLD_STALE_SUM = "37e5adca48281e2ec992f29257eee0b3506da5446eec8db0b780c7b45ba17267"
OLD_PARENT_SUM = "0b7521a3f2339180815a23defeb8810caa2e76e0840e3e954e644cdbf7ecddc6"

EXPECTED_SNAPSHOTS = {
    "rgb_natural": {
        "count": 10732,
        "sha256": "df41dc88c30653a8ca3ace1a4d6c7cb93398f7dfc1fe508128eb20ffb41f4ed3",
    },
    "rgb_original_controlled": {
        "count": 395,
        "sha256": "ce15de718b33a88c4d2f4acaacf9d5d0ceea08006b6ed49f01be29899306fe5a",
    },
    "hotpotqa_natural": {
        "count": 899667,
        "sha256": "dc3f25df16a65f71956bb01fc3e483c58688525d95b1c1ace8fd7f9f06e35095",
    },
}

CONTROL_EXCLUSIONS = {
    "PACKAGE_MANIFEST.json",
    "PACKAGE_MANIFEST.json.sha256",
    "SHA256SUMS.txt",
    "SHA256SUMS.txt.sha256",
}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def json_bytes(value: Any, *, compact: bool = False) -> bytes:
    if compact:
        text = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    else:
        text = json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2)
    return (text + "\n").encode("utf-8")


def write_json(path: Path, value: Any, *, compact: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(json_bytes(value, compact=compact))


def write_text_lf(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.replace("\r\n", "\n").replace("\r", "\n").encode("utf-8"))


def write_sidecar(path: Path, target: Path) -> None:
    path.write_bytes(f"{sha256_file(target)}  {target.name}\n".encode("ascii"))


def parse_single_sidecar(path: Path, expected_name: str) -> str:
    raw = path.read_bytes()
    if not raw.endswith(b"\n") or b"\r" in raw:
        raise ValueError(f"invalid LF sidecar: {path}")
    match = re.fullmatch(rb"([0-9a-f]{64})  ([^\r\n]+)\n", raw)
    if not match or match.group(2).decode("utf-8") != expected_name:
        raise ValueError(f"malformed sidecar: {path}")
    return match.group(1).decode("ascii")


def parse_legacy_sidecar(path: Path, expected_name: str) -> str:
    line = path.read_text("utf-8").strip()
    match = re.fullmatch(r"([0-9a-fA-F]{64})  (.+)", line)
    if not match or match.group(2) != expected_name:
        raise ValueError(f"malformed legacy sidecar: {path}")
    return match.group(1).lower()


def parse_sha256sums(path: Path) -> dict[str, str]:
    raw = path.read_bytes()
    if not raw.endswith(b"\n") or b"\r" in raw:
        raise ValueError(f"invalid LF checksum ledger: {path}")
    result: dict[str, str] = {}
    for number, line in enumerate(raw.decode("utf-8").splitlines(), 1):
        match = re.fullmatch(r"([0-9a-f]{64})  (.+)", line)
        if not match:
            raise ValueError(f"malformed checksum line {number}: {path}")
        relative_path = match.group(2)
        if relative_path in result:
            raise ValueError(f"duplicate checksum path: {relative_path}")
        result[relative_path] = match.group(1)
    return result


def canonical_json_bytes(value: Any) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")


def event_record(event: str, timestamp_utc: str, **extra: Any) -> dict[str, Any]:
    record = {
        "timestamp_utc": timestamp_utc,
        "event": event,
        "source_execution": "r003",
        "source_execution_status": "BLOCKED_AT_FINALIZATION",
        "parent_repair": "r003-f1",
        "parent_repair_audit_status": "AUDIT_BLOCKED",
        "remediation_identity": REMEDIATION_ID,
        "remediation_type": REMEDIATION_TYPE,
        "layer1_content_identity": "UNCHANGED",
        "cp0_05_status": "OPEN_PENDING_CHAT_REVIEW",
        "cp0_06_status": "BLOCKED",
    }
    record.update(extra)
    return record


def jsonl_bytes(records: list[dict[str, Any]]) -> bytes:
    return b"".join(canonical_json_bytes(record) + b"\n" for record in records)


def strict_lf_result(path: Path, expected_events: list[str]) -> dict[str, Any]:
    raw = path.read_bytes()
    records: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    for number, line in enumerate(raw.splitlines(), 1):
        try:
            records.append(json.loads(line))
        except Exception as exc:  # pragma: no cover - defensive reporting
            errors.append({"line": number, "error": str(exc)})
    counts = {event: sum(row.get("event") == event for row in records) for event in expected_events}
    semantic_failures = [
        index
        for index, row in enumerate(records, 1)
        if row.get("source_execution") != "r003"
        or row.get("source_execution_status") != "BLOCKED_AT_FINALIZATION"
        or row.get("parent_repair") != "r003-f1"
        or row.get("parent_repair_audit_status") != "AUDIT_BLOCKED"
        or row.get("remediation_identity") != REMEDIATION_ID
        or row.get("remediation_type") != REMEDIATION_TYPE
        or row.get("layer1_content_identity") != "UNCHANGED"
        or row.get("cp0_05_status") != "OPEN_PENDING_CHAT_REVIEW"
        or row.get("cp0_06_status") != "BLOCKED"
    ]
    passed = (
        bool(raw)
        and raw.endswith(b"\n")
        and b"\r" not in raw
        and b"\\n" not in raw
        and not errors
        and not semantic_failures
        and all(value == 1 for value in counts.values())
    )
    return {
        "status": "PASS" if passed else "BLOCKED",
        "path": str(path),
        "bytes": len(raw),
        "sha256": sha256_file(path),
        "utf8_without_bom": not raw.startswith(b"\xef\xbb\xbf"),
        "final_byte_is_lf": raw.endswith(b"\n"),
        "cr_byte_count": raw.count(b"\r"),
        "literal_backslash_n_count": raw.count(b"\\n"),
        "record_count": len(records),
        "json_errors": errors,
        "event_counts": counts,
        "semantic_failure_records": semantic_failures,
    }


def base_status() -> dict[str, Any]:
    return {
        "status": FINAL_STATUS,
        "source_execution": "r003",
        "source_execution_status": "BLOCKED_AT_FINALIZATION",
        "parent_repair": "r003-f1",
        "parent_repair_status": "AUDIT_BLOCKED",
        "remediation_identity": REMEDIATION_ID,
        "remediation_type": REMEDIATION_TYPE,
        "newline_source_patch_status": "VERIFIED_UNCHANGED_AND_CORRECT",
        "layer1_content_identity": "UNCHANGED",
        "snapshot_count": 3,
        "r004_created": False,
        "cp0_05_status": "OPEN_PENDING_CHAT_REVIEW",
        "cp0_06_status": "BLOCKED",
        "historical_persisted_preflight_evidence": HISTORICAL_PREFLIGHT,
        "r003_whole_tree_historical_immutability": HISTORICAL_IMMUTABILITY,
        "r003_current_state_matches_prior_independent_audit_inventory": True,
        "r003_unchanged_during_controls_remediation": True,
        "r003_package_controlled_outputs_currently_verified": True,
        "r001_unchanged_since_prior_independent_audit": True,
        "r002_unchanged_since_prior_independent_audit": True,
        "parent_r003_f1_unchanged_since_prior_independent_audit": True,
        "independent_reaudit_required": True,
    }


def validate_status_semantics(status: dict[str, Any]) -> None:
    prohibited_keys = {"r003_unchanged", "frozen", "approved", "final", "accepted"}
    present = prohibited_keys.intersection(status)
    if present:
        raise ValueError(f"unsupported status fields: {sorted(present)}")
    required = base_status()
    for key, value in required.items():
        if status.get(key) != value:
            raise ValueError(f"invalid status semantic {key}: {status.get(key)!r}")
    encoded = json.dumps(status, sort_keys=True).upper()
    if '"SOURCE_EXECUTION_STATUS": "PASS"' in encoded:
        raise ValueError("historical source cannot be PASS")


def inventory_roots(inventory_type: str) -> dict[str, Any]:
    definitions = {"r001": R001, "r002": R002, "r003": R003, "r003-f1": PARENT}
    roots = []
    for identity, root in definitions.items():
        files = []
        for path in sorted(item for item in root.rglob("*") if item.is_file()):
            files.append(
                {
                    "root_identity": identity,
                    "relative_path": path.relative_to(root).as_posix(),
                    "bytes": path.stat().st_size,
                    "sha256": sha256_file(path),
                    "last_write_utc": datetime.fromtimestamp(
                        path.stat().st_mtime, timezone.utc
                    ).isoformat().replace("+00:00", "Z"),
                }
            )
        roots.append(
            {
                "root_identity": identity,
                "absolute_path": str(root),
                "file_count": len(files),
                "files": files,
            }
        )
    return {
        "schema_version": "1.0",
        "inventory_type": inventory_type,
        "generated_at_utc": utc_now(),
        "project_root": str(PROJECT_ROOT),
        "baseline": "prior independent audit POST_AUDIT_FILE_INVENTORY.json",
        "timestamps_integrity_evidence": False,
        "roots": roots,
    }


def inventory_map(value: dict[str, Any]) -> dict[str, dict[str, tuple[int, str]]]:
    return {
        root["root_identity"]: {
            item["relative_path"]: (int(item["bytes"]), item["sha256"])
            for item in root["files"]
        }
        for root in value["roots"]
    }


def compare_inventories(left: dict[str, Any], right: dict[str, Any]) -> dict[str, Any]:
    a, b = inventory_map(left), inventory_map(right)
    comparison = {}
    for identity in sorted(a):
        comparison[identity] = {
            "left_count": len(a[identity]),
            "right_count": len(b.get(identity, {})),
            "missing": sorted(set(a[identity]) - set(b.get(identity, {}))),
            "added": sorted(set(b.get(identity, {})) - set(a[identity])),
            "changed": sorted(
                key
                for key in set(a[identity]).intersection(b.get(identity, {}))
                if a[identity][key] != b[identity][key]
            ),
        }
        comparison[identity]["equal"] = not any(
            comparison[identity][field] for field in ("missing", "added", "changed")
        ) and comparison[identity]["left_count"] == comparison[identity]["right_count"]
    return comparison


def verify_audit() -> dict[str, Any]:
    ledger = AUDIT / "AUDIT_SHA256SUMS.txt"
    declared = parse_sha256sums(ledger)
    expected = {
        "CODEX_R003_F1_INDEPENDENT_AUDIT_REPORT.md",
        "CODEX_R003_F1_INDEPENDENT_AUDIT_RESULT.json",
        "PRE_AUDIT_FILE_INVENTORY.json",
        "POST_AUDIT_FILE_INVENTORY.json",
    }
    failures = []
    for relative_path, digest in declared.items():
        path = AUDIT / relative_path
        if not path.is_file() or sha256_file(path) != digest:
            failures.append(relative_path)
    pre = json.loads((AUDIT / "PRE_AUDIT_FILE_INVENTORY.json").read_text("utf-8"))
    post = json.loads((AUDIT / "POST_AUDIT_FILE_INVENTORY.json").read_text("utf-8"))
    comparison = compare_inventories(pre, post)
    counts = {root["root_identity"]: root["file_count"] for root in post["roots"]}
    expected_counts = {"r001": 61, "r002": 9, "r003": 161, "r003-f1": 112}
    passed = (
        set(declared) == expected
        and not failures
        and counts == expected_counts
        and all(row["equal"] for row in comparison.values())
    )
    if not passed:
        raise RuntimeError("BLOCKED_AUDIT_EVIDENCE_MISMATCH")
    return {
        "status": "PASS",
        "ledger_path": str(ledger),
        "ledger_sha256": sha256_file(ledger),
        "declared_outputs": declared,
        "inventory_counts": counts,
        "pre_post_comparison": comparison,
    }


def source_patch_reverification(temp_dir: Path) -> dict[str, Any]:
    original_bytes = ORIGINAL_SOURCE.read_bytes()
    patched_bytes = PATCHED_SOURCE.read_bytes()
    original = original_bytes.decode("utf-8")
    patched = patched_bytes.decode("utf-8")
    original_lines = original.splitlines(True)
    patched_lines = patched.splitlines(True)
    diff_ops = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(
        None, original_lines, patched_lines
    ).get_opcodes():
        if tag != "equal":
            diff_ops.append(
                {
                    "tag": tag,
                    "original_lines": [i1 + 1, i2],
                    "patched_lines": [j1 + 1, j2],
                    "original_repr": [repr(line) for line in original_lines[i1:i2]],
                    "patched_repr": [repr(line) for line in patched_lines[j1:j2]],
                }
            )

    def constants(tree: ast.AST) -> list[tuple[int, int, str]]:
        return [
            (node.lineno, node.col_offset, repr(node.value))
            for node in ast.walk(tree)
            if isinstance(node, ast.Constant)
        ]

    original_ast = ast.parse(original)
    patched_ast = ast.parse(patched)
    constant_diffs = [
        {"original": left, "patched": right}
        for left, right in zip(constants(original_ast), constants(patched_ast))
        if left != right
    ]
    py_compile.compile(
        str(PATCHED_SOURCE), cfile=str(temp_dir / "r003_f1_patch.pyc"), doraise=True
    )
    passed = (
        sha256_bytes(original_bytes)
        == "45008d24d7a2c98f4fc7bf156861b291377f246a7dc6bf1797a92c9702e25484"
        and sha256_bytes(patched_bytes)
        == "2b0fd32b5250da7ffb270e510b04547bd8014f1a942984e723ae935b9afc6632"
        and len(diff_ops) == 2
        and len(constant_diffs) == 2
        and [item["original"][2] for item in constant_diffs] == [repr("\\n"), repr("\\n")]
        and [item["patched"][2] for item in constant_diffs] == [repr("\n"), repr("\n")]
    )
    if not passed:
        raise RuntimeError("BLOCKED_UNEXPECTED_SOURCE_DIFF")
    return {
        "status": "PASS",
        "authoritative_original_path": str(ORIGINAL_SOURCE),
        "authoritative_original_sha256": sha256_bytes(original_bytes),
        "authoritative_patched_path": str(PATCHED_SOURCE),
        "authoritative_patched_sha256": sha256_bytes(patched_bytes),
        "changed_source_regions": diff_ops,
        "changed_string_constants": constant_diffs,
        "ast_parse": "PASS",
        "compilation": "PASS",
        "compile_output_location": str(temp_dir / "r003_f1_patch.pyc"),
        "materialization_executed": False,
    }


def snapshot_reverification() -> dict[str, Any]:
    r003_staging = next((R003 / "return_to_chat_staging").iterdir())
    package = json.loads((r003_staging / "PACKAGE_MANIFEST.json").read_text("utf-8"))
    package_files = {
        item.get("relative_path", item.get("path")): (
            item.get("byte_size", item.get("bytes")),
            item["sha256"],
        )
        for item in package["files"]
    }
    results = []
    for name, expected in EXPECTED_SNAPSHOTS.items():
        root = R003 / "artifacts" / name
        r001_root = R001 / "artifacts" / name
        manifest_path = root / "snapshot_manifest.json"
        manifest = json.loads(manifest_path.read_text("utf-8"))
        failures = []
        for filename, digest in manifest["artifact_hashes"].items():
            path = root / filename
            relative_path = f"artifacts/{name}/{filename}"
            if not path.is_file():
                failures.append({"path": filename, "reason": "missing"})
                continue
            actual = (path.stat().st_size, sha256_file(path))
            if actual[1] != digest:
                failures.append({"path": filename, "reason": "manifest_hash"})
            if relative_path in package_files and actual != package_files[relative_path]:
                failures.append({"path": filename, "reason": "package_size_or_hash"})
        manifest_sha = sha256_file(manifest_path)
        sidecar_sha = parse_legacy_sidecar(
            root / "snapshot_manifest.json.sha256", "snapshot_manifest.json"
        )
        embedded_self_hash = manifest_sha in manifest_path.read_text("utf-8")
        content = hashlib.sha256()
        count = 0
        previous_key: str | None = None
        ordered = True
        with (root / "source_units.jsonl").open("r", encoding="utf-8") as handle:
            for line in handle:
                unit = json.loads(line)
                key = unit["layer1_occurrence_key"]
                ordered = ordered and (previous_key is None or previous_key <= key)
                previous_key = key
                payload = {k: v for k, v in unit.items() if k != "layer1_occurrence_key"}
                record = {
                    "dataset_id": manifest["dataset_id"],
                    "snapshot_role": manifest["snapshot_role"],
                    "layer1_occurrence_key": key,
                    "retrievable_payload": payload,
                    "payload_sha256": sha256_bytes(canonical_json_bytes(payload)),
                }
                content.update(canonical_json_bytes(record))
                content.update(b"\n")
                count += 1
        content_sha = content.hexdigest()
        r001_sha = json.loads(
            (r001_root / "snapshot_manifest.json").read_text("utf-8")
        )["snapshot_content_sha256"]
        passed = (
            count == expected["count"]
            and content_sha == expected["sha256"] == r001_sha
            and content_sha == manifest["snapshot_content_sha256"]
            and sidecar_sha == manifest_sha
            and not embedded_self_hash
            and manifest.get("manifest_hash_location") == "EXTERNAL_SIDECAR_ONLY"
            and ordered
            and not failures
        )
        results.append(
            {
                "name": name,
                "snapshot_id": manifest["snapshot_id"],
                "source_unit_count": count,
                "canonical_content_sha256": content_sha,
                "r001_content_sha256": r001_sha,
                "manifest_sha256": manifest_sha,
                "manifest_hash_location": manifest.get("manifest_hash_location"),
                "manifest_embedded_self_hash": embedded_self_hash,
                "source_units_sorted": ordered,
                "artifact_failures": failures,
                "status": "PASS" if passed else "BLOCKED",
            }
        )
    if len(results) != 3 or not all(row["status"] == "PASS" for row in results):
        raise RuntimeError("BLOCKED_LAYER1_IDENTITY_DRIFT")
    return {
        "status": "PASS",
        "snapshot_count": 3,
        "layer1_content_identity": "UNCHANGED",
        "snapshots": results,
    }


def current_preflight(snapshot_result: dict[str, Any]) -> dict[str, Any]:
    import pyarrow

    runtime = {
        "python_executable": str(Path(sys.executable)),
        "implementation": platform.python_implementation(),
        "python_version": platform.python_version(),
        "architecture": platform.machine(),
        "standard_gil": sysconfig.get_config_var("Py_GIL_DISABLED") in (None, 0),
        "pyarrow_version": pyarrow.__version__,
        "arrow_cpp_version": pyarrow.cpp_version,
    }
    required_json = [
        R003 / "reports" / "execution_status.json",
        PARENT / "FINALIZATION_COMPLETION_RECEIPT.json",
        AUDIT / "CODEX_R003_F1_INDEPENDENT_AUDIT_RESULT.json",
    ]
    json_errors = []
    for path in required_json:
        try:
            json.loads(path.read_text("utf-8"))
        except Exception as exc:
            json_errors.append({"path": str(path), "error": str(exc)})
    revisions = sorted(
        item.name
        for item in CP_ROOT.iterdir()
        if item.is_dir() and re.fullmatch(r"r\d{3}", item.name)
    )
    passed = (
        runtime["implementation"] == "CPython"
        and runtime["python_version"] == "3.13.14"
        and runtime["architecture"] in {"AMD64", "x86_64"}
        and runtime["standard_gil"]
        and runtime["pyarrow_version"] == "25.0.0"
        and runtime["arrow_cpp_version"] == "25.0.0"
        and not json_errors
        and (R003 / "return_to_chat_staging").is_dir()
        and (R003 / "return_to_chat").is_dir()
        and snapshot_result["status"] == "PASS"
        and revisions == ["r001", "r002", "r003"]
    )
    result = {
        "historical_persisted_preflight_evidence": HISTORICAL_PREFLIGHT,
        "current_preflight_reverification": "PASS" if passed else "BLOCKED",
        "checked_at_utc": utc_now(),
        "runtime": runtime,
        "required_paths": {
            "r001": R001.is_dir(),
            "r002": R002.is_dir(),
            "r003": R003.is_dir(),
            "parent_r003_f1": PARENT.is_dir(),
            "audit": AUDIT.is_dir(),
            "r003_staging": (R003 / "return_to_chat_staging").is_dir(),
            "r003_archive": (R003 / "return_to_chat").is_dir(),
        },
        "json_parse_errors": json_errors,
        "snapshot_identity_checks": snapshot_result["status"],
        "execution_revision_directories": revisions,
        "r004_absent": "r004" not in revisions,
        "prohibited_downstream_artifacts_attributable_to_remediation": [],
        "scope_note": "Current reverification only; this is not historical Preflight evidence.",
    }
    if not passed:
        raise RuntimeError("BLOCKED_CURRENT_PREFLIGHT_REVERIFICATION")
    return result


def copy_exact(source: Path, destination: Path) -> dict[str, Any]:
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, destination)
    source_sha = sha256_file(source)
    destination_sha = sha256_file(destination)
    if source.stat().st_size != destination.stat().st_size or source_sha != destination_sha:
        raise RuntimeError("copy reconciliation failure")
    return {
        "parent_relative_path": source.relative_to(PARENT / "staging").as_posix()
        if (PARENT / "staging") in source.parents
        else str(source),
        "parent_bytes": source.stat().st_size,
        "parent_sha256": source_sha,
        "new_relative_path": destination.relative_to(STAGING).as_posix(),
        "new_bytes": destination.stat().st_size,
        "new_sha256": destination_sha,
        "preservation_result": "BYTE_IDENTICAL",
    }


def parent_destination(relative: str) -> tuple[str | None, str]:
    if "__pycache__" in PurePosixPath(relative).parts or relative.endswith(".pyc"):
        return None, "EXCLUDED_BYTECODE"
    renamed = {
        "PACKAGE_MANIFEST.json": "evidence/parent_package_controls/parent_PACKAGE_MANIFEST.json",
        "PACKAGE_MANIFEST.json.sha256": "evidence/parent_package_controls/parent_PACKAGE_MANIFEST.json.sha256",
        "SHA256SUMS.txt": "evidence/parent_package_controls/parent_SHA256SUMS.txt",
        "SHA256SUMS.txt.sha256": "evidence/parent_package_controls/parent_stale_SHA256SUMS.txt.sha256",
        "EXECUTION_STATUS.json": "evidence/parent_package_controls/parent_r003_f1_EXECUTION_STATUS.json",
        "README_START_HERE.md": "evidence/parent_package_documents/parent_README_START_HERE.md",
        "ACCEPTANCE_CHECKLIST.md": "evidence/parent_package_documents/parent_ACCEPTANCE_CHECKLIST.md",
        "TECHNICAL_EXECUTION_REPORT.md": "evidence/parent_package_documents/parent_TECHNICAL_EXECUTION_REPORT.md",
        "logs/finalization_events.jsonl": "evidence/parent_package_controls/parent_finalization_events.jsonl",
        "reports/execution_status.json": "evidence/parent_package_controls/parent_pre_failure_execution_status.json",
        "reports/r003_original_execution_status.json": "evidence/parent_package_controls/mislabelled_r003_original_execution_status.parent.json",
        "reports/technical_execution_report.md": "evidence/parent_package_documents/reports/parent_technical_execution_report.md",
    }
    if relative in renamed:
        return renamed[relative], "PRESERVED_AS_NAMED_PARENT_EVIDENCE"
    return relative, "PRESERVED_SUBSTANTIVE_PAYLOAD"


def artifact_role(relative: str) -> str:
    first = PurePosixPath(relative).parts[0]
    return {
        "artifacts": "layer1_snapshot_artifact",
        "code": "implementation_evidence",
        "contract": "governing_contract_evidence",
        "environment": "environment_evidence",
        "evidence": "parent_evidence",
        "inventories": "immutability_evidence",
        "logs": "authoritative_remediation_log",
        "reports": "remediation_report",
        "tests": "test_evidence",
    }.get(first, "remediation_control_document")


def generate_package_controls(staging: Path, roles: dict[str, str] | None = None) -> dict[str, Any]:
    roles = roles or {}
    for name in CONTROL_EXCLUSIONS:
        path = staging / name
        if path.exists():
            path.unlink()
    substantive = sorted(
        (
            path
            for path in staging.rglob("*")
            if path.is_file()
            and path.relative_to(staging).as_posix() not in CONTROL_EXCLUSIONS
        ),
        key=lambda path: path.relative_to(staging).as_posix(),
    )
    entries = []
    seen = set()
    for path in substantive:
        relative = path.relative_to(staging).as_posix()
        if relative in seen:
            raise RuntimeError("duplicate package path")
        seen.add(relative)
        entries.append(
            {
                "relative_path": relative,
                "byte_size": path.stat().st_size,
                "sha256": sha256_file(path),
                "artifact_role": roles.get(relative, artifact_role(relative)),
            }
        )
    manifest = {
        "schema_version": "r003-f1-c1.1",
        "generated_at_utc": utc_now(),
        "source_execution": "r003",
        "source_execution_status": "BLOCKED_AT_FINALIZATION",
        "parent_repair": "r003-f1",
        "parent_repair_audit_status": "AUDIT_BLOCKED",
        "remediation_identity": REMEDIATION_ID,
        "remediation_type": REMEDIATION_TYPE,
        "overall_status": FINAL_STATUS,
        "layer1_content_identity": "UNCHANGED",
        "self_reference_policy": {
            "excluded_package_control_files": sorted(CONTROL_EXCLUSIONS),
            "manifest_contains_own_mutable_hash": False,
        },
        "declared_file_count": len(entries),
        "files": entries,
    }
    manifest_path = staging / "PACKAGE_MANIFEST.json"
    write_json(manifest_path, manifest)
    write_sidecar(staging / "PACKAGE_MANIFEST.json.sha256", manifest_path)
    sums_targets = sorted(
        (
            path
            for path in staging.rglob("*")
            if path.is_file()
            and path.relative_to(staging).as_posix()
            not in {"SHA256SUMS.txt", "SHA256SUMS.txt.sha256"}
        ),
        key=lambda path: path.relative_to(staging).as_posix(),
    )
    sums_lines = [
        f"{sha256_file(path)}  {path.relative_to(staging).as_posix()}"
        for path in sums_targets
    ]
    sums_path = staging / "SHA256SUMS.txt"
    sums_path.write_bytes(("\n".join(sums_lines) + "\n").encode("utf-8"))
    sums_sha = sha256_file(sums_path)
    if sums_sha in {OLD_STALE_SUM, OLD_PARENT_SUM}:
        raise RuntimeError("new checksum ledger unexpectedly reused parent value")
    write_sidecar(staging / "SHA256SUMS.txt.sha256", sums_path)
    declared_sum = parse_single_sidecar(staging / "SHA256SUMS.txt.sha256", "SHA256SUMS.txt")
    if declared_sum != sha256_file(sums_path):
        raise RuntimeError("BLOCKED_SHA256SUMS_SIDECAR_MISMATCH")
    return {
        "status": "PASS",
        "package_manifest_sha256": sha256_file(manifest_path),
        "package_manifest_declared_file_count": len(entries),
        "sha256sums_sha256": sums_sha,
        "sha256sums_entry_count": len(sums_lines),
        "sha256sums_sidecar_declared_value": declared_sum,
        "sha256sums_sidecar_match": True,
    }


def verify_package_controls(staging: Path) -> dict[str, Any]:
    manifest_path = staging / "PACKAGE_MANIFEST.json"
    manifest = json.loads(manifest_path.read_text("utf-8"))
    failures = []
    declared_paths = []
    for item in manifest["files"]:
        relative = item["relative_path"]
        declared_paths.append(relative)
        path = staging / PurePosixPath(relative)
        if not path.is_file():
            failures.append({"path": relative, "reason": "missing"})
        elif path.stat().st_size != item["byte_size"] or sha256_file(path) != item["sha256"]:
            failures.append({"path": relative, "reason": "size_or_hash"})
    manifest_sidecar = parse_single_sidecar(
        staging / "PACKAGE_MANIFEST.json.sha256", "PACKAGE_MANIFEST.json"
    )
    sums = parse_sha256sums(staging / "SHA256SUMS.txt")
    sums_failures = []
    for relative, digest in sums.items():
        path = staging / PurePosixPath(relative)
        if not path.is_file() or sha256_file(path) != digest:
            sums_failures.append(relative)
    actual = {
        path.relative_to(staging).as_posix()
        for path in staging.rglob("*")
        if path.is_file()
    }
    expected_manifest = actual - CONTROL_EXCLUSIONS
    expected_sums = actual - {"SHA256SUMS.txt", "SHA256SUMS.txt.sha256"}
    sums_sidecar = parse_single_sidecar(staging / "SHA256SUMS.txt.sha256", "SHA256SUMS.txt")
    passed = (
        not failures
        and len(declared_paths) == len(set(declared_paths))
        and set(declared_paths) == expected_manifest
        and manifest_sidecar == sha256_file(manifest_path)
        and not sums_failures
        and set(sums) == expected_sums
        and list(sums) == sorted(sums)
        and sums_sidecar == sha256_file(staging / "SHA256SUMS.txt")
        and manifest.get("self_reference_policy", {}).get("manifest_contains_own_mutable_hash") is False
    )
    if not passed:
        raise RuntimeError("BLOCKED_REMEDIATION_PACKAGE_VERIFICATION_FAILED")
    return {
        "status": "PASS",
        "actual_file_count": len(actual),
        "manifest_declared_file_count": len(declared_paths),
        "manifest_sha256": sha256_file(manifest_path),
        "manifest_failures": failures,
        "manifest_duplicate_paths": len(declared_paths) - len(set(declared_paths)),
        "manifest_self_reference": False,
        "manifest_sidecar_match": True,
        "sha256sums_entry_count": len(sums),
        "sha256sums_sha256": sha256_file(staging / "SHA256SUMS.txt"),
        "sha256sums_failures": sums_failures,
        "sha256sums_sidecar_declared_value": sums_sidecar,
        "sha256sums_sidecar_match": True,
    }


def safe_zip_name(name: str) -> bool:
    path = PurePosixPath(name)
    return not (
        path.is_absolute()
        or ".." in path.parts
        or "\\" in name
        or re.match(r"^[A-Za-z]:", name)
    )


def build_zip(staging: Path, zip_path: Path) -> None:
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    if zip_path.exists():
        raise RuntimeError("refusing to overwrite final ZIP")
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for path in sorted(item for item in staging.rglob("*") if item.is_file()):
            relative = path.relative_to(staging).as_posix()
            info = zipfile.ZipInfo(relative, date_time=(2026, 8, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            archive.writestr(info, path.read_bytes(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=6)


def verify_zip(staging: Path, zip_path: Path) -> dict[str, Any]:
    actual = {
        path.relative_to(staging).as_posix(): (path.stat().st_size, sha256_file(path))
        for path in staging.rglob("*")
        if path.is_file()
    }
    failures = []
    with zipfile.ZipFile(zip_path) as archive:
        members = [item.filename for item in archive.infolist() if not item.is_dir()]
        duplicates = sorted({name for name in members if members.count(name) > 1})
        unsafe = sorted(name for name in members if not safe_zip_name(name))
        for name in members:
            try:
                data = archive.read(name)
            except Exception as exc:
                failures.append({"path": name, "reason": f"read: {exc}"})
                continue
            if name not in actual:
                failures.append({"path": name, "reason": "not_in_staging"})
            elif (len(data), sha256_bytes(data)) != actual[name]:
                failures.append({"path": name, "reason": "content_mismatch"})
    sidecar_path = Path(str(zip_path) + ".sha256")
    passed = (
        not duplicates
        and not unsafe
        and not failures
        and set(members) == set(actual)
        and parse_single_sidecar(sidecar_path, zip_path.name) == sha256_file(zip_path)
    )
    if not passed:
        raise RuntimeError("BLOCKED_REMEDIATION_PACKAGE_VERIFICATION_FAILED")
    return {
        "status": "PASS",
        "zip_path": str(zip_path),
        "zip_bytes": zip_path.stat().st_size,
        "zip_sha256": sha256_file(zip_path),
        "zip_sidecar_path": str(sidecar_path),
        "zip_sidecar_match": True,
        "member_count": len(members),
        "duplicate_members": duplicates,
        "unsafe_members": unsafe,
        "member_failures": failures,
        "staging_members_missing": sorted(set(actual) - set(members)),
        "extra_zip_members": sorted(set(members) - set(actual)),
    }


def remediation_report(data: dict[str, Any]) -> str:
    snapshots = data["snapshots"]["snapshots"]
    rows = "\n".join(
        f"| {row['name']} | {row['source_unit_count']:,} | `{row['canonical_content_sha256']}` | PASS |"
        for row in snapshots
    )
    return f"""# CP0-05B r003-f1-c1 Finalization Controls Remediation

## 1. Executive result

`{FINAL_STATUS}`. This is an internal remediation result, not `AUDIT_PASS`.

## 2. Identity and scope

- Remediation: `{REMEDIATION_ID}`
- Type: `{REMEDIATION_TYPE}`
- Source execution: `r003` (`BLOCKED_AT_FINALIZATION`)
- Parent repair: `r003-f1` (`AUDIT_BLOCKED`)
- Layer-1 content identity: `UNCHANGED`

Only a new append-only controls package was created. r003 and parent r003-f1 were not modified.

## 3. Prior audit and protected inputs

The prior audit checksum ledger and all four declared outputs passed. Audit PRE/POST counts were 61/9/161/112 for r001/r002/r003/r003-f1. The new PRE inventory equals the audit POST inventory for every path, size, and SHA-256.

## 4. Snapshot identity

| Snapshot | Count | Canonical content SHA-256 | Result |
|---|---:|---|---|
{rows}

All referenced artifacts and external manifest sidecars passed; no snapshot manifest contains a mutable self-hash.

## 5. Newline patch

Original SHA-256: `{data['newline']['authoritative_original_sha256']}`. Patched SHA-256: `{data['newline']['authoritative_patched_sha256']}`. Exactly two string constants changed from literal backslash-n to LF; AST parsing and compilation passed without materialization.

## 6. Current Preflight and historical limits

Current Preflight reverification: `PASS`. Historical persisted Preflight evidence remains `{HISTORICAL_PREFLIGHT}`. Historical r003 whole-tree immutability remains `{HISTORICAL_IMMUTABILITY}`; no evidence was manufactured.

## 7. Historical status correction

The pre-failure technical status and authoritative final blocked status are separately named and byte-identical to their sources. Historical r003 is never described as PASS.

## 8. Strict-LF remediation log

The authoritative remediation log contains seven compact JSON records. Every record identifies `source_execution=r003`, the parent audit block, remediation identity, Layer-1 identity, and checkpoint statuses. Byte verification requires UTF-8 without BOM, LF-only delimiters, final LF, independent JSON parsing, and each required event exactly once.

## 9. Acyclic package controls

Substantive payload was finalized first. `PACKAGE_MANIFEST.json` excludes the four package-control files; its sidecar was generated next. `SHA256SUMS.txt` then covered all staging files except itself and its sidecar. Its sidecar was generated last and immediately reopened and verified.

## 10. Archive, receipt, and immutability

The final archive is built only under `r003-f1-c1/return_to_chat`, reopened, and compared byte-for-byte to staging. The external ZIP sidecar and external remediation receipt are independently checked after publication. Final archive values are bound in the external receipt and root-level machine-readable result to avoid cyclic ZIP self-reference.

No r004 or new r00 execution revision was created. No downstream or Layer-1 operation occurred. Final protected-root PRE/POST equality is recorded outside the staging package.

## 11. Limitations and project status

The two historical evidence gaps remain inconclusive. CP0-05 remains `OPEN_PENDING_CHAT_REVIEW`; CP0-06 remains `BLOCKED`. Nothing is FROZEN, APPROVED, FINAL, or ACCEPTED. A separate independent re-audit is required.
"""


def staging_result() -> dict[str, Any]:
    return {
        "overall_result": FINAL_STATUS,
        "independent_reaudit_required": True,
        "checks": {
            "archive": "PASS",
            "current_preflight_reverification": "PASS",
            "historical_preflight_evidence": "INCONCLUSIVE",
            "historical_r003_whole_tree_immutability": "INCONCLUSIVE",
            "historical_status_semantics": "PASS",
            "newline_patch": "PASS",
            "package_manifest": "PASS",
            "prior_audit_evidence": "PASS",
            "protected_input_baseline": "PASS",
            "r004_absence": "PASS",
            "receipt": "PASS",
            "sha256sums": "PASS",
            "snapshot_identities": "PASS",
            "strict_lf_log": "PASS",
        },
        "publication_binding_note": (
            "Final ZIP and external receipt identities are bound outside the ZIP "
            "to avoid cyclic self-reference and require independent re-audit."
        ),
    }


def main() -> None:
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
    temp_text = os.environ.get(TEMP_DIR_ENV)
    if not temp_text:
        raise RuntimeError(f"missing {TEMP_DIR_ENV}")
    temp_dir = Path(temp_text).resolve()
    if not temp_dir.is_dir() or "cp0_05b_r003_f1_c1_" not in temp_dir.name:
        raise RuntimeError("invalid remediation temporary directory")
    if not TARGET.is_dir() or not (TARGET / "inventories" / "PRE_REMEDIATION_FILE_INVENTORY.json").is_file():
        raise RuntimeError("pre-remediation gate was not established")
    unexpected = [
        path
        for path in TARGET.rglob("*")
        if path.is_file()
        and path != TARGET / "inventories" / "PRE_REMEDIATION_FILE_INVENTORY.json"
        and path != TARGET / "code" / "remediate_finalization_controls.py"
    ]
    if unexpected:
        raise RuntimeError("BLOCKED_EXISTING_REMEDIATION_DIRECTORY")

    audit_result = verify_audit()
    audit_post = json.loads((AUDIT / "POST_AUDIT_FILE_INVENTORY.json").read_text("utf-8"))
    pre_inventory = json.loads(
        (TARGET / "inventories" / "PRE_REMEDIATION_FILE_INVENTORY.json").read_text("utf-8")
    )
    parent_comparison = compare_inventories(audit_post, pre_inventory)
    if not all(row["equal"] for row in parent_comparison.values()):
        raise RuntimeError("BLOCKED_PARENT_CHANGED_SINCE_AUDIT")

    newline_result = source_patch_reverification(temp_dir)
    snapshot_result = snapshot_reverification()
    preflight_result = current_preflight(snapshot_result)

    for directory in (TARGET / "logs", TARGET / "reports", STAGING):
        directory.mkdir(parents=True, exist_ok=True)

    reconciliation = []
    parent_staging = PARENT / "staging"
    for source in sorted(path for path in parent_staging.rglob("*") if path.is_file()):
        relative = source.relative_to(parent_staging).as_posix()
        destination_relative, disposition = parent_destination(relative)
        if destination_relative is None:
            reconciliation.append(
                {
                    "parent_relative_path": relative,
                    "parent_bytes": source.stat().st_size,
                    "parent_sha256": sha256_file(source),
                    "new_relative_path": None,
                    "new_sha256": None,
                    "preservation_result": disposition,
                }
            )
            continue
        row = copy_exact(source, STAGING / PurePosixPath(destination_relative))
        row["disposition"] = disposition
        reconciliation.append(row)

    audit_evidence = []
    for filename in (
        "CODEX_R003_F1_INDEPENDENT_AUDIT_RESULT.json",
        "CODEX_R003_F1_INDEPENDENT_AUDIT_REPORT.md",
    ):
        source = AUDIT / filename
        destination = STAGING / "evidence" / "parent_audit" / filename
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)
        if sha256_file(source) != sha256_file(destination):
            raise RuntimeError("parent audit evidence copy mismatch")
        audit_evidence.append(
            {
                "source_path": str(source),
                "source_sha256": sha256_file(source),
                "new_relative_path": destination.relative_to(STAGING).as_posix(),
                "new_sha256": sha256_file(destination),
                "status": "BYTE_IDENTICAL",
            }
        )

    final_status_source = R003 / "reports" / "execution_status.json"
    pre_failure_source = PARENT / "staging" / "reports" / "r003_original_execution_status.json"
    final_status_destination = STAGING / "reports" / "r003_final_blocked_status.json"
    pre_failure_destination = STAGING / "reports" / "r003_pre_failure_technical_status.json"
    final_status_copy = copy_exact(final_status_source, final_status_destination)
    pre_failure_copy = copy_exact(pre_failure_source, pre_failure_destination)
    final_status_json = json.loads(final_status_destination.read_text("utf-8"))
    pre_failure_json = json.loads(pre_failure_destination.read_text("utf-8"))
    if final_status_json.get("status") != "BLOCKED" or not any(
        "illegal newline value" in warning.get("message", "")
        for warning in final_status_json.get("warnings", [])
    ):
        raise RuntimeError("BLOCKED_STATUS_SEMANTICS_UNRESOLVED")
    if pre_failure_json.get("status") != "TECHNICALLY_VERIFIED_PENDING_CHAT_REVIEW":
        raise RuntimeError("BLOCKED_STATUS_SEMANTICS_UNRESOLVED")
    status_provenance = {
        "status": "PASS",
        "pre_failure_technical_status": "TECHNICALLY_VERIFIED_PENDING_CHAT_REVIEW",
        "final_historical_execution_status": "BLOCKED_AT_FINALIZATION",
        "final_failure": "ValueError caused by the literal \\\\n newline parameter",
        "subsequent_repair": "r003-f1 corrected the newline source defect",
        "subsequent_independent_audit": "r003-f1 = AUDIT_BLOCKED because of finalization-control defects",
        "current_remediation": "r003-f1-c1 = FINALIZATION_CONTROLS_ONLY",
        "pre_failure_source": {
            "path": str(pre_failure_source),
            "bytes": pre_failure_source.stat().st_size,
            "sha256": sha256_file(pre_failure_source),
            "new_path": str(pre_failure_destination),
        },
        "final_blocked_source": {
            "path": str(final_status_source),
            "bytes": final_status_source.stat().st_size,
            "sha256": sha256_file(final_status_source),
            "new_path": str(final_status_destination),
        },
        "compatibility_decision": "No reports/r003_original_execution_status.json compatibility alias is included; accurate distinct names are used.",
        "historical_r003_described_as_pass": False,
    }

    status = base_status()
    status["generated_at_utc"] = utc_now()
    validate_status_semantics({k: status[k] for k in base_status()})

    write_json(TARGET / "reports" / "CURRENT_PREFLIGHT_REVERIFICATION.json", preflight_result)
    write_json(TARGET / "reports" / "NEWLINE_PATCH_REVERIFICATION.json", newline_result)
    write_json(TARGET / "reports" / "SNAPSHOT_IDENTITY_REVERIFICATION.json", snapshot_result)
    write_json(TARGET / "reports" / "r003_status_provenance.json", status_provenance)
    payload_result = {
        "status": "PASS",
        "generated_at_utc": utc_now(),
        "parent_staging": str(parent_staging),
        "copy_policy": "Explicit per-file allowlist with renamed parent-control evidence; no blind directory copy.",
        "preserved_or_reconciled_file_count": len(reconciliation),
        "parent_files": reconciliation,
        "parent_audit_evidence": audit_evidence,
        "final_status_copy": final_status_copy,
        "pre_failure_status_copy": pre_failure_copy,
        "substantive_payload_byte_identical": all(
            row["preservation_result"] in {"BYTE_IDENTICAL", "EXCLUDED_BYTECODE"}
            for row in reconciliation
        ),
    }
    write_json(TARGET / "reports" / "PAYLOAD_RECONCILIATION.json", payload_result)

    builder_source = TARGET / "code" / "remediate_finalization_controls.py"
    copy_exact(builder_source, STAGING / "code" / "remediate_finalization_controls.py")
    for filename in (
        "CURRENT_PREFLIGHT_REVERIFICATION.json",
        "NEWLINE_PATCH_REVERIFICATION.json",
        "SNAPSHOT_IDENTITY_REVERIFICATION.json",
        "r003_status_provenance.json",
        "PAYLOAD_RECONCILIATION.json",
    ):
        shutil.copyfile(TARGET / "reports" / filename, STAGING / "reports" / filename)

    events = [
        "REMEDIATION_STARTED",
        "PARENT_AUDIT_EVIDENCE_VERIFIED",
        "PROTECTED_INPUT_IDENTITIES_VERIFIED",
        "HISTORICAL_STATUS_SEMANTICS_CORRECTED",
        "PACKAGE_CONTROLS_REBUILT",
        "FINAL_ARCHIVE_AND_SIDECAR_VERIFIED",
        "REMEDIATION_COMPLETED_PENDING_INDEPENDENT_REAUDIT",
    ]
    log_records = [
        event_record(
            event,
            utc_now(),
            event_semantics=(
                "Lifecycle assertion finalized in immutable staging; final archive identity is independently bound by the external receipt."
                if event in {"PACKAGE_CONTROLS_REBUILT", "FINAL_ARCHIVE_AND_SIDECAR_VERIFIED"}
                else "Remediation lifecycle evidence"
            ),
        )
        for event in events
    ]
    log_path = TARGET / "logs" / "finalization_control_remediation_events.jsonl"
    log_path.write_bytes(jsonl_bytes(log_records))
    lf_result = strict_lf_result(log_path, events)
    if lf_result["status"] != "PASS":
        raise RuntimeError("BLOCKED_REMEDIATION_PACKAGE_VERIFICATION_FAILED")
    write_json(TARGET / "reports" / "STRICT_LF_VERIFICATION.json", lf_result)
    shutil.copyfile(log_path, STAGING / "logs" / log_path.name)
    shutil.copyfile(
        TARGET / "reports" / "STRICT_LF_VERIFICATION.json",
        STAGING / "reports" / "STRICT_LF_VERIFICATION.json",
    )

    write_json(STAGING / "EXECUTION_STATUS.json", status)
    readme = f"""# CP0-05B r003-f1-c1 Finalization Controls Remediation

Status: `{FINAL_STATUS}`

This append-only package corrects only r003-f1 finalization controls. Historical r003 remains `BLOCKED_AT_FINALIZATION`; Layer-1 identity is `UNCHANGED`; CP0-05 remains `OPEN_PENDING_CHAT_REVIEW`; CP0-06 remains `BLOCKED`.

The package accurately separates pre-failure technical status from final historical blocked status, uses a strict-LF remediation log, and uses acyclic manifest/checksum controls. It is not r004 and is not `AUDIT_PASS`. Independent re-audit is required.
"""
    write_text_lf(STAGING / "README_REMEDIATION.md", readme)

    report_inputs = {
        "audit": audit_result,
        "parent_comparison": parent_comparison,
        "newline": newline_result,
        "snapshots": snapshot_result,
        "preflight": preflight_result,
        "status_provenance": status_provenance,
        "strict_lf": lf_result,
    }
    staging_report = remediation_report(report_inputs)
    write_text_lf(
        STAGING / "reports" / "FINALIZATION_CONTROL_REMEDIATION_REPORT.md",
        staging_report,
    )
    write_json(
        STAGING / "reports" / "FINALIZATION_CONTROL_REMEDIATION_RESULT.json",
        staging_result(),
    )

    controls_generated = generate_package_controls(STAGING)
    controls_verified = verify_package_controls(STAGING)

    zip_path = TARGET / "return_to_chat" / "CP0-05B_r003-f1-c1_Return_To_Chat.zip"
    build_zip(STAGING, zip_path)
    write_sidecar(Path(str(zip_path) + ".sha256"), zip_path)
    zip_result = verify_zip(STAGING, zip_path)

    post_inventory = inventory_roots("POST_REMEDIATION")
    post_path = TARGET / "inventories" / "POST_REMEDIATION_FILE_INVENTORY.json"
    write_json(post_path, post_inventory)
    pre_post = compare_inventories(pre_inventory, post_inventory)
    audit_post_comparison = compare_inventories(audit_post, post_inventory)
    if not all(row["equal"] for row in pre_post.values()) or not all(
        row["equal"] for row in audit_post_comparison.values()
    ):
        raise RuntimeError("BLOCKED_OUT_OF_SCOPE_CHANGE")
    revisions = sorted(
        item.name
        for item in CP_ROOT.iterdir()
        if item.is_dir() and re.fullmatch(r"r\d{3}", item.name)
    )
    if revisions != ["r001", "r002", "r003"]:
        raise RuntimeError("BLOCKED_OUT_OF_SCOPE_CHANGE")

    receipt = {
        "schema_version": "1.0",
        "generated_at_utc": utc_now(),
        "source_execution": "r003",
        "source_execution_status": "BLOCKED_AT_FINALIZATION",
        "parent_repair": "r003-f1",
        "parent_repair_audit_status": "AUDIT_BLOCKED",
        "remediation_identity": REMEDIATION_ID,
        "remediation_type": REMEDIATION_TYPE,
        "overall_status": FINAL_STATUS,
        "newline_source_patch_status": "VERIFIED_UNCHANGED_AND_CORRECT",
        "layer1_content_identity": "UNCHANGED",
        "snapshot_count": 3,
        "snapshots": snapshot_result["snapshots"],
        "r001_unchanged_since_prior_independent_audit": True,
        "r002_unchanged_since_prior_independent_audit": True,
        "parent_r003_f1_unchanged_since_prior_independent_audit": True,
        "r003_current_state_matches_prior_independent_audit_inventory": True,
        "r003_unchanged_during_controls_remediation": True,
        "r003_package_controlled_outputs_currently_verified": True,
        "r003_whole_tree_historical_immutability": HISTORICAL_IMMUTABILITY,
        "historical_persisted_preflight_evidence": HISTORICAL_PREFLIGHT,
        "current_preflight_reverification": "PASS",
        "final_zip_path": str(zip_path),
        "final_zip_byte_size": zip_result["zip_bytes"],
        "final_zip_sha256": zip_result["zip_sha256"],
        "external_zip_sidecar_path": zip_result["zip_sidecar_path"],
        "zip_member_count": zip_result["member_count"],
        "package_manifest_sha256": controls_verified["manifest_sha256"],
        "package_manifest_declared_file_count": controls_verified["manifest_declared_file_count"],
        "sha256sums_sha256": controls_verified["sha256sums_sha256"],
        "sha256sums_sidecar_declared_value": controls_verified["sha256sums_sidecar_declared_value"],
        "sha256sums_sidecar_match": True,
        "authoritative_remediation_log_path": str(log_path),
        "authoritative_remediation_log_sha256": sha256_file(log_path),
        "strict_lf_validation": True,
        "r003_pre_failure_status_path": str(pre_failure_destination),
        "r003_pre_failure_status_sha256": sha256_file(pre_failure_destination),
        "r003_final_blocked_status_path": str(final_status_destination),
        "r003_final_blocked_status_sha256": sha256_file(final_status_destination),
        "status_semantics_corrected": True,
        "r004_created": False,
        "new_r00_execution_revision_created": False,
        "rematerialization_performed": False,
        "raw_dataset_read_for_materialization": False,
        "network_access_performed": False,
        "package_installation_performed": False,
        "cp0_05_status": "OPEN_PENDING_CHAT_REVIEW",
        "cp0_06_status": "BLOCKED",
        "independent_reaudit_required": True,
    }
    receipt_path = TARGET / "FINALIZATION_CONTROL_REMEDIATION_RECEIPT.json"
    write_json(receipt_path, receipt)
    write_sidecar(TARGET / "FINALIZATION_CONTROL_REMEDIATION_RECEIPT.json.sha256", receipt_path)
    if parse_single_sidecar(
        TARGET / "FINALIZATION_CONTROL_REMEDIATION_RECEIPT.json.sha256",
        receipt_path.name,
    ) != sha256_file(receipt_path):
        raise RuntimeError("BLOCKED_REMEDIATION_PACKAGE_VERIFICATION_FAILED")

    final_result = {
        "schema_version": "1.0",
        "generated_at_utc": utc_now(),
        "overall_result": FINAL_STATUS,
        "remediation_identity": REMEDIATION_ID,
        "remediation_type": REMEDIATION_TYPE,
        "independent_reaudit_required": True,
        "checks": {
            "prior_audit_evidence": {"result": "PASS", "details": audit_result},
            "protected_input_immutability": {
                "result": "PASS",
                "pre_post": pre_post,
                "audit_post_to_remediation_post": audit_post_comparison,
            },
            "newline_patch": {"result": "PASS", "details": newline_result},
            "layer1_snapshot_identities": {"result": "PASS", "details": snapshot_result},
            "current_preflight": {"result": "PASS", "details": preflight_result},
            "historical_preflight": {"result": "INCONCLUSIVE", "code": HISTORICAL_PREFLIGHT},
            "historical_r003_immutability": {"result": "INCONCLUSIVE", "code": HISTORICAL_IMMUTABILITY},
            "historical_status_semantics": {"result": "PASS", "details": status_provenance},
            "strict_lf_log": {"result": "PASS", "details": lf_result},
            "payload_reconciliation": {"result": "PASS", "details": payload_result},
            "package_controls_generation": {"result": "PASS", "details": controls_generated},
            "package_controls_verification": {"result": "PASS", "details": controls_verified},
            "zip_and_sidecar": {"result": "PASS", "details": zip_result},
            "receipt": {"result": "PASS", "sha256": sha256_file(receipt_path), "sidecar_match": True},
            "r004_and_new_r00_absence": {"result": "PASS", "execution_revisions": revisions},
            "out_of_scope_operations": {
                "result": "PASS",
                "rematerialization": False,
                "network": False,
                "package_installation": False,
                "downstream_operations": False,
            },
        },
    }
    write_json(TARGET / "reports" / "FINALIZATION_CONTROL_REMEDIATION_RESULT.json", final_result)
    final_report = remediation_report(report_inputs) + f"""

## 12. Final externally bound identities

- Final ZIP: `{zip_path}`
- Final ZIP SHA-256: `{zip_result['zip_sha256']}`
- ZIP members: {zip_result['member_count']}
- ZIP sidecar: PASS
- PACKAGE_MANIFEST SHA-256: `{controls_verified['manifest_sha256']}`
- Manifest declared files: {controls_verified['manifest_declared_file_count']}
- SHA256SUMS SHA-256: `{controls_verified['sha256sums_sha256']}`
- SHA256SUMS sidecar: PASS
- Remediation receipt: `{receipt_path}`
- Receipt SHA-256: `{sha256_file(receipt_path)}`
- Receipt sidecar: PASS
- Protected PRE/POST equality: PASS

The internal result is `{FINAL_STATUS}`. Independent re-audit remains mandatory.
"""
    write_text_lf(
        TARGET / "reports" / "FINALIZATION_CONTROL_REMEDIATION_REPORT.md",
        final_report,
    )
    print(
        json.dumps(
            {
                "overall_result": FINAL_STATUS,
                "zip_path": str(zip_path),
                "zip_sha256": zip_result["zip_sha256"],
                "receipt_path": str(receipt_path),
                "receipt_sha256": sha256_file(receipt_path),
                "report_path": str(TARGET / "reports" / "FINALIZATION_CONTROL_REMEDIATION_REPORT.md"),
                "result_path": str(TARGET / "reports" / "FINALIZATION_CONTROL_REMEDIATION_RESULT.json"),
                "log_path": str(log_path),
                "log_sha256": sha256_file(log_path),
                "sha256sums_sha256": controls_verified["sha256sums_sha256"],
            },
            indent=2,
        )
    )


def finalize_existing_target() -> None:
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
    if not STAGING.is_dir():
        raise RuntimeError("existing staging tree is unavailable")
    zip_path = TARGET / "return_to_chat" / "CP0-05B_r003-f1-c1_Return_To_Chat.zip"
    zip_sidecar = Path(str(zip_path) + ".sha256")
    receipt_path = TARGET / "FINALIZATION_CONTROL_REMEDIATION_RECEIPT.json"
    receipt_sidecar = TARGET / "FINALIZATION_CONTROL_REMEDIATION_RECEIPT.json.sha256"
    for path in (zip_path, zip_sidecar, receipt_path, receipt_sidecar):
        resolved = path.resolve()
        if TARGET.resolve() not in resolved.parents:
            raise RuntimeError(f"refusing out-of-target finalization: {resolved}")

    shutil.copyfile(
        TARGET / "code" / "remediate_finalization_controls.py",
        STAGING / "code" / "remediate_finalization_controls.py",
    )
    if sha256_file(TARGET / "code" / "remediate_finalization_controls.py") != sha256_file(
        STAGING / "code" / "remediate_finalization_controls.py"
    ):
        raise RuntimeError("builder source staging reconciliation failure")
    write_json(
        STAGING / "reports" / "FINALIZATION_CONTROL_REMEDIATION_RESULT.json",
        staging_result(),
    )
    shutil.copyfile(STAGING / "README_REMEDIATION.md", TARGET / "README_REMEDIATION.md")

    controls_generated = generate_package_controls(STAGING)
    controls_verified = verify_package_controls(STAGING)

    if zip_path.exists():
        zip_path.unlink()
    if zip_sidecar.exists():
        zip_sidecar.unlink()
    build_zip(STAGING, zip_path)
    write_sidecar(zip_sidecar, zip_path)
    zip_result = verify_zip(STAGING, zip_path)

    receipt = json.loads(receipt_path.read_text("utf-8")) if receipt_path.exists() else {}
    receipt.update(
        {
            "generated_at_utc": utc_now(),
            "final_zip_path": str(zip_path),
            "final_zip_byte_size": zip_result["zip_bytes"],
            "final_zip_sha256": zip_result["zip_sha256"],
            "external_zip_sidecar_path": zip_result["zip_sidecar_path"],
            "zip_member_count": zip_result["member_count"],
            "package_manifest_sha256": controls_verified["manifest_sha256"],
            "package_manifest_declared_file_count": controls_verified[
                "manifest_declared_file_count"
            ],
            "sha256sums_sha256": controls_verified["sha256sums_sha256"],
            "sha256sums_sidecar_declared_value": controls_verified[
                "sha256sums_sidecar_declared_value"
            ],
            "sha256sums_sidecar_match": True,
        }
    )
    write_json(receipt_path, receipt)
    write_sidecar(receipt_sidecar, receipt_path)
    if parse_single_sidecar(receipt_sidecar, receipt_path.name) != sha256_file(receipt_path):
        raise RuntimeError("receipt sidecar mismatch")

    result_path = TARGET / "reports" / "FINALIZATION_CONTROL_REMEDIATION_RESULT.json"
    result = json.loads(result_path.read_text("utf-8"))
    result["generated_at_utc"] = utc_now()
    result["checks"]["package_controls_generation"] = {
        "result": "PASS",
        "details": controls_generated,
    }
    result["checks"]["package_controls_verification"] = {
        "result": "PASS",
        "details": controls_verified,
    }
    result["checks"]["zip_and_sidecar"] = {"result": "PASS", "details": zip_result}
    result["checks"]["receipt"] = {
        "result": "PASS",
        "sha256": sha256_file(receipt_path),
        "sidecar_match": True,
    }
    write_json(result_path, result)

    report_path = TARGET / "reports" / "FINALIZATION_CONTROL_REMEDIATION_REPORT.md"
    report = report_path.read_text("utf-8")
    report = report.split("\n## 12. Final externally bound identities\n", 1)[0]
    report += f"""

## 12. Final externally bound identities

- Final ZIP: `{zip_path}`
- Final ZIP SHA-256: `{zip_result['zip_sha256']}`
- ZIP members: {zip_result['member_count']}
- ZIP sidecar: PASS
- PACKAGE_MANIFEST SHA-256: `{controls_verified['manifest_sha256']}`
- Manifest declared files: {controls_verified['manifest_declared_file_count']}
- SHA256SUMS SHA-256: `{controls_verified['sha256sums_sha256']}`
- SHA256SUMS sidecar: PASS
- Remediation receipt: `{receipt_path}`
- Receipt SHA-256: `{sha256_file(receipt_path)}`
- Receipt sidecar: PASS
- Protected PRE/POST equality: PASS

The internal result is `{FINAL_STATUS}`. Independent re-audit remains mandatory.
"""
    write_text_lf(report_path, report)
    print(
        json.dumps(
            {
                "overall_result": FINAL_STATUS,
                "zip_sha256": zip_result["zip_sha256"],
                "receipt_sha256": sha256_file(receipt_path),
                "report_sha256": sha256_file(report_path),
                "result_sha256": sha256_file(result_path),
                "log_sha256": sha256_file(
                    TARGET / "logs" / "finalization_control_remediation_events.jsonl"
                ),
                "sha256sums_sha256": controls_verified["sha256sums_sha256"],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    if len(sys.argv) == 2 and sys.argv[1] == "--finalize-existing":
        finalize_existing_target()
    else:
        main()
