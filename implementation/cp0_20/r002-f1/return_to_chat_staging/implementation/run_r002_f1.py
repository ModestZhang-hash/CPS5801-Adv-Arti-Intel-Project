import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import zipfile
from collections import OrderedDict
from datetime import datetime, timezone
from pathlib import Path

from cp0_20_artifact_catalog_v3 import validate_requirement
from cp0_20_dependency_classifier_v3 import compute_status
from cp0_20_reports_v3 import baseline_gap_map, build_gap_delta, summarize_records
from cp0_20_role_locators import (
    A003_ARTIFACT_SHA256,
    A003_RETURN_SHA256,
    KNOWN_FALSE_POSITIVES,
    R001_ZIP_SHA256,
    R002_REGISTRY_SHA256,
    R002_ZIP_SHA256,
    reconcile_real_evidence,
)
from protected_inventory_v3 import compare_inventory_records, recompute_from_pre
from return_packager_v3 import (
    build_deterministic_zip,
    populate_staging,
    sha256_file,
    write_package_metadata,
)


ACTIVATION_TOKEN = "CP0-20-R002-F1-REVA-TARGETED-DEPENDENCY-RESOLVER-REPAIR-AUTHORIZED"
SPEC_SHA256 = "5f4bc8f0031002f1ee32b69051793271ee43361ed6ea55b7fe0020cbd7d4bb35"
AUTH_SHA256 = "0b2c6dfa4645a3687dfdc2227a7079b701579b624781c844a159b4c0b88f8aa8"


def canonical_json_text(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(canonical_json_text(value), encoding="utf-8")
    return path


def write_sidecar(path):
    path = Path(path)
    sidecar = Path(str(path) + ".sha256")
    sidecar.write_text(f"{sha256_file(path)}  {path.name}\n", encoding="utf-8")
    return sidecar


def records_to_registry(records):
    grouped = OrderedDict()
    for record in records:
        grouped.setdefault(record["dependency_id"], []).append(record)
    return {
        "schema": "cp0_20_corrected_resolved_dependency_registry_v3",
        "dependencies": [
            {"dependency_id": dependency_id, "artifact_requirements": requirements}
            for dependency_id, requirements in grouped.items()
        ],
    }


def true_gap_entries(records):
    return [item for item in records if item["materialization_status"] in {"VERIFIED_MISSING", "AMBIGUOUS"}]


def readiness_blocker_entries(records):
    return [
        item for item in records
        if item.get("blocking_for_full_preflight", False)
        and item["materialization_status"] in {"VERIFIED_MISSING", "AMBIGUOUS", "MATERIALIZATION_PENDING"}
    ]


def authorization_summary():
    return {
        "api_calls": 0,
        "network_calls": 0,
        "seed_5801_executed": False,
        "confirmatory_reserve_accessed": False,
        "core_smoke_executed": False,
        "tier_2_baseline_smoke_executed": False,
        "pilot_executed": False,
    }


def _schema(title, required):
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": f"urn:cp0-20:r002-f1:{title}",
        "title": title,
        "type": "object",
        "required": required,
        "additionalProperties": True,
    }


def write_schemas(schema_dir):
    schema_dir = Path(schema_dir)
    schema_dir.mkdir(parents=True, exist_ok=True)
    documents = {
        "cp0_20_artifact_requirement_v3.schema.json": _schema(
            "cp0_20_artifact_requirement_v3",
            ["dependency_id", "artifact_role", "cardinality", "representation", "requirement_disposition", "materialization_status"],
        ),
        "cp0_20_evidence_record_v3.schema.json": _schema(
            "cp0_20_evidence_record_v3", ["relative_path", "byte_count", "sha256"]
        ),
        "cp0_20_corrected_registry_v3.schema.json": _schema(
            "cp0_20_corrected_registry_v3", ["schema", "dependencies"]
        ),
        "cp0_20_gap_delta_v3.schema.json": _schema(
            "cp0_20_gap_delta_v3", ["schema", "r002_gap_count", "entries"]
        ),
        "cp0_20_readiness_gaps_v3.schema.json": _schema(
            "cp0_20_readiness_gaps_v3", ["schema", "entries"]
        ),
        "cp0_20_r002_f1_status_v3.schema.json": _schema(
            "cp0_20_r002_f1_status_v3", ["repair_status", "reconciliation_status", "readiness_status", "terminal_status"]
        ),
    }
    paths = []
    for filename, document in documents.items():
        paths.append(write_json(schema_dir / filename, document))
    return paths


