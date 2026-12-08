"""Contract-focused tests: each group is introduced before its production fix."""
from __future__ import annotations

import copy
import ast
import importlib
import hashlib
import json
from pathlib import Path
import unittest
from unittest.mock import patch
import sys

import natural_rgb_runner as runner
from tests.fixtures import RetrievalFixture, frozen_generator_artifacts, load_profile, reserved_question

CANON = Path(r"D:\WKU_CIS\Advanced Artificial Intelligence\implementation\cp0_20\canonical_artifact_materialization\r001\canonical_artifacts")


def make_plan():
    return runner.build_cluster_plan(reserved_question(), load_profile(), RetrievalFixture())


class D002LoggingTests(unittest.TestCase):
    def test_cp018_agent_id_equals_run_id_for_all_three_runs(self):
        runs = make_plan()["runs"]
        self.assertEqual([run.get("agent_id") for run in runs], ["run_1", "run_2", "run_3"])

    def test_cp018_all_required_agent_run_fields_are_present(self):
        schema = json.loads((CANON / "cp0_18_logging_schema_v1.json").read_text())
        required = set(schema["protocol_record_types"]["agent_runs"]["required_fields"])
        for run in make_plan()["runs"]:
            self.assertEqual(required - run.keys(), set())

    def test_cp018_non_empirical_records_validate_against_frozen_schema(self):
        spec = importlib.util.find_spec("natural_rgb_logging_adapter")
        self.assertIsNotNone(spec, "deterministic frozen-schema validator missing")
        adapter = importlib.import_module("natural_rgb_logging_adapter")
        for run in make_plan()["runs"]:
            self.assertEqual(adapter.validate_dry_run_record(run)["status"], "PASS")
            missing = dict(run)
            missing.pop("agent_id")
            with self.assertRaises(ValueError):
                adapter.validate_dry_run_record(missing)
            secret = dict(run, authorization="non-secret-test-placeholder")
            with self.assertRaises(ValueError):
                adapter.validate_dry_run_record(secret)

    def test_cp018_records_contain_zero_api_attempts_and_zero_actual_cost(self):
        for run in make_plan()["runs"]:
            self.assertEqual(run.get("cost"), "0")
            self.assertEqual(run["api_attempt_count"], 0)
            self.assertEqual(run["actual_cost_usd"], "0")
            for field in ("raw_output_uri", "latency", "input_tokens", "output_tokens", "timestamp"):
                self.assertIn(field, run)
                self.assertIsNone(run[field], "must not invent real provider telemetry")

    def test_agent_id_does_not_change_homogeneous_repeated_run_semantics(self):
        self.assertEqual(load_profile()["execution_semantics"], "homogeneous_repeated_rag_runs")
        for run in make_plan()["runs"]:
            self.assertEqual(run.get("agent_id"), run["run_id"])
            self.assertIn("not an independent agent", run["legacy_agent_id_compatibility"])
            self.assertFalse(run["empirical_execution"])


class D003IdentityTests(unittest.TestCase):
    def test_profile_identity_is_checked_against_independent_accepted_binding(self):
        for field in ("retrieval_configuration_id", "rgbn_index_identity_sha256"):
            profile = load_profile()
            profile["frozen_identities"][field] = "invalid-identity"
            adapter = RetrievalFixture()
            with self.subTest(field=field):
                with self.assertRaises(runner.PlanValidationError):
                    runner.build_cluster_plan(reserved_question(), profile, adapter)
                self.assertEqual(adapter.calls, [], "must reject before adapter invocation")

    def test_wrong_profile_identity_fails_before_retrieval_adapter_call(self):
        profile = load_profile()
        profile["frozen_identities"]["retrieval_configuration_id"] = "invalid-identity"
        adapter = RetrievalFixture()
        with self.assertRaises(runner.PlanValidationError):
            runner.build_cluster_plan(reserved_question(), profile, adapter)
        self.assertEqual(adapter.calls, [])

    def test_wrong_package_identity_fails_closed(self):
        for field in ("retrieval_configuration_id", "index_identity_sha256"):
            adapter = RetrievalFixture()
            adapter.mutate = lambda package, call, field=field: {**package, field: "invalid-identity"}
            with self.subTest(field=field):
                with self.assertRaises(runner.PlanValidationError):
                    runner.build_cluster_plan(reserved_question(), load_profile(), adapter)

    def test_coordinated_profile_and_package_identity_tamper_fails_closed(self):
        profile = load_profile()
        profile["frozen_identities"]["retrieval_configuration_id"] = "invalid-identity"
        profile["frozen_identities"]["rgbn_index_identity_sha256"] = "invalid-identity"
        adapter = RetrievalFixture()
        adapter.mutate = lambda package, call: dict(package, retrieval_configuration_id="invalid-identity", index_identity_sha256="invalid-identity")
        with self.assertRaises(runner.PlanValidationError):
            runner.build_cluster_plan(reserved_question(), profile, adapter)
        self.assertEqual(adapter.calls, [])

    def test_correct_accepted_identity_reaches_each_of_three_fixture_calls(self):
        adapter = RetrievalFixture()
        plan = runner.build_cluster_plan(reserved_question(), load_profile(), adapter)
        self.assertEqual([(call["run_id"], call["retrieval_seed"]) for call in adapter.calls], [("run_1", 101), ("run_2", 202), ("run_3", 303)])
        for run in plan["runs"]:
            self.assertEqual(run["hidden_audit"]["retrieval_configuration_id"], "662dd1d9b213b6861fd97e4cdd364abe4348f61322a2ad1d1ef77a16ec432bf2")
            self.assertEqual(run["hidden_audit"]["index_identity_sha256"], "076e05107208baf62959380f01fe5f1cd0e9f0c98e9dd87bfe435eb106ac7af6")


