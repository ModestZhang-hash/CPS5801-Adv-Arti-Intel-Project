from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

MODULE_PATH = (
    Path(__file__).resolve().parents[1]
    / "scripts"
    / "cp0_05b_materialize_r2_i1.py"
)
SPEC = importlib.util.spec_from_file_location("cp0_05b_materialize_r2_i1", MODULE_PATH)
MOD = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(MOD)


class TestManifestCorrection(unittest.TestCase):
    def test_snapshot_manifest_has_no_self_reference(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "snapshot"
            unit = {
                "layer1_occurrence_key": "rgb::natural_source::x",
                "text": "alpha",
            }
            payload = {"text": "alpha"}
            inv = {
                "dataset_id": "rgb",
                "snapshot_role": "natural_source",
                "layer1_occurrence_key": unit["layer1_occurrence_key"],
                "payload_sha256": MOD.sha256_bytes(MOD.canonical_json_bytes(payload)),
                "payload_byte_size": len(MOD.canonical_json_bytes(payload)),
            }
            lineage = {
                "dataset_id": "rgb",
                "snapshot_role": "natural_source",
                "layer1_occurrence_key": unit["layer1_occurrence_key"],
                "payload_sha256": inv["payload_sha256"],
                "raw_artifact_id": "test",
            }
            MOD.materialize_snapshot(
                output_dir=out,
                dataset_id="rgb",
                snapshot_role="natural_source",
                parent_raw_manifest_sha256="0" * 64,
                source_artifacts=["test"],
                units=[unit],
                inventory=[inv],
                lineage=[lineage],
                malformed=[],
                warnings=[],
            )
            manifest = json.loads(
                (out / "snapshot_manifest.json").read_text(encoding="utf-8")
            )
            self.assertNotIn("snapshot_manifest.json", manifest["artifact_hashes"])
            self.assertNotIn(
                "snapshot_manifest.json.sha256", manifest["artifact_hashes"]
            )
            check = MOD.verify_snapshot_manifest(out)
            self.assertEqual(check["status"], "PASS")

    def test_staging_validator_rejects_empty_required_directories(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for name in MOD.RETURN_REQUIRED_TOP_LEVEL_FILES:
                (root / name).write_text("{}\n", encoding="utf-8")
            for name in MOD.RETURN_REQUIRED_DIRECTORIES:
                (root / name).mkdir()
            with self.assertRaises(RuntimeError):
                MOD.validate_return_staging(root)

    def test_authorized_revision_and_hashes_are_fixed(self):
        self.assertEqual(MOD.REQUIRED_EXECUTION_REVISION, "r003")
        self.assertEqual(
            MOD.EXPECTED_R001_CONTENT_HASHES["rgb_natural"],
            "df41dc88c30653a8ca3ace1a4d6c7cb93398f7dfc1fe508128eb20ffb41f4ed3",
        )


if __name__ == "__main__":
    unittest.main()