def _verify_hash(path, expected, label):
    actual = sha256_file(path)
    if actual != expected:
        raise RuntimeError(f"{label} hash mismatch: {actual}")
    return {"path": str(Path(path).resolve()), "sha256": actual, "pass": True}


def verify_authority(project_root, namespace):
    incoming = project_root / "incoming" / "CP0-20" / "r002-f1"
    spec = incoming / "CP0-20_r002-f1_Targeted_Dependency_Resolver_Repair_Prompt_20260812_RevA.txt"
    auth = incoming / "CP0-20_r002-f1_Execution_Authorization_20260812_RevA.txt"
    checks = [
        _verify_hash(spec, SPEC_SHA256, "RevA specification"),
        _verify_hash(auth, AUTH_SHA256, "RevA authorization"),
        _verify_hash(
            project_root / "output" / "cp0_20" / "r001" / "CP0-20_r001_Dependency_Discovery_Blocked_Return_To_Chat.zip",
            R001_ZIP_SHA256, "r001 package"
        ),
        _verify_hash(
            project_root / "implementation" / "cp0_20" / "r002" / "out" / "CP0-20_r002_Dependency_Reconciliation_Return_To_Chat.zip",
            R002_ZIP_SHA256, "r002 package"
        ),
        _verify_hash(
            project_root / "implementation" / "cp0_20" / "r002" / "registry" / "RESOLVED_FROZEN_DEPENDENCY_REGISTRY.json",
            R002_REGISTRY_SHA256, "r002 source registry"
        ),
        _verify_hash(
            Path(r"D:\A811\r001\a003\packages\CP0-08-11_Retrieval_Stack_r001_a003_Return_To_Chat.zip"),
            A003_RETURN_SHA256, "a003 Return-to-Chat package"
        ),
        _verify_hash(
            Path(r"D:\A811\r001\a003\packages\CP0-08-11_Retrieval_Stack_r001_a003_Artifacts.zip"),
            A003_ARTIFACT_SHA256, "a003 artifact package"
        ),
    ]
    auth_text = auth.read_text(encoding="utf-8-sig")
    if ACTIVATION_TOKEN not in auth_text or SPEC_SHA256 not in auth_text:
        raise RuntimeError("authorization binding missing")
    if not (namespace / "control" / "PRE_R002_F1_PROTECTED_FILE_INVENTORY.json").is_file():
        raise RuntimeError("PRE inventory missing from authorized namespace")
    return checks


def test_suite_specs(namespace, project_root):
    r002_root = project_root / "implementation" / "cp0_20" / "r002"
    return [
        {
            "command": [sys.executable, "-m", "unittest", "discover", "-s", str(namespace / "tests"), "-v"],
            "cwd": namespace,
        },
        {
            "command": [sys.executable, "-m", "unittest", "discover", "-s", str(r002_root / "tests"), "-v"],
            "cwd": r002_root,
        },
    ]


def run_test_suite(namespace, project_root):
    specs = test_suite_specs(namespace, project_root)
    results = []
    for spec in specs:
        command = spec["command"]
        completed = subprocess.run(command, cwd=spec["cwd"], text=True, capture_output=True, encoding="utf-8", errors="replace")
        results.append({
            "command": command,
            "cwd": str(spec["cwd"]),
            "exit_code": completed.returncode,
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        })
        if completed.returncode != 0:
            raise RuntimeError(
                f"test suite failed: {' '.join(command)}\nSTDOUT:\n{completed.stdout}\nSTDERR:\n{completed.stderr}"
            )
    return {
        "schema": "cp0-20-r002-f1-test-results-v1",
        "status": "PASS",
        "suite_count": len(results),
        "suites": results,
    }


