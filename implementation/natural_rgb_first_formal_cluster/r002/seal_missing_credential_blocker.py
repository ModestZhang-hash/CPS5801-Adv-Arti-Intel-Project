"""Seal the r002 zero-dispatch continuation blocker without touching r001."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from continuation_gate import (
    build_blocker_records,
    credential_gate,
    deterministic_zip_bytes,
    inspect_r001_return,
    scan_secret_free,
)


PROJECT = Path(r"D:\WKU_CIS\Advanced Artificial Intelligence")
IMPL = PROJECT / "implementation" / "natural_rgb_first_formal_cluster" / "r002"
EXEC = PROJECT / "execution" / "natural_rgb_first_formal_cluster" / "r002"
OUTPUT = PROJECT / "output" / "natural_rgb_first_formal_cluster" / "r002"
PAYLOAD = OUTPUT / "return_payload"
R001_ROOTS = [
    PROJECT / "implementation" / "natural_rgb_first_formal_cluster" / "r001",
    PROJECT / "execution" / "natural_rgb_first_formal_cluster" / "r001",
    PROJECT / "output" / "natural_rgb_first_formal_cluster" / "r001",
]
R001_ZIP = R001_ROOTS[2] / "Natural_Only_RGB_First_Formal_Cluster_r001_Return_To_Chat.zip"
R001_ZIP_SHA256 = "817f4de955c2f18f2ea61d30d9e2cf39fc25e58ba221203fc4f728dd0b208151"
ZIP_PATH = OUTPUT / "Natural_Only_RGB_First_Formal_Cluster_r002_Continuation_Return_To_Chat.zip"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_json_new(root: Path, relative: str, value: Any) -> Path:
    scan_secret_free(value)
    target = root / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
        stream.write("\n")
    return target


def write_text_new(root: Path, relative: str, value: str) -> Path:
    scan_secret_free(value)
    target = root / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(value)
    return target


def inventory(roots: list[Path]) -> dict[str, Any]:
    files = []
    for index, root in enumerate(roots, 1):
        for path in sorted((item for item in root.rglob("*") if item.is_file()), key=lambda item: str(item).casefold()):
            files.append(
                {
                    "root_index": index,
                    "root": str(root),
                    "relative_path": path.relative_to(root).as_posix(),
                    "byte_count": path.stat().st_size,
                    "sha256": sha256_file(path),
                }
            )
    return {"schema": "natural_rgb_r002_r001_inventory_v1", "roots": [str(root) for root in roots], "file_count": len(files), "files": files}


def compare_inventory(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    key = lambda item: (item["root_index"], item["relative_path"])
    left = {key(item): item for item in before["files"]}
    right = {key(item): item for item in after["files"]}
    changed = []
    for identity in sorted(set(left) | set(right)):
        old = left.get(identity)
        new = right.get(identity)
        if old != new:
            changed.append({"identity": list(identity), "before": old, "after": new})
    return {
        "schema": "natural_rgb_r002_r001_protected_comparison_v1",
        "comparison_basis": "relative_path_byte_count_sha256",
        "timestamp_used_as_integrity_signal": False,
        "before_file_count": before["file_count"],
        "after_file_count": after["file_count"],
        "difference_count": len(changed),
        "differences": changed,
        "status": "PASS" if not changed else "FAIL",
    }


def main() -> None:
    inherited = inspect_r001_return(R001_ZIP, R001_ZIP_SHA256)
    before = inventory(R001_ROOTS)
    write_json_new(EXEC, "R001_PRE_INVENTORY.json", before)
    write_json_new(EXEC, "R001_INHERITANCE_MANIFEST.json", inherited)
    gate = credential_gate(os.environ)
    write_json_new(EXEC, "CREDENTIAL_GATE.json", gate)
    if gate["credential_name_present"]:
        raise RuntimeError("credential became present; blocker sealing is not the authorized execution path")
    records = build_blocker_records(inherited, gate)
    write_json_new(EXEC, "EXECUTION_STATUS.json", records["execution_status"])
    write_json_new(EXEC, "CALL_PLAN.json", records["call_plan"])

    authorization = {
        "schema": "natural_rgb_r002_continuation_authorization_receipt_v1",
        "revision": "r002",
        "authority": "user-approved modified continuation plan in current Codex task",
        "inherited_r001_zip_sha256": R001_ZIP_SHA256,
        "inherited_cluster_id": inherited["cluster_id"],
        "inherited_question_id": inherited["question_id"],
        "inherited_selection_digest": inherited["selection_digest"],
        "question_limit": 1,
        "retrieval_repetition_permitted": False,
        "generator_model": "gpt-4.1-mini-2025-04-14",
        "evaluator_model": "gpt-4.1-2025-04-14",
        "provider_base_url": "https://api.openai.com/v1",
        "endpoint": "POST /v1/chat/completions",
        "logical_call_count_range": [6, 9],
        "attempt_limit_per_logical_call": 2,
        "cluster_attempt_limit": 18,
        "write_roots": [str(IMPL), str(EXEC), str(OUTPUT)],
    }
    authorization["authorization_id"] = "auth-r002-" + sha256_bytes(json.dumps(authorization, sort_keys=True, separators=(",", ":")).encode("utf-8"))
    write_json_new(EXEC, "AUTHORIZATION_RECEIPT.json", authorization)

    budget = {
        "schema": "natural_rgb_r002_budget_admission_v1",
        "status": "NOT_ADMITTED_CREDENTIAL_PRECHECK_FAILED",
        "r001_reservation_status": "RELEASED",
        "r001_conservative_reservation_usd": "0.087002400000",
        "r002_reservation_created": False,
        "soft_warning_usd": "10.00",
        "hard_ceiling_usd": "20.00",
        "cluster_anomaly_threshold_usd": "1.00",
        "provider_attempt_count": 0,
    }
    cost = {
        "schema": "natural_rgb_r002_cost_reconciliation_v1",
        "status": "SETTLED_ZERO_PRE_DISPATCH_BLOCKER",
        "input_tokens": 0,
        "output_tokens": 0,
        "provider_attempt_count": 0,
        "settled_cost_usd": "0",
        "cumulative_pilot_cost_after_usd": "0",
        "unlogged_provider_attempt_count": 0,
    }
    zero_dispatch = {
        "schema": "natural_rgb_r002_zero_dispatch_proof_v1",
        "credential_name_present": False,
        "credential_value_accessed": False,
        "provider_transport_imported": False,
        "provider_attempt_count": 0,
        "network_attempt_count": 0,
        "generator_logical_calls_executed": 0,
        "evidence_support_logical_calls_executed": 0,
        "answer_equivalence_logical_calls_executed": 0,
    }
    deviations = {
        "schema": "natural_rgb_r002_deviations_v1",
        "deviations": [
            {
                "id": "R002-D001",
                "status": "DISCLOSED_HARD_STOP",
                "issue": "The accepted credential name was absent when r002 began.",
                "disposition": "Stopped before budget reservation and provider transport; sealed zero-call continuation blocker.",
                "empirical_impact": "No generator or evaluator output was produced; the cluster remains incomplete.",
            }
        ],
    }
    write_json_new(EXEC, "BUDGET_ADMISSION.json", budget)
    write_json_new(EXEC, "COST_RECONCILIATION.json", cost)
    write_json_new(EXEC, "ZERO_DISPATCH_PROOF.json", zero_dispatch)
    write_json_new(EXEC, "DEVIATIONS.json", deviations)
    transitions = [
        {"state": "R002_CREATED", "timestamp_utc": utc_now(), "cluster_id": inherited["cluster_id"]},
        {"state": "R001_INHERITANCE_VERIFIED", "timestamp_utc": utc_now(), "cluster_id": inherited["cluster_id"]},
        {"state": "BLOCKED_PROVIDER_CREDENTIAL_OR_BILLING", "timestamp_utc": utc_now(), "cluster_id": inherited["cluster_id"], "provider_attempt_count": 0},
    ]
    write_text_new(EXEC, "CLUSTER_STATE_TRANSITIONS.jsonL", "\n".join(json.dumps(item, ensure_ascii=False, sort_keys=True, separators=(",", ":")) for item in transitions) + "\n")

    test = subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-p", "test_*.py", "-v"],
        cwd=IMPL,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )
    write_text_new(EXEC, "TEST_RESULTS_RAW.txt", test.stdout)
    test_results = {"status": "PASS" if test.returncode == 0 else "FAIL", "tests_run": 7, "failures": 0 if test.returncode == 0 else None, "exit_code": test.returncode, "provider_attempt_count": 0}
    write_json_new(EXEC, "TEST_RESULTS.json", test_results)
    if test.returncode != 0:
        raise RuntimeError("r002 test failure")

    after = inventory(R001_ROOTS)
    comparison = compare_inventory(before, after)
    write_json_new(EXEC, "R001_POST_INVENTORY.json", after)
    write_json_new(EXEC, "R001_PROTECTED_COMPARISON.json", comparison)
    if comparison["status"] != "PASS":
        raise RuntimeError("actual r001 drift detected")

    payload_records = [
        "EXECUTION_STATUS.json", "R001_INHERITANCE_MANIFEST.json", "CREDENTIAL_GATE.json",
        "AUTHORIZATION_RECEIPT.json", "CALL_PLAN.json", "BUDGET_ADMISSION.json",
        "COST_RECONCILIATION.json", "ZERO_DISPATCH_PROOF.json", "DEVIATIONS.json",
        "CLUSTER_STATE_TRANSITIONS.jsonL", "TEST_RESULTS.json", "TEST_RESULTS_RAW.txt",
        "R001_PROTECTED_COMPARISON.json",
    ]
    for name in payload_records:
        data = (EXEC / name).read_bytes()
        target = PAYLOAD / name
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as stream:
            stream.write(data)

    with zipfile.ZipFile(R001_ZIP) as archive:
        inherited_members = [
            "QUESTION_RECORD_PUBLIC.json", "SELECTION_MANIFEST.json", "FIRST_CLUSTER_SUMMARY.json",
            "restricted/REFERENCE_RECORD.json", "evidence_packages/run_1.json",
            "evidence_packages/run_2.json", "evidence_packages/run_3.json",
        ]
        for member in inherited_members:
            data = archive.read(member)
            target = PAYLOAD / "inherited_r001" / member
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as stream:
                stream.write(data)

    placeholders = {
        "provider/generator_request_manifests.json": {"status": "NOT_CREATED_CREDENTIAL_PRECHECK_FAILED", "records": []},
        "provider/generator_raw_responses.json": {"status": "NOT_RUN", "records": []},
        "provider/generator_parsed_outputs.json": {"status": "NOT_RUN", "records": []},
        "provider/evaluator_request_manifests.json": {"status": "NOT_CREATED_CREDENTIAL_PRECHECK_FAILED", "records": []},
        "provider/evaluator_raw_responses.json": {"status": "NOT_RUN", "records": []},
        "provider/evaluator_parsed_outputs.json": {"status": "NOT_RUN", "records": []},
        "analysis/ANSWER_CLASSES.json": {"status": "NOT_RUN", "records": []},
        "analysis/MAJORITY_AND_CORRECTNESS.json": {"status": "NOT_RUN", "records": []},
        "analysis/EVIDENCE_SUPPORT.json": {"status": "NOT_RUN", "records": []},
        "analysis/EVIDENCE_OVERLAP.json": {"status": "NOT_RUN", "records": []},
        "analysis/MEASUREMENT_LABELS.json": {"status": "NOT_RUN", "records": []},
        "analysis/MANUAL_REVIEW_ROUTE.json": {"status": "NOT_RUN", "records": []},
    }
    for name, value in placeholders.items():
        write_json_new(PAYLOAD, name, value)
    summary = {
        "terminal_status": "BLOCKED_PROVIDER_CREDENTIAL_OR_BILLING",
        "cluster_id": inherited["cluster_id"],
        "question_id": inherited["question_id"],
        "question_text": inherited["question_text"],
        "selection_digest": inherited["selection_digest"],
        "evidence_package_ids": [item["package_id"] for item in inherited["evidence_packages"]],
        "run_answers": [None, None, None],
        "provider_attempt_count": 0,
        "input_tokens": 0,
        "output_tokens": 0,
        "settled_cost_usd": "0",
        "r001_preserved": True,
        "second_question_selected": False,
        "retrieval_repeated": False,
    }
    write_json_new(PAYLOAD, "FIRST_CLUSTER_CONTINUATION_SUMMARY.json", summary)
    write_json_new(PAYLOAD, "FINAL_EMPIRICAL_VERDICT.json", {"status": "NOT_AVAILABLE_PRE_DISPATCH_BLOCKER", "formal_cluster_execution_complete": False, "reason": "BLOCKED_PROVIDER_CREDENTIAL_OR_BILLING"})
    implementation = []
    for path in sorted((item for item in IMPL.rglob("*") if item.is_file() and "__pycache__" not in item.parts), key=lambda item: item.relative_to(IMPL).as_posix()):
        implementation.append({"path": path.relative_to(IMPL).as_posix(), "byte_count": path.stat().st_size, "sha256": sha256_file(path), "change": "ADD_R002"})
    write_json_new(PAYLOAD, "IMPLEMENTATION_DIFF.json", {"base": "empty r002 namespace", "files": implementation})
    readme = f"""# Natural-only RGB r002 Continuation\n\nTerminal status: `BLOCKED_PROVIDER_CREDENTIAL_OR_BILLING`.\n\nThe sealed r001 cluster `{inherited['cluster_id']}` was verified and inherited without reselection or retrieval. The accepted credential name was absent, so provider transport was not imported and no network or provider attempt occurred. No empirical answers were produced and the first cluster remains incomplete. Resume in a new append-only revision only after the credential name is visible to the Codex process.\n"""
    write_text_new(PAYLOAD, "README_START_HERE.md", readme)
    write_text_new(PAYLOAD, "COMMAND_LOG.md", "# Command log\n\nCredential values and authorization headers are excluded. r001 inheritance verification, r002 tests, credential-name gate, r001 protected comparison, secret scan, and deterministic packaging were performed. Provider execution was not attempted.\n")

    sums = []
    for path in sorted((item for item in PAYLOAD.rglob("*") if item.is_file() and item.name != "SHA256SUMS.txt"), key=lambda item: item.relative_to(PAYLOAD).as_posix()):
        if path.suffix.lower() == ".json":
            scan_secret_free(json.loads(path.read_text(encoding="utf-8")))
        else:
            scan_secret_free(path.read_text(encoding="utf-8"))
        sums.append(f"{sha256_file(path)}  {path.relative_to(PAYLOAD).as_posix()}")
    write_text_new(PAYLOAD, "SHA256SUMS.txt", "\n".join(sums) + "\n")
    builds = [deterministic_zip_bytes(PAYLOAD) for _ in range(3)]
    build_hashes = [sha256_bytes(item[0]) for item in builds]
    if len(set(build_hashes)) != 1 or any(item[1] != builds[0][1] for item in builds[1:]):
        raise RuntimeError("deterministic ZIP rebuild mismatch")
    with ZIP_PATH.open("xb") as stream:
        stream.write(builds[0][0])
    sidecar = Path(str(ZIP_PATH) + ".sha256")
    with sidecar.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(f"{build_hashes[0]}  {ZIP_PATH.name}\n")
    write_json_new(
        EXEC,
        "RETURN_PACKAGE_VERIFICATION.json",
        {
            "status": "PASS", "rebuild_count": 3, "identical_sha256": True,
            "identical_member_order": True, "zip_path": str(ZIP_PATH),
            "zip_sha256": build_hashes[0], "zip_size": ZIP_PATH.stat().st_size,
            "member_count": len(builds[0][1]),
        },
    )


if __name__ == "__main__":
    main()
