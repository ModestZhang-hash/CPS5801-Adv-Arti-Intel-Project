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

from cp0_06b_core import CP0Error, normalize_record
from cp0_06b_layer1_adapter import adapt_physical_record, canonical_logical_record_bytes
from r3_test_support import RGB_HASH, RGB_PAYLOAD_BYTES, physical_inventory_lineage


def literal_object_bytes(text: str) -> bytes:
    return json.dumps(
        {"text": text},
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


class A2RgbLogicalPayloadTests(unittest.TestCase):
    def fixture(self, space: str = "rgbn"):
        return physical_inventory_lineage(space)

    def adapt(self, space: str = "rgbn"):
        return adapt_physical_record(space, *self.fixture(space))

    def assert_hash_rejected(self, invalid_bytes: bytes):
        physical, inventory, lineage, entry = self.fixture()
        invalid_hash = hashlib.sha256(invalid_bytes).hexdigest()
        inventory["payload_sha256"] = invalid_hash
        lineage["payload_sha256"] = invalid_hash
        with self.assertRaises(CP0Error) as caught:
            adapt_physical_record("rgbn", physical, inventory, lineage, entry)
        self.assertEqual(caught.exception.code, "BLOCKED_LAYER1_PAYLOAD_HASH_MISMATCH")

    def test_rgbn_logical_payload_is_exact_text_object(self):
        self.assertEqual(self.adapt()["retrievable_payload"], {"text": "Hello"})

    def test_rgbc_logical_payload_is_exact_text_object(self):
        self.assertEqual(self.adapt("rgbc")["retrievable_payload"], {"text": "Hello"})

    def test_bare_text_is_not_the_rgb_logical_payload(self):
        self.assertNotEqual(self.adapt()["retrievable_payload"], "Hello")

    def test_canonical_rgb_object_bytes_are_literal_16_bytes(self):
        self.assertEqual(RGB_PAYLOAD_BYTES, b'{"text":"Hello"}')
        self.assertEqual(len(RGB_PAYLOAD_BYTES), 16)

    def test_canonical_rgb_object_hash_is_literal(self):
        self.assertEqual(hashlib.sha256(RGB_PAYLOAD_BYTES).hexdigest(), RGB_HASH)
        self.assertEqual(self.adapt()["payload_sha256"], RGB_HASH)

    def test_adapter_does_not_normalize_before_layer1_hash(self):
        physical, inventory, lineage, entry = self.fixture()
        physical["text"] = "  Cafe\u0301\r\nline\t two  "
        payload_bytes = literal_object_bytes(physical["text"])
        inventory["payload_byte_size"] = len(payload_bytes)
        inventory["payload_sha256"] = hashlib.sha256(payload_bytes).hexdigest()
        lineage["payload_sha256"] = inventory["payload_sha256"]
        logical = adapt_physical_record("rgbn", physical, inventory, lineage, entry)
        self.assertEqual(logical["retrievable_payload"], {"text": "  Cafe\u0301\r\nline\t two  "})

    def test_normalizer_consumes_text_member_after_adapter(self):
        result = normalize_record("rgbn", self.adapt(), "snapshot", "a" * 64)
        self.assertEqual(result["body_normalized"], "Hello")

    def test_layer2_dedup_payload_remains_separate(self):
        result = normalize_record("rgbn", self.adapt(), "snapshot", "a" * 64)
        self.assertEqual(result["document_payload_schema"], "rgb_evidence_body_v1")
        self.assertEqual(json.loads(result["document_payload_bytes"]), {"payload_schema": "rgb_evidence_body_v1", "body": "Hello"})
        self.assertNotEqual(result["document_payload_bytes"], RGB_PAYLOAD_BYTES)

    def test_bare_string_logical_payload_is_rejected(self):
        logical = self.adapt()
        logical["retrievable_payload"] = "Hello"
        with self.assertRaises(CP0Error) as caught:
            canonical_logical_record_bytes(logical)
        self.assertEqual(caught.exception.code, "BLOCKED_LAYER1_LOGICAL_PAYLOAD_SCHEMA_MISMATCH")

    def test_body_object_logical_payload_is_rejected(self):
        logical = self.adapt()
        logical["retrievable_payload"] = {"body": "Hello"}
        with self.assertRaises(CP0Error) as caught:
            canonical_logical_record_bytes(logical)
        self.assertEqual(caught.exception.code, "BLOCKED_LAYER1_LOGICAL_PAYLOAD_SCHEMA_MISMATCH")

    def test_extra_key_rgb_logical_payload_is_rejected(self):
        logical = self.adapt()
        logical["retrievable_payload"] = {"text": "Hello", "question": "leak"}
        with self.assertRaises(CP0Error) as caught:
            canonical_logical_record_bytes(logical)
        self.assertEqual(caught.exception.code, "BLOCKED_LAYER1_LOGICAL_PAYLOAD_SCHEMA_MISMATCH")

    def test_bare_text_hash_is_rejected(self):
        self.assert_hash_rejected(b"Hello")

    def test_normalized_text_hash_is_rejected(self):
        physical, inventory, lineage, entry = self.fixture()
        physical["text"] = " Cafe\u0301 "
        invalid = literal_object_bytes("Caf\u00e9")
        inventory["payload_sha256"] = lineage["payload_sha256"] = hashlib.sha256(invalid).hexdigest()
        with self.assertRaises(CP0Error) as caught:
            adapt_physical_record("rgbn", physical, inventory, lineage, entry)
        self.assertEqual(caught.exception.code, "BLOCKED_LAYER1_PAYLOAD_HASH_MISMATCH")

    def test_trimmed_text_hash_is_rejected(self):
        physical, inventory, lineage, entry = self.fixture()
        physical["text"] = " Hello "
        invalid = literal_object_bytes("Hello")
        inventory["payload_sha256"] = lineage["payload_sha256"] = hashlib.sha256(invalid).hexdigest()
        with self.assertRaises(CP0Error) as caught:
            adapt_physical_record("rgbn", physical, inventory, lineage, entry)
        self.assertEqual(caught.exception.code, "BLOCKED_LAYER1_PAYLOAD_HASH_MISMATCH")

    def test_pretty_printed_object_hash_is_rejected(self):
        self.assert_hash_rejected(json.dumps({"text": "Hello"}, indent=2).encode("utf-8"))

    def test_trailing_lf_in_object_hash_is_rejected(self):
        self.assert_hash_rejected(RGB_PAYLOAD_BYTES + b"\n")

    def test_bom_in_object_hash_is_rejected(self):
        self.assert_hash_rejected(b"\xef\xbb\xbf" + RGB_PAYLOAD_BYTES)

    def test_ensure_ascii_true_non_ascii_hash_is_rejected(self):
        physical, inventory, lineage, entry = self.fixture()
        physical["text"] = "Caf\u00e9"
        invalid = json.dumps({"text": "Caf\u00e9"}, sort_keys=True, ensure_ascii=True, separators=(",", ":")).encode("utf-8")
        inventory["payload_sha256"] = lineage["payload_sha256"] = hashlib.sha256(invalid).hexdigest()
        with self.assertRaises(CP0Error) as caught:
            adapt_physical_record("rgbn", physical, inventory, lineage, entry)
        self.assertEqual(caught.exception.code, "BLOCKED_LAYER1_PAYLOAD_HASH_MISMATCH")

    def test_physical_line_hash_is_rejected_as_payload_hash(self):
        physical, inventory, lineage, entry = self.fixture()
        invalid = json.dumps(physical, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8") + b"\n"
        inventory["payload_sha256"] = lineage["payload_sha256"] = hashlib.sha256(invalid).hexdigest()
        with self.assertRaises(CP0Error) as caught:
            adapt_physical_record("rgbn", physical, inventory, lineage, entry)
        self.assertEqual(caught.exception.code, "BLOCKED_LAYER1_PAYLOAD_HASH_MISMATCH")

    def test_payload_byte_count_mismatch_has_precise_code(self):
        physical, inventory, lineage, entry = self.fixture()
        inventory["payload_byte_size"] += 1
        with self.assertRaises(CP0Error) as caught:
            adapt_physical_record("rgbn", physical, inventory, lineage, entry)
        self.assertEqual(caught.exception.code, "BLOCKED_LAYER1_PAYLOAD_BYTE_COUNT_MISMATCH")

    def test_input_records_are_not_mutated(self):
        args = self.fixture("rgbc")
        before = copy.deepcopy(args)
        adapt_physical_record("rgbc", *args)
        self.assertEqual(args, before)

    def test_packaged_registry_declares_rgb_object_payload_schema(self):
        registry = json.loads((ROOT / "config" / "cp0_06b_input_registry_v3.json").read_text(encoding="utf-8"))
        by_space = {entry["artifact_space"]: entry for entry in registry["entries"]}
        expected = {
            "additional_properties": False,
            "exact_keys": ["text"],
            "types": {"text": "string"},
        }
        self.assertEqual(by_space["rgbn"]["expected_logical_payload_schema"], expected)
        self.assertEqual(by_space["rgbc"]["expected_logical_payload_schema"], expected)

    def test_packaged_registry_declares_canonical_payload_serialization(self):
        registry = json.loads((ROOT / "config" / "cp0_06b_input_registry_v3.json").read_text(encoding="utf-8"))
        for entry in registry["entries"]:
            with self.subTest(space=entry["artifact_space"]):
                self.assertEqual(entry["expected_payload_serialization"]["encoding"], "utf-8")
                self.assertTrue(entry["expected_payload_serialization"]["sort_keys"])
                self.assertFalse(entry["expected_payload_serialization"]["ensure_ascii"])
                self.assertFalse(entry["expected_payload_serialization"]["allow_nan"])
                self.assertEqual(entry["expected_payload_serialization"]["separators"], [",", ":"])
                self.assertFalse(entry["expected_payload_serialization"]["bom"])
                self.assertFalse(entry["expected_payload_serialization"]["trailing_lf"])

    def test_registry_derivation_paths_are_non_identity_metadata(self):
        registry = json.loads((ROOT / "config" / "cp0_06b_input_registry_v3.json").read_text(encoding="utf-8"))
        for entry in registry["entries"]:
            with self.subTest(space=entry["artifact_space"]):
                self.assertTrue(entry["registry_derivation_source"])
                self.assertEqual(entry["non_identity_metadata"], {"path_values_identity_effect": "none"})


if __name__ == "__main__":
    unittest.main()
