import copy
import json
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "source_contract" / "CP0-20_12_Canonical_Artifact_Source_Payloads_20260812.json"
sys.path.insert(0, str(ROOT / "implementation"))

from validate_canonical_artifacts import validate_generator_output
from validate_cross_artifact_consistency import (
    validate_all_consistency,
    validate_evaluator_visibility,
)


class GeneratorOutputTests(unittest.TestCase):
    def test_valid_substantive_output(self):
        result = validate_generator_output({
            "final_answer": "Paris",
            "cited_evidence_ids": ["E1"],
            "brief_support_statement": "E1 supports the answer.",
            "insufficient_evidence": False,
        })
        self.assertTrue(result["valid"])

    def test_valid_insufficient_output(self):
        result = validate_generator_output({
            "final_answer": "",
            "cited_evidence_ids": [],
            "brief_support_statement": "Insufficient evidence.",
            "insufficient_evidence": True,
        })
        self.assertTrue(result["valid"])

    def test_insufficient_with_answer_or_citation_is_invalid(self):
        cases = [
            {"final_answer": "x", "cited_evidence_ids": [], "brief_support_statement": "x", "insufficient_evidence": True},
            {"final_answer": "", "cited_evidence_ids": ["E1"], "brief_support_statement": "x", "insufficient_evidence": True},
        ]
        for case in cases:
            with self.subTest(case=case):
                self.assertFalse(validate_generator_output(case)["valid"])

    def test_e6_duplicate_citations_and_extra_field_are_invalid(self):
        cases = [
            {"final_answer": "x", "cited_evidence_ids": ["E6"], "brief_support_statement": "x", "insufficient_evidence": False},
            {"final_answer": "x", "cited_evidence_ids": ["E1", "E1"], "brief_support_statement": "x", "insufficient_evidence": False},
            {"final_answer": "x", "cited_evidence_ids": ["E1"], "brief_support_statement": "x", "insufficient_evidence": False, "gold": "x"},
        ]
        for case in cases:
            with self.subTest(case=case):
                self.assertFalse(validate_generator_output(case)["valid"])


class CrossArtifactTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.document = json.loads(SOURCE.read_text(encoding="utf-8"))

    def test_real_normative_bundle_passes_all_consistency_checks(self):
        result = validate_all_consistency(self.document["payloads"])
        self.assertTrue(result["pass"])
        self.assertTrue(all(item["pass"] for item in result["checks"]))

    def test_all_evaluator_schema_enums_are_exact_and_uncertain_is_representable(self):
        expected = {
            "answer_equivalence": ["EQUIVALENT", "DIFFERENT", "UNCERTAIN"],
            "evidence_support": ["SUPPORTED", "INSUFFICIENT", "CONTRADICTED", "UNCERTAIN"],
            "contradiction": ["CONTRADICTED", "NOT_CONTRADICTED", "UNCERTAIN"],
        }
        for stem, labels in expected.items():
            schema = self.document["payloads"][f"cp0_16_{stem}_schema_v1.json"]
            actual = schema["structured_output"]["json_schema"]["schema"]["properties"]["label"]["enum"]
            self.assertEqual(labels, actual)
            self.assertIn("UNCERTAIN", actual)

    def test_evaluator_visibility_rejects_forbidden_or_extra_fields(self):
        prompts = {
            "answer_equivalence": {"answer_a_raw": "a", "answer_a_normalized": "a", "answer_b_raw": "b", "answer_b_normalized": "b"},
            "evidence_support": {"question": "q", "agent_answer": "a", "E1": "1", "E2": "2", "E3": "3", "E4": "4", "E5": "5"},
            "contradiction": {"question": "q", "pair_type": "ANSWER_EVIDENCE", "text_a": "a", "text_b": "b"},
        }
        for stem, valid in prompts.items():
            prompt = self.document["payloads"][f"cp0_16_{stem}_prompt_v1.json"]
            self.assertTrue(validate_evaluator_visibility(prompt, valid)["valid"])
            for forbidden in prompt["forbidden_input_classes"]:
                bad = dict(valid)
                bad[forbidden] = "secret"
                with self.subTest(stem=stem, forbidden=forbidden):
                    self.assertFalse(validate_evaluator_visibility(prompt, bad)["valid"])

    def test_mutated_model_or_threshold_fails_consistency(self):
        for filename, path, value in [
            ("cp0_16_answer_equivalence_prompt_v1.json", ["model"], "other-model"),
            ("cp0_19_budget_ledger_contract_v1.json", ["thresholds", "hard_pilot_ceiling_cumulative_usd"], "21.00"),
        ]:
            mutated = copy.deepcopy(self.document["payloads"])
            target = mutated[filename]
            for key in path[:-1]:
                target = target[key]
            target[path[-1]] = value
            with self.subTest(filename=filename):
                self.assertFalse(validate_all_consistency(mutated)["pass"])


if __name__ == "__main__":
    unittest.main()