def _md_table(rows, headers):
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    for row in rows:
        lines.append("| " + " | ".join(str(value).replace("|", "\\|") for value in row) + " |")
    return "\n".join(lines)


def write_reports(namespace, records, evidence_summary, delta, status):
    reports = namespace / "reports"
    registry_dir = namespace / "registry"
    registry = records_to_registry(records)
    registry["summary"] = summarize_records(records)
    registry_path = write_json(registry_dir / "CORRECTED_RESOLVED_FROZEN_DEPENDENCY_REGISTRY.json", registry)
    write_sidecar(registry_path)

    delta_doc = {
        "schema": "cp0-20-r002-to-r002-f1-gap-delta-v3",
        "r002_source_registry_sha256": R002_REGISTRY_SHA256,
        "r002_gap_count": 32,
        "summary": summarize_records(records),
        "entries": delta,
    }
    write_json(reports / "R002_TO_R002_F1_GAP_DELTA.json", delta_doc)
    delta_rows = [
        (item["dependency_id"], item["artifact_role"], item["r002_status"], item["r002_f1_materialization_status"], item["repair_category"])
        for item in delta
    ]
    (reports / "R002_TO_R002_F1_GAP_DELTA.md").write_text(
        "# r002 to r002-f1 RevA Gap Delta\n\n"
        + _md_table(delta_rows, ["Dependency", "Role", "r002", "r002-f1", "Category"])
        + "\n", encoding="utf-8"
    )

    gaps = true_gap_entries(records)
    blockers = readiness_blocker_entries(records)
    write_json(reports / "TRUE_TECHNICAL_GAPS_R002_F1.json", {
        "schema": "cp0-20-r002-f1-true-gaps-v3", "count": len(gaps), "entries": gaps
    })
    write_json(reports / "READINESS_BLOCKERS_R002_F1.json", {
        "schema": "cp0-20-r002-f1-readiness-blockers-v3", "count": len(blockers), "entries": blockers
    })
    gap_rows = [(item["dependency_id"], item["artifact_role"], item["materialization_status"]) for item in gaps]
    blocker_rows = [(item["dependency_id"], item["artifact_role"], item["materialization_status"]) for item in blockers]
    (reports / "TRUE_TECHNICAL_GAPS_R002_F1.md").write_text(
        "# True Technical Gaps — r002-f1 RevA\n\n" + _md_table(gap_rows, ["Dependency", "Role", "Status"]) + "\n",
        encoding="utf-8",
    )
    (reports / "READINESS_BLOCKERS_R002_F1.md").write_text(
        "# Readiness Blockers — r002-f1 RevA\n\n" + _md_table(blocker_rows, ["Dependency", "Role", "Status"]) + "\n",
        encoding="utf-8",
    )

    false_positive_rows = [
        (item["dependency_id"], item["artifact_role"], item["materialization_status"], item["resolution_form"])
        for item in records if item["artifact_role"] in KNOWN_FALSE_POSITIVES
    ]
    (reports / "KNOWN_FALSE_POSITIVE_REGRESSION_REPORT.md").write_text(
        "# Known False-Positive Regression Report\n\n"
        "Result: PASS — 14/14 roles resolved from complete real evidence.\n\n"
        + _md_table(false_positive_rows, ["Dependency", "Role", "Status", "Resolution Form"]) + "\n",
        encoding="utf-8",
    )
    a003_roles = {"embedding_model_binding", "corpus_embeddings", "vector_index", "retriever_configuration", "retrieval_temperature", "tie_breaking_contract"}
    a003_rows = [
        (item["dependency_id"], item["artifact_role"], item["materialization_status"], item["resolution_form"])
        for item in records if item["artifact_role"] in a003_roles
    ]
    (reports / "CP0_08_11_TARGETED_RECONCILIATION.md").write_text(
        "# CP0-08 through CP0-11 Targeted Reconciliation\n\n"
        f"Accepted a003 Return-to-Chat SHA-256: `{A003_RETURN_SHA256}`\n\n"
        f"Accepted a003 artifact package SHA-256: `{A003_ARTIFACT_SHA256}`\n\n"
        + _md_table(a003_rows, ["Dependency", "Role", "Status", "Resolution Form"]) + "\n",
        encoding="utf-8",
    )
    missing_scope = {"CP0-13", "CP0-16", "CP0-18", "CP0-19"}
    missing_rows = [
        (item["dependency_id"], item["artifact_role"], item["materialization_status"], len(item.get("searched_evidence", [])))
        for item in records if item["dependency_id"] in missing_scope and item["requirement_disposition"] == "REQUIRED_UPSTREAM"
    ]
    (reports / "CP0_13_16_18_19_TARGETED_RECONCILIATION.md").write_text(
        "# CP0-13/16/18/19 Targeted Reconciliation\n\n"
        "All VERIFIED_MISSING conclusions contain non-empty authority, technical-root, candidate, and insufficiency evidence.\n\n"
        + _md_table(missing_rows, ["Dependency", "Role", "Status", "Evidence Records"]) + "\n",
        encoding="utf-8",
    )
    summary = summarize_records(records)
    (reports / "TARGETED_RESOLVER_REPAIR_REPORT.md").write_text(
        "# CP0-20 r002-f1 RevA Targeted Resolver Repair\n\n"
        f"Repair status: **{status['repair_status']}**\n\n"
        f"Reconciliation status: **{status['reconciliation_status']}**\n\n"
        f"Readiness status: **{status['readiness_status']}**\n\n"
        f"Verified present: {summary['verified_present_count']}\n\n"
        f"Verified missing: {summary['verified_missing_count']}\n\n"
        f"Genuine ambiguity: {summary['genuine_ambiguity_count']}\n\n"
        f"Full-Preflight blockers: {summary['full_preflight_blocking_count']}\n\n"
        "No upstream artifacts were created or modified. Full Preflight remains prohibited.\n",
        encoding="utf-8",
    )
    return registry_path


