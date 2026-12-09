from __future__ import annotations

import copy
import unittest

from natural_rgb_verdict import (
    VerdictValidationError,
    build_future_cluster_verdict,
    build_gate_routing_matrix,
    build_implementation_verdict,
)
from tests.fixtures import load_profile


EXPECTED_DISPOSITIONS = {
    "S00-001": "REBIND_REQUIRED", "S00-002": "RETAIN_REQUIRED", "S00-003": "REBIND_REQUIRED",
    "S01-001": "REBIND_REQUIRED", "S01-002": "REBIND_REQUIRED", "S01-003": "REBIND_REQUIRED", "S01-004": "REBIND_REQUIRED",
    "S02-001": "RETAIN_REQUIRED", "S02-002": "RETAIN_REQUIRED", "S02-003": "RETAIN_REQUIRED", "S02-004": "RETAIN_REQUIRED", "S02-005": "RETAIN_REQUIRED",
    "S03-001": "NOT_APPLICABLE", "S03-002": "NOT_APPLICABLE", "S03-003": "NOT_APPLICABLE", "S03-004": "NOT_APPLICABLE", "S03-005": "REBIND_REQUIRED",
    "S04-N01": "RETAIN_REQUIRED", "S04-N02": "RETAIN_REQUIRED", "S04-N03": "RETAIN_REQUIRED", "S04-N04": "RETAIN_REQUIRED", "S04-N05": "RETAIN_REQUIRED", "S04-N06": "RETAIN_REQUIRED", "S04-N07": "RETAIN_REQUIRED", "S04-N08": "RETAIN_REQUIRED",
    "S05-001": "REBIND_REQUIRED", "S05-002": "NOT_APPLICABLE", "S05-003": "OPTIONAL_NON_EMPIRICAL",
    "S06-001": "REBIND_REQUIRED",
    "S07-001": "REBIND_REQUIRED", "S07-002": "REBIND_REQUIRED", "S07-003": "NOT_APPLICABLE", "S07-004": "RETAIN_REQUIRED",
    "S08-001": "RETAIN_REQUIRED", "S08-002": "REBIND_REQUIRED", "S08-003": "RETAIN_REQUIRED",
    "S09-001": "REBIND_REQUIRED",
}


def passing_checks() -> dict:
    return {
        "namespace_valid": True,
        "source_binding_pass": True,
        "protected_files_unchanged": True,
        "profile_consistent": True,
        "runner_tests_pass": True,
        "dispatch_denial_tests_pass": True,
        "gate_routing_tests_pass": True,
        "zero_external_api_calls": True,
        "api_call_count": 0,
        "network_call_count": 0,
        "question_selection_count": 0,
        "empirical_question_cluster_count": 0,
        "record_class": "NON_EMPIRICAL_TEST_ONLY",
        "mock_results_used": True,
    }


