from __future__ import annotations

import copy
import hashlib
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

from cp0_06b_core import normalize_record
from cp0_06b_layer1_adapter import (
    adapt_physical_record,
    canonical_logical_record_bytes,
)
from r3_test_support import HQA_HASH, RGB_HASH, RGB_PAYLOAD_BYTES, physical_inventory_lineage


class AdapterPositiveTests(unittest.TestCase):
    def adapt(self, space: str):
        physical, inventory, lineage, entry = physical_inventory_lineage(space)
        return adapt_physical_record(space, physical, inventory, lineage, entry)

    def test_valid_rgbn_physical_record_is_accepted(self):
        self.assertEqual(self.adapt("rgbn")["retrievable_payload"], {"text": "Hello"})

    def test_valid_rgbc_physical_record_is_accepted(self):
        self.assertEqual(self.adapt("rgbc")["payload_sha256"], RGB_HASH)

    def test_valid_hqan_physical_record_is_accepted(self):
        self.assertEqual(self.adapt("hqan")["payload_sha256"], HQA_HASH)

    def test_rgbn_static_mapping_is_exact(self):
        logical = self.adapt("rgbn")
        self.assertEqual((logical["dataset_id"], logical["snapshot_role"]), ("rgb", "natural_source"))

    def test_hqan_static_mapping_is_exact(self):
        logical = self.adapt("hqan")
        self.assertEqual((logical["dataset_id"], logical["snapshot_role"]), ("hotpotqa", "natural_source"))

    def test_rgbc_static_mapping_uses_a1_token(self):
        logical = self.adapt("rgbc")
        self.assertEqual(logical["snapshot_role"], "original_benchmark_controlled_evidence")

    def test_rgb_payload_is_text_object_preserving_exact_physical_text(self):
        payload = self.adapt("rgbn")["retrievable_payload"]
        self.assertEqual(payload, {"text": "Hello"})
        self.assertNotIsInstance(payload, str)

    def test_hotpotqa_payload_preserves_title(self):
        self.assertEqual(self.adapt("hqan")["retrievable_payload"]["title"], "T")

    def test_hotpotqa_payload_preserves_sentence_order_and_cardinality(self):
        self.assertEqual(self.adapt("hqan")["retrievable_payload"]["sentences"], [" A ", "B"])

    def test_rgb_payload_hash_is_canonical_text_object_without_lf(self):
        self.assertEqual(RGB_PAYLOAD_BYTES, b'{"text":"Hello"}')
        self.assertEqual(self.adapt("rgbn")["payload_sha256"], "ef73ae6a8b47cd3601ab3fad1fb8099eec54599cd43fc1b131df61bf50438a7e")

    def test_hotpotqa_payload_hash_is_compact_sorted_json(self):
        self.assertEqual(self.adapt("hqan")["payload_sha256"], "f73e50ae8b0538d10bb7339179cc76959087bb479622866c551b11d7573af2ff")

    def test_logical_record_has_exact_five_fields(self):
        self.assertEqual(set(self.adapt("rgbn")), {"dataset_id", "snapshot_role", "layer1_occurrence_key", "retrievable_payload", "payload_sha256"})

    def test_adapter_output_is_accepted_by_existing_normalization(self):
        logical = self.adapt("rgbn")
        result = normalize_record("rgbn", logical, "snapshot", "a" * 64)
        self.assertEqual(result["body_normalized"], "Hello")

    def test_adapter_does_not_mutate_input_objects(self):
        physical, inventory, lineage, entry = physical_inventory_lineage("hqan")
        before = copy.deepcopy((physical, inventory, lineage, entry))
        adapt_physical_record("hqan", physical, inventory, lineage, entry)
        self.assertEqual((physical, inventory, lineage, entry), before)

    def test_repeated_adaptation_is_deterministic(self):
        args = physical_inventory_lineage("rgbc")
        self.assertEqual(adapt_physical_record("rgbc", *args), adapt_physical_record("rgbc", *args))

    def test_canonical_logical_record_has_one_lf(self):
        encoded = canonical_logical_record_bytes(self.adapt("rgbn"))
        self.assertTrue(encoded.endswith(b"\n"))
        self.assertFalse(encoded.endswith(b"\n\n"))
        self.assertEqual(json.loads(encoded), self.adapt("rgbn"))

    def test_canonical_logical_keys_are_sorted(self):
        encoded = canonical_logical_record_bytes(self.adapt("rgbn"))
        self.assertTrue(encoded.startswith(b'{"dataset_id":'))


if __name__ == "__main__":
    unittest.main()
