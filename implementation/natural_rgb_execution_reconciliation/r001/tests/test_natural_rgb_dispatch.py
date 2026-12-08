from __future__ import annotations

import copy
import unittest

from natural_rgb_dispatch import (
    DispatchAuthorizationError,
    DispatchValidationError,
    build_generator_requests,
    build_zero_dispatch_receipt,
    dispatch_mock_requests_for_test,
    dispatch_requests,
)
from natural_rgb_runner import build_cluster_plan
from tests.fixtures import (
    RetrievalFixture,
    frozen_generator_artifacts,
    load_profile,
    reserved_question,
)


def valid_plan() -> dict:
    return build_cluster_plan(reserved_question(), load_profile(), RetrievalFixture())


class TransportSpy:
    def __init__(self, *, test_only: bool = False) -> None:
        self.calls: list[dict] = []
        self.is_non_empirical_test_transport = test_only

    def __call__(self, request: dict) -> dict:
        self.calls.append(request)
        return {
            "raw_response": {"fixture": "format-only mock response"},
            "parsed_output": {
                "final_answer": "fixture answer",
                "cited_evidence_ids": ["E1"],
                "brief_support_statement": "fixture support",
                "insufficient_evidence": False,
            },
            "retry_metadata": {"attempts": 1, "format_only_retries": 0},
        }


