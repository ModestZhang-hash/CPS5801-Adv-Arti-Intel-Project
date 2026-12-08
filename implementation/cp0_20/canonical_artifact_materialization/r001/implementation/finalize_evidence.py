"""Finalize the contract-defined offline evidence and deterministic return ZIP."""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from build_return_package import build_deterministic_zip
from evidence_builder import (
    authorized_project_root,
    build_artifact_manifest,
    compare_inventories,
    scan_protected_project,
    sha256_file,
    write_bytes_new,
    write_json,
    write_json_with_sidecar,
    write_text_new,
)
from execution_guard import ExecutionGuard
from materialize_canonical_artifacts import load_json
from validate_canonical_artifacts import validate_logging_contract, verify_artifact_directory
from validate_cross_artifact_consistency import validate_all_consistency
from validate_dependency_closure import build_closure_registry


TOKEN = "CP0-20-12-CANONICAL-ARTIFACT-MATERIALIZATION-AUTHORIZED"
BUNDLE_HASH = "316f38c0cac0ab9578204389593c5274d8c1e1d814c52c140b9ad3694efbc582"
SOURCE_IDENTITIES = {
    "CP0-20_12_Canonical_Artifact_Materialization_Codex_Execution_Contract_20260812.txt":
        "1e56767f7d200c60bbbb65f037da811b731a216a3f95da2e55a5d7af68c37586",
    "CP0-20_12_Canonical_Artifact_Materialization_Execution_Authorization_20260812.txt":
        "ffe296aa32aabd2228fc785143de50a0ed5b0edb0bdcd67ce5a09f4c0f49bf11",
    "CP0-20_12_Canonical_Artifact_Source_Payloads_20260812.json": BUNDLE_HASH,
    "CP0-20_12_Canonical_Artifact_Expected_SHA256_20260812.json":
        "805e46eca3d5b90ae38c2284f1921be0f40cafffd16b96445d9808c2dc0c69b4",
}


