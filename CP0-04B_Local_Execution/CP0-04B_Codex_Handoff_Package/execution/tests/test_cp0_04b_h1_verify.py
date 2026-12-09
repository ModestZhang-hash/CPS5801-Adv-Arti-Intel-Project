from __future__ import annotations

import pathlib
import sys
import unittest

EXECUTION_ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EXECUTION_ROOT))

import cp0_04b_h1_verify as h1


class H1StructuralValidationTests(unittest.TestCase):
    def test_supporting_facts_dict_of_lists_is_machine_readable(self) -> None:
        value = {"title": ["Alpha", "Beta"], "sent_id": [0, 2]}
        facts, readable = h1.normalize_supporting_facts(value)

        self.assertTrue(readable)
        self.assertEqual(facts, [("Alpha", 0), ("Beta", 2)])

    def test_context_dict_of_lists_resolves_supporting_references(self) -> None:
        supporting = {"title": ["Alpha", "Beta"], "sent_id": [1, 0]}
        context = {
            "title": ["Alpha", "Beta"],
            "sentences": [["a0", "a1"], ["b0"]],
        }

        result = h1.evaluate_supporting_structure(supporting, context)

        self.assertTrue(result["present_machine_readable"])
        self.assertTrue(result["references_resolve_to_context"])

    def test_out_of_range_supporting_reference_is_reported(self) -> None:
        supporting = {"title": ["Alpha"], "sent_id": [2]}
        context = {"title": ["Alpha"], "sentences": [["a0"]]}

        result = h1.evaluate_supporting_structure(supporting, context)

        self.assertTrue(result["present_machine_readable"])
        self.assertFalse(result["references_resolve_to_context"])

    def test_eligibility_reasons_are_independent_and_overlap_capable(self) -> None:
        reasons = h1.eligibility_exclusion_reasons(
            qtype="other",
            level="easy",
            answer="yes",
            support_machine_readable=False,
        )

        self.assertEqual(
            reasons,
            [
                "TYPE_NOT_BRIDGE_OR_COMPARISON",
                "LEVEL_NOT_MEDIUM_OR_HARD",
                "YES_NO_ANSWER",
                "SUPPORTING_FACT_STRUCTURE_NOT_MACHINE_READABLE",
            ],
        )

    def test_valid_bridge_medium_record_has_no_exclusion_reason(self) -> None:
        self.assertEqual(
            h1.eligibility_exclusion_reasons(
                qtype="bridge",
                level="medium",
                answer="An answer",
                support_machine_readable=True,
            ),
            [],
        )


if __name__ == "__main__":
    unittest.main()
