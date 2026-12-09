from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from cp0_06b_package_controls import (  # noqa: E402
    build_package_controls,
    create_deterministic_zip,
    verify_package_controls,
)


class PackageControlTests(unittest.TestCase):
    def make_package(self, root: Path) -> Path:
        package = root / "package"
        (package / "scripts").mkdir(parents=True)
        (package / "tests").mkdir()
        (package / "reports").mkdir()
        (package / "scripts" / "module.py").write_text("VALUE = 1\n", encoding="utf-8")
        (package / "tests" / "test_module.py").write_text("assert True\n", encoding="utf-8")
        (package / "reports" / "status.json").write_text('{"status":"PASS"}', encoding="utf-8")
        (package / "README_START_HERE.md").write_text("# Package\n", encoding="utf-8")
        return package

    def test_package_controls_verify_without_self_reference(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            package = self.make_package(Path(tmp))
            build_package_controls(package)
            result = verify_package_controls(package)
            self.assertEqual("PASS", result["status"])
            implementation = json.loads((package / "IMPLEMENTATION_BUNDLE_MANIFEST.json").read_text())
            package_manifest = json.loads((package / "PACKAGE_MANIFEST.json").read_text())
            self.assertNotIn("IMPLEMENTATION_BUNDLE_MANIFEST.json", {x["path"] for x in implementation["files"]})
            self.assertNotIn("PACKAGE_MANIFEST.json", {x["path"] for x in package_manifest["files"]})

    def test_deterministic_zip_has_identical_bytes_and_fixed_member_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            package = self.make_package(root)
            build_package_controls(package)
            first = root / "first.zip"
            second = root / "second.zip"
            create_deterministic_zip(package, first, "package")
            create_deterministic_zip(package, second, "package")
            self.assertEqual(hashlib.sha256(first.read_bytes()).digest(), hashlib.sha256(second.read_bytes()).digest())
            with zipfile.ZipFile(first) as archive:
                names = archive.namelist()
                self.assertEqual(sorted(names), names)
                self.assertTrue(all(info.date_time == (1980, 1, 1, 0, 0, 0) for info in archive.infolist()))


if __name__ == "__main__":
    unittest.main(verbosity=2)
