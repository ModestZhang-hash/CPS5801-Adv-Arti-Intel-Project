from decimal import Decimal
import json
from pathlib import Path
import unittest

from budget_guard import BudgetDenied, BudgetGuard, settled_cost
from logging_runtime import LogValidationError, append_canonical_record, validate_record


ROOT = Path(__file__).resolve().parent / "work" / "logging"


class LoggingBudgetTests(unittest.TestCase):
    def setUp(self):
        ROOT.mkdir(parents=True, exist_ok=True)
        self.log = ROOT / "records.jsonl"
        self.log.unlink(missing_ok=True)

    def test_logging_rejects_missing_field_and_secret(self):
        schema = {"required_fields": ["run_id", "model"], "secret_fields_prohibited": ["authorization"]}
        with self.assertRaises(LogValidationError):
            validate_record({"run_id": "r"}, schema)
        with self.assertRaises(LogValidationError):
            validate_record({"run_id": "r", "model": "m", "authorization": "Bearer secret"}, schema)

    def test_append_is_canonical_and_preserves_prior_record(self):
        append_canonical_record(self.log, {"z": 1, "a": 2})
        before = self.log.read_bytes()
        append_canonical_record(self.log, {"z": 3, "a": 4})
        after = self.log.read_bytes()
        self.assertTrue(after.startswith(before))
        self.assertEqual({"a": 2, "z": 1}, json.loads(after.splitlines()[0]))

    def test_decimal_cost_uses_uncached_cached_and_output_rates(self):
        cost = settled_cost(1_000_000, 250_000, 500_000, {"input": "2.00", "cached": "0.50", "output": "8.00"})
        self.assertEqual(Decimal("5.625"), cost)

    def test_over_budget_admission_denies_before_dispatch(self):
        guard = BudgetGuard(hard_ceiling="20.00", settled="19.50", reserved="0.25")
        with self.assertRaises(BudgetDenied):
            guard.admit("0.26")
        self.assertEqual(0, guard.dispatch_count)


if __name__ == "__main__":
    unittest.main()
