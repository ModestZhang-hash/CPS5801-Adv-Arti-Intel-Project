"""Verify effective human-review metadata and unchanged sealed source hashes."""

from __future__ import annotations

import json
from pathlib import Path

from materialize import OUT, ROOT, digest


def read(path: Path):
    return json.loads(path.read_bytes())


def main() -> None:
    manifest = read(OUT / "MANIFEST.json")
    records = manifest["records"]
    assert len(records) == manifest["question_count"] == 9
    assert len({record["cluster_id"] for record in records}) == 9
    assert manifest["false_consensus_negative_count"] == 8
    assert manifest["false_consensus_not_applicable_count"] == 1
    assert manifest["strict_three_valid_count"] == 7
    for family, sha in manifest["report_sha256"].items():
        report = ROOT / "execution" / f"natural_rgb_{family}_rerun" / (
            "FORMAL_RERUN_RESULT_2026-09-23.md" if family == "six" else "FORMAL_RERUN_RESULT_2026-09-26.md"
        )
        assert digest(report.read_bytes()) == sha, report

    for record in records:
        q = record["question_ordinal"]
        src = ROOT / record["source_cluster"]
        dst = OUT / "effective" / "clusters" / f"q{q:03}"
        decision = read(dst / "ADJUDICATION_DECISION.json")
        assert decision == record
        assert decision["manual_review_status"] == "DONE"
        assert decision["sealed_source_modified"] is False
        for name, sha in record["source_file_sha256"].items():
            assert digest((src / name).read_bytes()) == sha, (q, name, "source changed")
        for name, sha in record["effective_file_sha256"].items():
            assert digest((dst / name).read_bytes()) == sha, (q, name, "effective hash")

        labels = read(dst / "MEASUREMENT_LABELS.json")
        route = read(dst / "MANUAL_REVIEW_ROUTE.json")
        summary = read(dst / "CLUSTER_SUMMARY.json")
        majority = read(dst / "MAJORITY_AND_CORRECTNESS.json")
        status = read(dst / "EXECUTION_STATUS.json")
        verdict = read(dst / "FINAL_CLUSTER_VERDICT.json")
        cp_label = read(dst / "cp018/labels.json")[0]
        checkpoint = read(dst / "cp018/checkpoints.json")[0]
        expected_fc = record["false_consensus"]
        expected_truth = record["factual_correctness"]
        assert labels["false_consensus"] is expected_fc
        assert summary["false_consensus"] is expected_fc
        assert cp_label["FC"] is expected_fc
        assert summary["correctness"] == expected_truth
        assert majority["correctness"]["status"] == expected_truth
        assert cp_label["factual_correctness"] == expected_truth
        assert route["manual_review_status"] == "DONE"
        assert route["manual_review_seconds"] is None
        assert cp_label["unresolved_reason"] == []
        assert cp_label["reliable_agreement"] is (expected_fc is False)
        assert status["formal_cluster_label_complete"] is True
        assert verdict["formal_cluster_label_complete"] is True
        assert status["terminal_status"] == verdict["terminal_status"] == checkpoint["decision"] == "COMPLETE_EXECUTION_MANUAL_REVIEW_FINISHED"
        states = [run["scientific_output_state"] for run in summary["runs"]]
        valid = all(state in ("VALID_ANSWER", "VALID_ABSTENTION") for state in states)
        assert valid is record["strict_three_valid_outputs"]
        assert summary["majority_status"] == record["majority_status"]
        if q == 6:
            assert expected_fc is None and summary["majority_status"] == "NO_MAJORITY"
        else:
            assert expected_fc is False and expected_truth == "CORRECT"
    print("PASS: 9 reviewed routes DONE; 8 FC-negative, 1 FC not applicable; 7 three-valid; sealed source hashes unchanged.")


if __name__ == "__main__":
    main()
