"""Development-only fixture reservation before content inspection."""

from __future__ import annotations

import json
from pathlib import Path


REASON = "FULL_PREFLIGHT_OR_CORE_SMOKE_DEVELOPMENT_FIXTURE"


def reserve_lexical_candidate(candidate_ids: list[str], ledger_path: str | Path, dataset: str) -> str:
    if not candidate_ids:
        raise ValueError("no eligible candidates")
    ledger_path = Path(ledger_path)
    ledger_path.parent.mkdir(parents=True, exist_ok=True)
    existing: list[dict[str, object]] = []
    if ledger_path.exists():
        existing = [json.loads(line) for line in ledger_path.read_text(encoding="utf-8").splitlines() if line]
    for record in existing:
        if record.get("dataset") == dataset and record.get("reason") == REASON:
            return str(record["stable_id"])
    selected = sorted(set(candidate_ids))[0]
    record = {
        "stable_id": selected,
        "dataset": dataset,
        "reason": REASON,
        "content_inspected_before_reservation": False,
        "excluded_from_primary_24": True,
        "excluded_from_confirmatory": True,
    }
    with ledger_path.open("a", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n")
    return selected

