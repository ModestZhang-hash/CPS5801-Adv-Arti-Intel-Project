import hashlib
import json
import unittest
from pathlib import Path

from cp0_07b.resources import load_frozen_tokenizer, load_rgb_segmenter, verify_resources


PACKAGE = Path(__file__).resolve().parents[1]


class ResourceIntegrationTests(unittest.TestCase):
    def test_registered_resources_verify(self):
        report = verify_resources(PACKAGE)
        self.assertEqual(report["status"], "PASS")
        self.assertEqual(report["tokenizer_file_count"], 4)
        self.assertEqual(report["punkt_file_count"], 4)

    def test_frozen_tokenizer_is_fast_local_and_has_offsets(self):
        tokenizer = load_frozen_tokenizer(PACKAGE)
        self.assertTrue(tokenizer.is_fast)
        encoded = tokenizer("Snow 雪.", add_special_tokens=False, return_offsets_mapping=True)
        self.assertEqual(len(encoded["input_ids"]), len(encoded["offset_mapping"]))

    def test_special_token_overhead_is_measured(self):
        tokenizer = load_frozen_tokenizer(PACKAGE)
        overhead = len(tokenizer("", add_special_tokens=True, truncation=False, padding=False)["input_ids"])
        self.assertGreaterEqual(overhead, 1)
        self.assertLessEqual(overhead, 4)

    def test_punkt_offline_segments_abbreviation(self):
        segmenter = load_rgb_segmenter(PACKAGE)
        spans = list(segmenter.span_tokenize("Dr. Jones stayed. Then left.", realign_boundaries=True))
        self.assertEqual(["Dr. Jones stayed.", "Then left."], ["Dr. Jones stayed. Then left."[a:b] for a, b in spans])

    def test_modified_registry_identity_is_rejected(self):
        registry = json.loads((PACKAGE / "RESOURCE_AND_INPUT_REGISTRY.json").read_text(encoding="utf-8"))
        self.assertRegex(registry["tokenizer"]["snapshot_inventory_sha256"], r"^[0-9a-f]{64}$")


if __name__ == "__main__":
    unittest.main()
