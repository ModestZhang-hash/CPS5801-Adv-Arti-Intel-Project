import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PROJECT_ROOT = ROOT.parents[2]
A003_ROOT = Path(r"D:\A811\r001\a003")
sys.path.insert(0, str(ROOT / "implementation"))

from cp0_20_role_locators import reconcile_real_evidence


KNOWN_FALSE_POSITIVES = {
    "raw_rgb", "raw_hotpotqa", "raw_manifests", "hotpotqa_processed_eligibility",
    "layer1_rgb_natural", "layer1_hotpotqa_natural", "layer1_rgb_controlled",
    "layer2_rgb_natural", "layer2_hotpotqa_natural", "layer2_rgb_controlled",
    "passages_rgb_natural", "passages_hotpotqa_natural", "passages_rgb_controlled",
    "passage_manifests",
}

A003_ROLES = {
    "embedding_model_binding", "corpus_embeddings", "vector_index",
    "retriever_configuration", "retrieval_temperature", "tie_breaking_contract",
}

EXPECTED_TRUE_MISSING = {
    "generator_prompt", "generator_output_schema",
    "answer_equivalence_prompt", "answer_equivalence_schema",
    "evidence_support_prompt", "evidence_support_schema",
    "contradiction_prompt", "contradiction_schema",
    "logging_schema", "logging_storage_contract",
    "frozen_price_table", "budget_ledger_contract",
}


class RealEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records, cls.summary = reconcile_real_evidence(PROJECT_ROOT, A003_ROOT)
        cls.by_role = {item["artifact_role"]: item for item in cls.records}

    def test_all_40_roles_are_reconciled_once(self):
        self.assertEqual(40, len(self.records))
        self.assertEqual(40, len(self.by_role))

    def test_all_14_known_false_positives_resolve_from_complete_real_evidence(self):
        for role in sorted(KNOWN_FALSE_POSITIVES):
            with self.subTest(role=role):
                record = self.by_role[role]
                self.assertEqual("VERIFIED_PRESENT", record["materialization_status"])
                self.assertTrue(record["canonical_selected_solution"])
                self.assertTrue(record["selected_evidence"])

    def test_a003_roles_resolve_from_hash_bound_external_evidence(self):
        for role in sorted(A003_ROLES):
            with self.subTest(role=role):
                self.assertEqual("VERIFIED_PRESENT", self.by_role[role]["materialization_status"])
        self.assertEqual(
            "ACCEPTED_LOGICAL_INDEX",
            self.by_role["vector_index"]["resolution_form"],
        )
        self.assertEqual(0.1, self.by_role["retrieval_temperature"]["semantic_record"]["canonical_value"])
        self.assertEqual(
            "score descending, exact-score ties by passage_id ascending",
            self.by_role["tie_breaking_contract"]["semantic_record"]["canonical_value"],
        )

    def test_true_missing_roles_have_targeted_nonempty_evidence(self):
        actual_missing = {
            item["artifact_role"]
            for item in self.records
            if item["materialization_status"] == "VERIFIED_MISSING"
        }
        self.assertEqual(EXPECTED_TRUE_MISSING, actual_missing)
        for role in sorted(EXPECTED_TRUE_MISSING):
            with self.subTest(role=role):
                record = self.by_role[role]
                self.assertTrue(record["searched_evidence"])
                self.assertTrue(record["authority_sources_checked"])
                self.assertTrue(record["technical_roots_checked"])
                self.assertTrue(record["why_candidates_insufficient"])

    def test_no_genuine_ambiguity_or_materialization_pending_remains(self):
        self.assertEqual(0, self.summary["genuine_ambiguity_count"])
        self.assertEqual(0, self.summary["materialization_pending_count"])
        self.assertEqual(12, self.summary["verified_missing_count"])
        self.assertEqual(20, self.summary["corrected_gap_count"])

    def test_not_applicable_and_implementation_created_axes_are_preserved(self):
        statuses = [item["materialization_status"] for item in self.records]
        self.assertEqual(4, statuses.count("NOT_APPLICABLE"))
        self.assertEqual(4, statuses.count("NOT_YET_CREATED"))

    def test_zero_dispatch_contract_is_explicit(self):
        self.assertEqual(0, self.summary["network_calls"])
        self.assertEqual(0, self.summary["api_calls"])
        self.assertFalse(self.summary["seed_5801_executed"])
        self.assertFalse(self.summary["core_smoke_executed"])
        self.assertFalse(self.summary["pilot_executed"])


if __name__ == "__main__":
    unittest.main()
