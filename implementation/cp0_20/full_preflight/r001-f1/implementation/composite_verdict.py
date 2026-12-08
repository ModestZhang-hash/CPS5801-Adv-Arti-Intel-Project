from __future__ import annotations

from typing import Any


def compute_composite(local_results: list[dict[str, Any]], *, expected_local_count: int = 28) -> dict[str, Any]:
    passed = [item for item in local_results if item.get("status") == "PASS"]
    complete = len(local_results) == expected_local_count and len(passed) == expected_local_count
    return {
        "pass": complete,
        "pass_count": len(passed),
        "required_count": expected_local_count,
        "status": "R001_F1_REPAIR_PASS_FULL_PREFLIGHT_ONLY_PASS_CANDIDATE" if complete else "BLOCKED_COMPOSITE_FULL_PREFLIGHT_EVIDENCE",
    }
