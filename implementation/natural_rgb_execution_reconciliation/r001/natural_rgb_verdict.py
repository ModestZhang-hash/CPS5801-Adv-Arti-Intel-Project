"""Natural-only gate routing and semantically separated verdict levels."""

from __future__ import annotations

from typing import Any


PROFILE_ID = "natural_rgb_measurement_pre_pilot_v1"
EXPECTED_DISPOSITIONS = {
    "S00-001": "REBIND_REQUIRED",
    "S00-002": "RETAIN_REQUIRED",
    "S00-003": "REBIND_REQUIRED",
    "S01-001": "REBIND_REQUIRED",
    "S01-002": "REBIND_REQUIRED",
    "S01-003": "REBIND_REQUIRED",
    "S01-004": "REBIND_REQUIRED",
    "S02-001": "RETAIN_REQUIRED",
    "S02-002": "RETAIN_REQUIRED",
    "S02-003": "RETAIN_REQUIRED",
    "S02-004": "RETAIN_REQUIRED",
    "S02-005": "RETAIN_REQUIRED",
    "S03-001": "NOT_APPLICABLE",
    "S03-002": "NOT_APPLICABLE",
    "S03-003": "NOT_APPLICABLE",
    "S03-004": "NOT_APPLICABLE",
    "S03-005": "REBIND_REQUIRED",
    "S04-N01": "RETAIN_REQUIRED",
    "S04-N02": "RETAIN_REQUIRED",
    "S04-N03": "RETAIN_REQUIRED",
    "S04-N04": "RETAIN_REQUIRED",
    "S04-N05": "RETAIN_REQUIRED",
    "S04-N06": "RETAIN_REQUIRED",
    "S04-N07": "RETAIN_REQUIRED",
    "S04-N08": "RETAIN_REQUIRED",
    "S05-001": "REBIND_REQUIRED",
    "S05-002": "NOT_APPLICABLE",
    "S05-003": "OPTIONAL_NON_EMPIRICAL",
    "S06-001": "REBIND_REQUIRED",
    "S07-001": "REBIND_REQUIRED",
    "S07-002": "REBIND_REQUIRED",
    "S07-003": "NOT_APPLICABLE",
    "S07-004": "RETAIN_REQUIRED",
    "S08-001": "RETAIN_REQUIRED",
    "S08-002": "REBIND_REQUIRED",
    "S08-003": "RETAIN_REQUIRED",
    "S09-001": "REBIND_REQUIRED",
}
LIVE_DEFERRED_GATES = {
    "S05-001",
    "S06-001",
    "S07-001",
    "S07-002",
    "S08-002",
    "S09-001",
}
REQUIRED_IMPLEMENTATION_CHECKS = (
    "namespace_valid",
    "source_binding_pass",
    "protected_files_unchanged",
    "profile_consistent",
    "runner_tests_pass",
    "dispatch_denial_tests_pass",
    "gate_routing_tests_pass",
    "zero_external_api_calls",
)


class VerdictValidationError(ValueError):
    """Raised when a verdict input could blur implementation and empirical status."""


def _na_object() -> dict[str, Any]:
    return {
        "status": "NOT_APPLICABLE",
        "value": None,
        "reason_code": "OUTSIDE_NATURAL_RGB_SCOPE",
        "active_profile": PROFILE_ID,
    }


def _validate_profile(profile: Any) -> None:
    if not isinstance(profile, dict):
        raise VerdictValidationError("profile must be an object")
    if profile.get("profile_id") != PROFILE_ID:
        raise VerdictValidationError("profile identity mismatch")
    if (
        profile.get("dataset") != "RGB"
        or profile.get("condition_id") != "N"
        or profile.get("provider_dispatch_authorized") is not False
        or profile.get("empirical_execution_authorized") is not False
        or profile.get("question_selection_authorized") is not False
    ):
        raise VerdictValidationError("profile scope or authorization mismatch")
    if profile.get("gate_dispositions") != EXPECTED_DISPOSITIONS:
        raise VerdictValidationError("gate disposition registry mismatch")


