from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from cp0_06b_core import CP0Error
from cp0_06b_layer1_adapter import adapt_physical_record


class A1SnapshotRoleTests(unittest.TestCase):
    def setUp(self):
        self.registry = json.loads((ROOT / "config/cp0_06b_input_registry_v3.json").read_text(encoding="utf-8"))
        self.policy = json.loads((ROOT / "config/cp0_06b_policy.json").read_text(encoding="utf-8"))

    def test_rgbc_registry_uses_exact_accepted_role(self):
        entry = next(item for item in self.registry["entries"] if item["artifact_space"] == "rgbc")
        self.assertEqual(entry["expected_snapshot_role"], "original_benchmark_controlled_evidence")

    def test_rgbc_policy_uses_exact_accepted_role(self):
        self.assertEqual(self.policy["artifact_spaces"]["rgbc"]["snapshot_role"], "original_benchmark_controlled_evidence")

    def test_registry_has_no_generic_expected_sha256_field(self):
        self.assertTrue(all("expected_sha256" not in entry for entry in self.registry["entries"]))

    def test_registry_path_is_explicitly_non_identity(self):
        self.assertEqual(self.registry["registry_derivation_source_identity_effect"], "none")

    def test_rgbc_snapshot_id_preserves_exact_role_namespace(self):
        entry = next(item for item in self.registry["entries"] if item["artifact_space"] == "rgbc")
        self.assertTrue(entry["accepted_parent_snapshot_id"].startswith("rgb__original_benchmark_controlled_evidence__"))

    def test_wrong_rgbc_role_is_rejected_without_translation(self):
        entry = next(item for item in self.registry["entries"] if item["artifact_space"] == "rgbc")
        physical = {"layer1_occurrence_key": "rgb::original_benchmark_controlled_evidence::x", "text": "Hello"}
        inventory = {"dataset_id": "rgb", "layer1_occurrence_key": physical["layer1_occurrence_key"], "payload_byte_size": 16, "payload_sha256": "ef73ae6a8b47cd3601ab3fad1fb8099eec54599cd43fc1b131df61bf50438a7e", "snapshot_role": "wrong"}
        lineage = {"dataset_id": "rgb", "extraction_timestamp_utc": "x", "layer1_occurrence_key": physical["layer1_occurrence_key"], "payload_sha256": inventory["payload_sha256"], "raw_artifact_id": "x", "raw_field_path": "x", "raw_item_path": [0], "raw_path": "x", "raw_record_id": "x", "raw_record_index": 0, "snapshot_role": "wrong"}
        with self.assertRaises(CP0Error) as caught:
            adapt_physical_record("rgbc", physical, inventory, lineage, entry)
        self.assertEqual(caught.exception.code, "BLOCKED_LAYER1_CANONICAL_SNAPSHOT_ROLE_MISMATCH")


if __name__ == "__main__":
    unittest.main()
