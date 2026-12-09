"""Frozen generator request construction and a deny-default dispatch boundary."""

from __future__ import annotations

import hashlib
import json
from typing import Any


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


def _request_body(
    prompt: dict[str, Any],
    schema: dict[str, Any],
    *,
    question: str,
    evidence: dict[str, str],
) -> dict[str, Any]:
    try:
        user_content = str(prompt["user_template"]).format(question=question, **evidence)
        system_content = str(prompt["system_prompt"])
        response_format = schema["structured_output"]
    except (KeyError, ValueError) as error:
        raise DispatchValidationError("frozen prompt/schema is not constructible") from error
    return {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": system_content},
            {"role": "user", "content": user_content},
        ],
        "temperature": 0.2,
        "top_p": 1.0,
        "max_completion_tokens": 200,
        "n": 1,
        "frequency_penalty": 0.0,
        "presence_penalty": 0.0,
        "response_format": response_format,
        "store": False,
        "stream": False,
    }


def _validate_visibility(body: dict[str, Any], run: dict[str, Any]) -> None:
    visible = json.dumps(body["messages"], ensure_ascii=False)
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
        body = _request_body(
            prompt,
            schema,
            question=cluster_plan["question"],
            evidence=run["generator_evidence"],
        )
        _validate_visibility(body, run)
        request_id = f"generator:{cluster_plan['question_id']}:{run['run_id']}"
        request_plan_id = _sha256(
            {
                "profile_id": PROFILE_ID,
                "request_id": request_id,
                "evidence_package_record_id": run["evidence_package_record_id"],
                "request_body": body,
            }
        )
        requests.append(
            {
                "profile_id": PROFILE_ID,
                "question_id": cluster_plan["question_id"],
                "condition_id": "N",
                "run_id": run["run_id"],
                "legacy_agent_id": run["legacy_agent_id"],
                "legacy_agent_id_compatibility": run["legacy_agent_id_compatibility"],
                "retrieval_seed": run["retrieval_seed"],
                "evidence_package_id": run["evidence_package_id"],
                "evidence_package_record_id": run["evidence_package_record_id"],
                "request_id": request_id,
                "request_plan_id": request_plan_id,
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
            }
        )
    _validate_requests(requests)
    return requests


def _validate_requests(requests: Any) -> list[dict[str, Any]]:
    if not isinstance(requests, list) or len(requests) != 3:
        raise DispatchValidationError("exactly three generator requests are required")
    request_ids: set[str] = set()
    package_records: set[str] = set()
    for index, request in enumerate(requests):
        if not isinstance(request, dict):
            raise DispatchValidationError("request must be an object")
        expected_run, expected_seed = EXPECTED_RUNS[index]
        if request.get("run_id") != expected_run or request.get("retrieval_seed") != expected_seed:
            raise DispatchValidationError("request run/seed mismatch")
        request_id = request.get("request_id")
        if not isinstance(request_id, str) or not request_id or request_id in request_ids:
            raise DispatchValidationError("duplicate or missing request_id")
        package_record = request.get("evidence_package_record_id")
        if not isinstance(package_record, str) or not package_record or package_record in package_records:
            raise DispatchValidationError("reused or missing package record identity")
        request_ids.add(request_id)
        package_records.add(package_record)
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
        body = request.get("request_body")
        if not isinstance(body, dict) or body.get("model") != MODEL:
            raise DispatchValidationError("frozen request body mismatch")
    return requests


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

    validated = _validate_requests(requests)
    if getattr(mock_transport, "is_non_empirical_test_transport", False) is not True:
        raise DispatchAuthorizationError("MOCK_TRANSPORT_MARKER_REQUIRED")
    if not callable(mock_transport):
        raise DispatchAuthorizationError("MOCK_TRANSPORT_MUST_BE_CALLABLE")
    results: list[dict[str, Any]] = []
    for request in validated:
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