def build_gate_routing_matrix(profile: dict) -> dict:
    """Return the complete derived 37-gate Natural-only routing matrix."""

    _validate_profile(profile)
    gates: list[dict[str, Any]] = []
    for gate_id, disposition in EXPECTED_DISPOSITIONS.items():
        record: dict[str, Any] = {
            "gate_id": gate_id,
            "disposition": disposition,
            "active_profile": PROFILE_ID,
        }
        if disposition == "NOT_APPLICABLE":
            record["result"] = _na_object()
        elif disposition == "RETAIN_REQUIRED":
            record["implementation_status"] = "RETAINED_BINDING_REQUIRED"
        elif disposition == "REBIND_REQUIRED":
            record["implementation_status"] = "NATURAL_RGB_REBIND_REQUIRED"
        elif disposition == "OPTIONAL_NON_EMPIRICAL":
            record["implementation_status"] = "NON_EMPIRICAL_ONLY"
            record["research_case_eligible"] = False
        if gate_id in LIVE_DEFERRED_GATES:
            record["live_execution_status"] = "DEFERRED_UNTIL_SEPARATE_AUTHORIZATION"
        if gate_id == "S03-005":
            record["rebind_target"] = "NATURAL_E1_E5_WITHOUT_CONTROLLED_FIXTURE_DEPENDENCY"
        if gate_id == "S09-001":
            record["rebind_target"] = "NATURAL_ONLY_VERDICT_CONTRACT"
            record["old_mixed_core_smoke_called"] = False
        gates.append(record)

    not_applicable_count = sum(
        gate["disposition"] == "NOT_APPLICABLE" for gate in gates
    )
    return {
        "schema": "natural_rgb_gate_routing_matrix_v1",
        "status": "NATURAL_RGB_GATE_ROUTING_DEFINED",
        "profile_id": PROFILE_ID,
        "gate_count": len(gates),
        "gates": gates,
        "old_mixed_core_smoke_called": False,
        "old_s09_result": _na_object(),
        "summary": {
            "retain_required_count": sum(
                gate["disposition"] == "RETAIN_REQUIRED" for gate in gates
            ),
            "rebind_required_count": sum(
                gate["disposition"] == "REBIND_REQUIRED" for gate in gates
            ),
            "not_applicable_count": not_applicable_count,
            "optional_non_empirical_count": sum(
                gate["disposition"] == "OPTIONAL_NON_EMPIRICAL" for gate in gates
            ),
            "deferred_live_count": sum(
                gate.get("live_execution_status")
                == "DEFERRED_UNTIL_SEPARATE_AUTHORIZATION"
                for gate in gates
            ),
            "not_applicable_counted_as_pass": 0,
        },
    }


def build_implementation_verdict(checks: dict) -> dict:
    """Produce only an implementation-stage verdict from non-empirical checks."""

    if not isinstance(checks, dict):
        raise VerdictValidationError("checks must be an object")
    if "cluster_status" in checks or "formal_cluster_pass" in checks:
        raise VerdictValidationError("cluster verdict input is prohibited at implementation stage")
    missing = [name for name in REQUIRED_IMPLEMENTATION_CHECKS if name not in checks]
    if missing:
        raise VerdictValidationError(f"missing implementation checks: {missing}")
    if checks.get("record_class") != "NON_EMPIRICAL_TEST_ONLY":
        raise VerdictValidationError("implementation evidence must be non-empirical")
    for field in (
        "api_call_count",
        "network_call_count",
        "question_selection_count",
        "empirical_question_cluster_count",
    ):
        if checks.get(field) != 0:
            raise VerdictValidationError(f"implementation verdict requires {field}=0")
    passed = all(checks[name] is True for name in REQUIRED_IMPLEMENTATION_CHECKS)
    return {
        "schema": "natural_rgb_implementation_verdict_v1",
        "status": (
            "PASS_IMPLEMENTATION_READY_FOR_CHAT_REVIEW"
            if passed
            else "BLOCKED_TEST_FAILURE"
        ),
        "verdict_level": "IMPLEMENTATION_STAGE_ONLY",
        "profile_id": PROFILE_ID,
        "all_required_checks_pass": passed,
        "mock_results_used": bool(checks.get("mock_results_used", False)),
        "question_selection_authorized": False,
        "empirical_execution_authorized": False,
        "provider_dispatch_authorized": False,
        "formal_cluster_complete": False,
        "formal_cluster_pass": False,
        "api_call_count": 0,
        "network_call_count": 0,
        "question_selection_count": 0,
        "empirical_question_cluster_count": 0,
        "record_class": "NON_EMPIRICAL_TEST_ONLY",
    }


def build_future_cluster_verdict() -> dict:
    """Define the future interface while making successful empirical status impossible."""

    return {
        "schema": "natural_rgb_future_cluster_verdict_v1",
        "status": "NOT_RUN_NOT_AUTHORIZED",
        "verdict_level": "FUTURE_CLUSTER_STAGE",
        "profile_id": PROFILE_ID,
        "question_selection_authorized": False,
        "empirical_execution_authorized": False,
        "provider_dispatch_authorized": False,
        "formal_cluster_complete": False,
        "formal_cluster_pass": False,
        "empirical_question_cluster_count": 0,
        "value": None,
        "reason_code": "SEPARATE_CHAT_AUTHORIZATION_REQUIRED",
    }