class D005BuilderTests(unittest.TestCase):
    def adapter(self):
        self.assertIsNotNone(importlib.util.find_spec("natural_rgb_frozen_builder_adapter"), "frozen builder provenance adapter missing")
        return importlib.import_module("natural_rgb_frozen_builder_adapter")

    def test_frozen_builder_source_hash_matches_binding(self):
        adapter = self.adapter()
        self.assertEqual(hashlib.sha256(adapter.BUILDER_PATH.read_bytes()).hexdigest(), "966c9a46158cc3d9aa03d4e38cf56be57825912ef9fb6fe361cb2ad7b999b3ec")
        self.assertEqual(adapter.load_frozen_builder()._payload.__code__.co_filename, str(adapter.BUILDER_PATH))

    def test_frozen_builder_called_exactly_once_per_natural_run(self):
        import natural_rgb_dispatch as dispatch
        module = self.adapter().load_frozen_builder()
        plan = make_plan()
        with patch.object(module, "_payload", wraps=module._payload) as spy:
            requests = dispatch.build_generator_requests(plan, frozen_generator_artifacts())
            self.assertEqual(spy.call_count, 3)
        self.assertEqual(len(requests), 3)
        self.assertEqual([call.kwargs["seed"] for call in spy.call_args_list], [101, 202, 303])
        self.assertEqual([call.kwargs["question"] for call in spy.call_args_list], [plan["question"]] * 3)

    def test_three_built_request_bodies_match_frozen_builder_outputs(self):
        import natural_rgb_dispatch as dispatch
        builder = self.adapter().load_frozen_builder()._payload
        plan = make_plan()
        artifacts = frozen_generator_artifacts()
        requests = dispatch.build_generator_requests(plan, artifacts)
        for run, request in zip(plan["runs"], requests):
            reference = builder(run["run_id"], run["retrieval_seed"], artifacts["prompt_sha256"], artifacts["schema"]["structured_output"], run["generator_evidence"], artifacts["prompt"], plan["question"])
            self.assertEqual(request["request_body"], reference["request_body"])
            self.assertEqual(request["endpoint"], "POST /v1/chat/completions")
            self.assertEqual(request["request_body"]["temperature"], 0.2)
            self.assertEqual(request["request_body"]["model"], "gpt-4.1-mini-2025-04-14")

    def test_builder_adapter_never_imports_or_calls_inactive_routes(self):
        import natural_rgb_dispatch as dispatch
        requests = dispatch.build_generator_requests(make_plan(), frozen_generator_artifacts())
        self.assertEqual(len(requests), 3)
        self.assertFalse({"cp0_20_runner", "a003_worker", "evaluator_payload_builder", "verdict", "openai", "httpx"} & sys.modules.keys())

    def test_hidden_audit_identities_do_not_enter_provider_visible_messages(self):
        import natural_rgb_dispatch as dispatch
        plan = make_plan()
        requests = dispatch.build_generator_requests(plan, frozen_generator_artifacts())
        for run, request in zip(plan["runs"], requests):
            visible = json.dumps(request["request_body"]["messages"])
            for field in ("passage_ids", "document_ids", "source_ids"):
                for identity in run["hidden_audit"][field]:
                    self.assertNotIn(identity, visible)


