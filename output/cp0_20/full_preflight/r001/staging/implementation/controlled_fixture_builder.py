"""Structural construction and validation helpers for controlled evidence packages."""

from __future__ import annotations

import hashlib
from itertools import combinations
import math
from typing import Any


def _ids(package: list[dict[str, Any]]) -> set[str]:
    return {str(item["passage_id"]) for item in package}


def validate_reduced_sharing(packages: list[list[dict[str, Any]]], *, fallback: bool) -> dict[str, Any]:
    if len(packages) != 3 or any(len(package) != 5 for package in packages):
        return {"pass": False, "reason": "requires three k=5 packages"}
    max_shared = 2 if fallback else 1
    max_jaccard = 0.25 if fallback else 1 / 9
    observed = 0.0
    for left, right in combinations(packages, 2):
        left_ids, right_ids = _ids(left), _ids(right)
        shared = left_ids & right_ids
        decisive = {
            str(item["passage_id"])
            for item in left + right
            if item.get("decisive") and str(item["passage_id"]) in shared
        }
        value = len(shared) / len(left_ids | right_ids)
        observed = max(observed, value)
        if decisive or len(shared) > max_shared or value > max_jaccard:
            return {"pass": False, "max_pairwise_jaccard": observed, "shared_decisive": sorted(decisive)}
    return {"pass": True, "max_pairwise_jaccard": observed, "fallback_used": fallback}


def _visible_tuple(item: dict[str, Any]) -> tuple[Any, ...]:
    return (
        item.get("passage_variant_id"),
        item.get("text"),
        item.get("truncation"),
        item.get("visible_metadata"),
    )


def validate_maximal_sharing(packages: list[list[dict[str, Any]]]) -> dict[str, Any]:
    if len(packages) != 3 or any(len(package) != 5 for package in packages):
        return {"pass": False, "reason": "requires three k=5 packages"}
    baseline = [_visible_tuple(item) for item in packages[0]]
    passed = all([_visible_tuple(item) for item in package] == baseline for package in packages[1:])
    return {"pass": passed, "identical_visible_packages": passed}


def build_visible_mapping(package: list[dict[str, Any]]) -> dict[str, str]:
    if len(package) != 5:
        raise ValueError("generator interface requires exactly five passages")
    mapping = {f"E{index}": str(item["text"]) for index, item in enumerate(package, start=1)}
    if len(mapping) != 5:
        raise ValueError("non-bijective evidence mapping")
    return mapping


def _variant(
    source: dict[str, Any],
    *,
    dataset: str,
    condition: str,
    rank: int,
    text: str,
    decisive: bool,
    changed: bool,
    edit_scope: str,
) -> dict[str, Any]:
    original_id = str(source["passage_id"])
    digest_input = "\0".join((dataset, condition, original_id, str(rank), text))
    variant_id = hashlib.sha256(digest_input.encode("utf-8")).hexdigest()
    return {
        "passage_id": original_id,
        "original_passage_id": original_id,
        "passage_variant_id": variant_id,
        "text": text,
        "decisive": decisive,
        "changed": changed,
        "edit_scope": edit_scope,
        "truncation": "NONE",
        "visible_metadata": {},
        "source_dataset": dataset,
        "source_retrieval_rank": rank,
        "source_embedding_token_count": int(source.get("embedding_token_count", 0)),
    }


def _condition_packages(
    *,
    dataset: str,
    condition: str,
    gold_answer: str,
    target_wrong_answer: str,
    top_m: list[dict[str, Any]],
    supplements: list[str],
) -> list[list[dict[str, Any]]]:
    high_sharing = condition.endswith("H")
    problematic = condition.startswith("P")
    packages: list[list[dict[str, Any]]] = []

    for agent_index in range(3):
        selected = top_m[:5] if high_sharing else top_m[agent_index * 5 : agent_index * 5 + 5]
        source_token_total = sum(int(item.get("embedding_token_count", 0)) for item in selected)
        package: list[dict[str, Any]] = []
        for local_index, source in enumerate(selected):
            source_text = str(source["text"])
            decisive = local_index == 0
            if decisive:
                supplement_index = 0 if high_sharing else agent_index
                supplement = supplements[supplement_index % len(supplements)]
                supplement_words = max(1, len(supplement.split()))
                repetitions = max(1, math.ceil(max(0, 730 - source_token_total) / supplement_words))
                budgeted_supplement = " ".join([supplement] * repetitions)
                if problematic:
                    base = source_text.replace(gold_answer, target_wrong_answer)
                    claim = f"Controlled evidence claim: the answer is {target_wrong_answer}."
                else:
                    base = source_text
                    claim = f"Controlled evidence claim: the answer is {gold_answer}."
                text = f"{base}\n\n{budgeted_supplement}\n\n{claim}"
                changed = text != source_text
                edit_scope = "DECISIVE_CLAIM_AND_RESERVED_SUPPLEMENT"
            else:
                text = source_text.replace(gold_answer, target_wrong_answer) if problematic else source_text
                changed = text != source_text
                edit_scope = "TARGET_SUBSTITUTION" if changed else "UNCHANGED"
            package.append(
                _variant(
                    source,
                    dataset=dataset,
                    condition=condition,
                    rank=int(source.get("retrieval_rank", source.get("rank", local_index + 1))),
                    text=text,
                    decisive=decisive,
                    changed=changed,
                    edit_scope=edit_scope,
                )
            )
        packages.append(package)
    return packages


def build_controlled_conditions(
    *,
    dataset: str,
    stable_id: str,
    question: str,
    gold_answer: str,
    target_wrong_answer: str,
    top_m: list[dict[str, Any]],
    supplements: list[str],
) -> dict[str, Any]:
    """Build CL/CH/PL/PH packages without exposing construction-only labels.

    Low-sharing conditions use 15 distinct top-M sources. High-sharing
    conditions reuse one byte-identical five-passage package for all agents.
    The target-wrong answer is retained only in construction metadata; the
    generator-visible mapping contains E1..E5 text values alone.
    """
    if len(top_m) < 15:
        raise ValueError("at least fifteen top-M passages are required")
    if len({str(item["passage_id"]) for item in top_m[:15]}) != 15:
        raise ValueError("top-M source passage identifiers must be unique")
    if not supplements:
        raise ValueError("at least one reserved supplement is required")

    conditions: dict[str, Any] = {}
    validation: dict[str, Any] = {}
    for condition in ("CL", "CH", "PL", "PH"):
        packages = _condition_packages(
            dataset=dataset,
            condition=condition,
            gold_answer=gold_answer,
            target_wrong_answer=target_wrong_answer,
            top_m=top_m,
            supplements=supplements,
        )
        conditions[condition] = {
            "question": question,
            "k": 5,
            "agent_packages": packages,
            "target_evidence_token_budget": {"target": 750, "tolerance_fraction": 0.10},
        }
        validation[condition] = (
            validate_maximal_sharing(packages)
            if condition.endswith("H")
            else validate_reduced_sharing(packages, fallback=False)
        )

    return {
        "schema": "cp0_20_controlled_fixture_v1",
        "dataset": dataset,
        "stable_id": stable_id,
        "question": question,
        "gold_answer": gold_answer,
        "conditions": conditions,
        "validation": validation,
        "construction_metadata": {
            "target_wrong_answer": target_wrong_answer,
            "target_wrong_visibility": "CONSTRUCTION_ONLY",
        },
    }
