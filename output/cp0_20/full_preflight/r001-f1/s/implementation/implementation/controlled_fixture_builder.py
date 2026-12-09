from __future__ import annotations

from itertools import combinations
from typing import Any


class ConstructionInfeasible(RuntimeError):
    status = "BLOCKED_PREFLIGHT_FIXTURE_CONSTRUCTION_INFEASIBLE"


def apply_authorized_span_edit(
    source_text: str,
    *,
    old_text: str,
    new_text: str,
    expected_occurrences: int = 1,
) -> str:
    actual = source_text.count(old_text)
    if not old_text or actual != expected_occurrences:
        raise ValueError(f"AUTHORIZED_SPAN_OCCURRENCE_MISMATCH:expected={expected_occurrences}:actual={actual}")
    if expected_occurrences != 1:
        raise ValueError("MULTI_OCCURRENCE_EDIT_REQUIRES_SEPARATE_SPAN_AUTHORITY")
    start = source_text.index(old_text)
    return source_text[:start] + new_text + source_text[start + len(old_text) :]


def select_natural_budget_package(
    candidates: list[dict[str, Any]],
    *,
    k: int = 5,
    minimum_tokens: int = 675,
    maximum_tokens: int = 825,
) -> list[dict[str, Any]]:
    ordered = sorted(candidates, key=lambda item: str(item["id"]))
    for selected in combinations(ordered, k):
        total = sum(int(item["token_count"]) for item in selected)
        if minimum_tokens <= total <= maximum_tokens:
            return [dict(item) for item in selected]
    raise ConstructionInfeasible("No valid natural evidence package satisfies the frozen token budget without padding")


def build_visible_mapping(package: list[dict[str, Any]]) -> dict[str, str]:
    if len(package) != 5:
        raise ValueError("FROZEN_K_MUST_EQUAL_5")
    return {f"E{index}": str(item["text"]) for index, item in enumerate(package, start=1)}
