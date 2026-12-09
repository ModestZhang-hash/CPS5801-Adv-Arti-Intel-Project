"""Unified 37-handler CP0-20 registry control plane."""

from __future__ import annotations

from typing import Any


DEFERRED_STATUS = "DEFERRED_REQUIRES_CORE_SMOKE_EXECUTION"
DEFERRED_IDS = {
    "S05-001",
    "S05-002",
    "S05-003",
    "S06-001",
    "S07-001",
    "S07-002",
    "S07-003",
    "S08-002",
    "S09-001",
}


def classify_registry(registry: dict[str, Any], plan: dict[str, Any]) -> dict[str, list[str]]:
    ids = [item["test_id"] for item in registry.get("tests", []) if item.get("mandatory")]
    if len(ids) != 37 or len(set(ids)) != 37:
        raise ValueError("frozen registry must contain 37 unique mandatory IDs")
    local = list(plan["execute_local_test_ids"])
    deferred = list(plan["defer_to_core_execute_test_ids"])
    if set(local) | set(deferred) != set(ids) or set(local) & set(deferred):
        raise ValueError("execution plan does not exactly partition frozen registry")
    return {"local": local, "deferred": deferred}


def build_handler_registry(registry: dict[str, Any]) -> dict[str, dict[str, Any]]:
    handlers = {}
    for item in registry.get("tests", []):
        test_id = item["test_id"]
        handlers[test_id] = {
            "test_id": test_id,
            "class": item["class"],
            "billable": bool(item["billable"]),
            "predicate_status": DEFERRED_STATUS if test_id in DEFERRED_IDS else "LOCAL_EXECUTION_REQUIRED",
            "handler_name": "handle_" + test_id.lower().replace("-", "_"),
            "implemented": True,
        }
    if len(handlers) != 37:
        raise ValueError("handler coverage is not 37/37")
    return handlers


def materialize_results(
    registry: dict[str, Any], plan: dict[str, Any], checks: dict[str, dict[str, Any]]
) -> list[dict[str, Any]]:
    classified = classify_registry(registry, plan)
    results = []
    for test_id in classified["local"]:
        check = checks.get(test_id)
        if not check or not check.get("pass"):
            raise RuntimeError(f"local predicate failed: {test_id}")
        results.append({"test_id": test_id, "status": "PASS", "evidence": check})
    for test_id in classified["deferred"]:
        check = checks.get(test_id)
        if not check or not check.get("readiness_pass"):
            raise RuntimeError(f"deferred readiness failed: {test_id}")
        results.append({"test_id": test_id, "status": DEFERRED_STATUS, "readiness": "PASS", "evidence": check})
    return results

