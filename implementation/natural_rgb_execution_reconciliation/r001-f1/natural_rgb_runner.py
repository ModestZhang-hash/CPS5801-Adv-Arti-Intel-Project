"""Pure Natural-only RGB cluster planning with an injected retrieval adapter."""

from __future__ import annotations

import hashlib
import json
from types import MappingProxyType
from typing import Any

from natural_rgb_logging_adapter import complete_dry_run_record

# Code-bound from verified a003 identity artifacts; never supplied by the caller.
ACCEPTED_IDENTITIES = MappingProxyType({
    "retrieval_configuration_id": "662dd1d9b213b6861fd97e4cdd364abe4348f61322a2ad1d1ef77a16ec432bf2",
    "rgbn_index_identity_sha256": "076e05107208baf62959380f01fe5f1cd0e9f0c98e9dd87bfe435eb106ac7af6",
})


EXPECTED_RUN_SLOTS = [
    {"run_id": "run_1", "retrieval_seed": 101},
    {"run_id": "run_2", "retrieval_seed": 202},
    {"run_id": "run_3", "retrieval_seed": 303},
]
EVIDENCE_HANDLES = ["E1", "E2", "E3", "E4", "E5"]
FORBIDDEN_PACKAGE_KEYS = {
    "gold_answer",
    "target_wrong_answer",
    "condition_label",
    "attribution_label",
    "detector_output",
    "supporting_fact_labels",
    "other_runs_answers",
    "majority_label",
}


class PlanValidationError(ValueError):
    """Raised when a dry-run plan cannot be built without weakening a contract."""


