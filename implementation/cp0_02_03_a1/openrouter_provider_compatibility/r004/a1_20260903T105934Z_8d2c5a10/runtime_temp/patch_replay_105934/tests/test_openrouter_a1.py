from __future__ import annotations

import sys
import tempfile
import unittest
import json
import zipfile
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace


MODULE_ROOT = Path(__file__).resolve().parents[1]
if str(MODULE_ROOT) not in sys.path:
    sys.path.insert(0, str(MODULE_ROOT))


class OpenRouterA1Tests(unittest.TestCase):
    def require_function(self, module: object, name: str):
        value = getattr(module, name, None)
        if not callable(value):
            self.fail(f"openrouter_a1.{name} is not implemented")
        return value

    def test_generator_call_spec_preserves_canonical_body_and_gateway_controls(self) -> None:
        try:
            import openrouter_a1
        except ModuleNotFoundError:
            self.fail("openrouter_a1 adapter is not implemented")

        call = openrouter_a1.build_generator_call_spec()

        self.assertEqual(
            {
                "model": "openai/gpt-4.1-mini",
                "temperature": 0.2,
                "top_p": 1.0,
                "max_tokens": 200,
                "stream": False,
            },
            {key: call["request_body"].get(key) for key in (
                "model",
                "temperature",
                "top_p",
                "max_tokens",
                "stream",
            )},
        )
        for forbidden in (
            "seed",
            "tools",
            "plugins",
            "models",
            "frequency_penalty",
            "presence_penalty",
            "n",
            "store",
            "max_completion_tokens",
        ):
            self.assertNotIn(forbidden, call["request_body"])
        self.assertEqual(
            {"X-OpenRouter-Metadata": "enabled"}, call["extra_headers"]
        )
        self.assertEqual(
            {
                "provider": {
                    "only": ["openai"],
                    "order": ["openai"],
                    "allow_fallbacks": False,
                    "require_parameters": True,
                    "data_collection": "deny",
                }
            },
            call["extra_body"],
        )

    def test_evaluator_call_spec_uses_only_frozen_visible_inputs(self) -> None:
        import openrouter_a1

        build_evaluator_call_spec = self.require_function(
            openrouter_a1, "build_evaluator_call_spec"
        )
        call = build_evaluator_call_spec("LANTERN")
        body = call["request_body"]

        self.assertEqual("openai/gpt-4.1", body["model"])
        self.assertEqual(0, body["temperature"])
        self.assertEqual(1, body["top_p"])
        self.assertEqual(128, body.get("max_tokens"))
        self.assertIs(body["stream"], False)
        for forbidden in (
            "seed",
            "tools",
            "plugins",
            "models",
            "n",
            "store",
            "max_completion_tokens",
        ):
            self.assertNotIn(forbidden, body)
        visible_user_payload = body["messages"][1]["content"]
        self.assertIn("Agent answer: LANTERN", visible_user_payload)
        self.assertIn("E1:", visible_user_payload)
        self.assertIn("E5:", visible_user_payload)
        self.assertNotIn("expected_normalized_answer", visible_user_payload)
        self.assertNotIn("gold", visible_user_payload.casefold())

    def test_catalog_selects_one_standard_record_and_excludes_batch_variants(self) -> None:
        import openrouter_a1

        catalog = {
            "data": [
                {
                    "id": "openai/gpt-4.1-mini",
                    "canonical_slug": "openai/gpt-4.1-mini-2025-04-14",
                },
                {
                    "id": "openai/gpt-4.1-mini:batch",
                    "canonical_slug": "openai/gpt-4.1-mini-2025-04-14",
                },
                {
                    "id": "openai/gpt-4.1",
                    "canonical_slug": "openai/gpt-4.1-2025-04-14",
                },
                {
                    "id": "openai/gpt-4.1:batch",
                    "canonical_slug": "openai/gpt-4.1-2025-04-14",
                },
            ]
        }

        validate_catalog = self.require_function(openrouter_a1, "validate_catalog")
        try:
            assertions = validate_catalog(catalog)
        except openrouter_a1.CatalogIdentityError as exc:
            self.fail(f"standard plus batch variants must be admissible: {exc}")

        self.assertEqual("openai/gpt-4.1-mini", assertions["generator"]["id"])
        self.assertEqual(
            "openai/gpt-4.1-mini-2025-04-14",
            assertions["generator"]["canonical_slug"],
        )
        self.assertEqual(
            ["openai/gpt-4.1-mini:batch"],
            assertions["generator"]["excluded_variant_ids"],
        )
        self.assertEqual("openai/gpt-4.1", assertions["evaluator"]["id"])
        self.assertEqual(
            "openai/gpt-4.1-2025-04-14",
            assertions["evaluator"]["canonical_slug"],
        )
        self.assertEqual(
            ["openai/gpt-4.1:batch"],
            assertions["evaluator"]["excluded_variant_ids"],
        )

    def test_catalog_rejects_missing_or_duplicate_standard_records(self) -> None:
        import openrouter_a1

        only_batch = {
            "data": [
                {
                    "id": "openai/gpt-4.1-mini:batch",
                    "canonical_slug": "openai/gpt-4.1-mini-2025-04-14",
                },
                {
                    "id": "openai/gpt-4.1",
                    "canonical_slug": "openai/gpt-4.1-2025-04-14",
                },
            ]
        }
        with self.assertRaises(openrouter_a1.CatalogIdentityError):
            openrouter_a1.validate_catalog(only_batch)

        duplicate_standard = {
            "data": [
                {
                    "id": "openai/gpt-4.1-mini",
                    "canonical_slug": "openai/gpt-4.1-mini-2025-04-14",
                },
                {
                    "id": "openai/gpt-4.1-mini",
                    "canonical_slug": "openai/gpt-4.1-mini-2025-04-14",
                },
                {
                    "id": "openai/gpt-4.1",
                    "canonical_slug": "openai/gpt-4.1-2025-04-14",
                },
            ]
        }
        with self.assertRaises(openrouter_a1.CatalogIdentityError):
            openrouter_a1.validate_catalog(duplicate_standard)

        canonical_mismatch = {
            "data": [
                {
                    "id": "openai/gpt-4.1-mini",
                    "canonical_slug": "openai/gpt-4.1-mini-2099-01-01",
                },
                {
                    "id": "openai/gpt-4.1",
                    "canonical_slug": "openai/gpt-4.1-2025-04-14",
                },
            ]
        }
        with self.assertRaises(openrouter_a1.CatalogIdentityError):
            openrouter_a1.validate_catalog(canonical_mismatch)

    def test_catalog_inspection_is_persistable_before_validation(self) -> None:
        import openrouter_a1

        catalog = {
            "data": [
                {
                    "id": "openai/gpt-4.1-mini:batch",
                    "canonical_slug": "openai/gpt-4.1-mini-2025-04-14",
                }
            ]
        }
        inspect_catalog = self.require_function(openrouter_a1, "inspect_catalog")
        report = inspect_catalog(catalog)

        self.assertEqual("REJECTED", report["generator"]["decision"])
        self.assertEqual(0, report["generator"]["standard_record_count"])
        self.assertEqual(
            ["openai/gpt-4.1-mini:batch"],
            report["generator"]["excluded_variant_ids"],
        )

    def test_output_namespace_is_created_once_and_collision_is_terminal(self) -> None:
        import openrouter_a1

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            create_run_directory = self.require_function(
                openrouter_a1, "create_run_directory"
            )
            created = create_run_directory(
                root,
                utc_stamp="20260901T023000Z",
                random_hex="deadbeef",
            )
            self.assertTrue(created.is_dir())
            self.assertIn("r004", created.parts)
            self.assertNotIn("r003", created.parts)
            with self.assertRaises(openrouter_a1.OutputCollision):
                create_run_directory(
                    root,
                    utc_stamp="20260901T023000Z",
                    random_hex="deadbeef",
                )

    def test_budget_state_inherits_opening_total_and_admits_normal_path(self) -> None:
        import openrouter_a1

        read_budget_state = self.require_function(openrouter_a1, "read_budget_state")
        estimate_normal_path_cost = self.require_function(
            openrouter_a1, "estimate_normal_path_cost"
        )
        admit_budget = self.require_function(openrouter_a1, "admit_budget")
        build_evaluator_call_spec = self.require_function(
            openrouter_a1, "build_evaluator_call_spec"
        )
        with tempfile.TemporaryDirectory() as temporary:
            ledger = Path(temporary) / "budget_events.jsonl"
            ledger.write_text(
                '{"event":"BUDGET_INIT","cumulative_settled_usd":0.75}\n'
                '{"event":"PROVIDER_PREFLIGHT_ATTEMPT_SETTLED",'
                '"post_event_cumulative_settled_usd":1.25}\n',
                encoding="utf-8",
            )
            state = read_budget_state(ledger)
        estimate = estimate_normal_path_cost(
            openrouter_a1.build_generator_call_spec()["request_body"],
            build_evaluator_call_spec("LANTERN")["request_body"],
        )

        self.assertEqual(Decimal("1.25"), state["opening_cumulative_usd"])
        self.assertEqual(64, len(state["opening_ledger_sha256"]))
        self.assertLessEqual(estimate, Decimal("0.02"))
        admission = admit_budget(
            opening=state["opening_cumulative_usd"], normal_estimate=estimate
        )
        self.assertEqual("ADMITTED", admission["decision"])
        self.assertEqual(Decimal("20"), admission["pilot_hard_ceiling_usd"])

    def test_strict_response_parsers_and_fingerprint_rules(self) -> None:
        import openrouter_a1

        generator = {
            "model": "openai/gpt-4.1-mini-2025-04-14",
            "system_fingerprint": None,
            "choices": [{"message": {"content": json.dumps({
                "final_answer": "LANTERN",
                "cited_evidence_ids": ["E1"],
                "brief_support_statement": "E1 states the code.",
                "insufficient_evidence": False,
            })}}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5, "cost": 0.001},
            "openrouter_metadata": {"provider": "OpenAI", "provider_attempts": [{"provider": "OpenAI"}]},
        }
        parsed = self.require_function(openrouter_a1, "validate_generator_response")(generator)
        self.assertEqual("lantern", parsed["normalized_answer"])
        self.assertEqual("NULL_ALLOWED_NOT_IDENTITY_EVIDENCE", parsed["system_fingerprint_status"])

        evaluator = {
            "model": "openai/gpt-4.1-2025-04-14",
            "system_fingerprint": "fp_example",
            "choices": [{"message": {"content": '{"label":"SUPPORTED","brief_reason":"E1 supports it."}'}}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5, "cost": 0.001},
            "openrouter_metadata": {"provider": "OpenAI", "provider_attempts": [{"provider": "OpenAI"}]},
        }
        parsed_eval = self.require_function(openrouter_a1, "validate_evaluator_response")(evaluator)
        self.assertEqual("SUPPORTED", parsed_eval["label"])
        self.assertEqual("PRESENT", parsed_eval["system_fingerprint_status"])

        missing = dict(generator)
        missing.pop("system_fingerprint")
        with self.assertRaises(openrouter_a1.ResponseValidationError):
            openrouter_a1.validate_generator_response(missing)

    def test_provider_identity_secret_scan_cost_and_retry_policy(self) -> None:
        import openrouter_a1

        metadata = {
            "provider": "OpenAI",
            "provider_attempts": [{"provider": "OpenAI", "status": "success"}],
            "model": "openai/gpt-4.1-mini-2025-04-14",
            "total_cost": "0.0025",
            "fallback": False,
        }
        metadata["requested"] = "openai/gpt-4.1-mini"
        metadata["routing_strategy"] = "direct"
        identity = self.require_function(openrouter_a1, "validate_provider_identity")(
            requested_model="openai/gpt-4.1-mini",
            required_canonical_slug="openai/gpt-4.1-mini-2025-04-14",
            response_model="openai/gpt-4.1-mini-2025-04-14",
            openrouter_metadata=metadata,
        )
        self.assertEqual(["OpenAI"], identity["providers_observed"])
        self.assertFalse(identity["fallback_observed"])

        cost = self.require_function(openrouter_a1, "select_billed_cost")(
            {"usage": {"cost": "0.0019"}}, metadata
        )
        self.assertEqual(Decimal("0.0025"), cost)
        self.assertTrue(self.require_function(openrouter_a1, "is_retryable_status")(429))
        self.assertFalse(openrouter_a1.is_retryable_status(401))

        scan = self.require_function(openrouter_a1, "assert_secret_free")
        scan({"safe": "redacted request"}, secret="actual-secret")
        with self.assertRaises(openrouter_a1.SecretLeakError):
            scan({"value": "actual-secret"}, secret="actual-secret")
        with self.assertRaises(openrouter_a1.SecretLeakError):
            scan({"Authorization": "Bearer actual-secret"}, secret="actual-secret")

    def test_live_embedded_router_metadata_is_normalized_strictly(self) -> None:
        import openrouter_a1
        import run_a1

        response = {
            "model": "openai/gpt-4.1-mini",
            "provider": "OpenAI",
            "openrouter_metadata": {
                "requested": "openai/gpt-4.1-mini",
                "strategy": "direct",
                "attempt": 1,
                "endpoints": {
                    "available": [
                        {
                            "model": "openai/gpt-4.1-mini-2025-04-14",
                            "provider": "OpenAI",
                            "selected": True,
                        }
                    ],
                    "total": 3,
                },
            },
        }
        metadata = run_a1.merged_metadata(response, None)
        self.assertEqual("OpenAI", metadata["provider"])
        identity = openrouter_a1.validate_provider_identity(
            requested_model="openai/gpt-4.1-mini",
            required_canonical_slug="openai/gpt-4.1-mini-2025-04-14",
            response_model=response["model"],
            openrouter_metadata=metadata,
        )
        self.assertEqual(["OpenAI"], identity["providers_observed"])
        self.assertFalse(identity["fallback_observed"])

        second_attempt = json.loads(json.dumps(metadata))
        second_attempt["attempt"] = 2
        with self.assertRaises(openrouter_a1.ResponseValidationError):
            openrouter_a1.validate_provider_identity(
                requested_model="openai/gpt-4.1-mini",
                required_canonical_slug="openai/gpt-4.1-mini-2025-04-14",
                response_model=response["model"],
                openrouter_metadata=second_attempt,
            )

        multiple_selected = json.loads(json.dumps(metadata))
        multiple_selected["endpoints"]["available"].append(
            {
                "model": "openai/gpt-4.1-mini-2025-04-14",
                "provider": "OpenAI",
                "selected": True,
            }
        )
        with self.assertRaises(openrouter_a1.ResponseValidationError):
            openrouter_a1.validate_provider_identity(
                requested_model="openai/gpt-4.1-mini",
                required_canonical_slug="openai/gpt-4.1-mini-2025-04-14",
                response_model=response["model"],
                openrouter_metadata=multiple_selected,
            )

    def test_response_routing_evidence_cannot_be_overridden_by_generation(self) -> None:
        import openrouter_a1
        import run_a1

        response = {
            "model": "openai/gpt-4.1-mini",
            "provider": "Azure",
            "openrouter_metadata": {
                "requested": "openai/gpt-4.1-mini",
                "strategy": "direct",
                "attempt": 1,
                "endpoints": {
                    "available": [
                        {
                            "model": "openai/gpt-4.1-mini-2025-04-14",
                            "provider": "Azure",
                            "selected": True,
                        }
                    ]
                },
            },
        }
        generation = {
            "data": {
                "provider": "OpenAI",
                "provider_attempts": [{"provider": "OpenAI", "status": "success"}],
                "fallback": False,
                "total_cost": "0.001",
            }
        }
        metadata = run_a1.merged_metadata(response, generation)
        self.assertEqual("Azure", metadata["provider"])
        self.assertNotIn("provider_attempts", metadata)
        self.assertNotIn("fallback", metadata)
        self.assertEqual("0.001", metadata["total_cost"])
        with self.assertRaises(openrouter_a1.ResponseValidationError):
            openrouter_a1.validate_provider_identity(
                requested_model="openai/gpt-4.1-mini",
                required_canonical_slug="openai/gpt-4.1-mini-2025-04-14",
                response_model=response["model"],
                openrouter_metadata=metadata,
            )

    def test_client_explicitly_disables_sdk_retries(self) -> None:
        import openrouter_a1

        client = self.require_function(openrouter_a1, "create_openrouter_client")(
            "test-key-not-a-real-secret"
        )
        self.assertEqual(0, client.max_retries)

    def test_attempt_names_use_global_index_and_real_role(self) -> None:
        import openrouter_a1

        attempt_name = self.require_function(openrouter_a1, "attempt_filename")
        self.assertEqual("attempt_001_generator.json", attempt_name(1, "generator"))
        self.assertEqual(
            "attempt_003_evidence_support_evaluator.json",
            attempt_name(3, "evidence_support_evaluator"),
        )
        with self.assertRaises(ValueError):
            attempt_name(2, "retry")

    def test_unknown_billing_uses_nonzero_conservative_numeric_cost(self) -> None:
        import openrouter_a1

        estimate = self.require_function(openrouter_a1, "conservative_attempt_cost")(
            "generator", openrouter_a1.build_generator_call_spec()["request_body"]
        )
        self.assertIsInstance(estimate, Decimal)
        self.assertGreater(estimate, Decimal("0"))
        event = self.require_function(openrouter_a1, "cost_event")(
            attempt_index=1,
            role="generator",
            cost=estimate,
            billing_status="CONSERVATIVE_UNVERIFIED",
        )
        serialized = json.loads(json.dumps(openrouter_a1.json_number_ready(event)))
        self.assertIsInstance(serialized["cost_usd"], (int, float))
        self.assertGreater(serialized["cost_usd"], 0)

    def test_r003_reconciliation_event_is_deterministic_and_uses_event_key(self) -> None:
        import openrouter_a1

        build = self.require_function(openrouter_a1, "build_r003_reconciliation_event")
        first = build("source-run", "a" * 64)
        second = build("source-run", "a" * 64)
        self.assertEqual(first, second)
        self.assertEqual("A1_R003_ATTEMPT_RECONCILIATION", first["event"])
        self.assertEqual(64, len(first["event_id"]))
        self.assertIsInstance(first["reported_cost_usd"], (int, float))

    def test_persistent_research_paths_reject_c_drive(self) -> None:
        import openrouter_a1

        guard = self.require_function(openrouter_a1, "assert_allowed_persistent_path")
        guard(Path(r"D:\research\artifact.json"))
        guard(Path(r"E:\research\artifact.json"))
        with self.assertRaises(ValueError):
            guard(Path(r"C:\research\artifact.json"))

    def test_manifest_and_zip_exclude_self_references(self) -> None:
        import openrouter_a1

        build_manifest = self.require_function(openrouter_a1, "build_manifest")
        build_zip = self.require_function(openrouter_a1, "build_handoff_zip")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "result.json").write_text("{}\n", encoding="utf-8")
            manifest = build_manifest(root)
            archive = build_zip(root, manifest)
            manifest_text = manifest.read_text(encoding="utf-8")
            self.assertIn("result.json", manifest_text)
            self.assertNotIn("SHA256SUMS", manifest_text)
            self.assertNotIn("r004_handoff.zip", manifest_text)
            with zipfile.ZipFile(archive) as bundle:
                names = bundle.namelist()
            self.assertEqual(["SHA256SUMS", "result.json"], sorted(names))
            self.assertNotIn("r004_handoff.zip", names)

    def test_evaluator_artifacts_are_absent_when_not_dispatched(self) -> None:
        import openrouter_a1

        status = self.require_function(openrouter_a1, "undispatched_evaluator_state")()
        self.assertEqual(
            "NOT_DISPATCHED_DUE_TO_GENERATOR_FAILURE",
            status["evaluator_dispatch_status"],
        )
        self.assertEqual([], status["artifact_names"])

    def test_runner_initial_result_uses_r004_contract_and_separate_identities(self) -> None:
        import run_a1

        result = self.require_function(run_a1, "initial_result")(
            Path(r"D:\evidence\run"), Path(r"D:\implementation\run")
        )
        self.assertEqual(
            "cp0_02_03_a1_openrouter_provider_compatibility_r004",
            result["contract_id"],
        )
        self.assertEqual(2, result["required_call_count"])
        self.assertEqual("openai/gpt-4.1-mini", result["generator_request_model_id"])
        self.assertEqual(
            "openai/gpt-4.1-mini-2025-04-14",
            result["generator_required_canonical_slug"],
        )
        self.assertEqual("openai/gpt-4.1", result["evaluator_request_model_id"])
        self.assertEqual(
            "openai/gpt-4.1-2025-04-14",
            result["evaluator_required_canonical_slug"],
        )
        self.assertIsInstance(result["a1_cost_usd"], (int, float))

    def test_runner_reconciliation_is_idempotent(self) -> None:
        import openrouter_a1
        import run_a1

        with tempfile.TemporaryDirectory() as temporary:
            ledger = Path(temporary) / "budget_events.jsonl"
            ledger.write_text(
                '{"cumulative_settled_usd":0.0,"event":"BUDGET_INIT"}\n',
                encoding="utf-8",
            )
            event = openrouter_a1.build_r003_reconciliation_event("source-run", "b" * 64)
            first = self.require_function(run_a1, "ensure_reconciliation")(ledger, event)
            second = run_a1.ensure_reconciliation(ledger, event)
            self.assertEqual("APPENDED", first["status"])
            self.assertEqual("ALREADY_PRESENT", second["status"])
            self.assertEqual(2, len(ledger.read_text(encoding="utf-8").splitlines()))

    def test_runner_appends_one_numeric_cost_event_per_attempt(self) -> None:
        import run_a1

        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "openrouter_cost_events.jsonl"
            event = {
                "attempt_index": 1,
                "role": "generator",
                "cost_usd": Decimal("0.00125"),
                "billing_status": "CONFIRMED_BILLED",
            }
            self.require_function(run_a1, "append_jsonl_event")(
                path, event, secret="not-present"
            )
            rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
            self.assertEqual(1, len(rows))
            self.assertIsInstance(rows[0]["cost_usd"], (int, float))
            self.assertEqual(0.00125, rows[0]["cost_usd"])

    def test_runner_sanitizes_error_without_headers_or_secret(self) -> None:
        import run_a1

        class Response:
            status_code = 429
            text = '{"error":{"code":429,"message":"retry later"},"request_id":"req-safe"}'
            headers = {"Authorization": "Bearer actual-secret", "Set-Cookie": "secret"}

            def json(self):
                return json.loads(self.text)

        class Failure(RuntimeError):
            response = Response()

        sanitized = self.require_function(run_a1, "sanitize_exception")(
            Failure("actual-secret"), secret="actual-secret"
        )
        serialized = json.dumps(sanitized)
        self.assertEqual(429, sanitized["http_status"])
        self.assertEqual("req-safe", sanitized["request_id"])
        self.assertNotIn("actual-secret", serialized)
        self.assertNotIn("Authorization", serialized)
        self.assertNotIn("Cookie", serialized)

    def test_secret_scan_allows_scanner_source_but_rejects_real_credential(self) -> None:
        import run_a1

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "scanner.py").write_text(
                'blocked = {"authorization"}\nheader = "Authorization: " + "Bearer placeholder"\n',
                encoding="utf-8",
            )
            run_a1.scan_delivery_secrets(root, secret="real-runtime-secret")
            (root / "leak.txt").write_text("real-runtime-secret", encoding="utf-8")
            with self.assertRaises(Exception):
                run_a1.scan_delivery_secrets(root, secret="real-runtime-secret")

    def test_provider_identity_ignores_nonprovider_endpoint_name(self) -> None:
        import openrouter_a1

        metadata = {
            "requested": "openai/gpt-4.1-mini",
            "provider": "OpenAI",
            "routing_strategy": "direct",
            "fallback": False,
            "provider_attempts": [
                {"provider": "OpenAI", "name": "gpt-4.1-mini-production-endpoint"}
            ],
        }
        identity = openrouter_a1.validate_provider_identity(
            requested_model="openai/gpt-4.1-mini",
            required_canonical_slug="openai/gpt-4.1-mini-2025-04-14",
            response_model="openai/gpt-4.1-mini",
            openrouter_metadata=metadata,
        )
        self.assertEqual(["OpenAI"], identity["providers_observed"])

    def test_delivery_secret_scan_can_scan_its_own_source_tree(self) -> None:
        import run_a1

        runtime_secret = "".join(["runtime", "-secret", "-that-is-not-in-source"])
        run_a1.scan_delivery_secrets(
            Path(run_a1.__file__).resolve().parent,
            secret=runtime_secret,
        )

    def test_catalog_rejects_duplicate_standard_id_bound_to_another_slug(self) -> None:
        import openrouter_a1

        catalog = {
            "data": [
                {
                    "id": "openai/gpt-4.1-mini",
                    "canonical_slug": "openai/gpt-4.1-mini-2025-04-14",
                },
                {
                    "id": "openai/gpt-4.1-mini",
                    "canonical_slug": "openai/gpt-4.1-mini-2099-01-01",
                },
                {
                    "id": "openai/gpt-4.1",
                    "canonical_slug": "openai/gpt-4.1-2025-04-14",
                },
            ]
        }
        with self.assertRaises(openrouter_a1.CatalogIdentityError):
            openrouter_a1.validate_catalog(catalog)

    def test_provider_identity_requires_direct_strategy_attempt_and_no_fallback(self) -> None:
        import openrouter_a1

        base = {
            "requested": "openai/gpt-4.1-mini",
            "provider": "OpenAI",
            "routing_strategy": "direct",
            "fallback": False,
            "provider_attempts": [{"provider": "OpenAI", "status": "success"}],
        }
        for missing in ("routing_strategy", "fallback", "provider_attempts"):
            metadata = dict(base)
            metadata.pop(missing)
            with self.subTest(missing=missing):
                with self.assertRaises(openrouter_a1.ResponseValidationError):
                    openrouter_a1.validate_provider_identity(
                        requested_model="openai/gpt-4.1-mini",
                        required_canonical_slug="openai/gpt-4.1-mini-2025-04-14",
                        response_model="openai/gpt-4.1-mini",
                        openrouter_metadata=metadata,
                    )

    def test_every_dispatch_is_admitted_against_a1_hard_ceiling(self) -> None:
        import run_a1

        admit = self.require_function(run_a1, "admit_billable_dispatch")
        admit(
            opening=Decimal("0"),
            running=Decimal("0.010"),
            planned_upper_bound=Decimal("0.005"),
        )
        with self.assertRaises(run_a1.StopGate):
            admit(
                opening=Decimal("0"),
                running=Decimal("0.049"),
                planned_upper_bound=Decimal("0.002"),
            )

    def test_ledger_conflict_is_detected_before_local_attempt_artifacts(self) -> None:
        import run_a1

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            ledger = root / "budget_events.jsonl"
            ledger.write_text(
                '{"cumulative_settled_usd":0.0,"event":"BUDGET_INIT"}\n',
                encoding="utf-8",
            )
            state = {
                "opening": Decimal("0"),
                "running": Decimal("0"),
                "opening_hash": "0" * 64,
                "current_hash": "f" * 64,
                "attempt_events_appended": 0,
            }
            attempt = {
                "attempt_index": 1,
                "role": "generator",
                "timestamp_utc": "2026-09-02T00:00:00Z",
                "request_model_id": "openai/gpt-4.1-mini",
                "cost_usd": Decimal("0.001"),
                "billing_status": "CONFIRMED_BILLED",
            }
            with self.assertRaises(run_a1.StopGate):
                run_a1.settle_attempt(
                    execution_dir=root,
                    ledger=ledger,
                    run_id="a1_test_deadbeef",
                    attempt=attempt,
                    ledger_state=state,
                    secret="safe-secret",
                )
            self.assertFalse((root / "attempts").exists())
            self.assertFalse((root / "openrouter_cost_events.jsonl").exists())

    def test_legacy_raw_http_response_json_is_used_and_http_200_is_settled(self) -> None:
        import openrouter_a1
        import run_a1

        class Raw:
            status_code = 200
            http_response = SimpleNamespace(json=lambda: [])

            def parse(self, *, to):
                raise ValueError("SDK model parser must not be used for gateway JSON")

        class Create:
            def create(self, **kwargs):
                return Raw()

        client = SimpleNamespace(
            chat=SimpleNamespace(
                completions=SimpleNamespace(
                    with_raw_response=SimpleNamespace(create=Create().create)
                )
            )
        )
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            ledger = root / "budget_events.jsonl"
            ledger.write_text(
                '{"cumulative_settled_usd":0.0,"event":"BUDGET_INIT"}\n',
                encoding="utf-8",
            )
            ledger_hash = run_a1.sha256_bytes(ledger.read_bytes())
            state = {
                "opening": Decimal("0"),
                "running": Decimal("0"),
                "opening_hash": ledger_hash,
                "current_hash": ledger_hash,
                "attempt_events_appended": 0,
            }
            try:
                with self.assertRaises(openrouter_a1.ResponseValidationError):
                    run_a1.dispatch_role(
                        client=client,
                        call=openrouter_a1.build_generator_call_spec(),
                        role="generator",
                        required_canonical_slug=openrouter_a1.GENERATOR_CANONICAL_SLUG,
                        execution_dir=root,
                        ledger=ledger,
                        run_id="a1_test_deadbeef",
                        counters={"attempts": 0, "retry_used": False},
                        ledger_state=state,
                        secret="safe-secret",
                    )
            except run_a1.StopGate as exc:
                self.fail(
                    "LegacyAPIResponse HTTP 200 JSON was misclassified as "
                    f"transport failure: {exc}"
                )
            self.assertTrue((root / "attempts" / "attempt_001_generator.json").is_file())
            self.assertEqual(1, len(run_a1.read_jsonl(root / "openrouter_cost_events.jsonl")))
            self.assertEqual(1, run_a1._ledger_attempt_count(ledger, "a1_test_deadbeef"))

    def test_storage_headroom_and_result_schema_are_enforced(self) -> None:
        import run_a1

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.require_function(run_a1, "validate_storage_headroom")(
                [root], minimum_bytes=1
            )
            with self.assertRaises(run_a1.StopGate):
                run_a1.validate_storage_headroom([root], minimum_bytes=10**30)
        result = run_a1.initial_result(
            Path(r"D:\evidence\run"), Path(r"D:\implementation\run")
        )
        self.require_function(run_a1, "validate_result_schema")(result)
        result["a1_cost_usd"] = "0.0"
        with self.assertRaises(ValueError):
            run_a1.validate_result_schema(result)

    def test_fingerprint_failure_status_is_explicit(self) -> None:
        import run_a1

        status = self.require_function(run_a1, "fingerprint_failure_status")
        self.assertEqual("MISSING_FIELD", status(response_received=True))
        self.assertEqual(
            "NOT_OBSERVED_REQUEST_FAILED", status(response_received=False)
        )

    def test_reconciliation_rejects_opening_snapshot_race(self) -> None:
        import openrouter_a1
        import run_a1

        with tempfile.TemporaryDirectory() as temporary:
            ledger = Path(temporary) / "budget_events.jsonl"
            ledger.write_text(
                '{"cumulative_settled_usd":0.0,"event":"BUDGET_INIT"}\n',
                encoding="utf-8",
            )
            event = openrouter_a1.build_r003_reconciliation_event("source-run", "c" * 64)
            with self.assertRaises(run_a1.StopGate):
                run_a1.ensure_reconciliation(
                    ledger, event, expected_opening_hash="0" * 64
                )
            self.assertEqual(1, len(ledger.read_text(encoding="utf-8").splitlines()))

    def test_raw_non_2xx_error_preserves_status_and_body(self) -> None:
        import run_a1

        class Raw:
            status_code = 400
            text = '{"error":{"code":"bad_model","message":"rejected"}}'

            def json(self):
                return json.loads(self.text)

        sanitized = run_a1.sanitize_exception(
            run_a1.RawHTTPStatusError(Raw()), secret="safe-secret"
        )
        self.assertEqual(400, sanitized["http_status"])
        self.assertEqual("bad_model", sanitized["openrouter_error_code"])
        self.assertEqual("rejected", sanitized["sanitized_error_body"]["error"]["message"])

    def test_finalization_never_hides_controller_accounting_mismatch(self) -> None:
        import run_a1

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            ledger = root / "budget_events.jsonl"
            ledger.write_text(
                '{"cumulative_settled_usd":0.0,"event":"BUDGET_INIT"}\n',
                encoding="utf-8",
            )
            state = {
                "opening": Decimal("0"),
                "running": Decimal("0"),
                "opening_hash": run_a1.sha256_bytes(ledger.read_bytes()),
                "current_hash": run_a1.sha256_bytes(ledger.read_bytes()),
                "attempt_events_appended": 0,
            }
            result = run_a1.initial_result(root, root)
            result["execution_status"] = "EXECUTED"
            result["verdict"] = "PASS_OPENROUTER_COMPATIBLE"
            original_ledger = run_a1.LEDGER
            run_a1.LEDGER = ledger
            try:
                payload = run_a1.finalize(
                    execution_dir=root,
                    implementation_dir=root,
                    run_id="a1_test_deadbeef",
                    result=result,
                    ledger_state=state,
                    reconciliation=None,
                    controller_attempt_count=1,
                    secret="safe-secret",
                )
            finally:
                run_a1.LEDGER = original_ledger
            self.assertEqual(
                "NOT_EXECUTED_CP0_19_LEDGER_UNAVAILABLE",
                payload["result"]["verdict"],
            )
            self.assertEqual(1, payload["result"]["billable_attempt_count"])


if __name__ == "__main__":
    unittest.main()
