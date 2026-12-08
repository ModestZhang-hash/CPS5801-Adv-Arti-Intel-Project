from __future__ import annotations

import hashlib
import importlib
import pathlib
import unittest


IMPLEMENTATION_ROOT = pathlib.Path(__file__).resolve().parent
PACKAGE_ROOT = IMPLEMENTATION_ROOT.parents[1]
MODULE_NAME = "option_a_eligibility"

EXPECTED_NEWLY_EXCLUDED_IDS = {
    "5a7b23ca554299042af8f703",
    "5ab6b2fb5542995eadef0060",
    "5ae0e2df5542990adbacf6b1",
    "5a8d6138554299585d9e37c7",
    "5ab740165542992aa3b8c7fa",
    "5ae7e8ef5542994a481bbe05",
    "5a84517355429933447460d5",
    "5a7e5b2455429934daa2fc10",
    "5a846921554299123d8c2243",
    "5add66475542992200553af1",
    "5a847c91554299123d8c2268",
    "5a7b629555429927d897bfa4",
    "5a80577a5542996402f6a4e9",
    "5a8164fb5542995ce29dcbf6",
    "5abe4bb855429965af743eb8",
    "5a90abc355429933b8a2058a",
    "5ab6460b5542995eadeeff96",
    "5a8a317455429930ff3c0cef",
}


def require_implementation(test_case: unittest.TestCase):
    try:
        return importlib.import_module(MODULE_NAME)
    except ModuleNotFoundError:
        test_case.fail(
            "Option A implementation module is absent; expected RED failure"
        )


def valid_record(
    *,
    record_id: str = "record-1",
    supporting_titles: list[str] | None = None,
    supporting_sent_ids: list[int] | None = None,
    context_titles: list[str] | None = None,
    context_sentences: list[list[str]] | None = None,
    qtype: str = "bridge",
    level: str = "medium",
    answer: str = "answer",
) -> dict:
    return {
        "id": record_id,
        "question": "Question?",
        "answer": answer,
        "type": qtype,
        "level": level,
        "supporting_facts": {
            "title": supporting_titles or ["Alpha"],
            "sent_id": (
                supporting_sent_ids
                if supporting_sent_ids is not None
                else [0]
            ),
        },
        "context": {
            "title": context_titles or ["Alpha"],
            "sentences": context_sentences or [["a0", "a1"]],
        },
    }


class OptionARecordRuleTests(unittest.TestCase):
    def evaluate(self, row: dict) -> dict:
        implementation = require_implementation(self)
        return implementation.evaluate_record(row, "shard.parquet", 7)

    def test_exact_title_matching_does_not_trim_or_casefold(self) -> None:
        row = valid_record(
            supporting_titles=[" alpha "],
            context_titles=["Alpha"],
        )

        result = self.evaluate(row)

        self.assertFalse(result["all_supporting_fact_titles_resolve_exactly"])
        self.assertFalse(result["option_a_reference_eligible"])
        self.assertIn(
            "SUPPORTING_FACT_TITLE_NOT_FOUND",
            result["all_exclusion_reason_codes"],
        )

    def test_zero_and_last_sentence_indices_are_valid(self) -> None:
        row = valid_record(
            supporting_titles=["Alpha", "Alpha"],
            supporting_sent_ids=[0, 1],
        )

        result = self.evaluate(row)

        self.assertTrue(result["all_supporting_fact_sent_ids_valid"])
        self.assertEqual(result["unresolved_reference_count"], 0)
        self.assertTrue(result["pre_ambiguity_review_eligible"])

    def test_sent_id_equal_to_sentence_count_is_excluded(self) -> None:
        row = valid_record(supporting_sent_ids=[2])

        result = self.evaluate(row)

        self.assertFalse(result["all_supporting_fact_sent_ids_valid"])
        self.assertIn(
            "SUPPORTING_FACT_SENT_ID_OUT_OF_RANGE",
            result["all_exclusion_reason_codes"],
        )
        self.assertTrue(result["newly_excluded_by_option_a"])
        self.assertFalse(result["pre_ambiguity_review_eligible"])

    def test_negative_sent_id_is_excluded(self) -> None:
        row = valid_record(supporting_sent_ids=[-1])

        result = self.evaluate(row)

        self.assertFalse(result["all_supporting_fact_sent_ids_valid"])
        self.assertEqual(result["unresolved_reference_count"], 1)
        self.assertIn(
            "SUPPORTING_FACT_SENT_ID_OUT_OF_RANGE",
            result["all_exclusion_reason_codes"],
        )

    def test_title_not_found_is_excluded(self) -> None:
        row = valid_record(
            supporting_titles=["Missing"],
            context_titles=["Alpha"],
        )

        result = self.evaluate(row)

        self.assertFalse(result["option_a_reference_eligible"])
        self.assertEqual(result["unresolved_reference_count"], 1)
        self.assertIn(
            "SUPPORTING_FACT_TITLE_NOT_FOUND",
            result["all_exclusion_reason_codes"],
        )

    def test_valid_multi_support_record_passes(self) -> None:
        row = valid_record(
            supporting_titles=["Alpha", "Beta", "Alpha"],
            supporting_sent_ids=[0, 1, 1],
            context_titles=["Alpha", "Beta"],
            context_sentences=[["a0", "a1"], ["b0", "b1"]],
        )

        result = self.evaluate(row)

        self.assertEqual(result["supporting_fact_reference_count"], 3)
        self.assertEqual(result["resolved_reference_count"], 3)
        self.assertTrue(result["preliminary_eligible"])
        self.assertTrue(result["pre_ambiguity_review_eligible"])
        self.assertEqual(result["all_exclusion_reason_codes"], [])

    def test_one_invalid_reference_excludes_whole_record(self) -> None:
        row = valid_record(
            supporting_titles=["Alpha", "Beta"],
            supporting_sent_ids=[0, 2],
            context_titles=["Alpha", "Beta"],
            context_sentences=[["a0"], ["b0"]],
        )

        result = self.evaluate(row)

        self.assertEqual(result["resolved_reference_count"], 1)
        self.assertEqual(result["unresolved_reference_count"], 1)
        self.assertTrue(result["newly_excluded_by_option_a"])
        self.assertFalse(result["pre_ambiguity_review_eligible"])

    def test_already_ineligible_affected_record_is_not_newly_excluded(self) -> None:
        row = valid_record(level="easy", supporting_sent_ids=[2])

        result = self.evaluate(row)

        self.assertFalse(result["preliminary_eligible"])
        self.assertTrue(result["option_a_excluded"])
        self.assertFalse(result["newly_excluded_by_option_a"])
        self.assertFalse(result["pre_ambiguity_review_eligible"])


class FrozenDatasetIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        implementation = require_implementation(cls)
        shard_root = (
            PACKAGE_ROOT / "execution" / "raw" / "hotpotqa_h1"
        )
        cls.implementation = implementation
        cls.scan = implementation.scan_shards(
            [
                shard_root / "train-00000-of-00002.parquet",
                shard_root / "train-00001-of-00002.parquet",
            ]
        )

    def test_frozen_counts_reconcile_without_double_counting(self) -> None:
        summary = self.scan["summary"]

        self.assertEqual(summary["total_record_count"], 90_447)
        self.assertEqual(summary["preliminary_eligible_count"], 67_506)
        self.assertEqual(summary["unresolved_reference_record_count"], 22)
        self.assertEqual(summary["newly_excluded_by_option_a_count"], 18)
        self.assertEqual(
            summary["affected_already_preliminarily_ineligible_count"],
            4,
        )
        self.assertEqual(
            summary["PRE_AMBIGUITY_REVIEW_CANDIDATE_COUNT"],
            67_488,
        )

    def test_exact_18_newly_excluded_ids_are_identified(self) -> None:
        actual = {
            row["record_id"]
            for row in self.scan["records"]
            if row["newly_excluded_by_option_a"]
        }

        self.assertEqual(actual, EXPECTED_NEWLY_EXCLUDED_IDS)

    def test_eligible_id_order_is_canonical_shard_then_row(self) -> None:
        eligible_rows = [
            row
            for row in self.scan["records"]
            if row["pre_ambiguity_review_eligible"]
        ]
        keys = [
            (row["source_shard"], row["row_index_within_shard"])
            for row in eligible_rows
        ]

        self.assertEqual(len(eligible_rows), 67_488)
        self.assertEqual(keys, sorted(keys))
        self.assertEqual(
            self.scan["eligible_ids"],
            [row["record_id"] for row in eligible_rows],
        )

    def test_canonical_manifest_hash_is_stable(self) -> None:
        arguments = {
            "scan_summary": self.scan["summary"],
            "raw_manifest_filename": "hotpotqa_h1_raw_dataset_manifest.json",
            "raw_manifest_sha256": (
                "a767a9b7b13822cfc39028a210f5a71aa779f80ae72966ccf3e098ad5d4fc8bb"
            ),
            "raw_shards": [
                {
                    "filename": "train-00001-of-00002.parquet",
                    "byte_size": 166_162_479,
                    "sha256": (
                        "713661628434fbb19fff7392e2e321e4ed107e3c7c7784d0690946e5f722763f"
                    ),
                },
                {
                    "filename": "train-00000-of-00002.parquet",
                    "byte_size": 165_624_177,
                    "sha256": (
                        "76d3bb3048a7cc73c1958107c0c5872a00d7e7d00c105b81e92f6769e7822e68"
                    ),
                },
            ],
            "runtime_identity": {
                "python_version": "3.13.14",
                "architecture": "AMD64",
                "standard_gil_enabled": True,
                "pyarrow_version": "25.0.0",
                "arrow_cpp_version": "25.0.0",
            },
            "implementation_identity": {
                "filename": "option_a_eligibility.py",
                "sha256": "0" * 64,
            },
            "generated_utc": "2026-07-30T00:00:00Z",
        }

        first = self.implementation.build_processed_manifest(**arguments)
        second = self.implementation.build_processed_manifest(**arguments)
        first_bytes = self.implementation.canonical_json_bytes(first)
        second_bytes = self.implementation.canonical_json_bytes(second)

        self.assertEqual(first, second)
        self.assertEqual(first_bytes, second_bytes)
        self.assertEqual(
            hashlib.sha256(first_bytes).hexdigest(),
            hashlib.sha256(second_bytes).hexdigest(),
        )


if __name__ == "__main__":
    unittest.main()
