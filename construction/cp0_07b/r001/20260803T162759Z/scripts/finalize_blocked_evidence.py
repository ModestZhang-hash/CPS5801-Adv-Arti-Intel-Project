from __future__ import annotations

import hashlib
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path


PROJECT_ROOT = Path(r"D:\WKU_CIS\Advanced Artificial Intelligence")
STAGING_ROOT = PROJECT_ROOT / "construction" / "cp0_07b" / "r001" / "20260803T162759Z"
AUDIT_ROOT = PROJECT_ROOT / "audit" / "cp0_07b" / "r001_package_construction" / "20260803T162759Z"
FINAL_BASE = "CP0-07B_Codex_Handoff_and_Implementation_Package_20260804_r001"
STATUS = "CP0-07B_R001_IMPLEMENTATION_PACKAGE_CONSTRUCTION_BLOCKED_PENDING_CHAT_REVIEW"
HARD_STOP = "BLOCKED_AUTHORIZED_WRITE_BOUNDARY_VIOLATION"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def metadata_inventory(path: Path) -> dict[str, object]:
    digest = hashlib.sha256()
    count = 0
    total_bytes = 0
    if not path.exists():
        return {"exists": False, "file_count": 0, "total_bytes": 0, "metadata_sha256": None}
    for root, directories, filenames in os.walk(path):
        directories.sort()
        filenames.sort()
        root_path = Path(root)
        for filename in filenames:
            candidate = root_path / filename
            stat = candidate.stat()
            relative = candidate.relative_to(path).as_posix()
            digest.update(f"{relative}|{stat.st_size}|{stat.st_mtime_ns}\n".encode("utf-8"))
            count += 1
            total_bytes += stat.st_size
    return {
        "exists": True,
        "file_count": count,
        "total_bytes": total_bytes,
        "metadata_sha256": digest.hexdigest(),
    }


