from __future__ import annotations

from typing import Any

from anti_padding_validator import validate_passage_anti_padding
from edit_provenance import validate_edit_provenance
from matchedness_validator import validate_maximal_sharing, validate_reduced_sharing


def validate_changed_passages(passages: list[dict[str, Any]]) -> dict[str, Any]:
    violations: list[str] = []
    passage_results: list[dict[str, Any]] = []
    for index, passage in enumerate(passages):
        original = str(passage.get("original_text", passage.get("text", "")))
        final = str(passage.get("text", ""))
        changed = bool(passage.get("changed", original != final))
        provenance = list(passage.get("edit_provenance", []))
        if changed and not passage.get("decisive"):
            violations.append("UNAUTHORIZED_NON_DECISIVE_CHANGE")
        if changed != (original != final):
            violations.append("CHANGED_FLAG_TEXT_DIFF_MISMATCH")
        anti = validate_passage_anti_padding(original, final, provenance)
        if not anti["pass"]:
            violations.extend(anti["violations"])
        prov_results = [validate_edit_provenance(original, final, record) for record in provenance]
        if any(not result["pass"] for result in prov_results):
            violations.append("EDIT_PROVENANCE_VALIDATION_FAIL")
        passage_results.append({"index": index, "anti_padding": anti, "provenance": prov_results})
    violations = list(dict.fromkeys(violations))
    return {"pass": not violations, "violations": violations, "passages": passage_results}


def validate_condition(condition: str, data: dict[str, Any]) -> dict[str, Any]:
    packages = data["agent_packages"]
    violations: list[str] = []
    if len(packages) != 3 or any(len(package) != 5 for package in packages):
        violations.append("PACKAGE_CARDINALITY_INVALID")
    token_counts = list(data.get("exact_token_counts", []))
    if len(token_counts) != 3 or any(not 675 <= int(count) <= 825 for count in token_counts):
        violations.append("TOKEN_BUDGET_INVALID")
    passage_validation = [validate_changed_passages(package) for package in packages]
    if any(not result["pass"] for result in passage_validation):
        violations.append("PASSAGE_VALIDATION_FAIL")
    sharing = validate_maximal_sharing(packages) if condition.endswith("H") else validate_reduced_sharing(
        packages, fallback=bool(data.get("fallback_used", False))
    )
    if not sharing["pass"]:
        violations.append("SHARING_VALIDATION_FAIL")
    violations = list(dict.fromkeys(violations))
    return {
        "pass": not violations,
        "condition": condition,
        "violations": violations,
        "sharing": sharing,
        "passage_validation": passage_validation,
    }


def validate_fixture(fixture: dict[str, Any]) -> dict[str, Any]:
    results = {name: validate_condition(name, data) for name, data in fixture["conditions"].items()}
    return {
        "pass": all(item["pass"] for item in results.values()),
        "status": "CONTROLLED_FIXTURE_VALIDATION_PASS" if all(item["pass"] for item in results.values()) else "BLOCKED_CONTROLLED_PACKAGE_VALIDATION",
        "conditions": results,
    }
