from __future__ import annotations

from typing import Any


MANDATORY_REEXECUTE = {"S03-001", "S03-002", "S03-003", "S03-004", "S03-005"}
TRANSITIVE_REASSESS = {"S01-002", "S01-003", "S01-004", "S04-N04", "S04-N05", "S08-001"}


def classify_test(test: dict[str, Any], *, changed_evidence_kinds: set[str]) -> str:
    test_id = str(test["test_id"])
    if test.get("requires_core_smoke"):
        return "DEFERRED_REQUIRES_CORE_SMOKE_EXECUTION"
    if test_id in MANDATORY_REEXECUTE:
        return "REEXECUTE_REQUIRED"
    dependencies = set(test.get("evidence_dependencies", []))
    if dependencies & changed_evidence_kinds:
        return "REEXECUTE_REQUIRED"
    return "PRESERVED_PARENT_EVIDENCE"


def analyze_registry(registry: list[dict[str, Any]], *, changed_evidence_kinds: set[str]) -> list[dict[str, Any]]:
    return [dict(item, impact_classification=classify_test(item, changed_evidence_kinds=changed_evidence_kinds)) for item in registry]
