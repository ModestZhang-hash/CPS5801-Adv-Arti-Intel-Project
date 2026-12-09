import json
from pathlib import Path


GAP_STATUSES = {"AMBIGUOUS", "VERIFIED_MISSING"}


def baseline_gap_map(registry_path):
    registry = json.loads(Path(registry_path).read_text(encoding="utf-8-sig"))
    gaps = {}
    for dependency in registry["dependencies"]:
        for requirement in dependency["artifact_requirements"]:
            status = requirement["materialization_status"]
            if status in GAP_STATUSES:
                key = (dependency["dependency_id"], requirement["artifact_role"])
                if key in gaps:
                    raise ValueError(f"duplicate r002 gap key: {key}")
                gaps[key] = status
    if len(gaps) != 32:
        raise ValueError(f"r002 gap key count mismatch: {len(gaps)}")
    return gaps


def default_repair_category(record, old_status):
    role = record["artifact_role"]
    if record["materialization_status"] == "VERIFIED_MISSING":
        return "TRUE_TECHNICAL_GAP"
    if record["materialization_status"] == "MATERIALIZATION_PENDING":
        return "MATERIALIZATION_PENDING"
    if record["materialization_status"] == "AMBIGUOUS":
        return "REMAINS_GENUINELY_AMBIGUOUS"
    if record["resolution_form"] == "ACCEPTED_SEMANTIC_RECORD":
        return "SEMANTIC_RECORD_RESOLVED"
    if record["resolution_form"] == "ACCEPTED_LOGICAL_INDEX":
        return "LOGICAL_INDEX_RESOLVED"
    if role in {"raw_rgb", "raw_hotpotqa", "raw_manifests", "hotpotqa_processed_eligibility", "passage_manifests"}:
        return "FALSE_POSITIVE_CARDINALITY"
    if role.startswith("layer1_") or role.startswith("passages_"):
        return "FALSE_POSITIVE_FILENAME_LOCATOR"
    if role.startswith("layer2_"):
        return "FALSE_POSITIVE_EQUIVALENT_COPY"
    if old_status == "VERIFIED_MISSING":
        return "FALSE_POSITIVE_STALE_LINEAGE"
    return "FALSE_POSITIVE_FILENAME_LOCATOR"


def build_gap_delta(baseline, records):
    by_key = {(item["dependency_id"], item["artifact_role"]): item for item in records}
    delta = []
    for key, old_status in baseline.items():
        if key not in by_key:
            raise ValueError(f"missing corrected record for baseline key: {key}")
        record = by_key[key]
        new_status = record["materialization_status"]
        category = record.get("repair_category") or default_repair_category(record, old_status)
        delta.append({
            "dependency_id": key[0],
            "artifact_role": key[1],
            "r002_status": old_status,
            "r002_f1_materialization_status": new_status,
            "r002_f1_resolution_form": record["resolution_form"],
            "changed": new_status != old_status,
            "change_reason": category,
            "selected_evidence": record.get("selected_evidence", []),
            "repair_category": category,
            "blocking_for_full_preflight": record.get("blocking_for_full_preflight", False),
        })
    return delta


def summarize_records(records):
    counts = {
        "role_count": len(records),
        "verified_present_count": 0,
        "verified_missing_count": 0,
        "materialization_pending_count": 0,
        "genuine_ambiguity_count": 0,
        "not_yet_created_count": 0,
        "not_applicable_count": 0,
        "full_preflight_blocking_count": 0,
    }
    mapping = {
        "VERIFIED_PRESENT": "verified_present_count",
        "VERIFIED_MISSING": "verified_missing_count",
        "MATERIALIZATION_PENDING": "materialization_pending_count",
        "AMBIGUOUS": "genuine_ambiguity_count",
        "NOT_YET_CREATED": "not_yet_created_count",
        "NOT_APPLICABLE": "not_applicable_count",
    }
    for record in records:
        key = mapping.get(record["materialization_status"])
        if key:
            counts[key] += 1
        if record.get("blocking_for_full_preflight", False) and record["materialization_status"] in {
            "VERIFIED_MISSING", "MATERIALIZATION_PENDING", "AMBIGUOUS"
        }:
            counts["full_preflight_blocking_count"] += 1
    return counts