class NaturalRgbVerdictTests(unittest.TestCase):
    def test_routes_all_37_gates_to_the_exact_section_20_dispositions(self) -> None:
        matrix = build_gate_routing_matrix(load_profile())
        actual = {gate["gate_id"]: gate["disposition"] for gate in matrix["gates"]}
        self.assertEqual(actual, EXPECTED_DISPOSITIONS)
        self.assertEqual(matrix["gate_count"], 37)
        self.assertEqual(matrix["status"], "NATURAL_RGB_GATE_ROUTING_DEFINED")
        self.assertFalse(matrix["old_mixed_core_smoke_called"])

    def test_every_not_applicable_gate_has_the_exact_machine_readable_na_object(self) -> None:
        matrix = build_gate_routing_matrix(load_profile())
        expected_na = {
            "status": "NOT_APPLICABLE",
            "value": None,
            "reason_code": "OUTSIDE_NATURAL_RGB_SCOPE",
            "active_profile": "natural_rgb_measurement_pre_pilot_v1",
        }
        na_gates = [gate for gate in matrix["gates"] if gate["disposition"] == "NOT_APPLICABLE"]
        self.assertEqual([gate["gate_id"] for gate in na_gates], [
            "S03-001", "S03-002", "S03-003", "S03-004", "S05-002", "S07-003"
        ])
        self.assertTrue(all(gate["result"] == expected_na for gate in na_gates))
        self.assertEqual(matrix["summary"]["not_applicable_count"], 6)
        self.assertEqual(matrix["summary"]["not_applicable_counted_as_pass"], 0)
        self.assertEqual(matrix["old_s09_result"], expected_na)

    def test_live_only_rebound_portions_are_explicitly_deferred(self) -> None:
        matrix = build_gate_routing_matrix(load_profile())
        by_id = {gate["gate_id"]: gate for gate in matrix["gates"]}
        for gate_id in ("S05-001", "S06-001", "S07-001", "S07-002", "S08-002", "S09-001"):
            self.assertEqual(
                by_id[gate_id]["live_execution_status"],
                "DEFERRED_UNTIL_SEPARATE_AUTHORIZATION",
            )
        self.assertEqual(by_id["S05-003"]["disposition"], "OPTIONAL_NON_EMPIRICAL")
        self.assertFalse(by_id["S05-003"]["research_case_eligible"])

    def test_implementation_verdict_uses_only_the_allowed_pass_status(self) -> None:
        verdict = build_implementation_verdict(passing_checks())
        self.assertEqual(verdict["status"], "PASS_IMPLEMENTATION_READY_FOR_CHAT_REVIEW")
        self.assertEqual(verdict["verdict_level"], "IMPLEMENTATION_STAGE_ONLY")
        self.assertFalse(verdict["question_selection_authorized"])
        self.assertFalse(verdict["empirical_execution_authorized"])
        self.assertFalse(verdict["formal_cluster_pass"])
        self.assertEqual(verdict["api_call_count"], 0)

    def test_failed_or_unsafe_checks_cannot_produce_implementation_pass(self) -> None:
        failed = passing_checks()
        failed["runner_tests_pass"] = False
        verdict = build_implementation_verdict(failed)
        self.assertEqual(verdict["status"], "BLOCKED_TEST_FAILURE")

        for field, unsafe_value in (
            ("api_call_count", 1),
            ("network_call_count", 1),
            ("question_selection_count", 1),
            ("empirical_question_cluster_count", 1),
        ):
            checks = passing_checks()
            checks[field] = unsafe_value
            with self.subTest(field=field):
                with self.assertRaises(VerdictValidationError):
                    build_implementation_verdict(checks)
        checks = passing_checks()
        checks["cluster_status"] = "PASS"
        with self.assertRaises(VerdictValidationError):
            build_implementation_verdict(checks)

    def test_future_cluster_verdict_is_fixed_to_not_run_not_authorized(self) -> None:
        verdict = build_future_cluster_verdict()
        self.assertEqual(verdict["status"], "NOT_RUN_NOT_AUTHORIZED")
        self.assertEqual(verdict["verdict_level"], "FUTURE_CLUSTER_STAGE")
        self.assertFalse(verdict["formal_cluster_complete"])
        self.assertFalse(verdict["formal_cluster_pass"])
        self.assertEqual(verdict["empirical_question_cluster_count"], 0)

    def test_gate_router_rejects_profile_tampering(self) -> None:
        mutations = [
            lambda profile: profile.update(profile_id="wrong"),
            lambda profile: profile["gate_dispositions"].update({"S05-002": "RETAIN_REQUIRED"}),
            lambda profile: profile["gate_dispositions"].pop("S09-001"),
            lambda profile: profile.update(provider_dispatch_authorized=True),
        ]
        for mutation in mutations:
            profile = copy.deepcopy(load_profile())
            mutation(profile)
            with self.subTest(profile=profile):
                with self.assertRaises(VerdictValidationError):
                    build_gate_routing_matrix(profile)


if __name__ == "__main__":
    unittest.main()
