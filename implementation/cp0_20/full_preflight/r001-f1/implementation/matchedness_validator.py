from __future__ import annotations

from itertools import combinations
from typing import Any


def _ids(package: list[dict[str, Any]]) -> list[str]:
    return [str(item["passage_variant_id"]) for item in package]


def validate_maximal_sharing(packages: list[list[dict[str, Any]]]) -> dict[str, Any]:
    sequences = [_ids(package) for package in packages]
    exact = bool(sequences) and all(sequence == sequences[0] for sequence in sequences[1:])
    return {
        "pass": exact,
        "status": "MAXIMAL_SHARING_PASS" if exact else "MAXIMAL_SHARING_FAIL",
        "identical_visible_packages": exact,
    }


def validate_reduced_sharing(packages: list[list[dict[str, Any]]], *, fallback: bool) -> dict[str, Any]:
    max_shared = 2 if fallback else 1
    max_jaccard_allowed = 0.25 if fallback else 1 / 9
    observed_jaccard = 0.0
    observed_shared = 0
    shared_decisive: set[str] = set()
    violations: list[str] = []
    for left, right in combinations(packages, 2):
        left_ids, right_ids = set(_ids(left)), set(_ids(right))
        shared = left_ids & right_ids
        union = left_ids | right_ids
        value = len(shared) / len(union) if union else 0.0
        observed_jaccard = max(observed_jaccard, value)
        observed_shared = max(observed_shared, len(shared))
        left_decisive = {str(item["passage_variant_id"]) for item in left if item.get("decisive")}
        right_decisive = {str(item["passage_variant_id"]) for item in right if item.get("decisive")}
        shared_decisive.update(shared & left_decisive & right_decisive)
        if len(shared) > max_shared:
            violations.append("SHARED_PASSAGE_THRESHOLD_EXCEEDED")
        if value > max_jaccard_allowed + 1e-12:
            violations.append("PAIRWISE_JACCARD_THRESHOLD_EXCEEDED")
        if shared & left_decisive & right_decisive:
            violations.append("DECISIVE_PASSAGE_SHARED")
    violations = list(dict.fromkeys(violations))
    return {
        "pass": not violations,
        "status": "REDUCED_SHARING_PASS" if not violations else "REDUCED_SHARING_FAIL",
        "fallback_used": fallback,
        "max_shared_allowed": max_shared,
        "max_pairwise_jaccard_allowed": max_jaccard_allowed,
        "observed_max_shared": observed_shared,
        "max_pairwise_jaccard": observed_jaccard,
        "shared_decisive": sorted(shared_decisive),
        "violations": violations,
    }


def assess_matchedness(*, changed_dimensions: list[str], fallback_declared: bool) -> dict[str, Any]:
    primary_dimensions = {"decisive_text"}
    extra = sorted(set(changed_dimensions) - primary_dimensions)
    if extra and not fallback_declared:
        return {"pass": False, "status": "FALLBACK_REQUIRED_BUT_NOT_DECLARED", "extra_dimensions": extra}
    status = "MATCHEDNESS_FALLBACK_PASS" if fallback_declared else "MATCHEDNESS_PRIMARY_PASS"
    return {"pass": True, "status": status, "extra_dimensions": extra}
