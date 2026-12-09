"""Frozen generator request construction and a deny-default dispatch boundary."""

from __future__ import annotations

import hashlib
import json
import copy
import re
from typing import Any

from natural_rgb_frozen_builder_adapter import build_natural_payload, load_frozen_artifacts, load_frozen_semantics
from natural_rgb_logging_adapter import validate_dry_run_record
from natural_rgb_runner import ACCEPTED_IDENTITIES


MODEL = "gpt-4.1-mini-2025-04-14"
ENDPOINT = "POST /v1/chat/completions"
PROFILE_ID = "natural_rgb_measurement_pre_pilot_v1"
PROMPT_HASH = "cc95ea29f34a131720fe150da78e9349c049cbb7262568d33585b2ce6d72ce4b"
SCHEMA_HASH = "e705d26f68056fb6a4c011374de958f53e156ee2350d4bc46bb0af050898964f"
EXPECTED_RUNS = [("run_1", 101), ("run_2", 202), ("run_3", 303)]
EVIDENCE_HANDLES = ["E1", "E2", "E3", "E4", "E5"]
REQUIRED_RUN_LOG_FIELDS = {
    "run_id",
    "legacy_agent_id",
    "legacy_agent_id_compatibility",
    "retrieval_seed",
    "evidence_package_id",
    "evidence_package_record_id",
    "generator_evidence",
    "hidden_audit",
    "dispatch_authorized",
    "empirical_execution",
    "api_attempt_count",
    "actual_cost_usd",
    "record_class",
}
FORBIDDEN_MOCK_RESPONSE_KEYS = {
    "provider_request_id",
    "provider_id",
    "usage",
    "token_usage",
    "latency",
    "latency_ms",
    "cost",
    "cost_usd",
}


class DispatchValidationError(ValueError):
    """Raised when a request plan violates a frozen boundary."""


class DispatchAuthorizationError(RuntimeError):
    """Raised before any production-capable transport can be invoked."""


def _canonical_bytes(value: Any) -> bytes:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def _sha256(value: Any) -> str:
    return hashlib.sha256(_canonical_bytes(value)).hexdigest()


def compute_request_plan_id(request: dict) -> str:
    """Bind every request field except the digest itself, including body and audit/logs."""
    return _sha256({key: value for key, value in request.items() if key != "request_plan_id"})


