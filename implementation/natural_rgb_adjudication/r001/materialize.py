"""Materialize report-adjudicated metadata without changing sealed rerun archives."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "execution" / "natural_rgb_adjudication" / "r001"
FILES = (
    "MEASUREMENT_LABELS.json",
    "MANUAL_REVIEW_ROUTE.json",
    "CLUSTER_SUMMARY.json",
    "MAJORITY_AND_CORRECTNESS.json",
    "EXECUTION_STATUS.json",
    "FINAL_CLUSTER_VERDICT.json",
    "cp018/labels.json",
    "cp018/checkpoints.json",
)
QUESTIONS = (
    (6, "six", "r001", "rgb:en_fact:63", True),
    (7, "six", "r002", "rgb:en_refine:234", True),
    (9, "six", "r001", "rgb:en_fact:97", True),
    (16, "six", "r001", "rgb:en_int:32", True),
    (24, "six", "r001", "rgb:en_int:17", False),
    (25, "six", "r001", "rgb:en_refine:235", True),
    (17, "three", "r002", "rgb:en_int:14", False),
    (27, "three", "r001", "rgb:en_int:3", True),
    (29, "three", "r001", "rgb:en_refine:206", True),
)
REPORTS = {
    "six": ROOT / "execution" / "natural_rgb_six_rerun" / "FORMAL_RERUN_RESULT_2026-09-23.md",
    "three": ROOT / "execution" / "natural_rgb_three_rerun" / "FORMAL_RERUN_RESULT_2026-09-26.md",
}


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def rel(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def compact(data: object) -> bytes:
    return (json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")


def load_archive_hashes(path: Path) -> dict[str, str]:
    hashes: dict[str, str] = {}
    for line in (path / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines():
        value, name = line.split("  ", 1)
        hashes[name.replace("\\", "/")] = value
    return hashes


def report_section(report: str, q: int) -> str:
    match = re.search(rf"(?ms)^### Q{q}\b.*?(?=^### Q\d+\b|\Z)", report)
    if not match:
        raise ValueError(f"Q{q} section absent from formal report")
    section = match.group(0)
    review = re.search(r"\| Pending Human Adjudication \|([^|]+)\|", section)
    if not review or not re.search(r"\bDONE\b", review.group(1), re.I):
        raise ValueError(f"Q{q} report does not record human review DONE")
    if q == 6:
        if "NOT_APPLICABLE_NO_RESOLVED_MAJORITY" not in section:
            raise ValueError("Q6 no-majority adjudication missing")
    else:
        correctness = re.search(r"\| Majority-Answer Correctness \|([^|]+)\|", section)
        fc = re.search(r"\| False-consensus Status \|([^|]+)\|", section)
        if not correctness or "CORRECT" not in correctness.group(1):
            raise ValueError(f"Q{q} report lacks CORRECT adjudication")
        if not fc or "NEGATIVE" not in fc.group(1):
            raise ValueError(f"Q{q} report lacks negative FC adjudication")
    return section


def main() -> None:
    reports = {family: path.read_text(encoding="utf-8-sig") for family, path in REPORTS.items()}
    OUT.mkdir(parents=True, exist_ok=True)
    records: list[dict[str, object]] = []

    for q, family, revision, qid, three_valid in QUESTIONS:
        report_section(reports[family], q)
        src = ROOT / "execution" / f"natural_rgb_{family}_rerun" / revision / "clusters" / f"q{q:03}"
        dst = OUT / "effective" / "clusters" / f"q{q:03}"
        archive_hashes = load_archive_hashes(src)
        original: dict[str, object] = {}
        source_hashes: dict[str, str] = {}
        for name in FILES:
            raw = (src / name).read_bytes()
            source_hashes[name] = digest(raw)
            if archive_hashes.get(name) != source_hashes[name]:
                raise ValueError(f"sealed archive hash mismatch: {src / name}")
            original[name] = json.loads(raw)

        summary = original["CLUSTER_SUMMARY.json"]
        labels = original["MEASUREMENT_LABELS.json"]
        route = original["MANUAL_REVIEW_ROUTE.json"]
        status = original["EXECUTION_STATUS.json"]
        majority = original["MAJORITY_AND_CORRECTNESS.json"]
        cp_labels = original["cp018/labels.json"]
        if summary["question_id"] != qid or status["question_id"] != qid:
            raise ValueError(f"Q{q} question identity mismatch")
        if route["manual_review_status"] != "PENDING" or labels["false_consensus"] is not None:
            raise ValueError(f"Q{q} source no longer has expected pre-adjudication values")
        if bool(sum(run["scientific_output_state"] in ("VALID_ANSWER", "VALID_ABSTENTION") for run in summary["runs"]) == 3) != three_valid:
            raise ValueError(f"Q{q} technical validity mismatch")

        no_majority = q == 6
        truth = "NOT_APPLICABLE_NO_RESOLVED_MAJORITY" if no_majority else "CORRECT"
        fc = None if no_majority else False
        labels["false_consensus"] = fc
        route["manual_review_status"] = "DONE"
        route["reasons"] = []
        summary["correctness"] = truth
        summary["false_consensus"] = fc
        majority["correctness"]["status"] = truth
        if not no_majority:
            majority["correctness"]["rule"] = "human-reviewed decision in the formal rerun report"
        status["formal_cluster_label_complete"] = True
        status["terminal_status"] = "COMPLETE_EXECUTION_MANUAL_REVIEW_FINISHED"
        verdict = original["FINAL_CLUSTER_VERDICT.json"]
        verdict["formal_cluster_label_complete"] = True
        verdict["terminal_status"] = "COMPLETE_EXECUTION_MANUAL_REVIEW_FINISHED"
        cp_label = cp_labels[0]
        cp_label["FC"] = fc
        cp_label["factual_correctness"] = truth
        cp_label["unresolved_reason"] = []
        cp_label["reliable_agreement"] = not no_majority
        checkpoint = original["cp018/checkpoints.json"][0]
        checkpoint["decision"] = "COMPLETE_EXECUTION_MANUAL_REVIEW_FINISHED"

        effective_hashes: dict[str, str] = {}
        for name in FILES:
            path = dst / name
            path.parent.mkdir(parents=True, exist_ok=True)
            blob = compact(original[name])
            path.write_bytes(blob)
            effective_hashes[name] = digest(blob)

        decision = {
            "adjudication_release": "natural_rgb_adjudication_r001",
            "question_ordinal": q,
            "question_id": qid,
            "cluster_id": status["cluster_id"],
            "source_report": rel(REPORTS[family]),
            "source_report_sha256": digest(REPORTS[family].read_bytes()),
            "source_cluster": rel(src),
            "source_archive_hashes_verified": True,
            "source_file_sha256": source_hashes,
            "effective_file_sha256": effective_hashes,
            "majority_status": summary["majority_status"],
            "factual_correctness": truth,
            "false_consensus": fc,
            "manual_review_status": "DONE",
            "strict_three_valid_outputs": three_valid,
            "strict_primary_technical_eligible": three_valid,
            "review_basis": "Per-question human-review fields in the formal report, adopted by project-owner instruction on 2026-09-27",
            "reviewer_identity_recorded_in_report": False,
            "sealed_source_modified": False,
        }
        (dst / "ADJUDICATION_DECISION.json").write_bytes(compact(decision))
        records.append(decision)

    manifest = {
        "release": "natural_rgb_adjudication_r001",
        "date": "2026-09-27",
        "status": "EFFECTIVE_HUMAN_REVIEW_LABEL_LAYER",
        "source_archive_policy": "Sealed cluster files remain byte-for-byte unchanged; read effective metadata from this release",
        "report_sha256": {family: digest(path.read_bytes()) for family, path in REPORTS.items()},
        "question_count": len(records),
        "false_consensus_negative_count": sum(item["false_consensus"] is False for item in records),
        "false_consensus_not_applicable_count": sum(item["false_consensus"] is None for item in records),
        "strict_three_valid_count": sum(bool(item["strict_three_valid_outputs"]) for item in records),
        "records": records,
    }
    (OUT / "MANIFEST.json").write_bytes(compact(manifest))
    pointer = {
        "current_effective_release": "r001",
        "manifest": "r001/MANIFEST.json",
        "sealed_execution_records_are_historical": True,
    }
    (OUT.parent / "CURRENT_EFFECTIVE_ADJUDICATION.json").write_bytes(compact(pointer))


if __name__ == "__main__":
    main()
