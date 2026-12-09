from __future__ import annotations

import sys
import tempfile
import unittest
import json
from decimal import Decimal
from pathlib import Path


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
                "model": "openai/gpt-4.1-mini-2025-04-14",
                "temperature": 0.2,
                "top_p": 1.0,
                "max_completion_tokens": 200,
                "n": 1,
                "frequency_penalty": 0.0,
                "presence_penalty": 0.0,
                "store": False,
                "stream": False,
            },
            {key: call["request_body"][key] for key in (
                "model",
                "temperature",
                "top_p",
                "max_completion_tokens",
                "n",
                "frequency_penalty",
                "presence_penalty",
                "store",
                "stream",
            )},
        )
        for forbidden in ("seed", "tools", "plugins", "models"):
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

        self.assertEqual("openai/gpt-4.1-2025-04-14", body["model"])
        self.assertEqual(0, body["temperature"])
        self.assertEqual(1, body["top_p"])
        self.assertEqual(128, body["max_completion_tokens"])
        self.assertEqual(1, body["n"])
        self.assertIs(body["store"], False)
        self.assertIs(body["stream"], False)
        for forbidden in ("seed", "tools", "plugins", "models"):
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
            self.assertIn("r003", created.parts)
            self.assertNotIn("r002", created.parts)
            with self.assertRaises(openrouter_a1.OutputCollision):
                create_run_directory(
                    root,
                    utc_stamp="20260901T023000Z",
                    random_hex="deadbeef",
                )

    def test_budget_state_inherits_opening_total_and_admits_normal_path(self) -> None:
        import openrouter_a1

        ledger = (
            openrouter_a1.PROJECT_ROOT
            / "execution"
            / "natural_rgb_first_formal_cluster"
            / "r001"
            / "budget_events.jsonl"
        )
        read_budget_state = self.require_function(openrouter_a1, "read_budget_state")
        estimate_normal_path_cost = self.require_function(
            openrouter_a1, "estimate_normal_path_cost"
        )
        admit_budget = self.require_function(openrouter_a1, "admit_budget")
        build_evaluator_call_spec = self.require_function(
            openrouter_a1, "build_evaluator_call_spec"
        )
        state = read_budget_state(ledger)
        estimate = estimate_normal_path_cost(
            openrouter_a1.build_generator_call_spec()["request_body"],
            build_evaluator_call_spec("LANTERN")["request_body"],
        )

        self.assertEqual(Decimal("0"), state["opening_cumulative_usd"])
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
        }
        identity = self.require_function(openrouter_a1, "validate_provider_identity")(
            requested_model="openai/gpt-4.1-mini-2025-04-14",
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


if __name__ == "__main__":
    unittest.main()
