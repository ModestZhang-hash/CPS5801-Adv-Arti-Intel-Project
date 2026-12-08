"""Write and verify a pre-recheck CP1 reference baseline seal, not a final seal."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[3]
BATCH = ROOT / "outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50"
FREEZE = BATCH / "family_ranking_20261031_r001/INPUT_FREEZE.json"
RANKING = BATCH / "family_ranking_20261031_r001/FAMILY_RANKING.json"
SELECTION = BATCH / "selection_20261031_r001/SELECTION_MANIFEST_PROVISIONAL.json"
BINDINGS = BATCH / "reference_preparation_20261031_r001/REFERENCE_SOURCE_BINDINGS_PRE_RECHECK.json"
SEAL = BATCH / "reference_preparation_20261031_r001/INITIAL_REFERENCE_BASELINE_SEAL.json"
FREEZE_SHA = "910a3304fb23e9d14ed7013a38a9c9183426b696a0aa94eb7a7b0957f1e6d23a"
RANKING_SHA = "9c181a10a3af320f41b7d8fef9e10fad8ad132361022fdc96407436590c3b0e3"
SELECTION_SHA = "87a07b8cb5b59a2b49e8a852888d63db5171cad618533dcdc409c490c916fdf4"
BINDINGS_SHA = "8c85455f56222df251f8327cdaf7b131b0832b864b4714b6beeaff746ade3d01"
T0 = "2026-10-03T07:18:08.027012Z"


def require(condition: bool, reason: str) -> None:
    if not condition:
        raise ValueError(reason)


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def build(sealed_utc: str) -> dict:
    for path, expected in ((FREEZE, FREEZE_SHA), (RANKING, RANKING_SHA),
                           (SELECTION, SELECTION_SHA), (BINDINGS, BINDINGS_SHA)):
        require(digest(path) == expected, f"baseline input bytes changed: {path}")
    freeze, ranking = read_json(FREEZE), read_json(RANKING)
    selection, bindings = read_json(SELECTION), read_json(BINDINGS)
    for relative, expected in freeze["source_sha256"].items():
        require(digest(ROOT / relative) == expected, f"frozen source drift: {relative}")
    require(freeze["T0_utc"] == ranking["T0_utc"] == selection["T0_utc"] == bindings["T0_utc"] == T0,
            "T0 changed")
    require(selection["input_freeze_sha256"] == ranking["input_freeze_sha256"] == FREEZE_SHA,
            "selection/ranking input binding changed")
    require(bindings["selection_manifest_sha256"] == SELECTION_SHA and
            bindings["input_freeze_sha256"] == FREEZE_SHA, "reference binding changed")
    require(not selection["selection_finalized"] and not bindings["pre_run_truth_recheck_complete"] and
            not bindings["final_reference_manifest_sealed"], "later phase unexpectedly complete")
    selected = selection["provisionally_selected"]["U"] + selection["provisionally_selected"]["H"]
    by_cluster = {row["question_cluster_id"]: row for row in bindings["bindings"]}
    require(len(selected) == len(by_cluster) == 41 and
            {row["question_cluster_id"] for row in selected} == set(by_cluster),
            "selected/reference cluster mapping incomplete")
    references = []
    for row in selected:
        bound = by_cluster[row["question_cluster_id"]]
        require(bound["representative_component_id"] == row["representative_component_id"] and
                bound["family_id"] == row["family_id"] and bound["stratum"] == row["stratum"],
                "selected/reference identity mismatch")
        references.append({
            "question_cluster_id": row["question_cluster_id"],
            "representative_component_id": row["representative_component_id"],
            "family_id": row["family_id"],
            "stratum": row["stratum"],
            "frozen_question_wording_sha256": bound["frozen_question_wording_sha256"],
            "restricted_truth_source_file_sha256": bound["restricted_truth_source_file_sha256"],
            "restricted_truth_source_record_sha256": bound["restricted_truth_source_record_sha256"],
        })
    return {
        "version": "cp1-v26-initial-reference-baseline-seal-r001",
        "status": "INITIAL_BASELINE_SEALED_BEFORE_PRE_RUN_RECHECK",
        "sealed_utc": sealed_utc,
        "T0_utc": T0,
        "approved_v26_sha256": freeze["v26_amendment_sha256"],
        "inherited_v25_sha256": freeze["v25_protocol_sha256"],
        "frozen_input_manifest_sha256": FREEZE_SHA,
        "full_family_ranking_sha256": RANKING_SHA,
        "provisional_selection_manifest_sha256": SELECTION_SHA,
        "pre_recheck_reference_bindings_sha256": BINDINGS_SHA,
        "frozen_source_sha256": freeze["source_sha256"],
        "selected_reference_count": 41,
        "selected_references": references,
        "owner_sequence_decision": "Initial baseline seal now; pre-run truth recheck and final seal after a batch start is scheduled",
        "batch_start_scheduled": False,
        "pre_run_truth_recheck_complete": False,
        "final_selection_reference_seal_complete": False,
        "candidate_specific_retrieval_performed": False,
        "model_dispatch_count": 0,
        "real_dispatch_enabled": False,
    }


def main() -> None:
    require(len(sys.argv) == 2 and sys.argv[1] in ("create", "verify"),
            "usage: python -B seal_initial.py {create|verify}")
    if sys.argv[1] == "create":
        require(not SEAL.exists(), "initial seal already exists; do not overwrite")
        value = build(datetime.now(timezone.utc).isoformat())
        with SEAL.open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
    else:
        saved = read_json(SEAL)
        require(saved == build(saved["sealed_utc"]), "initial seal replay differs")
    print(json.dumps({"phase": sys.argv[1], "passed": True,
                      "selected_reference_count": 41,
                      "initial_baseline_sealed": True,
                      "pre_run_truth_recheck_complete": False,
                      "final_selection_reference_seal_complete": False}))


if __name__ == "__main__":
    main()
