from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

from cp0_06b_core import CP0Error, normalize_record
from cp0_06b_layer1_adapter import iter_adapted_records
from cp0_06b_materialize import materialize
from r3_test_support import physical_inventory_lineage
from test_cp0_06b_logical_snapshot_reconstruction import build_artifact, sha


def write_jsonl(path: Path, rows):
    path.write_text("".join(json.dumps(row, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n" for row in rows), encoding="utf-8", newline="\n")


class RealSchemaRegressionTests(unittest.TestCase):
    def test_real_physical_schema_requires_adapter_before_materializer(self):
        physical, inventory, lineage, entry = physical_inventory_lineage("rgbn")
        with tempfile.TemporaryDirectory() as td:
            directory = Path(td)
            write_jsonl(directory / "source.jsonl", [physical])
            write_jsonl(directory / "inventory.jsonl", [inventory])
            write_jsonl(directory / "lineage.jsonl", [lineage])
            logical = list(iter_adapted_records("rgbn", directory / "source.jsonl", directory / "inventory.jsonl", directory / "lineage.jsonl", entry))
        normalized = normalize_record("rgbn", logical[0], "snapshot", "a" * 64)
        self.assertEqual(normalized["body_normalized"], "Hello")

    def test_enriched_logical_record_is_rejected_by_physical_stream(self):
        physical, inventory, lineage, entry = physical_inventory_lineage("rgbn")
        physical = {"dataset_id": "rgb", "snapshot_role": "natural_source", "layer1_occurrence_key": physical["layer1_occurrence_key"], "retrievable_payload": {"text": "Hello"}, "payload_sha256": inventory["payload_sha256"]}
        with tempfile.TemporaryDirectory() as td:
            directory = Path(td)
            write_jsonl(directory / "source.jsonl", [physical])
            write_jsonl(directory / "inventory.jsonl", [inventory])
            write_jsonl(directory / "lineage.jsonl", [lineage])
            with self.assertRaises(CP0Error) as caught:
                list(iter_adapted_records("rgbn", directory / "source.jsonl", directory / "inventory.jsonl", directory / "lineage.jsonl", entry))
        self.assertEqual(caught.exception.code, "BLOCKED_LAYER1_SOURCE_UNIT_SCHEMA_MISMATCH")

    def test_physical_and_logical_schemas_are_intentionally_different(self):
        physical, inventory, lineage, entry = physical_inventory_lineage("hqan")
        with tempfile.TemporaryDirectory() as td:
            directory = Path(td)
            write_jsonl(directory / "source.jsonl", [physical])
            write_jsonl(directory / "inventory.jsonl", [inventory])
            write_jsonl(directory / "lineage.jsonl", [lineage])
            logical = next(iter_adapted_records("hqan", directory / "source.jsonl", directory / "inventory.jsonl", directory / "lineage.jsonl", entry))
        self.assertEqual(set(physical), {"layer1_occurrence_key", "title", "sentences"})
        self.assertEqual(set(logical), {"dataset_id", "snapshot_role", "layer1_occurrence_key", "retrievable_payload", "payload_sha256"})

    def test_materializer_production_entry_accepts_only_physical_streams_through_adapter(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            artifact = base / "artifact"
            artifact.mkdir()
            entry, _ = build_artifact(artifact, "rgbn")
            policy = json.loads((ROOT / "config/cp0_06b_policy.json").read_text(encoding="utf-8"))
            policy["artifact_spaces"]["rgbn"]["expected_records"] = 1
            result = materialize(
                "rgbn",
                artifact / "source_units.jsonl",
                artifact / "source_inventory.jsonl",
                artifact / "lineage_manifest.jsonl",
                entry,
                base / "out",
                entry["accepted_parent_snapshot_id"],
                entry["expected_logical_snapshot_content_sha256"],
                entry["expected_snapshot_manifest_sha256"],
                entry["expected_source_inventory_sha256"],
                entry["expected_lineage_manifest_sha256"],
                sha(artifact / "exclusion_and_malformed_ledger.jsonl"),
                policy,
            )
            occurrence = json.loads((base / "out/source_occurrence_ledger.jsonl").read_text(encoding="utf-8").splitlines()[0])
        self.assertEqual(result["counts"]["source_occurrence_count"], 1)
        self.assertEqual(occurrence["layer1_occurrence_key"], "rgb::natural_source::fixture/record_index=0")


if __name__ == "__main__":
    unittest.main()
