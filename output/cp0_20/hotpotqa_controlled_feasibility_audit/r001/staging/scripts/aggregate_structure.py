"""Governance-safe aggregate-only HotpotQA eligibility-ledger analysis."""

from __future__ import annotations

import collections
import hashlib
import json
from pathlib import Path


ROOT = Path(r"D:\WKU_CIS\Advanced Artificial Intelligence")
AUDIT = ROOT / "audit" / "cp0_20" / "hotpotqa_controlled_feasibility" / "r001"
LEDGER = ROOT / "CP0-04B_Local_Execution" / "CP0-04B_Codex_Handoff_Package" / "execution" / "cp0_04_hotpot_eligibility_option_a" / "hotpotqa_v22_processed_eligibility_ledger_v1.jsonl"
OUT = AUDIT / "HOTPOTQA_DATASET_STRUCTURE_AUDIT.json"
EXPECTED_SHA256 = "5b1abd1c82b5413632964c78a093ac3b7ca30f26266e9a1c5865b9829d40b9ae"


def file_hash(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    if OUT.exists():
        raise SystemExit(f"APPEND_ONLY_COLLISION:{OUT}")
    actual_hash = file_hash(LEDGER)
    if actual_hash != EXPECTED_SHA256:
        raise SystemExit(f"SOURCE_HASH_MISMATCH:{actual_hash}")
    total = eligible = option_a = title_ok = sent_ok = 0
    levels: collections.Counter[str] = collections.Counter()
    types: collections.Counter[str] = collections.Counter()
    support_counts: collections.Counter[int] = collections.Counter()
    eligible_support_counts: collections.Counter[int] = collections.Counter()
    unresolved_counts: collections.Counter[int] = collections.Counter()
    with LEDGER.open("r", encoding="utf-8") as fh:
        for line in fh:
            row = json.loads(line)
            total += 1
            is_eligible = bool(row.get("preliminary_eligible"))
            eligible += int(is_eligible)
            option_a += int(bool(row.get("option_a_reference_eligible")))
            title_ok += int(bool(row.get("all_supporting_fact_titles_resolve_exactly")))
            sent_ok += int(bool(row.get("all_supporting_fact_sent_ids_valid")))
            levels[str(row.get("level"))] += 1
            types[str(row.get("type"))] += 1
            count = int(row.get("supporting_fact_reference_count", 0))
            support_counts[count] += 1
            if is_eligible:
                eligible_support_counts[count] += 1
            unresolved_counts[int(row.get("unresolved_reference_count", 0))] += 1
    result = {
        "schema": "cp0_20_hotpotqa_dataset_structure_audit_v1",
        "status": "COMPLETE_AGGREGATE_ONLY",
        "source": {"path": str(LEDGER), "sha256": actual_hash},
        "row_count": total,
        "preliminary_eligible_count": eligible,
        "preliminary_eligible_rate": eligible / total,
        "option_a_reference_eligible_count": option_a,
        "option_a_reference_eligible_rate": option_a / total,
        "supporting_fact_title_resolution_rate": title_ok / total,
        "supporting_fact_sentence_id_valid_rate": sent_ok / total,
        "level_counts": dict(sorted(levels.items())),
        "type_counts": dict(sorted(types.items())),
        "supporting_fact_reference_count_distribution": {str(k): v for k, v in sorted(support_counts.items())},
        "eligible_supporting_fact_reference_count_distribution": {str(k): v for k, v in sorted(eligible_support_counts.items())},
        "unresolved_reference_count_distribution": {str(k): v for k, v in sorted(unresolved_counts.items())},
        "interpretation": [
            "HotpotQA provides structurally valid multi-hop items and remains suitable for Natural retrieval/error analysis.",
            "Supporting-fact cardinality describes one benchmark support chain; it does not demonstrate three pairwise non-shared sufficient support allocations.",
            "No dataset-wide controlled-factorial constructibility rate can be inferred from this metadata alone."
        ],
        "stable_ids_emitted": False,
        "question_text_emitted": False,
        "gold_answers_emitted": False,
        "new_eligible_candidate_content_inspected": False,
    }
    OUT.write_text(json.dumps(result, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(OUT), "row_count": total, "eligible": eligible, "support_counts": dict(sorted(support_counts.items()))}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
