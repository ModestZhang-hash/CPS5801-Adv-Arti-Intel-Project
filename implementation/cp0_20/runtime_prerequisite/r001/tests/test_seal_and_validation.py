import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "implementation"))

from phase_seal import build_seal, verify_seal
from runtime_validator import compare_distribution_sets


class SealTests(unittest.TestCase):
    def test_seal_detects_any_bound_file_mutation(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            first = root / "a.json"
            second = root / "b.txt"
            first.write_bytes(b"a")
            second.write_bytes(b"b")
            seal = build_seal([first, second], root)
            self.assertTrue(verify_seal(seal, root)["pass"])
            second.write_bytes(b"changed")
            self.assertFalse(verify_seal(seal, root)["pass"])


class DistributionValidationTests(unittest.TestCase):
    def test_distribution_set_rejects_missing_extra_or_wrong_version(self):
        expected = {"openai": "2.48.0", "dep": "1.0"}
        self.assertTrue(compare_distribution_sets(expected, expected)["pass"])
        for actual in ({"openai": "2.48.0"}, {**expected, "extra": "1"}, {**expected, "dep": "2"}):
            with self.subTest(actual=actual):
                self.assertFalse(compare_distribution_sets(expected, actual)["pass"])


if __name__ == "__main__":
    unittest.main()