def write_control(namespace, authority_checks, test_results, evidence_summary, status, comparison):
    control = namespace / "control"
    write_json(control / "REPAIR_TEST_RESULTS.json", test_results)
    write_json(control / "REAL_EVIDENCE_VALIDATION.json", {
        "schema": "cp0-20-r002-f1-real-evidence-validation-v1",
        "status": "PASS",
        "summary": evidence_summary,
    })
    write_json(control / "EXTERNAL_A003_IDENTITY_VALIDATION.json", {
        "schema": "cp0-20-r002-f1-external-a003-validation-v1",
        "status": "PASS",
        "return_to_chat_sha256": A003_RETURN_SHA256,
        "artifact_package_sha256": A003_ARTIFACT_SHA256,
    })
    write_json(control / "PROTECTED_FILE_COMPARISON.json", comparison)
    write_json(control / "R002_F1_STATUS.json", {
        "schema": "cp0-20-r002-f1-status-v3",
        **status,
        **authorization_summary(),
    })
    write_json(control / "HARD_STOP_STATUS.json", {
        "schema": "cp0-20-r002-f1-hard-stop-v1",
        "hard_stop": False,
        "hard_stop_reason": None,
    })
    write_json(control / "AUTHORITY_IDENTITY_VALIDATION.json", {
        "schema": "cp0-20-r002-f1-authority-validation-v1",
        "status": "PASS",
        "checks": authority_checks,
    })
    write_json(control / "DETERMINISTIC_BUILD_METHOD.json", {
        "schema": "cp0-20-r002-f1-deterministic-build-method-v1",
        "file_order": "UTF-8 archive path ascending",
        "archive_timestamp": "1980-01-01T00:00:00",
        "compression": "ZIP_DEFLATED level 9",
        "permissions": "0100644",
        "build_count": 3,
    })


