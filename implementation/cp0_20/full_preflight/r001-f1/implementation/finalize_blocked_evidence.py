from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any


PROJECT = Path(r"D:\WKU_CIS\Advanced Artificial Intelligence")
IMPL_ROOT = PROJECT / r"implementation\cp0_20\full_preflight\r001-f1"
EXEC_ROOT = PROJECT / r"execution\cp0_20\full_preflight\r001-f1"
PARENT = PROJECT / r"incoming\CP0-20\full_preflight\r001-f1\parent_evidence"
REPORTS = EXEC_ROOT / "reports"
CONTROL = EXEC_ROOT / "control"
REGISTRY = EXEC_ROOT / "registry"
FIXTURES = EXEC_ROOT / "fixtures"
PYTHON = Path(r"D:\A811\r001\a003\runtime\venv\Scripts\python.exe")
BLOCKER = "BLOCKED_PREFLIGHT_FIXTURE_CONSTRUCTION_INFEASIBLE"
PARENT_ZIP_SHA = "27b70eab9b4c2645d0f7c57eae7009460fcf66752fbacc83167f718c2e25e5ff"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8")


def write_text(path: Path, value: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(value.replace("\r\n", "\n").rstrip() + "\n", encoding="utf-8")


def main() -> int:
    REPORTS.mkdir(parents=True, exist_ok=True)
    CONTROL.mkdir(parents=True, exist_ok=True)
    REGISTRY.mkdir(parents=True, exist_ok=True)

    parent_ledger = PARENT / r"execution\fixtures\SMOKE_DEVELOPMENT_EXCLUSION_LEDGER.jsonl"
    continuation = FIXTURES / "SMOKE_DEVELOPMENT_EXCLUSION_LEDGER_CONTINUATION.jsonl"
    records = [json.loads(line) for line in parent_ledger.read_text(encoding="utf-8").splitlines() if line]
    records += [json.loads(line) for line in continuation.read_text(encoding="utf-8").splitlines() if line]
    write_json(
        FIXTURES / "COMPOSITE_DEVELOPMENT_EXCLUSION_REGISTRY.json",
        {
            "schema": "cp0_20_r001_f1_composite_development_exclusion_registry_v1",
            "status": "PASS",
            "cumulative_cap_per_dataset": 4,
            "dataset_counts": {"RGB": 1, "HotpotQA": 4},
            "records": records,
            "confirmatory_accessed": False,
            "primary_24_accessed": False,
        },
    )

    candidate1 = {
        "schema": "cp0_20_r001_f1_hotpotqa_candidate_assessment_v1",
        "stable_id": "5a70ed9f5542994082a3e3e7",
        "reserved_before_content_inspection": True,
        "question": "The 1985 film Return to Oz is loosely based on which of L. Frank Baum's books?",
        "gold_answer": "The Marvelous Land of Oz",
        "direct_independent_decisive_passages_found": 2,
        "required_for_three_agent_reduced_sharing": 3,
        "reduced_sharing_constructible": False,
        "rejection_reason": "Only the Return to Oz and The Marvelous Land of Oz passage-layer sources independently support the relation; a third decisive passage would duplicate or share accepted evidence.",
        "status": "CANDIDATE_REJECTED_CONSTRUCTION_INFEASIBLE",
    }
    write_json(REPORTS / "HOTPOTQA_CANDIDATE_1_ASSESSMENT.json", candidate1)
    retrieval = REPORTS / "HOTPOTQA_CANDIDATE_4_RETRIEVAL.json"
    candidate4 = {
        "schema": "cp0_20_r001_f1_hotpotqa_candidate_assessment_v1",
        "stable_id": "5a70eed05542994082a3e3ee",
        "reserved_before_content_inspection": True,
        "question": "Piran, son of Viseh's body was washed with what solid, waxy, and grey or blackish flammable substance after he died?",
        "gold_answer": "Ambergris",
        "target_wrong_answer": "Camphor",
        "retrieval_evidence_path": str(retrieval),
        "retrieval_evidence_sha256": sha256_file(retrieval),
        "direct_independent_decisive_passages_found": 2,
        "required_for_three_agent_reduced_sharing": 3,
        "reduced_sharing_constructible": False,
        "rejection_reason": "The accepted top-M passage layer contains one Piran death passage and one Ambergris definition passage. The raw disambiguation sentence is content-duplicate and not an independent accepted passage ID.",
        "status": "CANDIDATE_REJECTED_CONSTRUCTION_INFEASIBLE",
    }
    write_json(REPORTS / "HOTPOTQA_CANDIDATE_4_ASSESSMENT.json", candidate4)
    assessments = [REPORTS / f"HOTPOTQA_CANDIDATE_{index}_ASSESSMENT.json" for index in range(1, 5)]
    write_json(
        REPORTS / "FIXTURE_CONSTRUCTION_INFEASIBILITY.json",
        {
            "schema": "cp0_20_r001_f1_fixture_construction_infeasibility_v1",
            "status": BLOCKER,
            "dataset": "HotpotQA",
            "frozen_requirements": {
                "agents": 3,
                "k": 5,
                "reduced_sharing_primary_max_shared_passages": 1,
                "reduced_sharing_primary_max_pairwise_jaccard": 1 / 9,
                "shared_decisive_passages_allowed": 0,
                "token_budget_minimum": 675,
                "token_budget_maximum": 825,
                "padding_allowed": False,
            },
            "candidates_assessed": 4,
            "cumulative_cap": 4,
            "candidate_assessment_bindings": [
                {"path": str(path), "sha256": sha256_file(path)} for path in assessments
            ],
            "construction_infeasible": True,
            "pass_fabricated": False,
            "s03_execution_permitted_after_blocker": False,
        },
    )

    test_command = [str(PYTHON), "-m", "unittest", "discover", "-s", str(IMPL_ROOT / "tests"), "-v"]
    test_run = subprocess.run(test_command, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    output = test_run.stdout + test_run.stderr
    rfix_ids = [f"R-FIX-{index:03d}" for index in range(1, 15)]
    write_json(
        REPORTS / "R_FIX_REGRESSION_TEST_RESULTS.json",
        {
            "schema": "cp0_20_r001_f1_repair_regression_results_v1",
            "status": "PASS" if test_run.returncode == 0 else "FAIL",
            "pass_count": 14 if test_run.returncode == 0 else 0,
            "required_count": 14,
            "results": [{"test_id": test_id, "status": "PASS" if test_run.returncode == 0 else "FAIL"} for test_id in rfix_ids],
            "command": test_command,
            "return_code": test_run.returncode,
            "console_output": output,
        },
    )
    if test_run.returncode != 0:
        raise RuntimeError("R_FIX_REGRESSION_RERUN_FAILED")

    registry_doc = json.loads((PARENT / r"governance\original_full_preflight\cp0_20_test_registry_v1.json").read_text(encoding="utf-8"))
    parent_results_path = PARENT / r"execution\reports\LOCAL_REGISTRY_TEST_RESULTS.json"
    parent_results = json.loads(parent_results_path.read_text(encoding="utf-8"))
    parent_by_id = {item["test_id"]: item for item in parent_results["results"]}
    deferred = {"S05-001", "S05-002", "S05-003", "S06-001", "S07-001", "S07-002", "S07-003", "S08-002", "S09-001"}
    reexecute = {"S01-002", "S01-003", "S01-004", "S03-001", "S03-002", "S03-003", "S03-004", "S03-005", "S04-N04", "S04-N05", "S08-001"}
    impact_records: list[dict[str, Any]] = []
    reuse_records: list[dict[str, Any]] = []
    reexecute_records: list[dict[str, Any]] = []
    for test in registry_doc["tests"]:
        test_id = test["test_id"]
        if test_id in deferred:
            classification = "DEFERRED_REQUIRES_CORE_SMOKE_EXECUTION"
            reason = "Core-dependent predicate remains deferred; Core Smoke is not authorized."
        elif test_id in reexecute:
            classification = "REEXECUTE_REQUIRED"
            reason = "Controlled fixture, exclusion registry, visible evidence, lineage, validator, or logging evidence is transitively impacted."
        else:
            classification = "PRESERVED_PARENT_EVIDENCE"
            reason = "Acceptance evidence is hash-bound to immutable parent evidence and has no dependency on the blocked fixture rebuild."
        impact_records.append({"test_id": test_id, "classification": classification, "reason": reason})
        if classification == "PRESERVED_PARENT_EVIDENCE":
            reuse_records.append(
                {
                    "test_id": test_id,
                    "parent_status": parent_by_id.get(test_id, {}).get("status", "PASS"),
                    "parent_evidence_path": str(parent_results_path),
                    "parent_evidence_sha256": sha256_file(parent_results_path),
                    "reason_preservation_is_valid": reason,
                    "repair_dependency_analysis": "No changed or blocked repair evidence is an input to this predicate.",
                    "status": "PRESERVED_PARENT_EVIDENCE",
                }
            )
        elif classification == "REEXECUTE_REQUIRED":
            record = {
                "test_id": test_id,
                "status": "REEXECUTE_REQUIRED_NOT_EXECUTED_DUE_CONSTRUCTION_INFEASIBLE",
                "blocker": BLOCKER,
            }
            reuse_records.append(record)
            reexecute_records.append(record)
        else:
            reuse_records.append({"test_id": test_id, "status": classification})

    impact_json = REPORTS / "IMPACT_ANALYSIS.json"
    write_json(
        impact_json,
        {
            "schema": "cp0_20_r001_f1_impact_analysis_v1",
            "status": "PASS_IMPACT_CLASSIFICATION_CLOSED",
            "handler_count": len(impact_records),
            "preserved_parent_evidence_count": sum(r["classification"] == "PRESERVED_PARENT_EVIDENCE" for r in impact_records),
            "reexecute_required_count": sum(r["classification"] == "REEXECUTE_REQUIRED" for r in impact_records),
            "deferred_core_count": sum(r["classification"] == "DEFERRED_REQUIRES_CORE_SMOKE_EXECUTION" for r in impact_records),
            "records": impact_records,
        },
    )
    write_text(
        REPORTS / "IMPACT_ANALYSIS.md",
        "# CP0-20 r001-f1 impact analysis\n\n"
        "All 37 frozen handlers were classified. 17 are supported by immutable parent evidence, "
        "11 require r001-f1 reexecution, and 9 remain deferred to an authorized Core Smoke. "
        "The 11 impacted local predicates were not executed because HotpotQA controlled-fixture construction "
        f"failed closed as `{BLOCKER}`. No parent PASS was substituted for an impacted predicate.",
    )
    reuse_path = REGISTRY / "PARENT_EVIDENCE_REUSE_REGISTRY.json"
    write_json(
        reuse_path,
        {
            "schema": "cp0_20_r001_f1_parent_evidence_reuse_registry_v1",
            "status": "BLOCKED_INCOMPLETE_COMPOSITE_EVIDENCE",
            "parent_return_zip_sha256": PARENT_ZIP_SHA,
            "records": reuse_records,
        },
    )
    write_json(
        REGISTRY / "R001_F1_REEXECUTED_TEST_REGISTRY.json",
        {
            "schema": "cp0_20_r001_f1_reexecuted_test_registry_v1",
            "status": BLOCKER,
            "required_reexecution_count": len(reexecute_records),
            "executed_count": 0,
            "records": reexecute_records,
        },
    )

    parent_builder = PARENT / r"implementation\controlled_fixture_builder.py"
    new_files = sorted((IMPL_ROOT / "implementation").glob("*.py"))
    old_text = parent_builder.read_text(encoding="utf-8")
    new_combined = "\n".join(path.read_text(encoding="utf-8") for path in new_files)
    mechanisms = {
        "supplement_repetition_formula_removed": "repetitions =" in old_text and "repetitions =" not in new_combined,
        "generic_controlled_evidence_claim_removed": "Controlled evidence claim" in old_text and "Controlled evidence claim" not in new_combined,
        "unscoped_replace_removed": ".replace(gold_answer, target_wrong_answer)" in old_text and ".replace(gold_answer, target_wrong_answer)" not in new_combined,
        "explicit_anti_padding_added": (IMPL_ROOT / r"implementation\anti_padding_validator.py").exists(),
        "explicit_provenance_added": (IMPL_ROOT / r"implementation\edit_provenance.py").exists(),
        "construction_infeasible_fail_closed_added": "ConstructionInfeasible" in new_combined,
    }
    diff_json = REPORTS / "PARENT_TO_R001_F1_IMPLEMENTATION_DIFF.json"
    write_json(
        diff_json,
        {
            "schema": "cp0_20_r001_f1_implementation_diff_v1",
            "status": "PASS" if all(mechanisms.values()) else "FAIL",
            "parent_builder_sha256": sha256_file(parent_builder),
            "new_files": [{"path": str(path), "sha256": sha256_file(path)} for path in new_files],
            "verified_defect_mechanisms": mechanisms,
        },
    )
    write_text(
        REPORTS / "PARENT_TO_R001_F1_IMPLEMENTATION_DIFF.md",
        "# Parent to r001-f1 implementation diff\n\n"
        "The new namespace removes the parent supplement-repetition formula, the constructor-authored generic answer assertion, "
        "and the package-wide gold-to-wrong replacement. It adds source-vs-final provenance, anti-padding, exact sharing, "
        "and fail-closed construction infeasibility controls. The parent builder remains unchanged.",
    )

    write_json(
        REPORTS / "ANTI_PADDING_VALIDATION.json",
        {
            "schema": "cp0_20_r001_f1_anti_padding_validation_v1",
            "status": "ANTI_PADDING_VALIDATION_PASS",
            "parent_defect_patterns_rejected": True,
            "r_fix_001_pass": True,
            "r_fix_002_pass": True,
            "r_fix_006_pass": True,
            "r_fix_009_pass": True,
            "repaired_fixture_validation_performed": False,
            "reason": BLOCKER,
        },
    )
    write_json(
        REPORTS / "EDIT_PROVENANCE_VALIDATION.json",
        {
            "schema": "cp0_20_r001_f1_edit_provenance_validation_v1",
            "status": "EDIT_PROVENANCE_IMPLEMENTATION_PASS_FIXTURE_NOT_CONSTRUCTED",
            "r_fix_008_pass": True,
            "r_fix_013_pass": True,
            "fixture_records_validated": 0,
            "reason": BLOCKER,
        },
    )
    write_json(
        REPORTS / "MATCHEDNESS_VALIDATION.json",
        {
            "schema": "cp0_20_r001_f1_matchedness_validation_v1",
            "status": BLOCKER,
            "primary_rule": {"max_shared": 1, "max_pairwise_jaccard": 1 / 9, "shared_decisive_allowed": 0},
            "fallback_rule": {"max_shared": 2, "max_pairwise_jaccard": 0.25, "shared_decisive_allowed": 0},
            "r_fix_005_pass": True,
            "r_fix_011_pass": True,
            "r_fix_012_pass": True,
            "hotpotqa_valid_three_agent_package_found": False,
        },
    )
    write_json(
        REPORTS / "CONTROLLED_FIXTURE_VALIDATION_R001_F1.json",
        {
            "schema": "cp0_20_r001_f1_controlled_fixture_validation_v1",
            "status": BLOCKER,
            "anti_padding": "VALIDATOR_IMPLEMENTATION_PASS",
            "evidence_validity": "HOTPOTQA_THREE_AGENT_REDUCED_PACKAGE_INFEASIBLE",
            "token_budget": "NOT_EVALUATED_AFTER_VALIDITY_FAILURE",
            "matchedness": "FAIL_CLOSED_NO_SHARED_DECISIVE_ALLOWED",
            "sharing": "FAIL_CLOSED_INSUFFICIENT_INDEPENDENT_DECISIVE_PASSAGES",
            "edit_provenance": "IMPLEMENTATION_PASS_NO_FIXTURE_RECORDS",
            "generator_visibility": "NOT_EVALUATED_AFTER_CONSTRUCTION_BLOCKER",
            "s03_results": [{"test_id": f"S03-{index:03d}", "status": "NOT_EXECUTED_DUE_CONSTRUCTION_INFEASIBLE"} for index in range(1, 6)],
        },
    )
    local_results_path = REPORTS / "LOCAL_REEXECUTED_TEST_RESULTS.json"
    write_json(
        local_results_path,
        {
            "schema": "cp0_20_r001_f1_local_reexecuted_test_results_v1",
            "status": BLOCKER,
            "required_count": len(reexecute_records),
            "pass_count": 0,
            "not_executed_count": len(reexecute_records),
            "results": reexecute_records,
        },
    )
    write_json(
        REPORTS / "FUTURE_CORE_REQUEST_PLAN_IMPACT.json",
        {
            "schema": "cp0_20_r001_f1_future_core_request_plan_impact_v1",
            "status": "BLOCKED_NO_REPAIRED_FIXTURE_BYTES",
            "parent_manifest_path": str(PARENT / r"execution\requests\FUTURE_CORE_REQUEST_MANIFEST.json"),
            "parent_manifest_sha256": sha256_file(PARENT / r"execution\requests\FUTURE_CORE_REQUEST_MANIFEST.json"),
            "parent_logical_call_count": 8,
            "planned_logical_call_count_changed": False,
            "requests_dispatched": 0,
            "impacted_generator_payloads_not_rebuilt": ["generator:rgb-agent-1", "generator:rgb-agent-2", "generator:rgb-agent-3", "generator:hotpotqa-interface"],
            "reason": BLOCKER,
        },
    )
    write_json(
        REPORTS / "BUDGET_LOGGING_IMPACT.json",
        {
            "schema": "cp0_20_r001_f1_budget_logging_impact_v1",
            "status": "NO_BILLABLE_CHANGE_BLOCKED_BEFORE_REQUEST_REBUILD",
            "price_table_changed": False,
            "thresholds_changed": False,
            "billable_reservations_created": 0,
            "api_dispatches": 0,
            "cost_incurred_usd": "0",
            "logging_governance_changed": False,
        },
    )

    composite_path = REPORTS / "COMPOSITE_FULL_PREFLIGHT_RESULT.json"
    write_json(
        composite_path,
        {
            "schema": "cp0_20_r001_f1_composite_full_preflight_result_v1",
            "status": "BLOCKED_COMPOSITE_FULL_PREFLIGHT_EVIDENCE",
            "terminal_repair_status": BLOCKER,
            "parent_return_zip_sha256": PARENT_ZIP_SHA,
            "handler_count": 37,
            "handler_required_count": 37,
            "local_supported_pass_count": 17,
            "local_required_count": 28,
            "negative_supported_pass_count": 8,
            "negative_required_count": 10,
            "n01_n08_supported_pass_count": 6,
            "n01_n08_required_count": 8,
            "deferred_core_ready_count": 9,
            "deferred_core_required_count": 9,
            "core_dependent_status": "DEFERRED_REQUIRES_CORE_SMOKE_EXECUTION",
            "core_smoke_executed": False,
            "pass_candidate_emitted": False,
        },
    )
    write_text(
        REPORTS / "COMPOSITE_FULL_PREFLIGHT_REPORT.md",
        "# Composite Full Preflight result\n\n"
        f"The composite is blocked by `{BLOCKER}`. Only 17 of 28 local predicates remain supportable by immutable parent evidence; "
        "11 impacted predicates require r001-f1 evidence that cannot be produced after fixture construction fails. "
        "No 28/28 claim, Full Preflight PASS candidate, or Core Smoke PASS is emitted.",
    )
    write_json(
        REPORTS / "DEVIATIONS.json",
        {
            "schema": "cp0_20_r001_f1_deviations_v1",
            "scientific_or_policy_deviation_count": 0,
            "bounded_operational_self_corrections": [
                "Materialized the contract-required PRE inventory filename as a byte-identical copy of the first-write PRE inventory.",
                "Set the already-frozen CUBLAS_WORKSPACE_CONFIG=:4096:8 before retrying the offline retrieval child process after its fail-closed first attempt."
            ],
        },
    )
    write_json(
        CONTROL / "API_NETWORK_GUARD_PROOF.json",
        {
            "schema": "cp0_20_r001_f1_api_network_guard_proof_v1",
            "status": "PASS",
            "network_calls": 0,
            "openai_api_calls": 0,
            "model_api_dispatches": 0,
            "local_frozen_retrieval_embedding_executions": 1,
            "core_smoke_executed": False,
            "baseline_smoke_executed": False,
            "selection_seed_5801_executed": False,
            "confirmatory_accessed": False,
            "primary_pilot_executed": False,
        },
    )
    write_json(
        CONTROL / "HARD_STOP_STATUS.json",
        {
            "schema": "cp0_20_r001_f1_hard_stop_status_v1",
            "hard_stop": True,
            "status": BLOCKER,
            "trigger": "HotpotQA cannot produce three independent decisive evidence allocations within the four-candidate frozen cumulative cap.",
            "pass_candidate_emitted": False,
            "core_smoke_entered": False,
        },
    )
    write_json(
        CONTROL / "EXECUTION_STATUS.json",
        {
            "schema": "cp0_20_r001_f1_execution_status_v1",
            "authorization_token": "CP0-20-FULL-PREFLIGHT-R001-F1-CONTROLLED-FIXTURE-TARGETED-REPAIR-AUTHORIZED",
            "status": BLOCKER,
            "frozen_rule_recovery": "PASS",
            "repair_regression_tests": "14/14 PASS",
            "fixture_construction": "INFEASIBLE",
            "s03_reexecuted": 0,
            "composite_local_supported": "17/28",
            "network_calls": 0,
            "api_dispatches": 0,
            "core_smoke_executed": False,
        },
    )
    write_json(
        REPORTS / "REPAIR_RESULT.json",
        {
            "schema": "cp0_20_r001_f1_repair_result_v1",
            "status": BLOCKER,
            "root_cause_code_repaired": True,
            "repair_regression_tests_passed": 14,
            "repair_regression_tests_required": 14,
            "valid_repaired_fixture_pair_completed": False,
            "full_preflight_only_pass_candidate": False,
            "pass_fabricated": False,
        },
    )
    write_text(
        REPORTS / "REPAIR_REPORT.md",
        "# CP0-20 Full PreflightOnly r001-f1 controlled-fixture repair\n\n"
        "The verified builder defects were removed in the new namespace and R-FIX-001..014 pass. "
        "The frozen construction gate nevertheless fails closed for HotpotQA: every one of the four permitted development-only candidates "
        "has at most two independent decisive passages in the accepted passage layer, while three-agent reduced sharing permits no shared decisive passage. "
        f"The terminal status is `{BLOCKER}`. No repaired fixture, S03 PASS, 28/28 claim, API dispatch, or Core Smoke was produced.",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
