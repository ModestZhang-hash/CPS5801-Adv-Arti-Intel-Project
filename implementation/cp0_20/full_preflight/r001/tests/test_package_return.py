import hashlib
from pathlib import Path
import unittest

from package_return import build_deterministic_zip


ROOT = Path(__file__).resolve().parent / "work" / "package"


class PackageTests(unittest.TestCase):
    def test_same_staged_bytes_produce_identical_zip(self):
        source = ROOT / "source"
        source.mkdir(parents=True, exist_ok=True)
        (source / "b.txt").write_text("b", encoding="utf-8")
        (source / "a.txt").write_text("a", encoding="utf-8")
        hashes = []
        for i in range(3):
            output = ROOT / f"build-{i}.zip"
            build_deterministic_zip(source, output)
            hashes.append(hashlib.sha256(output.read_bytes()).hexdigest())
        self.assertEqual(1, len(set(hashes)))


if __name__ == "__main__":
    unittest.main()
