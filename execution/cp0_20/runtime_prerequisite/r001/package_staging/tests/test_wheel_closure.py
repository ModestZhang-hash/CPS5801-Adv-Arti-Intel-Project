import hashlib
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "implementation"))

from dependency_graph import build_dependency_graph
from lock_builder import build_hash_pinned_lock
from wheel_verifier import parse_wheel, verify_pypi_release


def make_wheel(root: Path, filename: str, name: str, version: str, requires=()) -> Path:
    path = root / filename
    metadata = ["Metadata-Version: 2.4", f"Name: {name}", f"Version: {version}"]
    metadata.extend(f"Requires-Dist: {item}" for item in requires)
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(f"{name.replace('-', '_')}-{version}.dist-info/METADATA", "\n".join(metadata) + "\n")
        archive.writestr(f"{name.replace('-', '_')}-{version}.dist-info/WHEEL", "Wheel-Version: 1.0\nTag: py3-none-any\n")
    return path


class WheelTests(unittest.TestCase):
    def test_parse_wheel_reads_identity_and_dependencies_from_metadata(self):
        with tempfile.TemporaryDirectory() as td:
            wheel = make_wheel(Path(td), "demo_pkg-1.2.0-py3-none-any.whl", "demo-pkg", "1.2.0", ["dep>=2", "extra-dep; extra == 'x'"])
            parsed = parse_wheel(wheel)
            self.assertEqual("demo-pkg", parsed["canonical_project_name"])
            self.assertEqual("demo-pkg", parsed["normalized_name"])
            self.assertEqual("1.2.0", parsed["version"])
            self.assertEqual(["dep>=2", "extra-dep; extra == 'x'"], parsed["requires_dist"])

    def test_pypi_verification_rejects_hash_size_or_yanked_mismatch(self):
        with tempfile.TemporaryDirectory() as td:
            wheel = make_wheel(Path(td), "demo_pkg-1.2.0-py3-none-any.whl", "demo-pkg", "1.2.0")
            digest = hashlib.sha256(wheel.read_bytes()).hexdigest()
            base = {"urls": [{"filename": wheel.name, "digests": {"sha256": digest}, "size": wheel.stat().st_size, "yanked": False, "requires_python": ">=3.9", "url": "https://files.pythonhosted.org/a.whl", "upload_time_iso_8601": "2026-01-01T00:00:00Z"}]}
            self.assertTrue(verify_pypi_release(wheel, base)["pass"])
            for mutation in ("hash", "size", "yanked"):
                bad = json.loads(json.dumps(base))
                if mutation == "hash": bad["urls"][0]["digests"]["sha256"] = "0" * 64
                if mutation == "size": bad["urls"][0]["size"] += 1
                if mutation == "yanked": bad["urls"][0]["yanked"] = True
                with self.subTest(mutation=mutation):
                    with self.assertRaises(ValueError):
                        verify_pypi_release(wheel, bad)


class ClosureTests(unittest.TestCase):
    def test_dependency_graph_excludes_extra_only_edges_and_requires_unique_satisfaction(self):
        distributions = [
            {"normalized_name": "openai", "canonical_project_name": "openai", "version": "2.48.0", "requires_dist": ["dep>=2", "optional; extra == 'voice'"]},
            {"normalized_name": "dep", "canonical_project_name": "dep", "version": "2.1", "requires_dist": []},
        ]
        graph = build_dependency_graph(distributions, root_name="openai", extras=())
        self.assertTrue(graph["pass"])
        self.assertEqual(["dep"], graph["edges"]["openai"])
        self.assertEqual(["openai", "dep"], graph["reachable"])
        with self.assertRaisesRegex(ValueError, "unsatisfied"):
            build_dependency_graph(distributions[:1], root_name="openai", extras=())

    def test_hash_pinned_lock_is_sorted_and_contains_no_url_or_extra(self):
        entries = [
            {"normalized_name": "z-dep", "version": "2", "wheel_sha256": "b" * 64},
            {"normalized_name": "a-dep", "version": "1", "wheel_sha256": "a" * 64},
        ]
        self.assertEqual(
            "a-dep==1 --hash=sha256:" + "a" * 64 + "\n" + "z-dep==2 --hash=sha256:" + "b" * 64 + "\n",
            build_hash_pinned_lock(entries),
        )


if __name__ == "__main__":
    unittest.main()
