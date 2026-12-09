import json
import sys
import unittest
from decimal import Decimal
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "source_contract" / "CP0-20_12_Canonical_Artifact_Source_Payloads_20260812.json"
sys.path.insert(0, str(ROOT / "implementation"))

from validate_canonical_artifacts import (
    enforce_append_only,
    validate_logging_contract,
    validate_log_record_fields,
)
from validate_cross_artifact_consistency import (
    admission_decision,
    authoritative_cost,
    cluster_anomaly_required,
    soft_warning_required,
    validate_historical_price_binding,
)
from execution_guard import ExecutionGuard, ProhibitedOperation


class LoggingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        payloads = json.loads(SOURCE.read_text(encoding="utf-8"))["payloads"]
        cls.schema = payloads["cp0_18_logging_schema_v1.json"]
        cls.storage = payloads["cp0_18_logging_storage_contract_v1.json"]

    def test_protocol_record_types_and_annotator_02_contract_are_preserved(self):
        result = validate_logging_contract(self.schema, self.storage)
        self.assertTrue(result["pass"])
        self.assertEqual(14, result["protocol_record_type_count"])
        self.assertTrue(result["api_attempts_present"])
        self.assertTrue(result["annotator_02_retained"])
        self.assertTrue(result["self_hash_cycle_absent"])

    def test_secret_fields_are_rejected(self):
        for name in ("api_key", "authorization", "proxy_authorization", "cookie", "set_cookie"):
            with self.subTest(name=name):
                self.assertFalse(validate_log_record_fields("api_attempts", {name: "secret"}, self.schema)["valid"])

    def test_raw_overwrite_and_unlinked_correction_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "overwrite"):
            enforce_append_only({"r1"}, {"record_id": "r1"})
        with self.assertRaisesRegex(ValueError, "prior"):
            enforce_append_only({"r1"}, {"record_id": "r2", "correction": True})
        result = enforce_append_only({"r1"}, {"record_id": "r2", "correction": True, "prior_record_id": "r1"})
        self.assertTrue(result["valid"])


class BudgetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        payloads = json.loads(SOURCE.read_text(encoding="utf-8"))["payloads"]
        cls.price = payloads["cp0_19_frozen_price_table_20260812.json"]
        cls.ledger = payloads["cp0_19_budget_ledger_contract_v1.json"]

    def test_exact_decimal_cost_and_cached_fallback(self):
        first = authoritative_cost(self.price, "gpt-4.1-mini-2025-04-14", 1_000_000, None, 1_000_000)
        second = authoritative_cost(self.price, "gpt-4.1-2025-04-14", 1_000_000, 250_000, 500_000)
        self.assertIsInstance(first, Decimal)
        self.assertEqual(Decimal("2.00"), first)
        self.assertEqual(Decimal("5.625"), second)

    def test_cached_tokens_greater_than_input_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "cached"):
            authoritative_cost(self.price, "gpt-4.1-mini-2025-04-14", 10, 11, 0)

    def test_warning_ceiling_whole_cluster_and_anomaly_rules(self):
        self.assertFalse(soft_warning_required(self.ledger, Decimal("9.99")))
        self.assertTrue(soft_warning_required(self.ledger, Decimal("10.00")))
        self.assertTrue(admission_decision(self.ledger, Decimal("19"), Decimal("0"), Decimal("1"))["admit"])
        self.assertFalse(admission_decision(self.ledger, Decimal("19"), Decimal("0.5"), Decimal("1"))["admit"])
        self.assertFalse(admission_decision(self.ledger, Decimal("0"), Decimal("0"), None)["admit"])
        self.assertFalse(cluster_anomaly_required(self.ledger, Decimal("1.00")))
        self.assertTrue(cluster_anomaly_required(self.ledger, Decimal("1.01")))

    def test_historical_events_cannot_be_repriced(self):
        self.assertTrue(validate_historical_price_binding("a" * 64, "a" * 64))
        with self.assertRaisesRegex(ValueError, "repricing"):
            validate_historical_price_binding("a" * 64, "b" * 64)


class GuardTests(unittest.TestCase):
    def test_every_prohibited_execution_path_fails_closed(self):
        guard = ExecutionGuard()
        for operation in ("network", "openai", "model", "seed_5801", "confirmatory", "full_preflight", "core_smoke", "pilot"):
            with self.subTest(operation=operation):
                with self.assertRaises(ProhibitedOperation):
                    guard.attempt(operation)
        self.assertEqual(0, guard.api_calls)
        self.assertEqual(0, guard.network_calls)


if __name__ == "__main__":
    unittest.main()
