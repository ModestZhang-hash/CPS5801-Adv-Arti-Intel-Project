"""Fail-closed core rules for exactly one formal Natural RGB cluster."""

from __future__ import annotations

import hashlib
import json
import re
from decimal import Decimal
from itertools import combinations
from typing import Any


class SelectionError(ValueError):
    pass


class EvidenceError(ValueError):
    pass


class AuthorizationError(ValueError):
    pass


class BudgetError(ValueError):
    pass


RUN_SEEDS = {"run_1": 101, "run_2": 202, "run_3": 303}
RETRIEVAL_CONFIGURATION_ID = "662dd1d9b213b6861fd97e4cdd364abe4348f61322a2ad1d1ef77a16ec432bf2"
INDEX_IDENTITY = "076e05107208baf62959380f01fe5f1cd0e9f0c98e9dd87bfe435eb106ac7af6"
SELECTOR_ID = "natural_rgb_first_cluster_selection_v1"
FORBIDDEN_VISIBLE_KEYS = {
    "gold_answer", "reference", "target_wrong_answer", "condition_label",
    "majority_label", "other_run_answers", "attribution_label", "detector_output",
}


def canonical_bytes(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def canonical_sha256(value: Any) -> str:
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


def _normalized_question(value: str) -> str:
    return " ".join(value.casefold().split())


def deterministic_select(records: list[dict[str, Any]], reserved_ids: set[str], prior_ids: set[str]) -> dict[str, Any]:
    if not isinstance(records, list):
        raise SelectionError("question source must be a list")
    current = [record for record in records if isinstance(record, dict)]
    counts: dict[str, int] = {"source_records": len(records)}
    current = [record for record in current if record.get("dataset") == "RGB" and record.get("language") == "en"]
    counts["english_rgb_records"] = len(current)
    current = [record for record in current if isinstance(record.get("question_id"), str) and bool(record["question_id"])]
    counts["stable_id_records"] = len(current)
    current = [record for record in current if isinstance(record.get("question"), str) and bool(record["question"].strip())]
    counts["nonempty_question_records"] = len(current)
    current = [record for record in current if record.get("reference") not in (None, "", [], {})]
    counts["reference_available_records"] = len(current)
    current = [record for record in current if record.get("artifact_space") == "rgbn"]
    counts["rgbn_compatible_records"] = len(current)
    current = [record for record in current if not any(record.get(key) is True for key in ("synthetic", "controlled_only", "quarantined", "malformed", "evidence_misidentified"))]
    counts["non_synthetic_noncontrolled_valid_records"] = len(current)
    reserved_exclusions = [record["question_id"] for record in current if record["question_id"] in reserved_ids]
    current = [record for record in current if record["question_id"] not in reserved_ids]
    counts["non_reserved_records"] = len(current)
    prior_exclusions = [record["question_id"] for record in current if record["question_id"] in prior_ids]
    candidates = [record for record in current if record["question_id"] not in prior_ids]
    counts["not_previously_executed_records"] = len(candidates)
    candidates.sort(key=lambda item: item["question_id"].encode("utf-8"))
    retained: list[dict[str, Any]] = []
    seen_text: set[str] = set()
    duplicate_count = 0
    for record in candidates:
        key = _normalized_question(record["question"])
        if key in seen_text:
            duplicate_count += 1
            continue
        seen_text.add(key)
        retained.append(record)
    counts["deduplicated_records"] = len(retained)
    if not retained:
        raise SelectionError("BLOCKED_NO_ELIGIBLE_RGB_QUESTION")
    ranked = []
    for record in retained:
        digest = hashlib.sha256(
            SELECTOR_ID.encode("utf-8") + b"\x00" + b"5801" + b"\x00" + record["question_id"].encode("utf-8")
        ).hexdigest()
        ranked.append((digest, record["question_id"], record))
    digest, _, selected = min(ranked)
    return {
        "selector_identity": SELECTOR_ID,
        "selector_seed": "5801",
        "selected": selected,
        "selected_count": 1,
        "selection_digest": digest,
        "eligible_ids": [item["question_id"] for item in retained],
        "candidate_count": len(retained),
        "reserved_exclusion_ids": sorted(reserved_exclusions),
        "prior_exclusion_ids": sorted(prior_exclusions),
        "duplicate_resolution_count": duplicate_count,
        "outcome_influenced_selection": False,
        "candidate_counts_after_rules": counts,
    }


def _find_forbidden(value: Any) -> set[str]:
    found: set[str] = set()
    if isinstance(value, dict):
        for key, child in value.items():
            if str(key).casefold() in FORBIDDEN_VISIBLE_KEYS:
                found.add(str(key).casefold())
            found.update(_find_forbidden(child))
    elif isinstance(value, list):
        for child in value:
            found.update(_find_forbidden(child))
    return found


def validate_evidence_package(package: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(package, dict) or _find_forbidden(package):
        raise EvidenceError("evidence leakage")
    run_id = package.get("run_id")
    if run_id not in RUN_SEEDS or package.get("retrieval_seed") != RUN_SEEDS[run_id]:
        raise EvidenceError("run/seed mismatch")
    expected = {
        "condition_id": "N", "artifact_space": "rgbn",
        "retrieval_configuration_id": RETRIEVAL_CONFIGURATION_ID,
        "index_identity_sha256": INDEX_IDENTITY,
        "candidate_count": 20,
    }
    if any(package.get(key) != value for key, value in expected.items()):
        raise EvidenceError("retrieval identity mismatch")
    candidates = package.get("candidate_passage_ids")
    passages = package.get("passages")
    if not isinstance(candidates, list) or len(candidates) != 20 or len(set(candidates)) != 20:
        raise EvidenceError("candidate shortage")
    if not isinstance(passages, list) or len(passages) != 5:
        raise EvidenceError("k mismatch")
    visible: dict[str, str] = {}
    audits = {"passage_ids": [], "document_ids": [], "source_ids": [], "retrieval_ranks": []}
    for index, passage in enumerate(passages, 1):
        if not isinstance(passage, dict) or _find_forbidden(passage):
            raise EvidenceError("invalid passage")
        for field in ("passage_id", "document_id", "source_id", "text"):
            if not isinstance(passage.get(field), str) or not passage[field]:
                raise EvidenceError("missing passage identity")
        rank = passage.get("retrieval_rank")
        if not isinstance(rank, int) or not 1 <= rank <= 20 or passage["passage_id"] not in candidates:
            raise EvidenceError("invalid retrieval rank")
        visible[f"E{index}"] = passage["text"]
        audits["passage_ids"].append(passage["passage_id"])
        audits["document_ids"].append(passage["document_id"])
        audits["source_ids"].append(passage["source_id"])
        audits["retrieval_ranks"].append(rank)
    if len(set(audits["passage_ids"])) != 5 or len(set(audits["retrieval_ranks"])) != 5:
        raise EvidenceError("duplicate selected evidence")
    return {"visible_evidence": visible, "hidden_audit": audits, "visible_evidence_sha256": canonical_sha256(visible)}


def build_request_plan(fields: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(fields, dict) or not fields:
        raise AuthorizationError("request fields required")
    plan = dict(fields)
    plan["request_plan_id"] = canonical_sha256(fields)
    return plan


def validate_transport_boundary(request: dict[str, Any], controls: dict[str, Any]) -> bool:
    mapping = {
        "request_plan_id": "request_plan_id", "manifest_id": "manifest_id",
        "reservation_id": "reservation_id", "authorization_id": "authorization_id",
    }
    if any(request.get(left) != controls.get(right) for left, right in mapping.items()):
        raise AuthorizationError("production boundary binding mismatch")
    return True


def build_evaluator_input(role: str, **values: Any) -> dict[str, Any]:
    if any(key in FORBIDDEN_VISIBLE_KEYS for key in values):
        raise AuthorizationError("evaluator leakage")
    if role == "answer_equivalence" and set(values) == {
        "answer_a_raw", "answer_a_normalized", "answer_b_raw", "answer_b_normalized"
    }:
        return dict(values)
    if role == "evidence_support" and set(values) == {"question", "answer", "evidence"}:
        evidence = values["evidence"]
        if not isinstance(evidence, dict) or list(evidence) != ["E1", "E2", "E3", "E4", "E5"]:
            raise AuthorizationError("exact own-run E1-E5 required")
        return dict(values)
    raise AuthorizationError("unsupported evaluator role or fields")


def retry_allowed(reason: str, attempt_no: int, *, total_attempts: int) -> bool:
    return reason in {"transport_failure", "schema_failure", "format_failure"} and attempt_no < 2 and total_attempts < 18


def whole_cluster_admission(cumulative: Decimal, outstanding: Decimal, proposed: Decimal) -> dict[str, str]:
    if proposed > Decimal("1.00"):
        raise BudgetError("cluster anomaly reservation exceeded")
    post = cumulative + outstanding + proposed
    if post > Decimal("20.00"):
        raise BudgetError("hard ceiling exceeded")
    return {"decision": "ADMITTED", "post_exposure_usd": str(post), "soft_warning": str(post >= Decimal("10.00")).lower()}


def settle_cost(*, input_tokens: int, cached_input_tokens: int, output_tokens: int, input_rate: Decimal, cached_rate: Decimal, output_rate: Decimal) -> Decimal:
    if not 0 <= cached_input_tokens <= input_tokens or min(input_tokens, output_tokens) < 0:
        raise BudgetError("invalid token usage")
    million = Decimal("1000000")
    return ((Decimal(input_tokens - cached_input_tokens) * input_rate) + (Decimal(cached_input_tokens) * cached_rate) + (Decimal(output_tokens) * output_rate)) / million


_MONTHS = {"january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6, "july": 7, "august": 8, "september": 9, "october": 10, "november": 11, "december": 12}


def normalize_answer(value: str) -> str:
    text = " ".join(str(value).strip().casefold().split())
    match = re.fullmatch(r"([a-z]+)\s+(\d{1,2}),?\s+(\d{4})", text)
    if match and match.group(1) in _MONTHS:
        return f"{int(match.group(3)):04d}-{_MONTHS[match.group(1)]:02d}-{int(match.group(2)):02d}"
    text = text.replace(",", "")
    text = re.sub(r"[^\w\s-]", "", text, flags=re.UNICODE)
    words = [word for word in text.split() if word not in {"a", "an", "the"}]
    return " ".join(words)


def answer_classes(answers: list[str], pair_relations: dict[tuple[str, str], str] | None = None) -> dict[str, Any]:
    if len(answers) != 3:
        raise ValueError("exactly three answers required")
    if pair_relations and "uncertain" in pair_relations.values():
        return {"majority_status": "UNRESOLVED_EQUIVALENCE", "classes": [], "majority_answer": None}
    classes: dict[str, list[int]] = {}
    for index, answer in enumerate(answers, 1):
        classes.setdefault(normalize_answer(answer), []).append(index)
    sizes = sorted((len(members), answer) for answer, members in classes.items())
    maximum, majority = sizes[-1]
    status = "UNANIMOUS_3_OF_3" if maximum == 3 else "MAJORITY_2_OF_3" if maximum == 2 else "NO_MAJORITY"
    return {"majority_status": status, "classes": [{"normalized_answer": key, "run_slots": value} for key, value in sorted(classes.items())], "majority_answer": majority if maximum >= 2 else None}


def compute_overlap(runs: list[dict[str, Any]]) -> dict[str, Any]:
    if len(runs) != 3:
        raise ValueError("exactly three runs required")
    result: dict[str, Any] = {}
    for level, field in (("passage", "passage_ids"), ("document", "document_ids"), ("source", "source_ids")):
        sets = [set(run[field]) for run in runs]
        pairs = []
        values = []
        for (left_index, left), (right_index, right) in combinations(enumerate(sets), 2):
            intersection = left & right
            union = left | right
            jaccard = Decimal(len(intersection)) / Decimal(len(union)) if union else Decimal(1)
            values.append(jaccard)
            pairs.append({"left_run_id": runs[left_index]["run_id"], "right_run_id": runs[right_index]["run_id"], "intersection_count": len(intersection), "union_count": len(union), "jaccard": str(jaccard)})
        result[level] = {"pairs": pairs, "mean_pairwise_jaccard": str(sum(values) / Decimal(3)), "all_three_shared_count": len(sets[0] & sets[1] & sets[2])}
    return result


def manual_review_route(reasons: list[str], *, human_review_occurred: bool, seconds: int | None = None) -> dict[str, Any]:
    required = bool(reasons)
    if human_review_occurred and (seconds is None or seconds < 0):
        raise ValueError("actual review seconds required")
    return {"manual_review_required": required, "reasons": list(reasons), "manual_review_status": "COMPLETE" if human_review_occurred else "PENDING" if required else "NOT_REQUIRED", "manual_review_seconds": seconds if human_review_occurred else None}


class SingleClusterGuard:
    def __init__(self) -> None:
        self._claimed: str | None = None

    def claim(self, cluster_id: str) -> None:
        if self._claimed is None:
            self._claimed = cluster_id
        elif self._claimed != cluster_id:
            raise AuthorizationError("second empirical cluster prohibited")
