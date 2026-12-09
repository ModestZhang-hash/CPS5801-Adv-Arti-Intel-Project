import hashlib
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "implementation"))

from base_runtime_probe import probe_interpreter
from offline_runtime_builder import offline_install_command
from package_return import build_deterministic_zip
from pypi_acquisition import assert_allowed_url, download_command
from runtime_manifest import build_content_manifest, build_reproducible_package_manifest


class BaseAndCommandTests(unittest.TestCase):
    def test_current_interpreter_satisfies_exact_gate(self):
        result = probe_interpreter(Path(sys.executable))
        self.assertTrue(result["exact_gate_pass"])
        self.assertEqual([3, 13, 14], result["version_info"][:3])
        self.assertFalse(result["free_threaded"])

    def test_phase_a_command_is_wheel_only_official_pypi_no_extras(self):
        command = download_command(Path("python.exe"), Path("wheelhouse"))
        self.assertIn("--isolated", command)
        self.assertIn("--disable-pip-version-check", command)
        self.assertIn("--only-binary=:all:", command)
        self.assertIn("--index-url", command)
        self.assertIn("https://pypi.org/simple", command)
        self.assertEqual("openai==2.48.0", command[-1])
        self.assertNotIn("--extra-index-url", command)

    def test_url_allowlist_rejects_subdomain_and_non_https(self):
        self.assertEqual("pypi.org", assert_allowed_url("https://pypi.org/pypi/x/1/json"))
        self.assertEqual("files.pythonhosted.org", assert_allowed_url("https://files.pythonhosted.org/a.whl"))
        for url in ("http://pypi.org/x", "https://evil.pypi.org/x", "https://api.openai.com/v1"):
            with self.subTest(url=url):
                with self.assertRaises(ValueError):
                    assert_allowed_url(url)

    def test_phase_b_install_command_is_offline_and_hash_required(self):
        command = offline_install_command(Path("python.exe"), Path("wheels"), Path("requirements.lock.txt"))
        self.assertIn("--no-index", command)
        self.assertIn("--require-hashes", command)
        self.assertIn("--find-links", command)


class ManifestAndPackageTests(unittest.TestCase):
    def test_reproducible_package_manifest_normalizes_only_host_bound_launcher_record_rows(self):
        with tempfile.TemporaryDirectory() as first_dir, tempfile.TemporaryDirectory() as second_dir:
            first = Path(first_dir)
            second = Path(second_dir)
            for root, launcher_hash in ((first, "aaa"), (second, "bbb")):
                (root / "demo").mkdir()
                (root / "demo/__init__.py").write_text("VALUE = 1\n", encoding="utf-8")
                (root / "demo-1.0.dist-info").mkdir()
                (root / "demo-1.0.dist-info/RECORD").write_text(
                    "demo/__init__.py,sha256=same,10\n"
                    f"../../Scripts/demo.exe,sha256={launcher_hash},108400\n"
                    "demo-1.0.dist-info/RECORD,,\n",
                    encoding="utf-8",
                )
            a = build_reproducible_package_manifest(first)
            b = build_reproducible_package_manifest(second)
            self.assertEqual(a["aggregate_identity_sha256"], b["aggregate_identity_sha256"])
            self.assertEqual(1, a["normalized_host_bound_record_row_count"])
            (second / "demo/__init__.py").write_text("VALUE = 2\n", encoding="utf-8")
            changed = build_reproducible_package_manifest(second)
            self.assertNotEqual(a["aggregate_identity_sha256"], changed["aggregate_identity_sha256"])

    def test_content_manifest_excludes_transient_bytecode(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "pkg").mkdir()
            (root / "pkg" / "a.py").write_bytes(b"a")
            (root / "pkg" / "a.pyc").write_bytes(b"compiled")
            (root / "pkg" / "__pycache__").mkdir()
            (root / "pkg" / "__pycache__" / "a.pyc").write_bytes(b"compiled")
            result = build_content_manifest(root)
            self.assertEqual(["pkg/a.py"], [item["relative_path"] for item in result["files"]])
            self.assertEqual(1, result["file_count"])

    def test_three_deterministic_zip_builds_are_identical(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "stage"
            root.mkdir()
            (root / "b.txt").write_bytes(b"b")
            (root / "a.txt").write_bytes(b"a")
            hashes = [build_deterministic_zip(root, Path(td) / f"b{i}.zip") for i in range(3)]
            self.assertEqual(1, len(set(hashes)))
            with zipfile.ZipFile(Path(td) / "b0.zip") as archive:
                self.assertEqual(["a.txt", "b.txt"], archive.namelist())
                self.assertTrue(all(item.date_time == (1980, 1, 1, 0, 0, 0) for item in archive.infolist()))


if __name__ == "__main__":
    unittest.main()
