"""Verdict rules that cannot confuse Full Preflight with Core Smoke."""

from __future__ import annotations

from typing import Any


def compute_core_verdict(results: dict[str, str], *, mode: str) -> dict[str, Any]:
    if mode != "CoreSmokeExecute":
        return {
            "status": "CORE_VERDICT_NOT_COMPUTABLE_BEFORE_CORE_EXECUTE",
            "core_smoke_pass": False,
        }
    required_billable = {"S05-001", "S05-002", "S05-003", "S07-001", "S07-002", "S07-003"}
    passed = all(results.get(test_id) == "PASS" for test_id in required_billable)
    return {"status": "CORE_SMOKE_PASS" if passed else "CORE_SMOKE_BLOCKED", "core_smoke_pass": passed}

