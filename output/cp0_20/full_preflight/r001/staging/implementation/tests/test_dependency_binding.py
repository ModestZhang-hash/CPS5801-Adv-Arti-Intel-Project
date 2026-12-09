import hashlib
import json
from pathlib import Path
import unittest

from dependency_binding import BindingError, canonical_json_bytes, resolve_exact_dependencies


ROOT = Path(__file__).resolve().parent / "work" / "dependency"


class DependencyBindingTests(unittest.TestCase):
    def setUp(self):
        ROOT.mkdir(parents=True, exist_ok=True)
        for path in ROOT.iterdir():
            if path.is_file():
                path.unlink()

    def _write_json(self, name, value):
        path = ROOT / name
        path.write_bytes(canonical_json_bytes(value) + b"\n")
        return path

    def test_binds_existing_and_canonical_roles_exactly(self):
        evidence = ROOT / "existing.bin"
        evidence.write_bytes(b"accepted")
        evidence_hash = hashlib.sha256(b"accepted").hexdigest()
        registry = self._write_json("registry.json", {"dependencies": [{"dependency_id": "CP0-04", "artifact_requirements": [{"artifact_role": "raw", "requirement_disposition": "REQUIRED_UPSTREAM", "materialization_status": "VERIFIED_PRESENT", "resolution_form": "SINGLE_CANONICAL_ARTIFACT", "canonical_selected_solution": str(evidence), "canonical_solution_sha256": evidence_hash, "selected_evidence": [{"absolute_path": str(evidence), "byte_count": 8, "sha256": evidence_hash}]}]}]})
        canonical = ROOT / "prompt.json"
        canonical.write_bytes(b"{}")
        canonical_hash = hashlib.sha256(b"{}").hexdigest()
        manifest = self._write_json("manifest.json", {"canonical_artifacts": {"prompt.json": {"dependency_id": "CP0-13", "artifact_role": "generator_prompt", "byte_count": 2, "sha256": canonical_hash}}})
        result = resolve_exact_dependencies(registry, manifest, ROOT)
        self.assertEqual(2, result["summary"]["role_count"])
        self.assertEqual(2, result["summary"]["resolved_exact_count"])
        self.assertEqual(0, result["summary"]["missing_count"])

    def test_hash_drift_is_rejected(self):
        evidence = ROOT / "drift.bin"
        evidence.write_bytes(b"drift")
        registry = self._write_json("registry.json", {"dependencies": [{"dependency_id": "CP0-04", "artifact_requirements": [{"artifact_role": "raw", "requirement_disposition": "REQUIRED_UPSTREAM", "materialization_status": "VERIFIED_PRESENT", "selected_evidence": [{"absolute_path": str(evidence), "byte_count": 5, "sha256": "0" * 64}]}]}]})
        manifest = self._write_json("manifest.json", {"canonical_artifacts": {}})
        with self.assertRaises(BindingError):
            resolve_exact_dependencies(registry, manifest, ROOT)


if __name__ == "__main__":
    unittest.main()
