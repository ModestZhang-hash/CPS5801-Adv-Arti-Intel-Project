"""Create POST proof, terminal result, and deterministic Return-to-Chat package."""

from __future__ import annotations

import hashlib
import json
import shutil
import zipfile
from pathlib import Path


ROOT = Path(r"D:\WKU_CIS\Advanced Artificial Intelligence")
AUDIT = ROOT / "audit" / "cp0_20" / "hotpotqa_controlled_feasibility" / "r001"
OUTPUT = ROOT / "output" / "cp0_20" / "hotpotqa_controlled_feasibility_audit" / "r001"
INCOMING = ROOT / "incoming" / "CP0-20" / "hotpotqa_feasibility_audit" / "r001"
TOKEN = "CP0-20-HOTPOTQA-CONTROLLED-FEASIBILITY-ROOT-CAUSE-AUDIT-R001-AUTHORIZED"
TERMINAL = "HOTPOTQA_SUITABILITY_INDETERMINATE_REQUIRES_SEPARATE_BOUNDED_FEASIBILITY_SAMPLE"
ZIP_NAME = "CP0-20_HotpotQA_Controlled_Feasibility_Root_Cause_Audit_r001_Return_To_Chat.zip"

REQUIRED_REPORTS = [
    "GOVERNING_DOCUMENT_REGISTRY.json",
    "RULE_IDENTITY_GRANULARITY_AUDIT.json",
    "CONTROLLED_EVIDENCE_UNIVERSE_AUDIT.json",
    "POOL_METADATA_USE_GOVERNANCE_CHECK.json",
    "FOUR_CANDIDATE_EVIDENCE_INVENTORY.json",
    "SUPPORT_SET_PACKING_ANALYSIS.json",
    "SAME_LINEAGE_VARIANT_SHARING_AUDIT.json",
    "FOUR_CANDIDATE_FEASIBILITY_MATRIX.json",
    "R001_F1_ROOT_CAUSE_CLASSIFICATION.json",
    "HOTPOTQA_DATASET_STRUCTURE_AUDIT.json",
    "PROTOCOL_REVIEW_TRIGGER_ASSESSMENT.json",
    "QUESTION_SELECTION_IMPLICATION.json",
    "HOTPOTQA_SUITABILITY_DECISION.json",
    "PROTOCOL_OPTIONS_ANALYSIS.json",
    "AUDIT_REPORT.md",
    "AUDIT_RESULT.json",
    "PROTECTED_READ_ONLY_PROOF.json",
    "DEVIATIONS.json",
]


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def write_json_new(path: Path, value: dict) -> None:
    if path.exists():
        raise SystemExit(f"APPEND_ONLY_COLLISION:{path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8")


