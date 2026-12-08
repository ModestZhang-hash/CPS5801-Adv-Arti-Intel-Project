import hashlib
import math
import unittest

from cp0_07b.identity import build_passage_id, build_passage_identity, payload_sha256
from cp0_07b.serialization import canonical_json_bytes, physical_json_bytes, physical_jsonl_bytes


class SerializationIdentityTests(unittest.TestCase):
    def test_canonical_json_is_sorted_compact_unicode_and_has_no_lf(self):
        self.assertEqual(canonical_json_bytes({"z": "雪", "a": 1}), b'{"a":1,"z":"\xe9\x9b\xaa"}')

    def test_nan_is_rejected(self):
        with self.assertRaises(ValueError):
            canonical_json_bytes({"bad": math.nan})

    def test_physical_json_has_one_final_lf(self):
        self.assertEqual(physical_json_bytes({"b": 2, "a": 1}), b'{"a":1,"b":2}\n')

    def test_physical_jsonl_has_one_final_lf(self):
        self.assertEqual(physical_jsonl_bytes([{"b": 2}, {"a": 1}]), b'{"b":2}\n{"a":1}\n')

    def test_payload_hash_is_full_sha256(self):
        payload = {"body": "Alpha.", "payload_schema": "rgb_passage_v1"}
        expected = hashlib.sha256(b'{"body":"Alpha.","payload_schema":"rgb_passage_v1"}').hexdigest()
        self.assertEqual(payload_sha256(payload), expected)
        self.assertEqual(len(expected), 64)

    def test_passage_identity_exact_fields_and_id(self):
        payload_hash = "1" * 64
        policy = "chk-" + "2" * 64
        document = "doc-testx-" + "3" * 64
        identity = build_passage_identity("testx", policy, document, 0, payload_hash)
        self.assertEqual(identity, {
            "artifact_space": "testx",
            "chunking_policy_id": policy,
            "document_id": document,
            "entity_type": "passage",
            "identifier_schema": "cp0_06a_06_v1",
            "passage_ordinal": 0,
            "passage_payload_sha256": payload_hash,
        })
        self.assertRegex(build_passage_id(identity), r"^psg-testx-[0-9a-f]{64}$")

    def test_changed_ordinal_changes_id(self):
        base = ("testx", "chk-" + "2" * 64, "doc-testx-" + "3" * 64, "1" * 64)
        first = build_passage_id(build_passage_identity(base[0], base[1], base[2], 0, base[3]))
        second = build_passage_id(build_passage_identity(base[0], base[1], base[2], 1, base[3]))
        self.assertNotEqual(first, second)

    def test_environmental_fields_are_rejected(self):
        with self.assertRaises(ValueError):
            build_passage_id({"artifact_space": "testx", "local_path": "x"})

    def test_malformed_hash_is_rejected(self):
        with self.assertRaises(ValueError):
            build_passage_identity("testx", "chk-short", "doc-testx-" + "3" * 64, 0, "1" * 64)

    def test_production_artifact_space_is_rejected_in_synthetic_mode(self):
        with self.assertRaises(ValueError):
            build_passage_identity("rgbn", "chk-" + "2" * 64, "doc-rgbn-" + "3" * 64, 0, "1" * 64)


if __name__ == "__main__":
    unittest.main()
