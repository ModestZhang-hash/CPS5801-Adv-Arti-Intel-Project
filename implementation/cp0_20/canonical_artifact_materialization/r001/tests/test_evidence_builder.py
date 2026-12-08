import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "implementation"))

from evidence_builder import (
    authorized_project_root,
    build_artifact_manifest,
    compare_inventories,
    write_json_with_sidecar,
)


class EvidenceBuilderTests(unittest.TestCase):
    def test_authorized_project_root_is_exactly_three_levels_above_implementation(self):
        self.assertEqual(
            Path(r"D:\WKU_CIS\Advanced Artificial Intelligence"),
            authorized_project_root(ROOT),
        )

    def test_manifest_has_exact_12_governance_pending_entries(self):
        expected = json.loads(
            (ROOT / "source_contract" / "CP0-20_12_Canonical_Artifact_Expected_SHA256_20260812.json").read_text(encoding="utf-8")
        )
        manifest = build_artifact_manifest(expected, "316f" + "0" * 60)
        self.assertEqual(12, len(manifest["artifacts"]))
        self.assertEqual(list(range(1, 13)), [entry["ordinal"] for entry in manifest["artifacts"]])
        self.assertTrue(all(entry["Chat_acceptance_status"] == "PENDING_RETURN_TO_CHAT_REVIEW" for entry in manifest["artifacts"]))
        required = {
            "ordinal", "dependency_id", "artifact_role", "filename", "byte_count", "sha256",
            "canonicalization_version", "normative_source_bundle_sha256", "materialization_revision",
            "semantic_validation_status", "local_test_status", "Chat_acceptance_status",
        }
        self.assertTrue(all(required <= set(entry) for entry in manifest["artifacts"]))

    def test_inventory_comparison_detects_no_change_and_mutation(self):
        base = {"files": [{"relative_path": "a", "byte_count": 1, "sha256": "a" * 64}]}
        same = {"files": list(base["files"])}
        self.assertTrue(compare_inventories(base, same)["pass"])
        changed = {"files": [{"relative_path": "a", "byte_count": 2, "sha256": "b" * 64}]}
        result = compare_inventories(base, changed)
        self.assertFalse(result["pass"])
        self.assertEqual(["a"], result["modified_files"])

    def test_json_sidecar_is_lowercase_sha_and_two_space_filename(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "x.json"
            digest = write_json_with_sidecar(path, {"b": 2, "a": 1})
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), digest)
            self.assertEqual(f"{digest}  x.json\n", (Path(td) / "x.json.sha256").read_text(encoding="ascii"))


if __name__ == "__main__":
    unittest.main()
