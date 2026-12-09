"""Independent read-only completion verification for the finished audit package."""

from __future__ import annotations

import hashlib
import json
import sys
import zipfile
from pathlib import Path


ROOT = Path(r"D:\WKU_CIS\Advanced Artificial Intelligence")
AUDIT = ROOT / "audit" / "cp0_20" / "hotpotqa_controlled_feasibility" / "r001"
OUT = ROOT / "output" / "cp0_20" / "hotpotqa_controlled_feasibility_audit" / "r001"
ZIP_NAME = "CP0-20_HotpotQA_Controlled_Feasibility_Root_Cause_Audit_r001_Return_To_Chat.zip"
TERMINAL = "HOTPOTQA_SUITABILITY_INDETERMINATE_REQUIRES_SEPARATE_BOUNDED_FEASIBILITY_SAMPLE"

REQUIRED = [
    "GOVERNING_DOCUMENT_REGISTRY.json", "RULE_IDENTITY_GRANULARITY_AUDIT.json",
    "CONTROLLED_EVIDENCE_UNIVERSE_AUDIT.json", "POOL_METADATA_USE_GOVERNANCE_CHECK.json",
    "FOUR_CANDIDATE_EVIDENCE_INVENTORY.json", "SUPPORT_SET_PACKING_ANALYSIS.json",
    "SAME_LINEAGE_VARIANT_SHARING_AUDIT.json", "FOUR_CANDIDATE_FEASIBILITY_MATRIX.json",
    "R001_F1_ROOT_CAUSE_CLASSIFICATION.json", "HOTPOTQA_DATASET_STRUCTURE_AUDIT.json",
    "PROTOCOL_REVIEW_TRIGGER_ASSESSMENT.json", "QUESTION_SELECTION_IMPLICATION.json",
    "HOTPOTQA_SUITABILITY_DECISION.json", "PROTOCOL_OPTIONS_ANALYSIS.json",
    "AUDIT_REPORT.md", "AUDIT_RESULT.json", "PROTECTED_READ_ONLY_PROOF.json", "DEVIATIONS.json",
]


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    errors: list[str] = []
    for name in REQUIRED:
        if not (AUDIT / name).is_file():
            errors.append(f"MISSING_REPORT:{name}")
    json_files = sorted(AUDIT.glob("*.json"))
    for path in json_files:
        try:
            json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            errors.append(f"INVALID_JSON:{path.name}:{exc}")

    result = json.loads((AUDIT / "AUDIT_RESULT.json").read_text(encoding="utf-8"))
    if result["audit_status"] != TERMINAL:
        errors.append("BAD_TERMINAL_STATUS")
    if any(result[key] != 0 for key in ("network_calls", "api_calls", "model_dispatches")):
        errors.append("NONZERO_DISPATCH_COUNT")
    if any(result[key] for key in ("new_eligible_candidate_content_inspected", "seed_5801_executed", "confirmatory_reserve_accessed")):
        errors.append("BOUNDARY_FLAG_TRUE")

    matrix = json.loads((AUDIT / "FOUR_CANDIDATE_FEASIBILITY_MATRIX.json").read_text(encoding="utf-8"))
    rows = matrix["candidates"]
    if len(rows) != 4:
        errors.append("BAD_CANDIDATE_COUNT")
    if sum(row["clean_reduced"] == "INFEASIBLE" for row in rows) != 4:
        errors.append("CLEAN_MATRIX_MISMATCH")
    problem_infeasible = sum(row["problematic_reduced"] == "INFEASIBLE" for row in rows)
    problem_indeterminate = sum(row["problematic_reduced"] == "INDETERMINATE" for row in rows)
    if (problem_infeasible, problem_indeterminate) != (2, 2):
        errors.append("PROBLEM_MATRIX_MISMATCH")

    support = json.loads((AUDIT / "SUPPORT_SET_PACKING_ANALYSIS.json").read_text(encoding="utf-8"))
    maxima = [row["maximum_pairwise_non_shared_clean_allocations"] for row in support["candidates"]]
    if maxima != [2, 2, 1, 1]:
        errors.append(f"PACKING_MAX_MISMATCH:{maxima}")

    structure = json.loads((AUDIT / "HOTPOTQA_DATASET_STRUCTURE_AUDIT.json").read_text(encoding="utf-8"))
    if sum(structure["supporting_fact_reference_count_distribution"].values()) != structure["row_count"]:
        errors.append("STRUCTURE_TOTAL_MISMATCH")
    if sum(structure["eligible_supporting_fact_reference_count_distribution"].values()) != structure["preliminary_eligible_count"]:
        errors.append("ELIGIBLE_TOTAL_MISMATCH")

    proof = json.loads((AUDIT / "PROTECTED_READ_ONLY_PROOF.json").read_text(encoding="utf-8"))
    post_drift = 0
    for item in proof["comparisons"]:
        if digest(Path(item["path"])) != item["post_sha256"]:
            post_drift += 1
    if proof["status"] != "PASS" or proof["mutation_count"] != 0 or post_drift:
        errors.append(f"PROTECTED_PROOF_FAIL:{post_drift}")

    archive = OUT / ZIP_NAME
    archive_hash = digest(archive)
    zip_sidecar = (OUT / f"{ZIP_NAME}.sha256").read_text(encoding="utf-8").split()[0]
    if archive_hash != zip_sidecar:
        errors.append("ZIP_SIDECAR_MISMATCH")
    build_path = OUT / "DETERMINISTIC_ZIP_BUILD_REPORT.json"
    build = json.loads(build_path.read_text(encoding="utf-8"))
    if not build["three_build_sha_equality"] or len(set(build["build_sha256"])) != 1 or build["final_zip_sha256"] != archive_hash:
        errors.append("DETERMINISTIC_BUILD_MISMATCH")
    build_sidecar = (OUT / "DETERMINISTIC_ZIP_BUILD_REPORT.json.sha256").read_text(encoding="utf-8").split()[0]
    if digest(build_path) != build_sidecar:
        errors.append("BUILD_REPORT_SIDECAR_MISMATCH")

    with zipfile.ZipFile(archive, "r") as zf:
        names = set(zf.namelist())
        for name in REQUIRED:
            if f"reports/{name}" not in names:
                errors.append(f"ZIP_MISSING_REPORT:{name}")
        for name in (
            "governance/CP0-20_HotpotQA_Controlled_Feasibility_Root_Cause_Audit_r001_Codex_Contract_20260814.txt",
            "governance/CP0-20_HotpotQA_Controlled_Feasibility_Root_Cause_Audit_r001_Execution_Authorization_20260814.txt",
            "PACKAGE_MANIFEST.json", "SHA256SUMS",
        ):
            if name not in names:
                errors.append(f"ZIP_MISSING:{name}")
        sums = zf.read("SHA256SUMS").decode("utf-8").splitlines()
        for line in sums:
            expected, name = line.split("  ", 1)
            if name not in names:
                errors.append(f"SHA_ENTRY_MISSING:{name}")
            elif hashlib.sha256(zf.read(name)).hexdigest() != expected:
                errors.append(f"ZIP_ENTRY_HASH_MISMATCH:{name}")

    summary = (OUT / "FINAL_CONSOLE_SUMMARY.txt").read_text(encoding="utf-8")
    if archive_hash not in summary:
        errors.append("FINAL_SUMMARY_HASH_MISSING")

    verification = {
        "status": "PASS" if not errors else "FAIL",
        "error_count": len(errors),
        "errors": errors,
        "required_reports_present": len(REQUIRED),
        "json_files_parsed": len(json_files),
        "candidate_count": len(rows),
        "clean_infeasible_count": sum(row["clean_reduced"] == "INFEASIBLE" for row in rows),
        "problematic_infeasible_count": problem_infeasible,
        "problematic_indeterminate_count": problem_indeterminate,
        "packing_maxima": maxima,
        "dataset_rows": structure["row_count"],
        "eligible_rows": structure["preliminary_eligible_count"],
        "protected_files_rehashed": len(proof["comparisons"]),
        "protected_drift_count": post_drift,
        "zip_sha256": archive_hash,
        "three_build_sha_equality": build["three_build_sha_equality"],
        "zip_entry_count": len(names),
        "sha256sums_checked": len(sums),
    }
    print(json.dumps(verification, indent=2))
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