def write_text(path: Path, text: str) -> None:
    resolved = path.resolve()
    audit_resolved = AUDIT_ROOT.resolve()
    summary = PROJECT_ROOT / "CP0-07B_r001_Package_Construction_Blocked_20260803T162759Z_SUMMARY.txt"
    if resolved != summary.resolve() and audit_resolved not in resolved.parents:
        raise RuntimeError(f"write outside blocked-evidence boundary: {resolved}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text.replace("\r\n", "\n").replace("\r", "\n"), encoding="utf-8", newline="\n")


def write_json(path: Path, value: object) -> None:
    write_text(path, json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n")


def main() -> int:
    captured = utc_now()
    pre_path = AUDIT_ROOT / "control" / "PRECONSTRUCTION_BOUNDARY.json"
    pre = json.loads(pre_path.read_text(encoding="utf-8"))
    current_r003 = metadata_inventory(PROJECT_ROOT / "execution" / "cp0_06b" / "r003")
    current_r003_f1 = metadata_inventory(
        PROJECT_ROOT / "execution" / "cp0_06b" / "finalization_repairs" / "r003-f1"
    )
    protected_unchanged = (
        current_r003 == pre["protected_state"]["r003"]
        and current_r003_f1 == pre["protected_state"]["r003_f1"]
        and not (PROJECT_ROOT / "execution" / "cp0_06b" / "r004").exists()
    )

    pip_log_path = STAGING_ROOT / "logs" / "pip_download_verbose.log"
    pip_log = pip_log_path.read_text(encoding="utf-8", errors="replace") if pip_log_path.is_file() else ""
    profile = str(Path.home())
    sanitized_log = pip_log.replace(profile, "%USERPROFILE%")
    sanitized_log = re.sub(r"(?i)(authorization|cookie):\s*\S+", r"\1: <redacted>", sanitized_log)
    write_text(AUDIT_ROOT / "logs" / "PIP_DOWNLOAD_VERBOSE_SANITIZED.log", sanitized_log)

    wheelhouse = (
        STAGING_ROOT / "package" / FINAL_BASE / "wheelhouse"
    )
    wheel_files = sorted(path.name for path in wheelhouse.glob("*.whl"))
    final_outputs = {
        "final_package_root": (PROJECT_ROOT / FINAL_BASE).exists(),
        "final_zip": (PROJECT_ROOT / f"{FINAL_BASE}.zip").exists(),
        "final_zip_sidecar": (PROJECT_ROOT / f"{FINAL_BASE}.zip.sha256").exists(),
        "success_return_to_chat": (PROJECT_ROOT / f"{FINAL_BASE}.RETURN_TO_CHAT.txt").exists(),
    }

    status = {
        "schema": "cp0-07b-r001-construction-blocked-status-v1",
        "task_id": "CP0-07B-01-IMPLEMENTATION-PACKAGE-CONSTRUCTION-R001",
        "package_revision": "r001",
        "status": STATUS,
        "hard_stop": HARD_STOP,
        "blocking_check": "All temporary downloads and tool-created temporary files must remain under the construction staging root.",
        "expected_value": str(STAGING_ROOT / "acquisition"),
        "observed_value": "%USERPROFILE%\\AppData\\Local\\Temp\\pip-build-tracker-* and %USERPROFILE%\\AppData\\Local\\Temp\\pip-download-*",
        "secondary_observation": "The first authorized PyPI request was denied by the application sandbox with WinError 10013; no HTTP response was received.",
        "last_completed_stage": "ISOLATED_CONSTRUCTION_ENVIRONMENT_CREATED",
        "captured_utc": captured,
        "staging_root_preserved": str(STAGING_ROOT),
        "audit_root": str(AUDIT_ROOT),
        "network_acquisition_attempted": True,
        "network_acquisition_succeeded": False,
        "network_domains_attempted": ["pypi.org"],
        "wheel_files_acquired": wheel_files,
        "dependency_installed_in_staging": False,
        "construction_environment_created": True,
        "real_corpus_opened": False,
        "real_passage_materialization_occurred": False,
        "real_passage_id_generated": False,
        "embedding_or_model_operation_occurred": False,
        "index_or_retrieval_operation_occurred": False,
        "execution_revision_created": False,
        "protected_cp0_06_unchanged": protected_unchanged,
        "post_boundary": {"r003": current_r003, "r003_f1": current_r003_f1},
        "final_success_outputs_exist": final_outputs,
        "acceptance_authorized": False,
        "downstream_authorized": False,
        "minimum_governing_chat_decision_required": "Review the Hard Stop and, if desired, authorize a new append-only package revision with TEMP and TMP explicitly redirected under its staging acquisition directory before pip starts.",
    }
    write_json(AUDIT_ROOT / "CONSTRUCTION_BLOCKED_STATUS.json", status)

    commands = [
        {
            "command_id": "CMD-0001",
            "purpose": "Verify project and r001 output namespaces",
            "result": "PASS",
            "mutation_scope": "NONE",
        },
        {
            "command_id": "CMD-0002",
            "purpose": "Create authorized staging and audit roots",
            "result": "PASS",
            "mutation_scope": "AUTHORIZED_ROOTS_ONLY",
        },
        {
            "command_id": "CMD-0003",
            "purpose": "Record preconstruction protected-state and interpreter evidence",
            "result": "PASS",
            "mutation_scope": "AUDIT_ROOT_ONLY",
        },
        {
            "command_id": "CMD-0004",
            "purpose": "Create isolated CPython 3.13 virtual environment",
            "result": "PASS",
            "mutation_scope": "STAGING_ROOT_ONLY",
        },
        {
            "command_id": "CMD-0005",
            "purpose": "Resolve and download exact binary wheels from authorized PyPI domains",
            "result": "BLOCKED",
            "exit_code": 1,
            "network_error": "WinError 10013 before HTTP response",
            "unauthorized_transient_write_observed": True,
            "observed_transient_paths": [
                "%USERPROFILE%\\AppData\\Local\\Temp\\pip-build-tracker-*",
                "%USERPROFILE%\\AppData\\Local\\Temp\\pip-download-*",
            ],
            "downloads_completed": 0,
        },
    ]
    command_log = "".join(json.dumps(item, ensure_ascii=False, sort_keys=True) + "\n" for item in commands)
    write_text(AUDIT_ROOT / "COMMAND_EXECUTION_LOG.jsonl", command_log)

    report = f"""# CP0-07B r001 Package Construction Hard Stop

Status: `{STATUS}`

Hard Stop: `{HARD_STOP}`

## Blocking check

The governing prompt requires all temporary downloads and construction-tool writes to remain under the timestamped staging root. The first pip acquisition attempt created transient build-tracker and download directories under `%USERPROFILE%\\AppData\\Local\\Temp` before network resolution failed. Even though pip subsequently removed those directories, the write-boundary validation can no longer pass for r001.

Expected temporary root: `{STAGING_ROOT / 'acquisition'}`

Observed transient path patterns:

- `%USERPROFILE%\\AppData\\Local\\Temp\\pip-build-tracker-*`
- `%USERPROFILE%\\AppData\\Local\\Temp\\pip-download-*`

The network request to `https://pypi.org/simple/nltk/` received no HTTP response because the application sandbox denied socket access with `WinError 10013`.

## Last completed stage

`ISOLATED_CONSTRUCTION_ENVIRONMENT_CREATED`

- Compliant CPython 3.13.14 source interpreter verified.
- New virtual environment created only under staging.
- No wheel acquired.
- No requested dependency installed.
- No tokenizer or NLTK resource acquired.
- Offline boundary was not declared because acquisition did not complete.

## Protected-state confirmation

- CP0-06 r003/r003-f1 metadata boundary unchanged: `{str(protected_unchanged).lower()}`
- r004 created: `false`
- Real corpus opened: `false`
- Real passage generated: `false`
- Real passage ID generated: `false`
- Embedding/model/index/retrieval/API/pilot operation: `false`
- CP0-07B execution revision created: `false`

## Minimum governing-Chat decision

Review this Hard Stop. Any retry requires an explicitly authorized new append-only package revision or other governing instruction. A future construction must set `TEMP`, `TMP`, `TMPDIR`, and pip cache/build locations inside its authorized staging root before pip starts. Codex did not select r002 automatically.
"""
    write_text(AUDIT_ROOT / "CONSTRUCTION_HARD_STOP_REPORT.md", report)

    summary = f"""final_status: {STATUS}
hard_stop: {HARD_STOP}
blocking_check: temporary pip writes occurred outside the authorized staging root
expected_temporary_root: {STAGING_ROOT / 'acquisition'}
observed_transient_paths: %USERPROFILE%\\AppData\\Local\\Temp\\pip-build-tracker-*; %USERPROFILE%\\AppData\\Local\\Temp\\pip-download-*
secondary_network_result: sandbox denied pypi.org request with WinError 10013 before HTTP response
last_completed_stage: ISOLATED_CONSTRUCTION_ENVIRONMENT_CREATED
staging_root_preserved: {STAGING_ROOT}
audit_root: {AUDIT_ROOT}
network_acquisition_succeeded: false
wheel_files_acquired: {len(wheel_files)}
dependency_installed_in_staging: false
real_corpus_opened: false
real_passage_materialization_occurred: false
real_passage_id_generated: false
embedding_model_index_retrieval_api_pilot_occurred: false
protected_cp0_06_unchanged: {str(protected_unchanged).lower()}
execution_revision_created: false
successful_final_package_created: false
acceptance_authorized: false
required_next_action: governing-Chat review of the blocked evidence; no automatic r002
"""
    summary_path = PROJECT_ROOT / "CP0-07B_r001_Package_Construction_Blocked_20260803T162759Z_SUMMARY.txt"
    if summary_path.exists():
        raise RuntimeError("blocked summary namespace collision")
    write_text(summary_path, summary)

    sums_path = AUDIT_ROOT / "BLOCKED_EVIDENCE_SHA256SUMS.txt"
    evidence = sorted(
        (path for path in AUDIT_ROOT.rglob("*") if path.is_file() and path != sums_path),
        key=lambda path: path.relative_to(AUDIT_ROOT).as_posix(),
    )
    lines = [f"{sha256_file(path)}  {path.relative_to(AUDIT_ROOT).as_posix()}" for path in evidence]
    write_text(sums_path, "\n".join(lines) + "\n")
    print(json.dumps({
        "status": STATUS,
        "hard_stop": HARD_STOP,
        "audit_root": str(AUDIT_ROOT),
        "summary_path": str(summary_path),
        "blocked_evidence_file_count": len(evidence) + 1,
        "protected_cp0_06_unchanged": protected_unchanged,
    }, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