def _copy_new(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        raise FileExistsError(f"append-only staging collision: {destination}")
    shutil.copyfile(source, destination)


def _source_gate(root: Path) -> list[dict[str, Any]]:
    records = []
    for name, expected in SOURCE_IDENTITIES.items():
        path = root / "source_contract" / name
        actual = sha256_file(path)
        records.append({"filename": name, "expected_sha256": expected, "actual_sha256": actual, "pass": actual == expected})
        if actual != expected:
            raise RuntimeError(f"BLOCKED_NORMATIVE_PAYLOAD_INTEGRITY: {name}")
        sidecar = path.with_name(path.name + ".sha256")
        expected_sidecar = f"{actual}  {name}\n".encode("ascii")
        if sidecar.read_bytes() != expected_sidecar:
            raise RuntimeError(f"BLOCKED_NORMATIVE_PAYLOAD_INTEGRITY: sidecar {name}")
    authorization = (root / "source_contract" / "CP0-20_12_Canonical_Artifact_Materialization_Execution_Authorization_20260812.txt").read_text(encoding="utf-8")
    if TOKEN not in authorization or BUNDLE_HASH not in authorization:
        raise RuntimeError("BLOCKED_NORMATIVE_PAYLOAD_INTEGRITY: authorization binding")
    return records


def _write_bounded_correction_evidence(root: Path) -> None:
    write_text_new(root / "source_contract" / "BOUNDED_SELF_CORRECTION_REVA.md", """# Bounded Operational Self-Correction RevA

Status: APPLIED

Scope: local test harness and local semantic validator only.

The RED test used an incorrect expectation of 13 Protocol v2.2 record types. The frozen normative `cp0_18_logging_schema_v1.json` contains 14 protocol record types plus one separate operational `api_attempts` record. The execution contract requires every frozen Protocol v2.2 record type to remain present; it does not set the count to 13.

Correction: change the local expected protocol count from 13 to 14 in the test and two local validators.

Normative payloads, expected hashes, prompt semantics, evaluator labels/firewalls, logging required fields, model IDs, price rates, and CP0-19 thresholds were not changed.
""")
    write_text_new(root / "source_contract" / "BOUNDED_SELF_CORRECTION_DIFF.patch", """--- tests/test_logging_budget_guard.py (RED)
+++ tests/test_logging_budget_guard.py (RevA)
@@
- self.assertEqual(13, result[\"protocol_record_type_count\"])
+ self.assertEqual(14, result[\"protocol_record_type_count\"])
--- implementation/validate_canonical_artifacts.py (RED)
+++ implementation/validate_canonical_artifacts.py (RevA)
@@
- checks[\"protocol_record_type_count\"] == 13
+ checks[\"protocol_record_type_count\"] == 14
--- implementation/validate_cross_artifact_consistency.py (RED)
+++ implementation/validate_cross_artifact_consistency.py (RevA)
@@
- len(protocol_record_types) == 13
+ len(protocol_record_types) == 14
""")


def _cross_markdown(result: dict[str, Any]) -> str:
    rows = "\n".join(f"| {item['id']} | {'PASS' if item['pass'] else 'BLOCKED'} | {item['detail']} |" for item in result["checks"])
    return f"""# Cross-Artifact Consistency Report

Overall: **{'PASS' if result['pass'] else 'BLOCKED'}**

| Check | Status | Evidence |
|---|---|---|
{rows}

CP0-14 model/decoding references were not modified: this execution created only CP0-13/16/18/19 artifacts, and the protected pre/post comparison is byte-identical. No forbidden alternative model or alias occurs in the 12 artifacts.
"""


def _build_package_manifest(staging: Path) -> dict[str, Any]:
    entries = []
    for path in sorted((p for p in staging.rglob("*") if p.is_file()), key=lambda p: p.relative_to(staging).as_posix()):
        entries.append({
            "path": path.relative_to(staging).as_posix(),
            "byte_count": path.stat().st_size,
            "sha256": sha256_file(path),
        })
    return {
        "schema": "cp0_20_canonical_materialization_package_manifest_v1",
        "manifest_scope": "all members existing before PACKAGE_MANIFEST and SHA256SUMS creation",
        "self_reference_exclusions": ["control/PACKAGE_MANIFEST.json", "control/PACKAGE_MANIFEST.json.sha256", "control/SHA256SUMS.txt"],
        "entry_count": len(entries),
        "entries": entries,
    }


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    project = authorized_project_root(root)
    source_gate = _source_gate(root)
    expected_path = root / "source_contract" / "CP0-20_12_Canonical_Artifact_Expected_SHA256_20260812.json"
    bundle_path = root / "source_contract" / "CP0-20_12_Canonical_Artifact_Source_Payloads_20260812.json"
    expected = load_json(expected_path)
    bundle = load_json(bundle_path)

    artifact_verification = verify_artifact_directory(root / "canonical_artifacts", expected_path)
    if not artifact_verification["pass"]:
        raise RuntimeError("BLOCKED_CANONICAL_ARTIFACT_MATERIALIZATION")

    test_process = subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
        cwd=root, text=True, capture_output=True, encoding="utf-8", errors="replace", check=False,
    )
    test_transcript = test_process.stdout + test_process.stderr
    test_count = test_transcript.count(" ... ok")
    if test_process.returncode != 0 or test_count != 29:
        raise RuntimeError("BLOCKED_CANONICAL_ARTIFACT_MATERIALIZATION: local tests")

    cross = validate_all_consistency(bundle["payloads"])
    logging = validate_logging_contract(
        bundle["payloads"]["cp0_18_logging_schema_v1.json"],
        bundle["payloads"]["cp0_18_logging_storage_contract_v1.json"],
    )
    if not cross["pass"] or not logging["pass"]:
        raise RuntimeError("BLOCKED_CROSS_ARTIFACT_CONSISTENCY")

    manifest = build_artifact_manifest(expected, BUNDLE_HASH)
    closure = build_closure_registry(manifest["artifacts"])
    if not closure["pass"]:
        raise RuntimeError("BLOCKED_DEPENDENCY_CLOSURE_NOT_ZERO")

    pre_path = root / "control" / "PRE_MATERIALIZATION_PROTECTED_FILE_INVENTORY.json"
    pre = load_json(pre_path)
    post = scan_protected_project(project, "POST")
    comparison = compare_inventories(pre, post)
    if not comparison["pass"]:
        raise RuntimeError("BLOCKED_PROTECTED_UPSTREAM_MUTATION")
    write_json(root / "control" / "POST_MATERIALIZATION_PROTECTED_FILE_INVENTORY.json", post)
    write_json(root / "control" / "PROTECTED_FILE_COMPARISON.json", comparison)

    _write_bounded_correction_evidence(root)
    write_json_with_sidecar(root / "registry" / "CANONICAL_ARTIFACT_MANIFEST.json", manifest)
    write_json_with_sidecar(root / "registry" / "DEPENDENCY_CLOSURE_REGISTRY.json", closure)

    materialization_result = {
        "schema": "cp0_20_canonical_artifact_materialization_result_v1",
        "status": "CANONICAL_ARTIFACT_MATERIALIZATION_PASS_CANDIDATE",
        "authorization_token": TOKEN,
        "bounded_self_correction_used": True,
        "source_gate": source_gate,
        "artifact_count": 12,
        "sidecar_count": 12,
        "artifact_hash_verification": "PASS",
        "normative_payload_bundle_sha256": BUNDLE_HASH,
        "local_tests": {"status": "PASS", "passed": 29, "total": 29},
        "cross_artifact_consistency": "PASS",
        "dependency_closure": "PASS",
        "remaining_missing": 0,
        "remaining_ambiguity": 0,
    }
    write_json(root / "reports" / "MATERIALIZATION_RESULT.json", materialization_result)
    write_json(root / "reports" / "CROSS_ARTIFACT_CONSISTENCY_RESULT.json", {**cross, "logging_contract": logging})
    write_text_new(root / "reports" / "MATERIALIZATION_REPORT.md", """# Materialization Report

Status: **CANONICAL_ARTIFACT_MATERIALIZATION_PASS_CANDIDATE**

All 12 frozen CP0-13/16/18/19 normative payloads were canonicalized as UTF-8 JSON without BOM or trailing newline, matched the frozen byte counts and SHA-256 identities, and were finalized with exact two-space SHA sidecars. Governance acceptance remains `PENDING_RETURN_TO_CHAT_REVIEW`.
""")
    write_text_new(root / "reports" / "CROSS_ARTIFACT_CONSISTENCY_REPORT.md", _cross_markdown(cross))
    write_text_new(root / "reports" / "DEPENDENCY_CLOSURE_REPORT.md", """# Dependency Closure Report

Status: **PASS**

| Dependency | Materialized |
|---|---:|
| CP0-13 | 2/2 |
| CP0-16 | 6/6 |
| CP0-18 | 2/2 |
| CP0-19 | 2/2 |

Remaining missing among the 12 roles: **0**  
Remaining genuine ambiguity among the 12 roles: **0**

This is local, non-billable reconciliation only; it is not Full Preflight.
""")
    write_text_new(root / "reports" / "LOCAL_TEST_REPORT.md", f"""# Local Test Report

Command: `{sys.executable} -m unittest discover -s tests -v`

Result: **PASS (29/29)**

```text
{test_transcript.strip()}
```
""")
    lineage_rows = "\n".join(f"| {item['filename']} | `{item['actual_sha256']}` | PASS |" for item in source_gate)
    write_text_new(root / "reports" / "SOURCE_LINEAGE_REPORT.md", f"""# Source Lineage Report

| Source | SHA-256 | Status |
|---|---|---|
{lineage_rows}

The authorization binds the execution contract, normative payload bundle, expected SHA manifest, and token. The bounded RevA evidence records only a local test/validator count correction; no normative content changed.
""")

    guard = ExecutionGuard().evidence()
    hard_stop = {"schema": "cp0_20_hard_stop_status_v1", "triggered": False, "reason": None, "terminal_status": "CANONICAL_ARTIFACT_MATERIALIZATION_PASS_CANDIDATE"}
    execution = {
        "schema": "cp0_20_canonical_materialization_execution_status_v1",
        "terminal_status": "CANONICAL_ARTIFACT_MATERIALIZATION_PASS_CANDIDATE",
        "authorization_token": TOKEN,
        "bounded_self_correction_used": True,
        "protected_upstream_mutation": False,
        "OpenAI_model_API_calls": guard["api_calls"],
        "network_calls": guard["network_calls"],
        "seed_5801_executed": False,
        "confirmatory_reserve_accessed": False,
        "Full_Preflight_executed": False,
        "Core_Smoke_executed": False,
        "24_question_pilot_executed": False,
        "Chat_acceptance_status": "PENDING_RETURN_TO_CHAT_REVIEW",
    }
    write_json(root / "control" / "HARD_STOP_STATUS.json", hard_stop)
    write_json(root / "control" / "EXECUTION_STATUS.json", execution)
    write_json(root / "control" / "DETERMINISTIC_BUILD_METHOD.json", {
        "schema": "deterministic_zip_build_method_v1",
        "member_order": "lexicographically sorted POSIX paths",
        "member_timestamp": "1980-01-01T00:00:00",
        "member_mode": "0100644",
        "compression": "ZIP_DEFLATED",
        "compression_level": 9,
        "build_count": 3,
        "external_report": "DETERMINISTIC_ZIP_BUILD_REPORT.json",
    })
    write_text_new(root / "README_START_HERE.md", """# CP0-20 12-Artifact Canonical Materialization r001

Terminal status: `CANONICAL_ARTIFACT_MATERIALIZATION_PASS_CANDIDATE`

Start with `reports/MATERIALIZATION_REPORT.md`, then inspect the canonical manifest, dependency closure registry, cross-artifact report, protected inventory comparison, and source lineage. This package proves offline materialization readiness for Chat review only. It does not claim Full Preflight, smoke, pilot, final CP0-20 PASS, or Chat acceptance.
""")

    staging = root / "return_to_chat_staging"
    if staging.exists():
        raise FileExistsError(f"append-only staging root exists: {staging}")
    staging.mkdir()
    _copy_new(root / "README_START_HERE.md", staging / "README_START_HERE.md")
    for directory in ("canonical_artifacts", "registry", "reports", "control", "source_contract"):
        for source in sorted((root / directory).rglob("*")):
            if source.is_file():
                _copy_new(source, staging / directory / source.relative_to(root / directory))
    for source in sorted((root / "implementation").glob("*.py")):
        _copy_new(source, staging / "implementation" / source.name)
    for source in sorted((root / "tests").glob("*.py")):
        _copy_new(source, staging / "implementation" / "tests" / source.name)

    package_manifest = _build_package_manifest(staging)
    write_json_with_sidecar(staging / "control" / "PACKAGE_MANIFEST.json", package_manifest)
    sum_lines = []
    for path in sorted((p for p in staging.rglob("*") if p.is_file()), key=lambda p: p.relative_to(staging).as_posix()):
        sum_lines.append(f"{sha256_file(path)}  {path.relative_to(staging).as_posix()}")
    write_text_new(staging / "control" / "SHA256SUMS.txt", "\n".join(sum_lines) + "\n")

    builds = root / "builds"
    builds.mkdir()
    hashes = []
    for index in range(1, 4):
        hashes.append(build_deterministic_zip(staging, builds / f"build_{index}.zip"))
    if len(set(hashes)) != 1:
        raise RuntimeError("deterministic ZIP three-build proof failed")

    output = project / "output" / "cp0_20" / "canonical_artifact_materialization" / "r001"
    if output.exists():
        raise FileExistsError(f"authorized output root already exists: {output}")
    output.mkdir(parents=True)
    zip_name = "CP0-20_12_Canonical_Artifact_Materialization_r001_Return_To_Chat.zip"
    delivered = output / zip_name
    write_bytes_new(delivered, (builds / "build_1.zip").read_bytes())
    delivered_hash = sha256_file(delivered)
    if delivered_hash != hashes[0]:
        raise RuntimeError("final ZIP differs from validated builds")
    write_bytes_new(output / f"{zip_name}.sha256", f"{delivered_hash}  {zip_name}\n".encode("ascii"))
    zip_report = {
        "schema": "deterministic_zip_three_build_report_v1",
        "build_1_sha256": hashes[0],
        "build_2_sha256": hashes[1],
        "build_3_sha256": hashes[2],
        "final_delivered_sha256": delivered_hash,
        "all_byte_identical": True,
        "pass": True,
        "report_external_to_zip_to_avoid_self_reference": True,
    }
    write_json_with_sidecar(output / "DETERMINISTIC_ZIP_BUILD_REPORT.json", zip_report)

    print(f"""CP0-20 12-artifact canonical materialization
authorization token:
{TOKEN}

revision root:
{root}

bounded self-correction used:
true

normative payload bundle SHA-256:
{BUNDLE_HASH}

12-artifact materialization:
PASS

materialized artifact count:
12/12

artifact hash verification:
PASS

local tests:
PASS (29/29)

cross-artifact consistency:
PASS

dependency closure:
PASS

remaining missing among 12:
0

remaining ambiguity among 12:
0

protected upstream mutation:
false

OpenAI/model API calls:
0

network calls:
0

seed 5801 executed:
false

confirmatory reserve accessed:
false

Full Preflight executed:
false

Core Smoke executed:
false

24-question pilot executed:
false

terminal status:
CANONICAL_ARTIFACT_MATERIALIZATION_PASS_CANDIDATE

Return-to-Chat ZIP:
{delivered}

Return-to-Chat ZIP SHA-256:
{delivered_hash}

deterministic three-build proof:
PASS""")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