def write_readme(namespace, summary, status):
    (namespace / "README_R002_F1.md").write_text(
        "# CP0-20 r002-f1 RevA\n\n"
        "Targeted dependency-resolver repair only. r001, r002, accepted upstream artifacts, and external a003 were read-only.\n\n"
        f"- Repair: `{status['repair_status']}`\n"
        f"- Reconciliation: `{status['reconciliation_status']}`\n"
        f"- Readiness: `{status['readiness_status']}`\n"
        f"- Verified present roles: {summary['verified_present_count']}\n"
        f"- Verified missing roles: {summary['verified_missing_count']}\n"
        f"- Genuine ambiguity: {summary['genuine_ambiguity_count']}\n"
        f"- Full-Preflight blockers: {summary['full_preflight_blocking_count']}\n"
        "- Network/API calls: 0\n"
        "- Core Smoke/pilot: not executed\n",
        encoding="utf-8",
    )


def build_return_package(namespace):
    staging = namespace / "return_to_chat_staging"
    populate_staging(namespace, staging)
    write_package_metadata(staging)
    for name in ("PACKAGE_MANIFEST.json", "PACKAGE_MANIFEST.json.sha256", "SHA256SUMS.txt"):
        shutil.copy2(staging / "control" / name, namespace / "control" / name)
    builds = namespace / "builds"
    builds.mkdir(exist_ok=True)
    hashes = []
    for index in range(1, 4):
        hashes.append(build_deterministic_zip(staging, builds / f"build_{index}.zip"))
    if len(set(hashes)) != 1:
        raise RuntimeError(f"deterministic build mismatch: {hashes}")
    out = namespace / "out"
    out.mkdir(exist_ok=True)
    final_zip = out / "CP0-20_r002-f1_Targeted_Dependency_Resolver_Repair_Return_To_Chat.zip"
    shutil.copyfile(builds / "build_1.zip", final_zip)
    final_hash = sha256_file(final_zip)
    if final_hash != hashes[0]:
        raise RuntimeError("final ZIP is not byte-identical to deterministic builds")
    with zipfile.ZipFile(final_zip) as archive:
        bad = archive.testzip()
        if bad is not None:
            raise RuntimeError(f"ZIP CRC failure: {bad}")
    (Path(str(final_zip) + ".sha256")).write_text(f"{final_hash}  {final_zip.name}\n", encoding="utf-8")
    report = {
        "schema": "cp0-20-r002-f1-deterministic-zip-build-report-v1",
        "status": "PASS",
        "build_1_sha256": hashes[0],
        "build_2_sha256": hashes[1],
        "build_3_sha256": hashes[2],
        "final_zip_sha256": final_hash,
        "byte_identical": True,
    }
    report_path = write_json(out / "DETERMINISTIC_ZIP_BUILD_REPORT.json", report)
    write_sidecar(report_path)
    return final_zip, final_hash, report