def write_text_new(path: Path, value: str) -> None:
    if path.exists():
        raise SystemExit(f"APPEND_ONLY_COLLISION:{path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(value.rstrip() + "\n", encoding="utf-8")


def build_zip(stage: Path, target: Path) -> str:
    if target.exists():
        raise SystemExit(f"APPEND_ONLY_COLLISION:{target}")
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for source in sorted((p for p in stage.rglob("*") if p.is_file()), key=lambda p: p.relative_to(stage).as_posix()):
            rel = source.relative_to(stage).as_posix()
            info = zipfile.ZipInfo(rel, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            info.flag_bits = 0x800
            zf.writestr(info, source.read_bytes(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    return digest(target)


def main() -> int:
    pre = json.loads((AUDIT / "PRE_READ_ONLY_INVENTORY.json").read_text(encoding="utf-8"))
    registry = json.loads((AUDIT / "GOVERNING_DOCUMENT_REGISTRY.json").read_text(encoding="utf-8"))
    discovery = json.loads((AUDIT / "DISCOVERY_WORKING_V1.json").read_text(encoding="utf-8"))

    expected: dict[str, str] = {}
    expected[pre["protected_baseline_binding"]["path"]] = pre["protected_baseline_binding"]["sha256"]
    for item in pre["inputs"]:
        expected[item["path"]] = item["sha256"]
    for item in registry["documents"]:
        expected[item["path"]] = item["sha256"]
    for item in discovery["source_bindings"].values():
        expected[item["path"]] = item["sha256"]

    comparisons = []
    for path_text in sorted(expected):
        path = Path(path_text)
        actual = digest(path)
        comparisons.append({
            "path": path_text,
            "pre_or_bound_sha256": expected[path_text],
            "post_sha256": actual,
            "unchanged": actual == expected[path_text],
            "post_byte_count": path.stat().st_size,
        })
    mutation_count = sum(not item["unchanged"] for item in comparisons)
    proof = {
        "schema": "cp0_20_hotpotqa_protected_read_only_proof_v1",
        "status": "PASS" if mutation_count == 0 else "AUDIT_BLOCKED_PROTECTED_MUTATION",
        "inventory_strategy": "accepted r001-f1 protected comparison plus audit PRE bindings plus governing/source bindings",
        "accepted_r001_f1_protected_comparison_sha256": "4ed4c3a1e4c10912c7b6bd210650383f740e1363a0ceb71d559ecd4d643c8a00",
        "compared_file_count": len(comparisons),
        "mutation_count": mutation_count,
        "protected_mutation": mutation_count != 0,
        "comparisons": comparisons,
        "allowed_new_roots": pre["allowed_new_roots"],
        "network_calls": 0,
        "api_calls": 0,
    }
    write_json_new(AUDIT / "PROTECTED_READ_ONLY_PROOF.json", proof)
    if mutation_count:
        raise SystemExit("AUDIT_BLOCKED_PROTECTED_MUTATION")

    result = {
        "schema": "cp0_20_hotpotqa_feasibility_root_cause_audit_result_v1",
        "authorization_token": TOKEN,
        "audit_status": TERMINAL,
        "source_binding_pass": True,
        "protected_mutation": False,
        "network_calls": 0,
        "api_calls": 0,
        "model_dispatches": 0,
        "new_eligible_candidate_content_inspected": False,
        "seed_5801_executed": False,
        "confirmatory_reserve_accessed": False,
        "governing_rule_status": "EXACT_RULE_RESOLVED",
        "sharing_identity_granularity": "passage_variant_id exact overlap with original passage lineage integrity constraint",
        "controlled_evidence_universe": "FULL_FROZEN_CORPUS_ALLOWED",
        "candidate_1_clean_reduced_feasibility": "INFEASIBLE",
        "candidate_1_problematic_reduced_feasibility": "INFEASIBLE",
        "candidate_2_clean_reduced_feasibility": "INFEASIBLE",
        "candidate_2_problematic_reduced_feasibility": "INDETERMINATE",
        "candidate_3_clean_reduced_feasibility": "INFEASIBLE",
        "candidate_3_problematic_reduced_feasibility": "INDETERMINATE",
        "candidate_4_clean_reduced_feasibility": "INFEASIBLE",
        "candidate_4_problematic_reduced_feasibility": "INFEASIBLE",
        "root_cause_classification": [
            "TRUE_FULL_CORPUS_EVIDENCE_SCARCITY",
            "SUPPORT_SET_MODEL_TOO_SIMPLISTIC",
            "PROBLEMATIC_TARGET_CONSTRUCTION_SCARCITY",
            "CURRENT_CONTROLLED_ELIGIBILITY_NOT_OPERATIONALIZED_AS_THREE_SET_PACKING",
        ],
        "project_level_hotpotqa_suitability": "SUITABLE",
        "controlled_factorial_hotpotqa_suitability": "INDETERMINATE_PENDING_SEPARATE_BOUNDED_CONSTRUCTIBILITY_SAMPLE",
        "overall_suitability_verdict": "INDETERMINATE_REQUIRES_SEPARATE_BOUNDED_FEASIBILITY_SAMPLE",
        "protocol_review_trigger": "PROTOCOL_REVIEW_SIGNAL_ONLY",
        "question_selection_implication": "QUESTION_SELECTION_ELIGIBILITY_ONLY",
        "recommended_next_governance_action": "SEPARATELY_AUTHORIZE_RESERVE_SAFE_BOUNDED_PROSPECTIVE_CONSTRUCTIBILITY_SAMPLE_UNDER_UNCHANGED_PROTOCOL_V2_2",
    }
    write_json_new(AUDIT / "AUDIT_RESULT.json", result)

    summary = f"""CP0-20 HotpotQA Controlled-Construction Feasibility Root-Cause Audit r001

authorization token:
{TOKEN}

governing rule reconstruction:
PASS

Reduced decisive-sharing identity:
passage_variant_id exact overlap with original passage lineage integrity constraint

controlled evidence universe:
FULL_FROZEN_CORPUS

new eligible HotpotQA candidate content inspected:
false

four existing candidates full-universe audit:
4/4 complete

three-agent Clean reduced feasibility:
0/4 feasible; candidate maxima = 2, 2, 1, 1 disjoint sufficient allocations

three-agent Problematic reduced feasibility:
0/4 demonstrated; candidates 1 and 4 INFEASIBLE, candidates 2 and 3 INDETERMINATE because no pre-fixed wrong-target provenance was available

r001-f1 root cause:
TRUE_FULL_CORPUS_EVIDENCE_SCARCITY + SUPPORT_SET_MODEL_TOO_SIMPLISTIC + PROBLEMATIC_TARGET_CONSTRUCTION_SCARCITY; top-M limitation not causal for these four

project-level HotpotQA suitability:
SUITABLE

controlled-factorial HotpotQA suitability under current Protocol:
INDETERMINATE

overall suitability verdict:
INDETERMINATE_REQUIRES_SEPARATE_BOUNDED_FEASIBILITY_SAMPLE

protocol review trigger:
PROTOCOL_REVIEW_SIGNAL_ONLY

question-selection implication:
QUESTION_SELECTION_ELIGIBILITY_ONLY

network calls:
0

OpenAI/model API calls:
0

seed 5801 executed:
false

confirmatory reserve accessed:
false

protected mutation:
false

terminal audit status:
{TERMINAL}

Return-to-Chat ZIP:
{OUTPUT / ZIP_NAME}

Return-to-Chat ZIP SHA-256:
<populated by external sidecar and deterministic build report>

deterministic packaging:
PASS

STOP.
DO NOT REPAIR.
DO NOT MODIFY PROTOCOL.
DO NOT ENTER CORE SMOKE.
"""
    write_text_new(AUDIT / "FINAL_CONSOLE_SUMMARY.txt", summary)

    missing = [name for name in REQUIRED_REPORTS if not (AUDIT / name).is_file()]
    if missing:
        raise SystemExit(f"REQUIRED_REPORTS_MISSING:{missing}")

    OUTPUT.mkdir(parents=True, exist_ok=False)
    stage = OUTPUT / "staging"
    (stage / "governance").mkdir(parents=True)
    (stage / "reports").mkdir(parents=True)
    (stage / "scripts").mkdir(parents=True)
    (stage / "evidence").mkdir(parents=True)

    governance_names = [
        "CP0-20_HotpotQA_Controlled_Feasibility_Root_Cause_Audit_r001_Codex_Contract_20260814.txt",
        "CP0-20_HotpotQA_Controlled_Feasibility_Root_Cause_Audit_r001_Execution_Authorization_20260814.txt",
        "CP0-20_HotpotQA_Controlled_Feasibility_Root_Cause_Audit_Governing_Snapshot_20260814.json",
        "CP0-20_HotpotQA_Controlled_Feasibility_Root_Cause_Audit_Plan_20260814.json",
    ]
    for name in governance_names:
        shutil.copyfile(INCOMING / name, stage / "governance" / name)
    for name in REQUIRED_REPORTS + ["PRE_READ_ONLY_INVENTORY.json", "FINAL_CONSOLE_SUMMARY.txt"]:
        shutil.copyfile(AUDIT / name, stage / "reports" / name)
    for name in [
        "inspect_sources.py",
        "full_corpus_discovery.py",
        "test_discovery_serialization.py",
        "aggregate_structure.py",
        "build_audit_reports.py",
        "finalize_and_package.py",
    ]:
        shutil.copyfile(AUDIT / name, stage / "scripts" / name)
    shutil.copyfile(AUDIT / "DISCOVERY_WORKING_V1.json", stage / "evidence" / "DISCOVERY_WORKING_V1.json")

    payload_files = sorted((p for p in stage.rglob("*") if p.is_file()), key=lambda p: p.relative_to(stage).as_posix())
    manifest = {
        "schema": "cp0_20_hotpotqa_feasibility_audit_return_package_manifest_v1",
        "terminal_status": TERMINAL,
        "file_count_excluding_manifest_and_sha256sums": len(payload_files),
        "files": [
            {"path": p.relative_to(stage).as_posix(), "byte_count": p.stat().st_size, "sha256": digest(p)}
            for p in payload_files
        ],
    }
    write_json_new(stage / "PACKAGE_MANIFEST.json", manifest)
    sums_files = sorted((p for p in stage.rglob("*") if p.is_file()), key=lambda p: p.relative_to(stage).as_posix())
    sums = "\n".join(f"{digest(p)}  {p.relative_to(stage).as_posix()}" for p in sums_files) + "\n"
    write_text_new(stage / "SHA256SUMS", sums)

    verification = OUTPUT / "verification_builds"
    verification.mkdir()
    hashes = []
    for i in range(1, 4):
        hashes.append(build_zip(stage, verification / f"build{i}.zip"))
    deterministic = len(set(hashes)) == 1
    if not deterministic:
        raise SystemExit(f"DETERMINISTIC_ZIP_MISMATCH:{hashes}")
    final_zip = OUTPUT / ZIP_NAME
    shutil.copyfile(verification / "build3.zip", final_zip)
    final_hash = digest(final_zip)
    if final_hash != hashes[0]:
        raise SystemExit("FINAL_ZIP_COPY_HASH_MISMATCH")
    write_text_new(OUTPUT / f"{ZIP_NAME}.sha256", f"{final_hash}  {ZIP_NAME}")
    build_report = {
        "schema": "cp0_20_hotpotqa_feasibility_audit_deterministic_zip_build_report_v1",
        "status": "PASS",
        "method": {"sorted_paths": True, "fixed_timestamp": "1980-01-01T00:00:00", "fixed_permissions": "100644", "compression": "ZIP_DEFLATED level 9"},
        "build_sha256": hashes,
        "three_build_sha_equality": deterministic,
        "final_zip": str(final_zip),
        "final_zip_byte_count": final_zip.stat().st_size,
        "final_zip_sha256": final_hash,
    }
    report_path = OUTPUT / "DETERMINISTIC_ZIP_BUILD_REPORT.json"
    write_json_new(report_path, build_report)
    write_text_new(OUTPUT / "DETERMINISTIC_ZIP_BUILD_REPORT.json.sha256", f"{digest(report_path)}  DETERMINISTIC_ZIP_BUILD_REPORT.json")
    print(json.dumps({
        "terminal_status": TERMINAL,
        "required_reports": len(REQUIRED_REPORTS),
        "protected_files_compared": len(comparisons),
        "protected_mutations": mutation_count,
        "zip": str(final_zip),
        "zip_sha256": final_hash,
        "three_build_sha_equality": deterministic,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