class NaturalRgbDispatchTests(unittest.TestCase):
    def test_builds_exactly_three_frozen_requests_with_visibility_firewall(self) -> None:
        plan = valid_plan()
        requests = build_generator_requests(plan, frozen_generator_artifacts())

        self.assertEqual(len(requests), 3)
        self.assertEqual([item["run_id"] for item in requests], ["run_1", "run_2", "run_3"])
        self.assertEqual([item["retrieval_seed"] for item in requests], [101, 202, 303])
        self.assertEqual(len({item["request_id"] for item in requests}), 3)
        for request in requests:
            self.assertEqual(request["endpoint"], "POST /v1/chat/completions")
            self.assertEqual(request["request_body"]["model"], "gpt-4.1-mini-2025-04-14")
            self.assertEqual(request["prompt_sha256"], frozen_generator_artifacts()["prompt_sha256"])
            self.assertEqual(request["schema_sha256"], frozen_generator_artifacts()["schema_sha256"])
            self.assertFalse(request["dispatch_authorized"])
            self.assertFalse(request["empirical_execution"])
            self.assertEqual(request["api_attempt_count"], 0)
            self.assertEqual(request["actual_cost_usd"], "0")
            self.assertEqual(request["record_class"], "NON_EMPIRICAL_TEST_ONLY")
            serialized_messages = repr(request["request_body"]["messages"])
            self.assertNotIn(request["evidence_package_id"], serialized_messages)
            for passage_id in next(
                run["hidden_audit"]["passage_ids"]
                for run in plan["runs"]
                if run["run_id"] == request["run_id"]
            ):
                self.assertNotIn(passage_id, serialized_messages)

    def test_duplicate_run_request_or_package_record_identity_fails_closed(self) -> None:
        plan = valid_plan()
        plan["runs"][1]["run_id"] = "run_1"
        with self.assertRaises(DispatchValidationError):
            build_generator_requests(plan, frozen_generator_artifacts())

        plan = valid_plan()
        plan["runs"][1]["evidence_package_record_id"] = plan["runs"][0]["evidence_package_record_id"]
        with self.assertRaises(DispatchValidationError):
            build_generator_requests(plan, frozen_generator_artifacts())

        requests = build_generator_requests(valid_plan(), frozen_generator_artifacts())
        requests[1]["request_id"] = requests[0]["request_id"]
        with self.assertRaises(DispatchValidationError):
            dispatch_requests(requests, TransportSpy())

    def test_seed_unknown_handle_missing_log_field_and_inactive_route_fail_closed(self) -> None:
        mutations = [
            lambda plan: plan["runs"][0].update(retrieval_seed=999),
            lambda plan: plan["runs"][0]["generator_evidence"].update(E6="unknown"),
            lambda plan: plan["runs"][0].pop("actual_cost_usd"),
            lambda plan: plan.update(dataset="HotpotQA"),
            lambda plan: plan.update(condition_id="RGB_Controlled"),
            lambda plan: plan.update(inactive_route="old_mixed_core_smoke"),
        ]
        for mutation in mutations:
            plan = valid_plan()
            mutation(plan)
            with self.subTest(mutation=mutation):
                with self.assertRaises(DispatchValidationError):
                    build_generator_requests(plan, frozen_generator_artifacts())

    def test_prompt_or_schema_hash_mismatch_fails_closed(self) -> None:
        for field in ("prompt_sha256", "schema_sha256"):
            artifacts = frozen_generator_artifacts()
            artifacts[field] = "wrong"
            with self.subTest(field=field):
                with self.assertRaises(DispatchValidationError):
                    build_generator_requests(valid_plan(), artifacts)
        artifacts = frozen_generator_artifacts()
        artifacts["prompt"]["system_prompt"] += " tampered"
        with self.assertRaises(DispatchValidationError):
            build_generator_requests(valid_plan(), artifacts)

    def test_dispatch_is_denied_before_transport_for_default_and_true_flag(self) -> None:
        requests = build_generator_requests(valid_plan(), frozen_generator_artifacts())
        for flag in (False, True):
            transport = TransportSpy()
            with self.subTest(flag=flag):
                with self.assertRaises(DispatchAuthorizationError):
                    dispatch_requests(requests, transport, dispatch_authorized=flag)
                self.assertEqual(transport.calls, [])

    def test_explicit_mock_entry_point_labels_and_separates_non_empirical_results(self) -> None:
        requests = build_generator_requests(valid_plan(), frozen_generator_artifacts())
        transport = TransportSpy(test_only=True)
        results = dispatch_mock_requests_for_test(requests, transport)
        self.assertEqual(len(transport.calls), 3)
        self.assertEqual(len(results), 3)
        for result in results:
            self.assertEqual(result["record_class"], "NON_EMPIRICAL_TEST_ONLY")
            self.assertFalse(result["empirical_execution"])
            self.assertFalse(result["formal_cluster_complete"])
            self.assertIn("raw_response", result)
            self.assertIn("parsed_output", result)
            self.assertIn("retry_metadata", result)
            self.assertNotEqual(result["raw_response"], result["parsed_output"])
        with self.assertRaises(DispatchAuthorizationError):
            dispatch_mock_requests_for_test(requests, TransportSpy(test_only=False))

    def test_mock_response_cannot_contain_real_provider_or_cost_fields(self) -> None:
        class InvalidMock(TransportSpy):
            def __call__(self, request: dict) -> dict:
                result = super().__call__(request)
                result["provider_request_id"] = "real-looking-id"
                return result

        with self.assertRaises(DispatchValidationError):
            dispatch_mock_requests_for_test(
                build_generator_requests(valid_plan(), frozen_generator_artifacts()),
                InvalidMock(test_only=True),
            )

    def test_zero_dispatch_receipt_requires_zero_transport_calls(self) -> None:
        requests = build_generator_requests(valid_plan(), frozen_generator_artifacts())
        receipt = build_zero_dispatch_receipt(requests, transport_call_count=0)
        self.assertEqual(receipt["status"], "ZERO_DISPATCH_CONFIRMED")
        self.assertEqual(receipt["planned_request_count"], 3)
        self.assertEqual(receipt["api_call_count"], 0)
        self.assertEqual(receipt["network_call_count"], 0)
        self.assertEqual(receipt["actual_cost_usd"], "0")
        with self.assertRaises(DispatchValidationError):
            build_zero_dispatch_receipt(requests, transport_call_count=1)


if __name__ == "__main__":
    unittest.main()
