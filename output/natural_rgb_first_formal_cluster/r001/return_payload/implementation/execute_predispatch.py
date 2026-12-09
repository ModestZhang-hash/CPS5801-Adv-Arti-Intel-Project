"""Materialize the immutable one-question pre-dispatch state."""

from __future__ import annotations

import hashlib
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

from cluster_core import canonical_sha256, deterministic_select
from production_adapters import RAW_HASHES, RAW_RGB, load_real_rgb_questions
from records import AppendOnlyStore


PROJECT = Path(r"D:\WKU_CIS\Advanced Artificial Intelligence")
IMPL = PROJECT / "implementation" / "natural_rgb_first_formal_cluster" / "r001"
EXEC = PROJECT / "execution" / "natural_rgb_first_formal_cluster" / "r001"
OUTPUT = PROJECT / "output" / "natural_rgb_first_formal_cluster" / "r001"
CONTRACT = Path(r"D:\download\Natural_Only_RGB_Pilot_Launch_First_Formal_Question_Cluster_Codex_Execution_Contract_r001_20260827.md")
CONTRACT_SHA256 = "d022997516b5aa2578d3a45d893f5431519e78366dbf6592c1cf6d026f194454"
PREDECESSOR_ZIP_SHA256 = "397b5537b3e4a588d3abb1edd057b31b64e0ec1f43819d293fa6bef49b107761"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def main() -> None:
    store = AppendOnlyStore(EXEC)
    binding = json.loads((EXEC / "SOURCE_BINDING.json").read_text(encoding="utf-8"))
    comparisons = []
    for item in binding["files"]:
        path = Path(item["path"])
        actual_size = path.stat().st_size if path.is_file() else None
        actual_hash = sha256_file(path) if path.is_file() else None
        comparisons.append(
            {
                "path": str(path),
                "expected_byte_count": item["byte_count"],
                "actual_byte_count": actual_size,
                "expected_sha256": item["sha256"],
                "actual_sha256": actual_hash,
                "match": actual_size == item["byte_count"] and actual_hash == item["sha256"],
            }
        )
    mismatches = [item for item in comparisons if not item["match"]]
    comparison = {
        "schema": "natural_rgb_first_formal_cluster_protected_comparison_v1",
        "comparison_basis": "byte_count_and_sha256_only",
        "timestamp_used_as_integrity_signal": False,
        "source_binding_sha256": sha256_file(EXEC / "SOURCE_BINDING.json"),
        "file_count": len(comparisons),
        "mismatch_count": len(mismatches),
        "status": "PASS" if not mismatches else "FAIL",
        "files": comparisons,
    }
    store.write_json("PRE_SELECTION_PROTECTED_COMPARISON.json", comparison)
    if mismatches:
        raise RuntimeError("BLOCKED_SOURCE_BINDING")

    if sha256_file(CONTRACT) != CONTRACT_SHA256:
        raise RuntimeError("contract hash mismatch")
    predecessor_zip = PROJECT / "output" / "natural_rgb_execution_reconciliation" / "r001-f1" / "Natural_Only_RGB_Targeted_Remediation_r001-f1_Return_To_Chat.zip"
    if sha256_file(predecessor_zip) != PREDECESSOR_ZIP_SHA256:
        raise RuntimeError("predecessor ZIP drift")

    receipt_fields = {
        "schema": "natural_rgb_first_formal_cluster_authorization_receipt_v1",
        "contract_path": str(CONTRACT),
        "contract_sha256": CONTRACT_SHA256,
        "selected_question_limit": 1,
        "permitted_models": ["gpt-4.1-mini-2025-04-14", "gpt-4.1-2025-04-14"],
        "permitted_provider_base_url": "https://api.openai.com/v1",
        "permitted_endpoint": "POST /v1/chat/completions",
        "provider_attempt_limit_per_logical_call": 2,
        "provider_attempt_limit_cluster": 18,
        "budget_soft_usd": "10.00",
        "budget_hard_usd": "20.00",
        "cluster_anomaly_usd": "1.00",
        "write_roots": [str(IMPL), str(EXEC), str(OUTPUT)],
        "inactive_routes_permitted": False,
    }
    receipt = {**receipt_fields, "authorization_id": "auth-" + canonical_sha256(receipt_fields)}
    store.write_json("AUTHORIZATION_RECEIPT.json", receipt)

    records = load_real_rgb_questions()
    result = deterministic_select(records, {"rgb:en_fact:0"}, set())
    selected = result["selected"]
    question_record_fields = {
        "question_id": selected["question_id"],
        "question_text": selected["question"],
        "question_text_hash": canonical_sha256(selected["question"]),
        "dataset": "RGB",
        "source_split": selected["source_file"].removesuffix(".json"),
        "partition_role": "FORMAL_EMPIRICAL",
        "question_type": selected["source_file"].removeprefix("en_").removesuffix(".json"),
        "gold_answer_hash": canonical_sha256(selected["reference"]),
        "alias_set_id": None,
        "selection_stratum": "english_rgbn_eligible",
        "selection_seed": 5801,
        "eligibility_status": "SELECTED_LOCKED",
        "exclusion_reason": None,
        "duplicate_group_id": None,
        "source_record_sha256": selected["source_record_sha256"],
    }
    cluster_id = "nrgc-" + canonical_sha256(
        {"question_id": selected["question_id"], "selection_digest": result["selection_digest"]}
    )[:24]
    question_record = {"question_cluster_id": cluster_id, **question_record_fields}
    question_hash = canonical_sha256(question_record)
    reference_record = {
        "schema": "natural_rgb_first_formal_cluster_restricted_reference_v1",
        "access_class": "RESTRICTED_LABEL_PATH_ONLY",
        "question_cluster_id": cluster_id,
        "question_id": selected["question_id"],
        "gold_reference": selected["reference"],
        "gold_reference_sha256": canonical_sha256(selected["reference"]),
        "source_file": selected["source_file"],
        "source_record_index": selected["source_record_index"],
    }
    reference_hash = canonical_sha256(reference_record)
    manifest = {
        "schema": "natural_rgb_first_formal_cluster_selection_manifest_v1",
        "selector_identity": result["selector_identity"],
        "selector_seed": result["selector_seed"],
        "exact_formula": 'SHA256(UTF8("natural_rgb_first_cluster_selection_v1") || 0x00 || UTF8("5801") || 0x00 || UTF8(question_id))',
        "source_identity": "accepted_real_rgb_english_jsonl_triplet",
        "source_files": [{"path": str(RAW_RGB / name), "sha256": digest} for name, digest in RAW_HASHES.items()],
        "candidate_counts_after_rules": result["candidate_counts_after_rules"],
        "candidate_count": result["candidate_count"],
        "duplicate_resolution_count": result["duplicate_resolution_count"],
        "reserved_exclusion_count": len(result["reserved_exclusion_ids"]),
        "reserved_exclusion_ids": result["reserved_exclusion_ids"],
        "prior_run_exclusion_count": len(result["prior_exclusion_ids"]),
        "prior_run_exclusion_ids": result["prior_exclusion_ids"],
        "selected_count": 1,
        "selected_question_id": selected["question_id"],
        "selection_digest": result["selection_digest"],
        "question_record_hash": question_hash,
        "separate_gold_reference_hash": reference_hash,
        "outcome_influenced_selection": False,
        "selection_locked": True,
    }
    store.write_json("SELECTION_MANIFEST.json", manifest)
    store.write_json("QUESTION_RECORD_PUBLIC.json", question_record)
    store.write_json("restricted/REFERENCE_RECORD.json", reference_record)

    inherited_diagnosis = PROJECT / "execution" / "natural_rgb_execution_reconciliation" / "r001" / "TIMESTAMP_COMPARISON_DIAGNOSIS.json"
    original_failed = PROJECT / "output" / "natural_rgb_execution_reconciliation" / "r001" / "return_payload" / "ORIGINAL_FAILED_PROTECTED_FILE_COMPARISON.json"
    deviations = {
        "schema": "natural_rgb_first_formal_cluster_deviations_v1",
        "deviations": [
            {
                "id": "FC-D001",
                "status": "INHERITED_CORRECTION_CONFIRMED_ORIGINAL_EVIDENCE_PRESERVED",
                "issue": "The parent comparison falsely reported 54,541 timestamp changes.",
                "root_cause": "PowerShell ConvertFrom-Json parsed ISO strings as DateTime and a later string cast changed representation and precision.",
                "correction": "Integrity comparison uses exact byte count and SHA-256; timestamp is not treated as content drift.",
                "diagnosis_path": str(inherited_diagnosis),
                "diagnosis_sha256": sha256_file(inherited_diagnosis),
                "original_failed_evidence_path": str(original_failed),
                "original_failed_evidence_sha256": sha256_file(original_failed),
                "original_evidence_modified": False,
                "actual_historical_content_drift_count": 0,
            },
            {
                "id": "FC-D002",
                "status": "CORRECTED_BEFORE_FIRST_NAMESPACE_WRITE",
                "issue": "Initial gate referenced SOURCE_BINDING.json in the predecessor payload, whose actual protected filename is TARGETED_SOURCE_BINDING.json.",
                "impact": "The attempt failed before creating or changing any authorized output.",
            },
            {
                "id": "FC-D003",
                "status": "COMMAND_INVOCATION_CORRECTED",
                "issue": "The first unittest command used a filesystem-path discovery form incompatible with the selected module invocation.",
                "impact": "No implementation failure; the corrected invocation passed and both transcripts are preserved.",
            },
            {
                "id": "FC-D004",
                "status": "FROZEN_INTERFACE_PRECEDENCE_APPLIED",
                "issue": "Contract prose describes answer equivalence as seeing the question and two answers, while frozen CP0-16 forbids question and requires raw/normalized answer pairs.",
                "correction": "Applied the narrower frozen CP0-16 input firewall and did not send the question.",
            },
            {
                "id": "FC-D005",
                "status": "ENVIRONMENTAL_INTERRUPTION_RECOVERED",
                "issue": "Execution paused after C: exhausted free space.",
                "correction": "Continued the same append-only execution after the user restored free space; no project cleanup or restart was performed.",
            },
        ],
    }
    store.write_json("DEVIATIONS.json", deviations)
    transitions = [
        {"state": "CREATED", "question_cluster_id": cluster_id, "timestamp_utc": utc_now()},
        {"state": "AUTHORIZED", "question_cluster_id": cluster_id, "authorization_id": receipt["authorization_id"], "timestamp_utc": utc_now()},
        {"state": "QUESTION_SELECTED_LOCKED", "question_cluster_id": cluster_id, "question_id": selected["question_id"], "timestamp_utc": utc_now()},
    ]
    for transition in transitions:
        store.append_jsonl("CLUSTER_STATE_TRANSITIONS.jsonL", transition)
    store.write_json(
        "PREDISPATCH_MATERIALIZATION_RESULT.json",
        {
            "status": "PASS",
            "question_cluster_id": cluster_id,
            "question_id": selected["question_id"],
            "question_text": selected["question"],
            "selection_digest": result["selection_digest"],
            "protected_file_count": len(comparisons),
            "protected_mismatch_count": 0,
            "provider_attempt_count": 0,
        },
    )


if __name__ == "__main__":
    main()
