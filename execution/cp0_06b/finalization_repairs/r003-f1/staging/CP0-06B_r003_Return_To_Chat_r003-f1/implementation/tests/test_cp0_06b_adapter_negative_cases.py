from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

from cp0_06b_core import CP0Error
from cp0_06b_layer1_adapter import adapt_physical_record
from r3_test_support import physical_inventory_lineage


class AdapterNegativeTests(unittest.TestCase):
    def assert_code(self, space, mutate, code):
        physical, inventory, lineage, entry = physical_inventory_lineage(space)
        mutate(physical, inventory, lineage, entry)
        with self.assertRaises(CP0Error) as caught:
            adapt_physical_record(space, physical, inventory, lineage, entry)
        self.assertEqual(caught.exception.code, code)

    def test_missing_rgb_occurrence_key(self):
        self.assert_code("rgbn", lambda p, *_: p.pop("layer1_occurrence_key"), "BLOCKED_LAYER1_SOURCE_UNIT_SCHEMA_MISMATCH")

    def test_missing_rgb_text(self):
        self.assert_code("rgbn", lambda p, *_: p.pop("text"), "BLOCKED_LAYER1_SOURCE_UNIT_SCHEMA_MISMATCH")

    def test_extra_rgb_field(self):
        self.assert_code("rgbn", lambda p, *_: p.update(question="leak"), "BLOCKED_LAYER1_SOURCE_UNIT_SCHEMA_MISMATCH")

    def test_non_string_rgb_text(self):
        self.assert_code("rgbn", lambda p, *_: p.update(text=7), "BLOCKED_LAYER1_SOURCE_UNIT_SCHEMA_MISMATCH")

    def test_empty_occurrence_key(self):
        self.assert_code("rgbn", lambda p, *_: p.update(layer1_occurrence_key=""), "BLOCKED_LAYER1_OCCURRENCE_KEY_TYPE_OR_VALUE")

    def test_integer_occurrence_key(self):
        self.assert_code("rgbn", lambda p, *_: p.update(layer1_occurrence_key=7), "BLOCKED_LAYER1_OCCURRENCE_KEY_TYPE_OR_VALUE")

    def test_null_occurrence_key(self):
        self.assert_code("rgbn", lambda p, *_: p.update(layer1_occurrence_key=None), "BLOCKED_LAYER1_OCCURRENCE_KEY_TYPE_OR_VALUE")

    def test_missing_hotpotqa_title(self):
        self.assert_code("hqan", lambda p, *_: p.pop("title"), "BLOCKED_LAYER1_SOURCE_UNIT_SCHEMA_MISMATCH")

    def test_missing_hotpotqa_sentences(self):
        self.assert_code("hqan", lambda p, *_: p.pop("sentences"), "BLOCKED_LAYER1_SOURCE_UNIT_SCHEMA_MISMATCH")

    def test_extra_hotpotqa_field(self):
        self.assert_code("hqan", lambda p, *_: p.update(answer="leak"), "BLOCKED_LAYER1_SOURCE_UNIT_SCHEMA_MISMATCH")

    def test_non_string_title(self):
        self.assert_code("hqan", lambda p, *_: p.update(title=3), "BLOCKED_LAYER1_SOURCE_UNIT_SCHEMA_MISMATCH")

    def test_non_array_sentences(self):
        self.assert_code("hqan", lambda p, *_: p.update(sentences="A"), "BLOCKED_LAYER1_SOURCE_UNIT_SCHEMA_MISMATCH")

    def test_non_string_sentence_item(self):
        self.assert_code("hqan", lambda p, *_: p.update(sentences=["A", 2]), "BLOCKED_LAYER1_SOURCE_UNIT_SCHEMA_MISMATCH")

    def test_rgb_one_character_change_rejects_payload(self):
        self.assert_code("rgbn", lambda p, *_: p.update(text="hello"), "BLOCKED_LAYER1_PAYLOAD_HASH_MISMATCH")

    def test_hotpotqa_title_change_rejects_payload(self):
        self.assert_code("hqan", lambda p, *_: p.update(title="t"), "BLOCKED_LAYER1_PAYLOAD_HASH_MISMATCH")

    def test_hotpotqa_sentence_change_rejects_payload(self):
        self.assert_code("hqan", lambda p, *_: p["sentences"].__setitem__(0, "A"), "BLOCKED_LAYER1_PAYLOAD_HASH_MISMATCH")

    def test_hotpotqa_sentence_order_change_rejects_payload(self):
        self.assert_code("hqan", lambda p, *_: p["sentences"].reverse(), "BLOCKED_LAYER1_PAYLOAD_HASH_MISMATCH")

    def test_hotpotqa_sentence_deletion_rejects_payload(self):
        self.assert_code("hqan", lambda p, *_: p["sentences"].pop(), "BLOCKED_LAYER1_PAYLOAD_HASH_MISMATCH")

    def test_inventory_key_mismatch(self):
        self.assert_code("rgbn", lambda p, i, *_: i.update(layer1_occurrence_key="other"), "BLOCKED_LAYER1_OCCURRENCE_SIDECAR_JOIN_FAILURE")

    def test_lineage_key_mismatch(self):
        self.assert_code("rgbn", lambda p, i, l, e: l.update(layer1_occurrence_key="other"), "BLOCKED_LAYER1_OCCURRENCE_SIDECAR_JOIN_FAILURE")

    def test_inventory_dataset_mismatch(self):
        self.assert_code("rgbn", lambda p, i, *_: i.update(dataset_id="hotpotqa"), "BLOCKED_LAYER1_ARTIFACT_METADATA_MISMATCH")

    def test_lineage_role_mismatch(self):
        self.assert_code("rgbc", lambda p, i, l, e: l.update(snapshot_role="natural_source"), "BLOCKED_LAYER1_CANONICAL_SNAPSHOT_ROLE_MISMATCH")

    def test_registry_role_mismatch(self):
        self.assert_code("rgbc", lambda p, i, l, e: e.update(expected_snapshot_role="controlled_original_benchmark"), "BLOCKED_LAYER1_UNAUTHORIZED_ROLE_TRANSLATION")

    def test_enriched_five_field_record_cannot_bypass_adapter(self):
        def mutate(p, *_):
            p.clear(); p.update(dataset_id="rgb", snapshot_role="natural_source", layer1_occurrence_key="x", retrievable_payload={"text": "Hello"}, payload_sha256="0" * 64)
        self.assert_code("rgbn", mutate, "BLOCKED_LAYER1_SOURCE_UNIT_SCHEMA_MISMATCH")

    def test_inventory_payload_hash_mismatch(self):
        self.assert_code("rgbn", lambda p, i, *_: i.update(payload_sha256="0" * 64), "BLOCKED_LAYER1_PAYLOAD_HASH_MISMATCH")

    def test_lineage_payload_hash_mismatch(self):
        self.assert_code("rgbn", lambda p, i, l, e: l.update(payload_sha256="0" * 64), "BLOCKED_LAYER1_PAYLOAD_HASH_MISMATCH")


if __name__ == "__main__":
    unittest.main()