def _validate_artifacts(frozen_artifacts: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    if not isinstance(frozen_artifacts, dict):
        raise DispatchValidationError("frozen_artifacts must be an object")
    prompt = frozen_artifacts.get("prompt")
    schema = frozen_artifacts.get("schema")
    if not isinstance(prompt, dict) or not isinstance(schema, dict):
        raise DispatchValidationError("frozen prompt and schema objects are required")
    if prompt.get("artifact_id") != "cp0_13_generator_prompt_v1":
        raise DispatchValidationError("generator prompt identity mismatch")
    if schema.get("artifact_id") != "cp0_13_generator_output_schema_v1":
        raise DispatchValidationError("generator schema identity mismatch")
    if frozen_artifacts.get("prompt_sha256") != PROMPT_HASH or _sha256(prompt) != PROMPT_HASH:
        raise DispatchValidationError("generator prompt hash mismatch")
    if frozen_artifacts.get("schema_sha256") != SCHEMA_HASH or _sha256(schema) != SCHEMA_HASH:
        raise DispatchValidationError("generator schema hash mismatch")
    if prompt.get("visible_evidence_handles") != EVIDENCE_HANDLES:
        raise DispatchValidationError("frozen prompt evidence handles mismatch")
    return prompt, schema


def _validate_plan(cluster_plan: Any) -> list[dict[str, Any]]:
    if not isinstance(cluster_plan, dict):
        raise DispatchValidationError("cluster plan must be an object")
    expected_header = {
        "status": "DRY_RUN_PLAN_ONLY",
        "profile_id": PROFILE_ID,
        "dataset": "RGB",
        "condition_id": "N",
        "record_class": "NON_EMPIRICAL_TEST_ONLY",
        "empirical_execution": False,
        "formal_cluster_complete": False,
        "question_selection_count": 0,
    }
    for key, value in expected_header.items():
        if cluster_plan.get(key) != value:
            raise DispatchValidationError(f"cluster plan mismatch: {key}")
    if any(
        key in cluster_plan
        for key in (
            "inactive_route",
            "controlled_route",
            "hotpotqa_route",
            "contradiction_route",
            "detector_route",
            "baseline_route",
        )
    ):
        raise DispatchValidationError("inactive route metadata is prohibited")
    question_id = cluster_plan.get("question_id")
    question = cluster_plan.get("question")
    if not isinstance(question_id, str) or not question_id:
        raise DispatchValidationError("question_id is required")
    if not isinstance(question, str) or not question.strip():
        raise DispatchValidationError("question text is required")
    runs = cluster_plan.get("runs")
    if not isinstance(runs, list) or len(runs) != 3:
        raise DispatchValidationError("exactly three run plans are required")
    seen_runs: set[str] = set()
    seen_packages: set[str] = set()
    seen_package_records: set[str] = set()
    for index, run in enumerate(runs):
        if not isinstance(run, dict):
            raise DispatchValidationError("run plan must be an object")
        missing = sorted(REQUIRED_RUN_LOG_FIELDS - set(run))
        if missing:
            raise DispatchValidationError(f"run plan missing log fields: {missing}")
        try:
            validate_dry_run_record(run)
        except ValueError as error:
            raise DispatchValidationError(str(error)) from error
        if run["question_id"] != question_id:
            raise DispatchValidationError("run/question linkage mismatch")
        expected_run, expected_seed = EXPECTED_RUNS[index]
        if run.get("run_id") != expected_run or run.get("retrieval_seed") != expected_seed:
            raise DispatchValidationError("run order or retrieval seed mismatch")
        if run["run_id"] in seen_runs:
            raise DispatchValidationError("duplicate run_id")
        if run["evidence_package_id"] in seen_packages:
            raise DispatchValidationError("duplicate evidence package identity")
        if run["evidence_package_record_id"] in seen_package_records:
            raise DispatchValidationError("reused evidence package record identity")
        seen_runs.add(run["run_id"])
        seen_packages.add(run["evidence_package_id"])
        seen_package_records.add(run["evidence_package_record_id"])
        evidence = run.get("generator_evidence")
        if not isinstance(evidence, dict) or list(evidence) != EVIDENCE_HANDLES:
            raise DispatchValidationError("generator evidence handles must be exactly E1-E5")
        if not all(isinstance(value, str) and value.strip() for value in evidence.values()):
            raise DispatchValidationError("generator evidence text must be nonempty")
        if (
            run.get("dispatch_authorized") is not False
            or run.get("empirical_execution") is not False
            or run.get("api_attempt_count") != 0
            or run.get("actual_cost_usd") != "0"
            or run.get("record_class") != "NON_EMPIRICAL_TEST_ONLY"
        ):
            raise DispatchValidationError("run log fields are not dry-run safe")
    return runs


def _validate_visibility(body: dict[str, Any], run: dict[str, Any]) -> None:
    visible = "\n".join(message["content"] for message in body["messages"])
    hidden_audit = run.get("hidden_audit")
    if not isinstance(hidden_audit, dict):
        raise DispatchValidationError("hidden audit metadata is required")
    hidden_values = [
        run["evidence_package_id"],
        run["evidence_package_record_id"],
        *hidden_audit.get("passage_ids", []),
        *hidden_audit.get("document_ids", []),
        *hidden_audit.get("source_ids", []),
    ]
    if any(isinstance(value, str) and value and value in visible for value in hidden_values):
        raise DispatchValidationError("authoritative evidence identity leaked to generator")


def build_generator_requests(
    cluster_plan: dict,
    frozen_artifacts: dict,
) -> list[dict]:
    """Build exactly three frozen requests without reaching any transport."""

    runs = _validate_plan(cluster_plan)
    prompt, schema = _validate_artifacts(frozen_artifacts)
    requests: list[dict[str, Any]] = []
    for run in runs:
        frozen = build_natural_payload(
            run_id=run["run_id"], seed=run["retrieval_seed"],
            prompt=prompt, schema=schema,
            question=cluster_plan["question"],
            evidence=run["generator_evidence"],
        )
        body = frozen["request_body"]
        _validate_visibility(body, run)
        request_id = f"generator:{cluster_plan['question_id']}:{run['run_id']}"
        request = {
                **copy.deepcopy(run),
                "profile_id": PROFILE_ID,
                "question_id": cluster_plan["question_id"],
                "question": cluster_plan["question"],
                "condition_id": "N",
                "run_id": run["run_id"],
                "legacy_agent_id": run["legacy_agent_id"],
                "legacy_agent_id_compatibility": run["legacy_agent_id_compatibility"],
                "retrieval_seed": run["retrieval_seed"],
                "evidence_package_id": run["evidence_package_id"],
                "evidence_package_record_id": run["evidence_package_record_id"],
                "request_id": request_id,
                "endpoint": ENDPOINT,
                "prompt_sha256": PROMPT_HASH,
                "schema_sha256": SCHEMA_HASH,
                "request_body": body,
                "controlled_only_fields": cluster_plan["controlled_only_fields"],
                "dispatch_authorized": False,
                "empirical_execution": False,
                "api_attempt_count": 0,
                "actual_cost_usd": "0",
                "record_class": "NON_EMPIRICAL_TEST_ONLY",
                "question_selection_count": 0,
                "formal_cluster_complete": False,
            }
        request["request_plan_id"] = compute_request_plan_id(request)
        requests.append(request)
    _validate_requests(requests)
    return requests


def _validate_requests(requests: Any) -> list[dict[str, Any]]:
    """The single final validator used by construction, mock, denial and receipts."""
    try:
        return _validate_request_batch(requests)
    except DispatchValidationError:
        raise
    except (KeyError, TypeError, ValueError, AttributeError) as error:
        raise DispatchValidationError("invalid request structure or frozen identity: " + str(error)) from error


def _validate_request_batch(requests: Any) -> list[dict[str, Any]]:
    if not isinstance(requests, list) or len(requests) != 3:
        raise DispatchValidationError("exactly three generator requests are required")
    request_ids: set[str] = set()
    package_ids: set[str] = set()
    package_records: set[str] = set()
    question_ids: set[str] = set()
    questions: set[str] = set()
    for index, request in enumerate(requests):
        if not isinstance(request, dict):
            raise DispatchValidationError("request must be an object")
        validate_dry_run_record(request)
        expected_run, expected_seed = EXPECTED_RUNS[index]
        if request.get("run_id") != expected_run or type(request.get("retrieval_seed")) is not int or request["retrieval_seed"] != expected_seed:
            raise DispatchValidationError("request run/seed mismatch")
        request_id = request.get("request_id")
        if request_id != f"generator:{request['question_id']}:{expected_run}" or request_id in request_ids:
            raise DispatchValidationError("duplicate or missing request_id")
        package_id = request["evidence_package_id"]
        if package_id in package_ids:
            raise DispatchValidationError("reused package identity")
        package_ids.add(package_id)
        package_record = request.get("evidence_package_record_id")
        if not isinstance(package_record, str) or not package_record or package_record in package_records:
            raise DispatchValidationError("reused or missing package record identity")
        request_ids.add(request_id)
        package_records.add(package_record)
        question_ids.add(request["question_id"])
        question = request.get("question")
        if not isinstance(question, str) or not question.strip():
            raise DispatchValidationError("question text missing")
        questions.add(question)
        if (
            request.get("profile_id") != PROFILE_ID
            or request.get("condition_id") != "N"
            or request.get("endpoint") != ENDPOINT
            or request.get("prompt_sha256") != PROMPT_HASH
            or request.get("schema_sha256") != SCHEMA_HASH
            or request.get("dispatch_authorized") is not False
            or request.get("empirical_execution") is not False
            or request.get("api_attempt_count") != 0
            or request.get("actual_cost_usd") != "0"
            or request.get("record_class") != "NON_EMPIRICAL_TEST_ONLY"
        ):
            raise DispatchValidationError("request dry-run identity mismatch")
        if type(request.get("question_selection_count")) is not int or request["question_selection_count"] != 0 or request.get("formal_cluster_complete") is not False:
            raise DispatchValidationError("request is not a non-empirical plan")
        expected_na = {"status": "NOT_APPLICABLE", "value": None, "reason_code": "OUTSIDE_NATURAL_RGB_SCOPE", "active_profile": PROFILE_ID}
        if request.get("controlled_only_fields") != expected_na:
            raise DispatchValidationError("inactive condition metadata mismatch")
        _validate_request_evidence(request)
        _validate_frozen_body(request)
        _validate_visibility(request["request_body"], request)
        plan_id = request.get("request_plan_id")
        if not isinstance(plan_id, str) or re.fullmatch(r"[0-9a-f]{64}", plan_id) is None:
            raise DispatchValidationError("missing or malformed request_plan_id")
        if plan_id != compute_request_plan_id(request):
            raise DispatchValidationError("request_plan_id recomputation mismatch")
    if len(question_ids) != 1 or len(questions) != 1:
        raise DispatchValidationError("requests must belong to one question")
    return requests


def _validate_request_evidence(request: dict) -> None:
    evidence = request.get("generator_evidence")
    if not isinstance(evidence, dict) or list(evidence) != EVIDENCE_HANDLES:
        raise DispatchValidationError("exact E1-E5 evidence required")
    if not all(isinstance(text, str) and text.strip() for text in evidence.values()):
        raise DispatchValidationError("nonempty visible evidence required")
    audit = request.get("hidden_audit")
    if not isinstance(audit, dict):
        raise DispatchValidationError("hidden evidence audit missing")
    for field in ("passage_ids", "document_ids", "source_ids"):
        values = audit.get(field)
        if not isinstance(values, list) or len(values) != 5 or not all(isinstance(value, str) and value for value in values):
            raise DispatchValidationError("invalid hidden evidence identities")
    if len(set(audit["passage_ids"])) != 5:
        raise DispatchValidationError("duplicate selected passage identity")
    ranks = audit.get("retrieval_ranks")
    if not isinstance(ranks, list) or len(ranks) != 5 or not all(type(rank) is int and 1 <= rank <= 20 for rank in ranks) or len(set(ranks)) != 5:
        raise DispatchValidationError("invalid hidden retrieval ranks")
    if audit.get("retrieval_configuration_id") != ACCEPTED_IDENTITIES["retrieval_configuration_id"] or audit.get("index_identity_sha256") != ACCEPTED_IDENTITIES["rgbn_index_identity_sha256"]:
        raise DispatchValidationError("request retrieval/index identity mismatch")
    if audit.get("visible_evidence_sha256") != _sha256(evidence):
        raise DispatchValidationError("visible evidence hash mismatch")
    if audit.get("passage_text_sha256") != [hashlib.sha256(text.encode("utf-8")).hexdigest() for text in evidence.values()]:
        raise DispatchValidationError("passage text hash mismatch")


def _validate_frozen_body(request: dict) -> None:
    """Validate the accepted builder's exact wire representation, not a second builder."""
    body = request.get("request_body")
    if not isinstance(body, dict) or set(body) != {"model", "messages", "temperature", "top_p", "max_completion_tokens", "n", "stream", "store", "response_format"}:
        raise DispatchValidationError("frozen request body field set mismatch")
    artifacts = load_frozen_artifacts()
    semantic = load_frozen_semantics()
    decoding = semantic["generator_decoding"]
    generator = semantic["generator"]
    values = {"model": generator["model"], "temperature": decoding["temperature"], "top_p": decoding["top_p"], "max_completion_tokens": decoding["max_completion_tokens"], "n": generator["n"], "stream": generator["stream"], "store": generator["store"]}
    for field, expected in values.items():
        if type(body[field]) is not type(expected) or body[field] != expected:
            raise DispatchValidationError("frozen decoding mismatch: " + field)
    # The accepted builder omits penalties/logprobs/unset options. Preserve that
    # exact representation; any addition (even a default-valued one) is rejected.
    if decoding["frequency_penalty"] != 0.0 or decoding["presence_penalty"] != 0.0 or decoding["logprobs"] is not False:
        raise DispatchValidationError("frozen default decoding identity mismatch")
    if _canonical_bytes(body["response_format"]) != _canonical_bytes(artifacts["schema"]["structured_output"]):
        raise DispatchValidationError("frozen structured output schema mismatch")
    prompt = artifacts["prompt"]
    expected_messages = [
        {"role": "system", "content": prompt["system_prompt"]},
        {"role": "user", "content": prompt["user_template"].format(question=request["question"], **request["generator_evidence"])},
    ]
    if body["messages"] != expected_messages:
        raise DispatchValidationError("frozen prompt/messages mismatch")


def dispatch_requests(
    requests: list[dict],
    transport: object,
    *,
    dispatch_authorized: bool = False,
) -> list[dict]:
    """Fail closed for every production dispatch state in revision r001."""

    _validate_requests(requests)
    if dispatch_authorized is False:
        raise DispatchAuthorizationError("PROVIDER_DISPATCH_DENIED_BY_DEFAULT")
    raise DispatchAuthorizationError("PROVIDER_DISPATCH_NOT_AUTHORIZED_IN_R001")


def _find_forbidden_response_keys(value: Any) -> set[str]:
    found: set[str] = set()
    if isinstance(value, dict):
        for key, child in value.items():
            lowered = str(key).lower()
            if lowered in FORBIDDEN_MOCK_RESPONSE_KEYS:
                found.add(lowered)
            found.update(_find_forbidden_response_keys(child))
    elif isinstance(value, list):
        for child in value:
            found.update(_find_forbidden_response_keys(child))
    return found


def dispatch_mock_requests_for_test(
    requests: list[dict],
    mock_transport: object,
) -> list[dict]:
    """Invoke only an explicitly marked in-memory test transport."""

    validated = copy.deepcopy(_validate_requests(requests))
    if getattr(mock_transport, "is_non_empirical_test_transport", False) is not True:
        raise DispatchAuthorizationError("MOCK_TRANSPORT_MARKER_REQUIRED")
    if not callable(mock_transport):
        raise DispatchAuthorizationError("MOCK_TRANSPORT_MUST_BE_CALLABLE")
    results: list[dict[str, Any]] = []
    for request in validated:
        _validate_requests(validated)
        mock_result = mock_transport(request)
        if not isinstance(mock_result, dict):
            raise DispatchValidationError("mock transport must return an object")
        if _find_forbidden_response_keys(mock_result):
            raise DispatchValidationError("mock result resembles real provider/cost telemetry")
        if set(mock_result) != {"raw_response", "parsed_output", "retry_metadata"}:
            raise DispatchValidationError("mock result must preserve raw/parsed/retry separation")
        if not isinstance(mock_result["retry_metadata"], dict):
            raise DispatchValidationError("mock retry metadata must be an object")
        results.append(
            {
                "request_id": request["request_id"],
                "run_id": request["run_id"],
                "raw_response": mock_result["raw_response"],
                "parsed_output": mock_result["parsed_output"],
                "retry_metadata": mock_result["retry_metadata"],
                "record_class": "NON_EMPIRICAL_TEST_ONLY",
                "empirical_execution": False,
                "formal_cluster_complete": False,
                "api_attempt_count": 0,
                "actual_cost_usd": "0",
            }
        )
    return results


def build_zero_dispatch_receipt(
    requests: list[dict],
    transport_call_count: int,
) -> dict:
    """Build a machine-readable receipt only when runtime transport calls equal zero."""

    validated = _validate_requests(requests)
    if transport_call_count != 0:
        raise DispatchValidationError("zero-dispatch receipt requires zero transport calls")
    return {
        "schema": "natural_rgb_zero_dispatch_receipt_v1",
        "status": "ZERO_DISPATCH_CONFIRMED",
        "profile_id": PROFILE_ID,
        "planned_request_count": len(validated),
        "dispatch_authorized": False,
        "empirical_execution": False,
        "api_call_count": 0,
        "network_call_count": 0,
        "actual_cost_usd": "0",
        "record_class": "NON_EMPIRICAL_TEST_ONLY",
    }
