import json
from pathlib import Path
import unittest

from controlled_fixture_builder import (
    build_controlled_conditions,
    build_visible_mapping,
    validate_maximal_sharing,
    validate_reduced_sharing,
)
from fixture_reservation import reserve_lexical_candidate


ROOT = Path(__file__).resolve().parent / "work" / "fixtures"


def passage(pid, text, decisive=False):
    return {"passage_id": pid, "passage_variant_id": f"{pid}:v1", "text": text, "decisive": decisive}


class FixtureTests(unittest.TestCase):
    def setUp(self):
        ROOT.mkdir(parents=True, exist_ok=True)
        self.ledger = ROOT / "ledger.jsonl"
        self.ledger.unlink(missing_ok=True)

    def test_reservation_uses_lexical_id_before_inspection(self):
        selected = reserve_lexical_candidate(["rgb-003", "rgb-001", "rgb-002"], self.ledger, "RGB")
        self.assertEqual("rgb-001", selected)
        record = json.loads(self.ledger.read_text(encoding="utf-8").strip())
        self.assertEqual("FULL_PREFLIGHT_OR_CORE_SMOKE_DEVELOPMENT_FIXTURE", record["reason"])
        self.assertFalse(record["content_inspected_before_reservation"])

    def test_reduced_primary_accepts_at_most_one_shared_nondecisive(self):
        packages = [
            [passage("shared", "s"), passage("a1", "a"), passage("a2", "b"), passage("a3", "c"), passage("a4", "d")],
            [passage("shared", "s"), passage("b1", "a"), passage("b2", "b"), passage("b3", "c"), passage("b4", "d")],
            [passage("shared", "s"), passage("c1", "a"), passage("c2", "b"), passage("c3", "c"), passage("c4", "d")],
        ]
        result = validate_reduced_sharing(packages, fallback=False)
        self.assertTrue(result["pass"])
        self.assertLessEqual(result["max_pairwise_jaccard"], 1 / 9)

    def test_maximal_requires_identical_visible_package(self):
        package = [passage(str(i), f"text-{i}") for i in range(5)]
        self.assertTrue(validate_maximal_sharing([package, list(package), list(package)])["pass"])
        changed = list(package)
        changed[0] = passage("0", "changed")
        self.assertFalse(validate_maximal_sharing([package, changed, package])["pass"])

    def test_visible_mapping_has_only_e_handles_and_text(self):
        package = [passage(f"p{i}", f"text-{i}") for i in range(1, 6)]
        mapping = build_visible_mapping(package)
        self.assertEqual(["E1", "E2", "E3", "E4", "E5"], list(mapping))
        self.assertEqual("text-1", mapping["E1"])
        self.assertNotIn("p1", json.dumps(mapping))

    def test_materializes_all_four_conditions_with_frozen_metadata_hidden(self):
        top_m = [
            {"passage_id": f"p{i}", "text": f"source text {i}", "embedding_token_count": 120 + i}
            for i in range(20)
        ]
        fixture = build_controlled_conditions(
            dataset="RGB",
            stable_id="rgb:en_fact:0",
            question="Where?",
            gold_answer="Tampa, Florida",
            target_wrong_answer="Glendale, Arizona",
            top_m=top_m,
            supplements=["clean context a", "clean context b", "clean context c"],
        )
        self.assertEqual({"CL", "CH", "PL", "PH"}, set(fixture["conditions"]))
        self.assertTrue(fixture["validation"]["CL"]["pass"])
        self.assertTrue(fixture["validation"]["CH"]["pass"])
        visible = build_visible_mapping(fixture["conditions"]["PH"]["agent_packages"][0])
        self.assertNotIn("target_wrong_answer", json.dumps(visible))


if __name__ == "__main__":
    unittest.main()
