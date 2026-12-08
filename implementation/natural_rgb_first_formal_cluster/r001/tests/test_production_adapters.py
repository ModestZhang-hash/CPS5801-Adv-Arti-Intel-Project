from __future__ import annotations

import unittest

from production_adapters import (
    AdapterError,
    build_evaluator_body,
    build_generator_body,
    credential_available,
    load_real_rgb_questions,
    parse_generator_response,
)


class ProductionAdapterTests(unittest.TestCase):
    def test_real_source_reader_builds_500_stable_rgb_questions(self) -> None:
        records = load_real_rgb_questions()
        self.assertEqual(len(records), 500)
        self.assertEqual(records[0]["question_id"], "rgb:en_fact:0")
        self.assertEqual(records[0]["question"], "Super Bowl 2021 location")
        self.assertEqual(records[0]["reference"], "Tampa, Florida")
        self.assertEqual(records[-1]["question_id"], "rgb:en_refine:299")

    def test_generator_body_matches_frozen_field_representation(self) -> None:
        evidence = {f"E{i}": f"text {i}" for i in range(1, 6)}
        body = build_generator_body("run_1", 101, "Question?", evidence)
        self.assertEqual(
            list(body),
            ["model", "messages", "temperature", "top_p", "max_completion_tokens", "n", "stream", "store", "response_format"],
        )
        self.assertEqual(body["model"], "gpt-4.1-mini-2025-04-14")
        self.assertNotIn("seed", body)
        self.assertNotIn("frequency_penalty", body)

    def test_answer_equivalence_uses_exact_frozen_four_field_firewall(self) -> None:
        body = build_evaluator_body(
            "answer_equivalence",
            answer_a_raw="Paris",
            answer_a_normalized="paris",
            answer_b_raw="PARIS",
            answer_b_normalized="paris",
        )
        self.assertEqual(body["model"], "gpt-4.1-2025-04-14")
        self.assertIn("Answer A raw: Paris", body["messages"][1]["content"])
        with self.assertRaises(AdapterError):
            build_evaluator_body(
                "answer_equivalence",
                question="Where?",
                answer_a_raw="Paris",
                answer_a_normalized="paris",
                answer_b_raw="PARIS",
                answer_b_normalized="paris",
            )

    def test_evidence_support_rejects_gold_and_requires_exact_evidence(self) -> None:
        fields = {"question": "Q", "agent_answer": "A", **{f"E{i}": str(i) for i in range(1, 6)}}
        body = build_evaluator_body("evidence_support", **fields)
        self.assertIn("E5: 5", body["messages"][1]["content"])
        with self.assertRaises(AdapterError):
            build_evaluator_body("evidence_support", **fields, gold_answer="G")

    def test_generator_parser_separates_raw_and_parsed_and_enforces_semantics(self) -> None:
        raw = {
            "id": "chatcmpl-test",
            "model": "gpt-4.1-mini-2025-04-14",
            "choices": [{"finish_reason": "stop", "message": {"content": '{"final_answer":"Paris","cited_evidence_ids":["E1"],"brief_support_statement":"E1 supports it.","insufficient_evidence":false}'}}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
        }
        parsed = parse_generator_response(raw)
        self.assertEqual(parsed["parsed_output"]["final_answer"], "Paris")
        self.assertEqual(parsed["raw_response"], raw)
        broken = dict(raw)
        broken["choices"] = [{"finish_reason": "stop", "message": {"content": '{"final_answer":"x","cited_evidence_ids":[],"brief_support_statement":"","insufficient_evidence":true}'}}]
        with self.assertRaises(AdapterError):
            parse_generator_response(broken)

    def test_credential_precheck_reports_presence_without_value(self) -> None:
        self.assertFalse(credential_available())


if __name__ == "__main__":
    unittest.main()
