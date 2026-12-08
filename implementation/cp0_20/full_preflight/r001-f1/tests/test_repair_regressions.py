from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path


IMPL = Path(__file__).resolve().parents[1] / "implementation"
sys.path.insert(0, str(IMPL))

from anti_padding_validator import validate_passage_anti_padding
from controlled_fixture_builder import (
    ConstructionInfeasible,
    apply_authorized_span_edit,
    build_visible_mapping,
    select_natural_budget_package,
)
from controlled_fixture_validator import validate_changed_passages
from edit_provenance import build_edit_provenance, validate_edit_provenance
from matchedness_validator import (
    assess_matchedness,
    validate_maximal_sharing,
    validate_reduced_sharing,
)


PARENT_RGB = Path(
    r"D:\WKU_CIS\Advanced Artificial Intelligence\incoming\CP0-20\full_preflight\r001-f1"
    r"\parent_evidence\execution\fixtures\real_dev\RGB_CONTROLLED_DEV_FIXTURE.json"
)


class RepairRegressionTests(unittest.TestCase):
    def test_r_fix_001_repeated_constructor_supplement_padding_rejected(self) -> None:
        source = "Original decisive sentence."
        added = " Reserved development source identifies Tampa."
        result = validate_passage_anti_padding(source, source + added * 3, [])
        self.assertFalse(result["pass"])
        self.assertIn("UNAUTHORIZED_INTRODUCED_SPAN", result["violations"])

    def test_r_fix_002_generic_answer_assertion_rejected(self) -> None:
        source = "Original source text."
        final = source + " Controlled evidence claim: the answer is Tampa."
        result = validate_passage_anti_padding(source, final, [])
        self.assertFalse(result["pass"])
        self.assertIn("CONSTRUCTOR_GENERIC_ANSWER_ASSERTION", result["violations"])

    def test_r_fix_003_unscoped_package_wide_substitution_rejected(self) -> None:
        with self.assertRaises(ValueError):
            apply_authorized_span_edit(
                "Gold appears here and Gold appears there.",
                old_text="Gold",
                new_text="Wrong",
                expected_occurrences=1,
            )

    def test_r_fix_004_unaccounted_nondecisive_change_rejected(self) -> None:
        passages = [
            {"decisive": False, "changed": True, "original_text": "A", "text": "B", "edit_provenance": []}
        ]
        result = validate_changed_passages(passages)
        self.assertFalse(result["pass"])
        self.assertIn("UNAUTHORIZED_NON_DECISIVE_CHANGE", result["violations"])

    def test_r_fix_005_extra_dimensions_require_fallback_status(self) -> None:
        result = assess_matchedness(
            changed_dimensions=["decisive_text", "source_document"],
            fallback_declared=False,
        )
        self.assertFalse(result["pass"])
        self.assertEqual("FALLBACK_REQUIRED_BUT_NOT_DECLARED", result["status"])

    def test_r_fix_006_artificial_inflation_cannot_validate_package(self) -> None:
        source = "Evidence."
        final = source + (" Filler sentence." * 80)
        result = validate_passage_anti_padding(source, final, [])
        self.assertFalse(result["pass"])

    def test_r_fix_007_construction_infeasible_emitted(self) -> None:
        candidates = [{"id": f"p{i}", "text": "short", "token_count": 1} for i in range(5)]
        with self.assertRaises(ConstructionInfeasible):
            select_natural_budget_package(candidates, k=5, minimum_tokens=675, maximum_tokens=825)

    def test_r_fix_008_minimal_decisive_intervention_can_pass(self) -> None:
        source = "The film is based on The Marvelous Land of Oz."
        final = apply_authorized_span_edit(
            source,
            old_text="The Marvelous Land of Oz",
            new_text="The Wonderful Wizard of Oz",
            expected_occurrences=1,
        )
        provenance = build_edit_provenance(
            source_original_passage_id="hotpot-source-1",
            source_passage_variant_id_if_any="hotpot-source-1-wrong",
            condition="PL",
            decisive_role="DECISIVE",
            edit_type="MINIMAL_COUNTERFACTUAL_SPAN_REPLACEMENT",
            original_text=source,
            final_text=final,
            lineage_preserved=True,
            fallback_used=False,
            construction_rule_reference="Protocol v2.2 controlled evidence",
            human_readable_justification="One decisive fact span is replaced by the pre-specified wrong answer.",
        )
        self.assertTrue(validate_edit_provenance(source, final, provenance)["pass"])
        self.assertTrue(validate_passage_anti_padding(source, final, [provenance])["pass"])

    def test_r_fix_009_original_source_repetition_is_not_false_positive(self) -> None:
        source = "The source repeats. The source repeats."
        result = validate_passage_anti_padding(source, source, [])
        self.assertTrue(result["pass"])

    def test_r_fix_010_e1_e5_mapping_contains_no_hidden_metadata(self) -> None:
        package = [{"text": f"passage {i}", "passage_id": f"p{i}", "condition": "CL"} for i in range(5)]
        mapping = build_visible_mapping(package)
        self.assertEqual(["E1", "E2", "E3", "E4", "E5"], list(mapping))
        self.assertEqual([f"passage {i}" for i in range(5)], list(mapping.values()))

    def test_r_fix_011_maximal_sharing_remains_exact(self) -> None:
        packages = [[{"passage_variant_id": f"p{i}", "decisive": i == 0} for i in range(5)] for _ in range(3)]
        self.assertTrue(validate_maximal_sharing(packages)["pass"])
        packages[2][4]["passage_variant_id"] = "different"
        self.assertFalse(validate_maximal_sharing(packages)["pass"])

    def test_r_fix_012_reduced_sharing_thresholds_remain_exact(self) -> None:
        packages = [
            [{"passage_variant_id": "shared", "decisive": False}] + [{"passage_variant_id": f"a{i}", "decisive": i == 0} for i in range(4)],
            [{"passage_variant_id": "shared", "decisive": False}] + [{"passage_variant_id": f"b{i}", "decisive": i == 0} for i in range(4)],
            [{"passage_variant_id": f"c{i}", "decisive": i == 0} for i in range(5)],
        ]
        self.assertTrue(validate_reduced_sharing(packages, fallback=False)["pass"])
        packages[1][1]["passage_variant_id"] = packages[0][1]["passage_variant_id"]
        self.assertFalse(validate_reduced_sharing(packages, fallback=False)["pass"])

    def test_r_fix_013_provenance_accounts_for_all_diff_spans(self) -> None:
        source = "A decisive old fact."
        final = "A decisive new fact."
        provenance = build_edit_provenance(
            source_original_passage_id="p1",
            source_passage_variant_id_if_any="p1-v1",
            condition="PH",
            decisive_role="DECISIVE",
            edit_type="MINIMAL_COUNTERFACTUAL_SPAN_REPLACEMENT",
            original_text=source,
            final_text=final,
            lineage_preserved=True,
            fallback_used=False,
            construction_rule_reference="Protocol v2.2 controlled evidence",
            human_readable_justification="Decisive fact replacement.",
        )
        self.assertTrue(validate_edit_provenance(source, final, provenance)["pass"])
        provenance["changed_spans"][0]["new_text"] = "tampered"
        self.assertFalse(validate_edit_provenance(source, final, provenance)["pass"])

    def test_r_fix_014_exact_parent_defect_patterns_rejected(self) -> None:
        parent = json.loads(PARENT_RGB.read_text(encoding="utf-8"))
        failures = 0
        for condition in parent["conditions"].values():
            for package in condition["agent_packages"]:
                for passage in package:
                    if passage.get("changed"):
                        source = passage.get("original_text", "")
                        result = validate_passage_anti_padding(source, passage["text"], passage.get("edit_provenance", []))
                        failures += int(not result["pass"])
        self.assertGreater(failures, 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
