import json
from pathlib import Path
import unittest

from cp0_20_runner import DEFERRED_STATUS, build_handler_registry, classify_registry
from verdict import compute_core_verdict


HANDOFF = Path(r"D:\WKU_CIS\Advanced Artificial Intelligence\incoming\CP0-20\full_preflight\r001")


class RunnerRegistryTests(unittest.TestCase):
    def test_registry_has_37_handlers_28_local_and_9_deferred(self):
        registry = json.loads((HANDOFF / "cp0_20_test_registry_v1.json").read_text(encoding="utf-8"))
        plan = json.loads((HANDOFF / "CP0-20_Full_PreflightOnly_Test_Execution_Plan_20260812.json").read_text(encoding="utf-8"))
        classified = classify_registry(registry, plan)
        handlers = build_handler_registry(registry)
        self.assertEqual(37, len(handlers))
        self.assertEqual(28, len(classified["local"]))
        self.assertEqual(9, len(classified["deferred"]))
        self.assertEqual(set(plan["defer_to_core_execute_test_ids"]), {x for x, h in handlers.items() if h["predicate_status"] == DEFERRED_STATUS})

    def test_preflight_cannot_compute_core_pass(self):
        result = compute_core_verdict({"S00-001": "PASS"}, mode="PreflightOnly")
        self.assertEqual("CORE_VERDICT_NOT_COMPUTABLE_BEFORE_CORE_EXECUTE", result["status"])
        self.assertFalse(result["core_smoke_pass"])


if __name__ == "__main__":
    unittest.main()
