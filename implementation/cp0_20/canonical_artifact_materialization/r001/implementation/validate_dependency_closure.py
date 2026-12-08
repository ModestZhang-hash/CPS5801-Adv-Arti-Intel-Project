"""Build and validate the exact CP0-13/16/18/19 dependency closure."""

from __future__ import annotations

from collections import Counter
from typing import Any


EXPECTED_ROLES = {
    "generator_output_schema": "CP0-13",
    "generator_prompt": "CP0-13",
    "answer_equivalence_prompt": "CP0-16",
    "answer_equivalence_schema": "CP0-16",
    "contradiction_prompt": "CP0-16",
    "contradiction_schema": "CP0-16",
    "evidence_support_prompt": "CP0-16",
    "evidence_support_schema": "CP0-16",
    "logging_schema": "CP0-18",
    "logging_storage_contract": "CP0-18",
    "budget_ledger_contract": "CP0-19",
    "frozen_price_table": "CP0-19",
}


def build_closure_registry(entries: list[dict[str, Any]]) -> dict[str, Any]:
    roles: dict[str, list[dict[str, Any]]] = {}
    for entry in entries:
        roles.setdefault(entry.get("artifact_role"), []).append(entry)
    missing = sorted(set(EXPECTED_ROLES) - set(roles))
    ambiguous = sorted(role for role, matches in roles.items() if role in EXPECTED_ROLES and len(matches) != 1)
    invalid_binding = sorted(
        role for role, matches in roles.items()
        if role in EXPECTED_ROLES and any(item.get("dependency_id") != EXPECTED_ROLES[role] for item in matches)
    )
    counts = Counter(item.get("dependency_id") for item in entries)
    role_map = {
        role: {
            "dependency_id": EXPECTED_ROLES[role],
            "filename": matches[0]["filename"],
            "sha256": matches[0]["sha256"],
        }
        for role, matches in sorted(roles.items()) if role in EXPECTED_ROLES and len(matches) == 1
    }
    return {
        "schema": "cp0_20_dependency_closure_registry_v1",
        "materialized_count": len(entries),
        "remaining_missing": len(missing),
        "remaining_ambiguity": len(ambiguous) + len(invalid_binding),
        "missing_roles": missing,
        "ambiguous_roles": ambiguous,
        "invalid_dependency_bindings": invalid_binding,
        "counts_by_dependency": {name: counts.get(name, 0) for name in ("CP0-13", "CP0-16", "CP0-18", "CP0-19")},
        "role_bindings": role_map,
        "pass": len(entries) == 12 and not missing and not ambiguous and not invalid_binding,
    }
