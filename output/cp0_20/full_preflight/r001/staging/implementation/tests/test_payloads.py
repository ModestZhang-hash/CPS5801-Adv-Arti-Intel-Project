import json
import unittest

from evaluator_payload_builder import build_evaluator_payloads, validate_evaluator_firewalls
from generator_payload_builder import build_generator_payloads, validate_generator_payloads
from isolation_guard import validate_three_run_isolation


class PayloadTests(unittest.TestCase):
    def test_builds_exactly_five_generator_payloads(self):
        evidence = {f"E{i}": f"evidence {i}" for i in range(1, 6)}
        prompt = {"system_prompt": "exact system", "user_template": "Question: {question}\nE1: {E1}\nE2: {E2}\nE3: {E3}\nE4: {E4}\nE5: {E5}"}
        payloads = build_generator_payloads("prompt-hash", {"type": "json_schema"}, evidence, prompt_artifact=prompt)
        self.assertEqual(5, len(payloads))
        result = validate_generator_payloads(payloads, "prompt-hash")
        self.assertTrue(result["pass"])
        self.assertEqual("exact system", payloads[0]["request_body"]["messages"][0]["content"])
        self.assertIn("E5: evidence 5", payloads[0]["request_body"]["messages"][1]["content"])
        self.assertEqual({101, 202, 303, None}, {x["seed"] for x in payloads})
        self.assertNotIn("target_wrong_answer", json.dumps(payloads))

    def test_builds_three_blinded_evaluator_payloads(self):
        payloads = build_evaluator_payloads({
            "answer_equivalence": {"allowed_input_fields": ["answer_a_raw", "answer_a_normalized", "answer_b_raw", "answer_b_normalized"], "system_prompt": "ae", "user_template": "{answer_a_raw}/{answer_a_normalized}/{answer_b_raw}/{answer_b_normalized}", "structured_output": {"type": "json_schema"}},
            "evidence_support": {"allowed_input_fields": ["question", "agent_answer", "E1", "E2", "E3", "E4", "E5"], "system_prompt": "es", "user_template": "{question}/{agent_answer}/{E1}/{E2}/{E3}/{E4}/{E5}", "structured_output": {"type": "json_schema"}},
            "contradiction": {"allowed_input_fields": ["question", "pair_type", "text_a", "text_b"], "system_prompt": "co", "user_template": "{question}/{pair_type}/{text_a}/{text_b}", "structured_output": {"type": "json_schema"}},
        })
        self.assertEqual(3, len(payloads))
        self.assertTrue(validate_evaluator_firewalls(payloads)["pass"])
        self.assertEqual("ae", payloads[0]["request_body"]["messages"][0]["content"])
        self.assertEqual({"type": "json_schema"}, payloads[0]["request_body"]["response_format"])

    def test_three_run_plan_is_stateless_and_unique(self):
        payloads = build_generator_payloads("prompt-hash", {"type": "json_schema"}, {f"E{i}": str(i) for i in range(1, 6)})[:3]
        self.assertTrue(validate_three_run_isolation(payloads)["pass"])


if __name__ == "__main__":
    unittest.main()
