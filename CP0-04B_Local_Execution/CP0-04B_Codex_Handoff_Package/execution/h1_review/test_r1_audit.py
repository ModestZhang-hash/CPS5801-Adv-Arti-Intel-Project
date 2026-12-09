from __future__ import annotations

import pathlib
import sys
import unittest


REVIEW_ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(REVIEW_ROOT))

import r1_audit


class SupportingFactDiagnosticTests(unittest.TestCase):
    def test_out_of_range_reference_remains_in_preliminary_pool(self) -> None:
        row = {
            "id": "record-1",
            "question": "Question?",
            "answer": "Answer",
            "type": "bridge",
            "level": "hard",
            "supporting_facts": {"title": ["Alpha"], "sent_id": [2]},
            "context": {"title": ["Alpha"], "sentences": [["a0"]]},
        }

        result = r1_audit.diagnose_record(row, "shard.parquet", 7)

        self.assertTrue(result["counted_inside_reported_67506"])
        self.assertEqual(
            result["diagnostic_reason_codes"],
            ["SUPPORTING_FACT_SENT_ID_OUT_OF_RANGE"],
        )
        self.assertEqual(result["supporting_fact_reference_count"], 1)
        self.assertEqual(result["resolved_reference_count"], 0)
        self.assertEqual(result["unresolved_reference_count"], 1)
        self.assertEqual(result["unresolved_references"][0]["sent_id"], 2)
        self.assertEqual(
            result["unresolved_references"][0][
                "matching_context_sentence_count"
            ],
            1,
        )

    def test_casefold_title_match_is_only_a_normalization_diagnostic(self) -> None:
        row = {
            "id": "record-2",
            "question": "Question?",
            "answer": "Answer",
            "type": "comparison",
            "level": "medium",
            "supporting_facts": {"title": ["alpha"], "sent_id": [0]},
            "context": {"title": ["Alpha"], "sentences": [["a0"]]},
        }

        result = r1_audit.diagnose_record(row, "shard.parquet", 8)

        self.assertEqual(
            result["diagnostic_reason_codes"],
            [
                "SUPPORTING_FACT_TITLE_NOT_FOUND",
                "EXACT_TITLE_MISMATCH_NORMALIZATION_SUSPECTED",
            ],
        )
        self.assertEqual(
            result["unresolved_references"][0][
                "available_matching_context_title_candidates"
            ],
            ["Alpha"],
        )
        self.assertTrue(result["counted_inside_reported_67506"])

    def test_length_mismatch_is_not_machine_readable_or_preliminary_eligible(
        self,
    ) -> None:
        row = {
            "id": "record-3",
            "question": "Question?",
            "answer": "Answer",
            "type": "bridge",
            "level": "hard",
            "supporting_facts": {
                "title": ["Alpha", "Beta"],
                "sent_id": [0],
            },
            "context": {
                "title": ["Alpha", "Beta"],
                "sentences": [["a0"], ["b0"]],
            },
        }

        result = r1_audit.diagnose_record(row, "shard.parquet", 9)

        self.assertFalse(result["supporting_facts_machine_readable"])
        self.assertFalse(result["counted_inside_reported_67506"])
        self.assertEqual(
            result["diagnostic_reason_codes"],
            ["SUPPORTING_FACT_TITLE_AND_SENT_ID_LENGTH_MISMATCH"],
        )

    def test_duplicate_context_title_is_reported_without_repair(self) -> None:
        row = {
            "id": "record-4",
            "question": "Question?",
            "answer": "Answer",
            "type": "bridge",
            "level": "hard",
            "supporting_facts": {"title": ["Alpha"], "sent_id": [0]},
            "context": {
                "title": ["Alpha", "Alpha"],
                "sentences": [["a0"], ["a1"]],
            },
        }

        result = r1_audit.diagnose_record(row, "shard.parquet", 10)

        self.assertFalse(result["context_machine_readable"])
        self.assertEqual(
            result["diagnostic_reason_codes"],
            ["DUPLICATE_CONTEXT_TITLE_AMBIGUITY"],
        )
        self.assertTrue(result["counted_inside_reported_67506"])


class SummaryTests(unittest.TestCase):
    def test_summary_reconciles_inside_and_outside_counts(self) -> None:
        records = [
            {
                "shard_filename": "a.parquet",
                "type": "bridge",
                "level": "hard",
                "answer_is_yes_no": False,
                "counted_inside_reported_67506": True,
                "diagnostic_reason_codes": [
                    "SUPPORTING_FACT_SENT_ID_OUT_OF_RANGE"
                ],
            },
            {
                "shard_filename": "b.parquet",
                "type": "bridge",
                "level": "easy",
                "answer_is_yes_no": False,
                "counted_inside_reported_67506": False,
                "diagnostic_reason_codes": [
                    "SUPPORTING_FACT_TITLE_NOT_FOUND"
                ],
            },
        ]

        result = r1_audit.summarize_unresolved(records)

        self.assertEqual(result["total_affected_records"], 2)
        self.assertEqual(result["affected_records_inside_67506"], 1)
        self.assertEqual(result["affected_records_outside_67506"], 1)
        self.assertEqual(
            result[
                "COUNTERFACTUAL_COUNT_IF_CHAT_LATER_EXCLUDES_ALL_AFFECTED_ELIGIBLE_RECORDS"
            ],
            67505,
        )


if __name__ == "__main__":
    unittest.main()
