import hashlib
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "implementation"))

from build_return_package import build_deterministic_zip
from validate_dependency_closure import build_closure_registry


class ClosureTests(unittest.TestCase):
    def test_12_manifest_entries_close_all_roles_without_ambiguity(self):
        expected = json.loads(
            (ROOT / "source_contract" / "CP0-20_12_Canonical_Artifact_Expected_SHA256_20260812.json").read_text(encoding="utf-8")
        )
        entries = []
        for ordinal, (filename, meta) in enumerate(expected["artifacts"].items(), 1):
            entries.append({"ordinal": ordinal, "filename": filename, **meta})
        result = build_closure_registry(entries)
        self.assertEqual(12, result["materialized_count"])
        self.assertEqual(0, result["remaining_missing"])
        self.assertEqual(0, result["remaining_ambiguity"])
        self.assertEqual({"CP0-13": 2, "CP0-16": 6, "CP0-18": 2, "CP0-19": 2}, result["counts_by_dependency"])


class PackagingTests(unittest.TestCase):
    def test_three_equivalent_builds_are_byte_identical(self):
        with tempfile.TemporaryDirectory() as td:
            staging = Path(td) / "staging"
            staging.mkdir()
            (staging / "b.txt").write_bytes(b"b")
            (staging / "a.txt").write_bytes(b"a")
            hashes = []
            for index in range(3):
                hashes.append(build_deterministic_zip(staging, Path(td) / f"build_{index}.zip"))
            self.assertEqual(1, len(set(hashes)))
            with zipfile.ZipFile(Path(td) / "build_0.zip") as archive:
                self.assertEqual(["a.txt", "b.txt"], archive.namelist())
                self.assertTrue(all(item.date_time == (1980, 1, 1, 0, 0, 0) for item in archive.infolist()))
            self.assertEqual(
                hashes[0], hashlib.sha256((Path(td) / "build_0.zip").read_bytes()).hexdigest()
            )


if __name__ == "__main__":
    unittest.main()
