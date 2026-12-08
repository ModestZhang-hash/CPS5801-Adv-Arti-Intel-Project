"""Bind selected CP1 questions to existing restricted truth records, without rechecking truth."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[3]
BATCH = ROOT / "outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50"
SELECTION = BATCH / "selection_20261031_r001/SELECTION_MANIFEST_PROVISIONAL.json"
FREEZE = BATCH / "family_ranking_20261031_r001/INPUT_FREEZE.json"
FIRST = BATCH / "consolidated_first250_20261017_r001/CP1_first250_raw_record_processing_list.json"
SECOND = BATCH / "next250_20261018_r001/closeout_20261023_r005/RESTRICTED_TRUTH_RECORDS.json"
OUT = BATCH / "reference_preparation_20261031_r001"
TARGET = OUT / "REFERENCE_SOURCE_BINDINGS_PRE_RECHECK.json"
SELECTION_SHA = "87a07b8cb5b59a2b49e8a852888d63db5171cad618533dcdc409c490c916fdf4"
FREEZE_SHA = "910a3304fb23e9d14ed7013a38a9c9183426b696a0aa94eb7a7b0957f1e6d23a"
T0 = "2026-10-03T07:18:08.027012Z"


def require(condition: bool, reason: str) -> None:
    if not condition:
        raise ValueError(reason)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def file_sha(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def record_sha(value: dict) -> str:
    data = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"),
                      allow_nan=False).encode("utf-8")
    return sha256_bytes(data)


def build(created_utc: str) -> dict:
    require(file_sha(SELECTION) == SELECTION_SHA, "selection manifest bytes changed")
    require(file_sha(FREEZE) == FREEZE_SHA, "frozen input manifest bytes changed")
    selection, freeze = read_json(SELECTION), read_json(FREEZE)
    require(selection["input_freeze_sha256"] == FREEZE_SHA and selection["T0_utc"] == T0,
            "selection identity changed")
    require(selection["status"] == "PROVISIONAL_PENDING_TRUTH_RECHECK_AND_FINAL_SELECTION_REFERENCE_SEAL"
            and not selection["selection_finalized"], "selection unexpectedly finalized")
    for relative, expected in freeze["source_sha256"].items():
        path = ROOT / relative
        require(path.is_file() and file_sha(path) == expected, f"frozen input drift: {relative}")

    first_records = {}
    for parent_index, parent in enumerate(read_json(FIRST)["records"]):
        for review_index, review in enumerate(parent["review_units"]):
            if review["zero_component"] or review["formal_status"] != "PASS":
                continue
            component_id = review["unit_id"]
            require(component_id not in first_records, "duplicate first-250 truth identity")
            first_records[component_id] = (
                review["accepted_truth_verbatim"],
                f"/records/{parent_index}/review_units/{review_index}/accepted_truth_verbatim")
    second_records = {}
    for index, record in enumerate(read_json(SECOND)):
        component_id = record["unit_id"]
        require(component_id not in second_records, "duplicate later-250 truth identity")
        second_records[component_id] = (record, f"/{index}")

    selected = selection["provisionally_selected"]["U"] + selection["provisionally_selected"]["H"]
    require(len(selected) == 41, "selected question count changed")
    bindings = []
    for item in selected:
        component_id = item["representative_component_id"]
        require((component_id in first_records) != (component_id in second_records),
                f"selected reference is missing or ambiguous: {component_id}")
        if component_id in first_records:
            record, pointer = first_records[component_id]
            path = FIRST
            wording = record.get("question_wording") or record.get("confirmed_wording")
            recorded_wording_hash = record.get("question_wording_sha256") or record.get("confirmed_wording_sha256")
            sources_present = bool(record.get("sources") or record.get("source_keys"))
            human_present = bool(record.get("human_primary_examination"))
            answer_present = bool(record.get("canonical_answer") or record.get("independent_answer"))
        else:
            record, pointer = second_records[component_id]
            path = SECOND
            wording = record.get("frozen_wording_for_this_screened_component")
            recorded_wording_hash = None
            sources_present = bool(record.get("assistant_source_records") or
                                   record.get("supplemental_primary_source_records"))
            human_present = bool(record.get("human_screener") and record.get("human_review_date"))
            answer_present = bool(record.get("independent_answer"))
        require(isinstance(record, dict) and record["unit_id"] == component_id, "truth record identity mismatch")
        require(record.get("stratum") == item["stratum"], f"truth stratum mismatch: {component_id}")
        require(isinstance(wording, str) and wording and answer_present and sources_present and human_present,
                f"incomplete existing screening truth: {component_id}")
        wording_hash = sha256_bytes(wording.encode("utf-8"))
        require(not recorded_wording_hash or recorded_wording_hash == wording_hash,
                f"screening wording hash mismatch: {component_id}")
        bindings.append({
            "question_cluster_id": item["question_cluster_id"],
            "family_id": item["family_id"],
            "representative_component_id": component_id,
            "stratum": item["stratum"],
            "frozen_question_wording_sha256": wording_hash,
            "restricted_truth_source_file": path.relative_to(ROOT).as_posix(),
            "restricted_truth_source_file_sha256": file_sha(path),
            "restricted_truth_json_pointer": pointer,
            "restricted_truth_source_record_sha256": record_sha(record),
            "screening_truth_fields_present": True,
            "pre_run_truth_recheck_status": "NOT_PERFORMED",
        })
    require(len({row["question_cluster_id"] for row in bindings}) == 41,
            "reference bindings have duplicate clusters")
    return {
        "version": "cp1-v26-reference-source-bindings-pre-recheck-r001",
        "created_utc": created_utc,
        "T0_utc": T0,
        "selection_manifest_sha256": SELECTION_SHA,
        "input_freeze_sha256": FREEZE_SHA,
        "status": "PRE_RECHECK_SOURCE_BINDING_ONLY",
        "selected_reference_count": 41,
        "bindings": bindings,
        "pre_run_truth_recheck_complete": False,
        "final_reference_manifest_sealed": False,
        "real_dispatch_enabled": False,
    }


def main() -> None:
    require(len(sys.argv) == 2 and sys.argv[1] in ("create", "verify"),
            "usage: python -B prepare_bindings.py {create|verify}")
    if sys.argv[1] == "create":
        require(not OUT.exists(), "reference preparation output exists; do not overwrite")
        result = build(datetime.now(timezone.utc).isoformat())
        OUT.mkdir(parents=True)
        with TARGET.open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(result, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
    else:
        saved = read_json(TARGET)
        require(saved == build(saved["created_utc"]), "reference source binding replay differs")
    print(json.dumps({"phase": sys.argv[1], "passed": True,
                      "bound_selected_references": 41, "pre_run_truth_recheck_complete": False,
                      "final_reference_manifest_sealed": False}))


if __name__ == "__main__":
    main()