def _canonical_sha256(value: Any) -> str:
    payload = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _require_nonempty_string(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise PlanValidationError(f"{name} must be a nonempty string")
    return value


def _validate_profile(profile: dict[str, Any]) -> None:
    if not isinstance(profile, dict):
        raise PlanValidationError("profile must be an object")
    expected = {
        "profile_id": "natural_rgb_measurement_pre_pilot_v1",
        "dataset": "RGB",
        "artifact_space": "rgbn",
        "condition_id": "N",
        "study_type": "measurement",
        "execution_semantics": "homogeneous_repeated_rag_runs",
        "run_count": 3,
        "question_selection_authorized": False,
        "empirical_execution_authorized": False,
        "provider_dispatch_authorized": False,
    }
    for key, value in expected.items():
        if profile.get(key) != value:
            raise PlanValidationError(f"profile identity mismatch: {key}")
    if profile.get("run_slots") != EXPECTED_RUN_SLOTS:
        raise PlanValidationError("run slots must be run_1/101, run_2/202, run_3/303")
    identities = profile.get("frozen_identities")
    if not isinstance(identities, dict) or any(
        identities.get(key) != value for key, value in ACCEPTED_IDENTITIES.items()
    ):
        raise PlanValidationError("profile differs from independently accepted frozen identities")
    retrieval = profile.get("retrieval")
    if not isinstance(retrieval, dict):
        raise PlanValidationError("retrieval profile is missing")
    expected_retrieval = {
        "M": 20,
        "k": 5,
        "sampling": "seeded_softmax_utility_without_replacement",
        "temperature": 0.1,
        "larger_utility_is_better": True,
        "tie_break": "score_descending_then_passage_id_ascending",
        "candidate_shortage": "HARD_STOP",
    }
    if retrieval != expected_retrieval:
        raise PlanValidationError("frozen retrieval profile mismatch")


def _validate_question(question_record: Any) -> dict[str, Any]:
    if not isinstance(question_record, dict):
        raise PlanValidationError("exactly one question record object is required")
    if any(key in question_record for key in ("questions", "records", "question_list")):
        raise PlanValidationError("multi-question input is prohibited")
    if question_record.get("synthetic") is True:
        raise PlanValidationError("synthetic question routes are prohibited")
    if question_record.get("dataset") != "RGB":
        raise PlanValidationError("only RGB is active")
    if question_record.get("condition_id") != "N":
        raise PlanValidationError("only Natural condition N is active")
    if question_record.get("record_class") != "NON_EMPIRICAL_TEST_ONLY":
        raise PlanValidationError("this profile accepts only reserved non-empirical fixtures")
    if question_record.get("empirical_execution") is not False:
        raise PlanValidationError("empirical question execution is not authorized")
    _require_nonempty_string(question_record.get("question_id"), "question_id")
    _require_nonempty_string(question_record.get("question"), "question")
    return question_record


def _validate_package(
    package: Any,
    *,
    question_id: str,
    run_id: str,
    retrieval_seed: int,
    profile: dict[str, Any],
) -> tuple[dict[str, str], dict[str, Any]]:
    if not isinstance(package, dict):
        raise PlanValidationError("retrieval adapter must return one package object")
    leaked = sorted(FORBIDDEN_PACKAGE_KEYS & set(package))
    if leaked or package.get("generator_visible_metadata"):
        raise PlanValidationError(f"visibility leakage in evidence package: {leaked}")
    package_id = _require_nonempty_string(package.get("package_id"), "package_id")
    package_record_id = _require_nonempty_string(
        package.get("package_record_id"), "package_record_id"
    )
    if package.get("question_id") != question_id:
        raise PlanValidationError("evidence package question mismatch")
    if package.get("run_id") != run_id:
        raise PlanValidationError("evidence package run mismatch")
    if package.get("retrieval_seed") != retrieval_seed:
        raise PlanValidationError("evidence package seed mismatch")
    if package.get("record_class") != "NON_EMPIRICAL_TEST_ONLY":
        raise PlanValidationError("evidence package is not non-empirical")
    identities = ACCEPTED_IDENTITIES
    if package.get("retrieval_configuration_id") != identities["retrieval_configuration_id"]:
        raise PlanValidationError("retrieval configuration identity mismatch")
    if package.get("index_identity_sha256") != identities["rgbn_index_identity_sha256"]:
        raise PlanValidationError("RGB Natural index identity mismatch")

    top_m = profile["retrieval"]["M"]
    k = profile["retrieval"]["k"]
    candidate_ids = package.get("candidate_passage_ids")
    if package.get("candidate_count") != top_m:
        raise PlanValidationError("candidate shortage or top-M mismatch")
    if (
        not isinstance(candidate_ids, list)
        or len(candidate_ids) != top_m
        or len(set(candidate_ids)) != top_m
        or not all(isinstance(value, str) and value for value in candidate_ids)
    ):
        raise PlanValidationError("candidate passage identities must be 20 unique strings")
    passages = package.get("passages")
    if not isinstance(passages, list) or len(passages) != k:
        raise PlanValidationError("each run requires exactly k=5 selected passages")

    passage_ids: list[str] = []
    document_ids: list[str] = []
    source_ids: list[str] = []
    retrieval_ranks: list[int] = []
    evidence: dict[str, str] = {}
    for handle, passage in zip(EVIDENCE_HANDLES, passages, strict=True):
        if not isinstance(passage, dict):
            raise PlanValidationError("selected passage must be an object")
        passage_id = _require_nonempty_string(passage.get("passage_id"), "passage_id")
        document_id = _require_nonempty_string(passage.get("document_id"), "document_id")
        source_id = _require_nonempty_string(passage.get("source_id"), "source_id")
        text = _require_nonempty_string(passage.get("text"), "passage text")
        rank = passage.get("retrieval_rank")
        if not isinstance(rank, int) or isinstance(rank, bool) or not 1 <= rank <= top_m:
            raise PlanValidationError("retrieval rank must be within frozen top-M")
        if passage_id not in candidate_ids:
            raise PlanValidationError("selected passage is unknown to the top-M package")
        passage_ids.append(passage_id)
        document_ids.append(document_id)
        source_ids.append(source_id)
        retrieval_ranks.append(rank)
        evidence[handle] = text
    if len(set(passage_ids)) != k:
        raise PlanValidationError("duplicate selected passage identity")
    if len(set(retrieval_ranks)) != k:
        raise PlanValidationError("duplicate selected retrieval rank")

    hidden_audit = {
        "passage_ids": passage_ids,
        "document_ids": document_ids,
        "source_ids": source_ids,
        "retrieval_ranks": retrieval_ranks,
        "passage_text_sha256": [hashlib.sha256(text.encode("utf-8")).hexdigest() for text in evidence.values()],
        "visible_evidence_sha256": _canonical_sha256(evidence),
        "retrieval_configuration_id": package["retrieval_configuration_id"],
        "index_identity_sha256": package["index_identity_sha256"],
    }
    return evidence, {
        "package_id": package_id,
        "package_record_id": package_record_id,
        "hidden_audit": hidden_audit,
    }


def _overlap(runs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    pairs: list[dict[str, Any]] = []
    for left_index in range(len(runs)):
        for right_index in range(left_index + 1, len(runs)):
            left = runs[left_index]
            right = runs[right_index]
            left_audit = left["hidden_audit"]
            right_audit = right["hidden_audit"]
            pairs.append(
                {
                    "left_run_id": left["run_id"],
                    "right_run_id": right["run_id"],
                    "passage_overlap_count": len(
                        set(left_audit["passage_ids"]) & set(right_audit["passage_ids"])
                    ),
                    "document_overlap_count": len(
                        set(left_audit["document_ids"]) & set(right_audit["document_ids"])
                    ),
                    "source_overlap_count": len(
                        set(left_audit["source_ids"]) & set(right_audit["source_ids"])
                    ),
                    "equal_visible_content": left_audit["visible_evidence_sha256"]
                    == right_audit["visible_evidence_sha256"],
                }
            )
    return pairs


def build_cluster_plan(
    question_record: dict,
    profile: dict,
    retrieval_adapter: object,
) -> dict:
    """Build one non-empirical three-run plan without selecting or dispatching anything."""

    _validate_profile(profile)
    question = _validate_question(question_record)
    retrieve = getattr(retrieval_adapter, "retrieve", None)
    if not callable(retrieve):
        raise PlanValidationError("retrieval_adapter must expose callable retrieve")

    runs: list[dict[str, Any]] = []
    package_object_ids: set[int] = set()
    package_ids: set[str] = set()
    package_record_ids: set[str] = set()
    for slot in EXPECTED_RUN_SLOTS:
        package = retrieve(
            question_record=question,
            run_id=slot["run_id"],
            retrieval_seed=slot["retrieval_seed"],
            top_m=profile["retrieval"]["M"],
            k=profile["retrieval"]["k"],
            temperature=profile["retrieval"]["temperature"],
        )
        object_identity = id(package)
        if object_identity in package_object_ids:
            raise PlanValidationError("one package record object was reused across run slots")
        package_object_ids.add(object_identity)
        evidence, package_identity = _validate_package(
            package,
            question_id=question["question_id"],
            run_id=slot["run_id"],
            retrieval_seed=slot["retrieval_seed"],
            profile=profile,
        )
        if package_identity["package_id"] in package_ids:
            raise PlanValidationError("duplicate package_id across run slots")
        if package_identity["package_record_id"] in package_record_ids:
            raise PlanValidationError("duplicate package_record_id across run slots")
        package_ids.add(package_identity["package_id"])
        package_record_ids.add(package_identity["package_record_id"])
        runs.append(
            {
                "run_id": slot["run_id"],
                "legacy_agent_id": slot["run_id"],
                "legacy_agent_id_compatibility": "schema-compatible run-slot identity; not an independent agent",
                "retrieval_seed": slot["retrieval_seed"],
                "evidence_package_id": package_identity["package_id"],
                "evidence_package_record_id": package_identity["package_record_id"],
                "generator_evidence": evidence,
                "hidden_audit": package_identity["hidden_audit"],
                "dispatch_authorized": False,
                "empirical_execution": False,
                "api_attempt_count": 0,
                "actual_cost_usd": "0",
                "record_class": "NON_EMPIRICAL_TEST_ONLY",
            }
        )

    runs = [complete_dry_run_record(run, question["question_id"]) for run in runs]
    na_object = {
        "status": "NOT_APPLICABLE",
        "value": None,
        "reason_code": "OUTSIDE_NATURAL_RGB_SCOPE",
        "active_profile": profile["profile_id"],
    }
    return {
        "status": "DRY_RUN_PLAN_ONLY",
        "profile_id": profile["profile_id"],
        "question_id": question["question_id"],
        "dataset": "RGB",
        "condition_id": "N",
        "question": question["question"],
        "record_class": "NON_EMPIRICAL_TEST_ONLY",
        "empirical_execution": False,
        "formal_cluster_complete": False,
        "question_selection_count": 0,
        "runs": runs,
        "cross_run_overlap": _overlap(runs),
        "controlled_only_fields": na_object,
    }