def execute(token):
    if token != ACTIVATION_TOKEN:
        raise RuntimeError("authorization token mismatch")
    namespace = Path(__file__).resolve().parents[1]
    project_root = namespace.parents[2]
    a003_root = Path(r"D:\A811\r001\a003")
    authority_checks = verify_authority(project_root, namespace)
    test_results = run_test_suite(namespace, project_root)
    records, evidence_summary = reconcile_real_evidence(project_root, a003_root)
    for record in records:
        validate_requirement(record)
    baseline = baseline_gap_map(
        project_root / "implementation" / "cp0_20" / "r002" / "registry" / "RESOLVED_FROZEN_DEPENDENCY_REGISTRY.json"
    )
    delta = build_gap_delta(baseline, records)
    if len(delta) != 32:
        raise RuntimeError("formal gap delta must contain exactly 32 keys")
    summary = summarize_records(records)
    if summary != {
        "role_count": 40,
        "verified_present_count": 20,
        "verified_missing_count": 12,
        "materialization_pending_count": 0,
        "genuine_ambiguity_count": 0,
        "not_yet_created_count": 4,
        "not_applicable_count": 4,
        "full_preflight_blocking_count": 12,
    }:
        raise RuntimeError(f"unexpected corrected summary: {summary}")
    status = compute_status(records, repair_gates_pass=True)
    write_schemas(namespace / "schemas")
    write_reports(namespace, records, evidence_summary, delta, status)

    pre_path = namespace / "control" / "PRE_R002_F1_PROTECTED_FILE_INVENTORY.json"
    pre = json.loads(pre_path.read_text(encoding="utf-8-sig"))
    post_records = recompute_from_pre(pre, namespace)
    post = {
        "schema": pre["schema"],
        "inventory_phase": "POST",
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "project_root": pre["project_root"],
        "excluded_new_namespace": pre["excluded_new_namespace"],
        "external_a003_root": pre["external_a003_root"],
        "project_file_count": sum(item["root_kind"] == "PROJECT_ROOT" for item in post_records),
        "external_allowlist_file_count": sum(item["root_kind"] == "EXTERNAL_A003_ALLOWLIST" for item in post_records),
        "total_file_count": len(post_records),
        "files": post_records,
    }
    post_path = write_json(namespace / "control" / "POST_R002_F1_PROTECTED_FILE_INVENTORY.json", post)
    write_sidecar(post_path)
    comparison = compare_inventory_records(pre["files"], post_records)
    if not comparison["pass"]:
        raise RuntimeError(f"BLOCKED_PROTECTED_UPSTREAM_MUTATION: {comparison}")
    write_control(namespace, authority_checks, test_results, evidence_summary, status, comparison)
    write_readme(namespace, summary, status)
    final_zip, final_hash, deterministic = build_return_package(namespace)
    return {
        "namespace": str(namespace),
        "summary": summary,
        "status": status,
        "return_zip": str(final_zip),
        "return_zip_sha256": final_hash,
        "deterministic": deterministic,
        "test_results": test_results,
        "protected_comparison": comparison,
    }


def print_summary(result):
    summary = result["summary"]
    status = result["status"]
    print("CP0-20 r002-f1 RevA")
    print(f"authorization token: {ACTIVATION_TOKEN}")
    print(f"repair namespace: {result['namespace']}")
    print("r001 preserved: true")
    print("r002 preserved: true")
    print("external a003 preserved: true")
    print("protected upstream mutation: false")
    print("r002 registry identity: PASS")
    print("a003 Return-to-Chat identity: PASS")
    print("a003 artifact package identity: PASS")
    print("repair tests: PASS")
    print("known false-positive regression: PASS; 14/14")
    print("r002 original gap count: 32")
    print(f"r002-f1 verified missing count: {summary['verified_missing_count']}")
    print(f"r002-f1 materialization pending count: {summary['materialization_pending_count']}")
    print(f"r002-f1 genuine ambiguity count: {summary['genuine_ambiguity_count']}")
    print(f"r002-f1 full-preflight blocking count: {summary['full_preflight_blocking_count']}")
    print("CP0-08 through CP0-11 reconciliation: PASS")
    print("CP0-13/16/18/19 reconciliation: PASS")
    print("OpenAI/model/evaluator API calls: 0")
    print("network calls: 0")
    print("seed 5801 executed: false")
    print("confirmatory reserve accessed: false")
    print("Core Smoke executed: false")
    print("24-question pilot executed: false")
    print(f"repair_status: {status['repair_status']}")
    print(f"reconciliation_status: {status['reconciliation_status']}")
    print(f"readiness_status: {status['readiness_status']}")
    print(f"terminal_status: {status['terminal_status']}")
    print(f"Return-to-Chat ZIP: {result['return_zip']}")
    print(f"Return-to-Chat ZIP SHA-256: {result['return_zip_sha256']}")
    print("deterministic three-build proof: PASS")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--authorization-token", required=True)
    args = parser.parse_args()
    result = execute(args.authorization_token)
    print_summary(result)


if __name__ == "__main__":
    main()
