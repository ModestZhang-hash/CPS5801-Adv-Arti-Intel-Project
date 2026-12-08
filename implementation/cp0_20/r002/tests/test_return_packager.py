import tempfile
import unittest
import zipfile
from pathlib import Path

from implementation.return_packager import (
    build_staging_manifest,
    build_three_and_prove,
    build_zip,
    validate_entry_names,
    validate_zip,
)


class ReturnPackagerTests(unittest.TestCase):
    def make_staging(self, root: Path) -> Path:
        staging = root / "staging"
        staging.mkdir()
        (staging / "a.txt").write_bytes(b"a\n")
        (staging / "nested").mkdir()
        (staging / "nested/b.json").write_bytes(b'{"b":1}\n')
        return staging

    def test_three_builds_byte_identical(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            staging = self.make_staging(root)
            proof = build_three_and_prove(staging, root / "builds", root / "out/final.zip", "CP0-20_r002")
            self.assertEqual(len(set(proof["build_sha256"])), 1)

    def test_fixed_raw_dos_timestamp(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            staging = self.make_staging(root)
            target = root / "one.zip"
            build_zip(staging, target, "root")
            with zipfile.ZipFile(target) as archive:
                self.assertTrue(all(info.date_time == (2000, 1, 1, 0, 0, 0) for info in archive.infolist()))

    def test_unsafe_or_duplicate_path_rejected(self):
        with self.assertRaises(ValueError):
            validate_entry_names(["../escape", "safe.txt"])
        with self.assertRaises(ValueError):
            validate_entry_names(["same.txt", "same.txt"])

    def test_builds_outputs_proof_excluded(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            staging = self.make_staging(root)
            for excluded in ("builds", "out"):
                (staging / excluded).mkdir()
                (staging / excluded / "excluded.txt").write_bytes(b"x")
            (staging / "DETERMINISTIC_ZIP_BUILD_REPORT.json").write_bytes(b"{}\n")
            manifest = build_staging_manifest(staging)
            self.assertEqual([item["path"] for item in manifest["files"]], ["a.txt", "nested/b.json"])

    def test_manifest_and_sidecars_verify(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            staging = self.make_staging(root)
            manifest = build_staging_manifest(staging)
            target = root / "one.zip"
            digest = build_zip(staging, target, "root")
            self.assertEqual(validate_zip(target, manifest), [])
            self.assertEqual(len(digest), 64)