class D004RequestIntegrityTests(unittest.TestCase):
    def requests(self):
        import natural_rgb_dispatch as dispatch
        return dispatch.build_generator_requests(make_plan(), frozen_generator_artifacts())

    def assert_rejected(self, mutation, *, rehash=False):
        import natural_rgb_dispatch as dispatch
        requests = self.requests()
        mutation(requests[0])
        if rehash:
            material = {key: value for key, value in requests[0].items() if key != "request_plan_id"}
            requests[0]["request_plan_id"] = hashlib.sha256(json.dumps(material, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()
        with self.assertRaises(dispatch.DispatchValidationError):
            dispatch._validate_requests(requests)

    def test_final_validation_rejects_missing_request_plan_id(self):
        self.assert_rejected(lambda request: request.pop("request_plan_id"))

    def test_final_validation_rejects_malformed_request_plan_id(self):
        for value in (None, "invalid", "A" * 64, 123):
            with self.subTest(value=value):
                self.assert_rejected(lambda request: request.update(request_plan_id=value))

    def test_final_validation_rejects_recomputed_request_plan_mismatch(self):
        self.assert_rejected(lambda request: request.update(request_plan_id="0" * 64))
        self.assert_rejected(lambda request: request["request_body"].update(temperature=0.9), rehash=True)

    def test_final_validation_rejects_model_endpoint_prompt_schema_or_response_format_mutation(self):
        mutations = {
            "model": lambda r: r["request_body"].update(model="wrong-model"),
            "endpoint": lambda r: r.update(endpoint="POST /v1/responses"),
            "prompt_hash": lambda r: r.update(prompt_sha256="0" * 64),
            "schema_hash": lambda r: r.update(schema_sha256="0" * 64),
            "response_format": lambda r: r["request_body"].update(response_format={"type": "json_object"}),
            "schema_object": lambda r: r["request_body"]["response_format"]["json_schema"]["schema"].update(additionalProperties=True),
            "prompt_text": lambda r: r["request_body"]["messages"][0].update(content="changed system prompt"),
            "messages": lambda r: r["request_body"]["messages"].append({"role": "assistant", "content": "extra"}),
            "user_text": lambda r: r["request_body"]["messages"][1].update(content="changed user text"),
        }
        for name, mutation in mutations.items():
            with self.subTest(field=name):
                self.assert_rejected(mutation, rehash=True)

    def test_final_validation_rejects_run_seed_package_or_logging_mutation(self):
        mutations = {
            "run_id": "run_9", "retrieval_seed": 999, "request_id": "changed-id",
            "evidence_package_id": "changed-package", "evidence_package_record_id": "changed-record",
            "profile_id": "other-profile", "condition_id": "other-condition", "question_id": "changed-question",
            "agent_id": "run_9", "dispatch_authorized": None, "empirical_execution": None,
            "api_attempt_count": 1, "actual_cost_usd": "0.01", "record_class": "INVALID_TEST_RECORD",
        }
        for field, value in mutations.items():
            with self.subTest(field=field):
                self.assert_rejected(lambda request: request.update({field: value}))
        for field in ("agent_id", "question_cluster_id", "condition_id", "matched_pair_id", "replicate_id", "seed", "package_id", "model_version", "prompt_hash", "raw_output_uri", "parse_status", "abstention_status", "output_consistency_status", "retry_reason", "latency", "input_tokens", "output_tokens", "cost", "timestamp"):
            with self.subTest(required_log_field=field):
                self.assert_rejected(lambda request: request.pop(field, None))

    def test_final_validation_rejects_hidden_identity_visibility_leakage(self):
        self.assert_rejected(lambda r: r["request_body"]["messages"][1].update(content=r["request_body"]["messages"][1]["content"] + " passage-101-01"), rehash=True)

    def test_false_dispatch_is_rejected_before_transport_with_zero_calls(self):
        import natural_rgb_dispatch as dispatch
        calls = []
        with self.assertRaises(dispatch.DispatchAuthorizationError):
            dispatch.dispatch_requests(self.requests(), lambda request: calls.append(request), dispatch_authorized=False)
        self.assertEqual(calls, [])

    def test_mock_entry_point_runs_the_same_final_validator(self):
        import natural_rgb_dispatch as dispatch
        from tests.test_natural_rgb_dispatch import TransportSpy
        requests = self.requests()
        requests[0]["request_body"]["temperature"] = 0.9
        mock = TransportSpy(test_only=True)
        with patch.object(dispatch, "_validate_requests", wraps=dispatch._validate_requests) as validator:
            with self.assertRaises(dispatch.DispatchValidationError):
                dispatch.dispatch_mock_requests_for_test(requests, mock)
            with self.assertRaises(dispatch.DispatchValidationError):
                dispatch.dispatch_requests(requests, mock, dispatch_authorized=False)
            self.assertEqual(validator.call_count, 2)
        self.assertEqual(mock.calls, [])


# Independent test methods expose every decoding mutation separately in transcripts.
DECODING_MUTATIONS = {
    "temperature": 0.9, "top_p": 0.5, "max_completion_tokens": 201, "n": 2,
    "frequency_penalty": 0.5, "presence_penalty": 0.5, "store": True, "stream": True,
    "logprobs": True, "stop": ["stop"], "reasoning_effort": "high", "verbosity": "high",
    "tools": [{"type": "function"}], "tool_choice": "auto", "service_tier": "priority",
    "conversation_state": "injected-state",
}


def decoding_mutation_test(field, value):
    def test(self):
        self.assert_rejected(lambda r: r["request_body"].update({field: value}), rehash=True)
    return test


for _field, _value in DECODING_MUTATIONS.items():
    setattr(D004RequestIntegrityTests, "test_final_validation_rejects_frozen_decoding_" + _field, decoding_mutation_test(_field, _value))


class ActiveScopeTests(unittest.TestCase):
    def test_network_guard_is_installed_before_test_project_imports(self):
        import socket
        import os
        self.assertEqual(os.environ.get("NATURAL_RGB_OFFLINE_GUARD_INSTALLED"), "1")
        for target, field in ((socket, "getaddrinfo"), (socket, "create_connection"), (socket.socket, "connect"), (socket.socket, "connect_ex"), (socket.socket, "sendto")):
            self.assertEqual(getattr(target, field).__name__, "deny_network")

    def test_active_production_import_scope_is_local_or_standard_library(self):
        root = Path(__file__).resolve().parents[1]
        allowed = {"__future__", "ast", "copy", "hashlib", "json", "pathlib", "re", "types", "typing", "natural_rgb_runner", "natural_rgb_logging_adapter", "natural_rgb_frozen_builder_adapter"}
        for path in root.glob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    self.assertTrue({alias.name for alias in node.names} <= allowed, path.name)
                elif isinstance(node, ast.ImportFrom):
                    self.assertIn(node.module, allowed, path.name)

    def test_request_canonical_hash_binds_full_record_without_mutable_self_hash(self):
        import natural_rgb_dispatch as dispatch
        requests = dispatch.build_generator_requests(make_plan(), frozen_generator_artifacts())
        for request in requests:
            material = {key: value for key, value in request.items() if key != "request_plan_id"}
            expected = hashlib.sha256(json.dumps(material, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")).hexdigest()
            self.assertEqual(request["request_plan_id"], expected)

    def test_duplicate_package_identity_rejected_even_with_recomputed_plan_hash(self):
        import natural_rgb_dispatch as dispatch
        requests = dispatch.build_generator_requests(make_plan(), frozen_generator_artifacts())
        requests[1]["evidence_package_id"] = requests[0]["evidence_package_id"]
        requests[1]["package_id"] = requests[0]["package_id"]
        material = {key: value for key, value in requests[1].items() if key != "request_plan_id"}
        requests[1]["request_plan_id"] = hashlib.sha256(json.dumps(material, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()
        with self.assertRaises(dispatch.DispatchValidationError):
            dispatch._validate_requests(requests)

    def test_mock_revalidates_before_each_individual_callback(self):
        import natural_rgb_dispatch as dispatch
        from tests.test_natural_rgb_dispatch import TransportSpy
        requests = dispatch.build_generator_requests(make_plan(), frozen_generator_artifacts())
        spy = TransportSpy(test_only=True)
        with patch.object(dispatch, "_validate_requests", wraps=dispatch._validate_requests) as validator:
            result = dispatch.dispatch_mock_requests_for_test(requests, spy)
            self.assertEqual(validator.call_count, 4)  # once on entry, once per request
        self.assertEqual(len(result), 3)
        self.assertFalse(any(record["formal_cluster_complete"] for record in result))
