from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

from cp0_06b_core import CP0Error
from cp0_06b_layer1_adapter import scan_artifact_space
from r3_test_support import physical_inventory_lineage


def compact(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def sha(path: Path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_artifact(directory: Path, space: str = "rgbn", duplicate: bool = False, orphan: bool = False):
    physical, inventory, lineage, entry = physical_inventory_lineage(space)
    source_rows = [physical, physical] if duplicate else [physical]
    inventory_rows = [inventory, inventory] if duplicate else [inventory]
    lineage_rows = [lineage, lineage] if duplicate else [lineage]
    if orphan:
        inventory_rows[0] = dict(inventory_rows[0], layer1_occurrence_key="orphan")
    for filename, rows in (("source_units.jsonl", source_rows), ("source_inventory.jsonl", inventory_rows), ("lineage_manifest.jsonl", lineage_rows)):
        (directory / filename).write_bytes(b"".join(compact(row) + b"\n" for row in rows))
    (directory / "duplicate_diagnostics.json").write_bytes(compact({"status": "PASS"}))
    (directory / "exclusion_and_malformed_ledger.jsonl").write_bytes(b"")
    logical_rows = []
    for row in source_rows:
        payload = {"text": row["text"]} if space != "hqan" else {"title": row["title"], "sentences": row["sentences"]}
        logical_rows.append({
            "dataset_id": entry["dataset_id"],
            "layer1_occurrence_key": row["layer1_occurrence_key"],
            "payload_sha256": inventory["payload_sha256"],
            "retrievable_payload": payload,
            "snapshot_role": entry["expected_snapshot_role"],
        })
    logical_hash = hashlib.sha256(b"".join(compact(row) + b"\n" for row in logical_rows)).hexdigest()
    manifest = {
        "artifact_hashes": {name: sha(directory / name) for name in ("duplicate_diagnostics.json", "exclusion_and_malformed_ledger.jsonl", "lineage_manifest.jsonl", "source_inventory.jsonl", "source_units.jsonl")},
        "dataset_id": entry["dataset_id"],
        "snapshot_content_sha256": logical_hash,
        "snapshot_id": entry["accepted_parent_snapshot_id"],
        "snapshot_role": entry["expected_snapshot_role"],
        "source_unit_count": len(source_rows),
    }
    (directory / "snapshot_manifest.json").write_bytes(compact(manifest))
    all_names = ("duplicate_diagnostics.json", "exclusion_and_malformed_ledger.jsonl", "lineage_manifest.jsonl", "snapshot_manifest.json", "source_inventory.jsonl", "source_units.jsonl")
    for name in all_names:
        target_hash = sha(directory / name)
        (directory / f"{name}.sha256").write_text(f"{target_hash}  {name}\n", encoding="ascii", newline="\n")
    entry.update({
        "expected_source_unit_count": len(source_rows),
        "expected_source_units_byte_count": (directory / "source_units.jsonl").stat().st_size,
        "expected_physical_source_units_sha256": sha(directory / "source_units.jsonl"),
        "expected_source_inventory_byte_count": (directory / "source_inventory.jsonl").stat().st_size,
        "expected_source_inventory_sha256": sha(directory / "source_inventory.jsonl"),
        "expected_lineage_manifest_byte_count": (directory / "lineage_manifest.jsonl").stat().st_size,
        "expected_lineage_manifest_sha256": sha(directory / "lineage_manifest.jsonl"),
        "expected_snapshot_manifest_byte_count": (directory / "snapshot_manifest.json").stat().st_size,
        "expected_snapshot_manifest_sha256": sha(directory / "snapshot_manifest.json"),
        "expected_logical_snapshot_content_sha256": logical_hash,
        "required_sibling_artifact_identities": {"duplicate_diagnostics": "duplicate_diagnostics.json", "exclusion_and_malformed_ledger": "exclusion_and_malformed_ledger.jsonl", "lineage_manifest": "lineage_manifest.jsonl", "source_inventory": "source_inventory.jsonl"},
        "required_sibling_physical_sha256_values": {name: {"expected_byte_count": (directory / name).stat().st_size, "expected_physical_sha256": sha(directory / name)} for name in ("duplicate_diagnostics.json", "exclusion_and_malformed_ledger.jsonl", "lineage_manifest.jsonl", "source_inventory.jsonl")},
        "required_external_sidecar_identities": {f"{name}.sha256": {"expected_byte_count": (directory / f"{name}.sha256").stat().st_size, "expected_declared_target_sha256": sha(directory / name), "expected_physical_sha256": sha(directory / f"{name}.sha256"), "target_filename": name} for name in all_names},
    })
    return entry, logical_hash


class ReconstructionTests(unittest.TestCase):
    def test_complete_rgb_reconstruction_matches_expected_hash(self):
        with tempfile.TemporaryDirectory() as td:
            entry, expected = build_artifact(Path(td), "rgbn")
            result = scan_artifact_space(Path(td), entry)
            self.assertEqual((result["record_count"], result["logical_snapshot_content_sha256"]), (1, expected))

    def test_complete_hotpotqa_reconstruction_matches_expected_hash(self):
        with tempfile.TemporaryDirectory() as td:
            entry, expected = build_artifact(Path(td), "hqan")
            result = scan_artifact_space(Path(td), entry)
            self.assertEqual(result["logical_snapshot_content_sha256"], expected)

    def test_duplicate_occurrence_key_is_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            entry, _ = build_artifact(Path(td), "rgbn", duplicate=True)
            with self.assertRaises(CP0Error) as caught:
                scan_artifact_space(Path(td), entry)
            self.assertEqual(caught.exception.code, "BLOCKED_LAYER1_OCCURRENCE_KEY_DUPLICATE")

    def test_inventory_orphan_is_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            entry, _ = build_artifact(Path(td), "rgbn", orphan=True)
            with self.assertRaises(CP0Error) as caught:
                scan_artifact_space(Path(td), entry)
            self.assertEqual(caught.exception.code, "BLOCKED_LAYER1_OCCURRENCE_SIDECAR_JOIN_FAILURE")

    def test_logical_hash_mismatch_is_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            entry, _ = build_artifact(Path(td), "rgbc")
            entry["expected_logical_snapshot_content_sha256"] = "0" * 64
            with self.assertRaises(CP0Error) as caught:
                scan_artifact_space(Path(td), entry)
            self.assertEqual(caught.exception.code, "BLOCKED_LAYER1_LOGICAL_SNAPSHOT_RECONSTRUCTION_MISMATCH")

    def test_scan_does_not_mutate_artifact_bytes(self):
        with tempfile.TemporaryDirectory() as td:
            directory = Path(td)
            entry, _ = build_artifact(directory, "rgbc")
            before = {p.name: sha(p) for p in directory.iterdir()}
            result = scan_artifact_space(directory, entry)
            after = {p.name: sha(p) for p in directory.iterdir()}
            self.assertEqual(before, after)
            self.assertTrue(result["no_mutation"])


if __name__ == "__main__":
    unittest.main()
