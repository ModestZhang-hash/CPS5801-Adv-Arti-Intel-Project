import hashlib
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "source_contract"
sys.path.insert(0, str(ROOT / "implementation"))

from materialize_canonical_artifacts import (
    canonical_json_bytes,
    materialize_to_directory,
    render_and_verify_payloads,
)
from validate_canonical_artifacts import verify_artifact_directory


class CanonicalizationTests(unittest.TestCase):
    def test_key_order_does_not_change_canonical_bytes(self):
        left = {"b": 2, "a": {"z": 1, "x": 0}}
        right = {"a": {"x": 0, "z": 1}, "b": 2}
        self.assertEqual(canonical_json_bytes(left), canonical_json_bytes(right))

    def test_array_order_remains_significant(self):
        self.assertNotEqual(canonical_json_bytes({"a": [1, 2]}), canonical_json_bytes({"a": [2, 1]}))

    def test_utf8_has_no_bom_or_trailing_newline(self):
        rendered = canonical_json_bytes({"text": "证据"})
        self.assertEqual('{"text":"证据"}', rendered.decode("utf-8"))
        self.assertFalse(rendered.startswith(b"\xef\xbb\xbf"))
        self.assertFalse(rendered.endswith(b"\n"))

    def test_nan_and_infinity_are_rejected(self):
        for value in (math.nan, math.inf, -math.inf):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    canonical_json_bytes({"value": value})


class MaterializationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bundle = SOURCE / "CP0-20_12_Canonical_Artifact_Source_Payloads_20260812.json"
        cls.expected = SOURCE / "CP0-20_12_Canonical_Artifact_Expected_SHA256_20260812.json"

    def test_rendered_real_payloads_match_all_12_expected_identities(self):
        rendered = render_and_verify_payloads(self.bundle, self.expected)
        self.assertEqual(12, len(rendered))
        self.assertEqual(999, len(rendered["cp0_13_generator_output_schema_v1.json"]))
        self.assertEqual(
            "e705d26f68056fb6a4c011374de958f53e156ee2350d4bc46bb0af050898964f",
            hashlib.sha256(rendered["cp0_13_generator_output_schema_v1.json"]).hexdigest(),
        )

    def test_materializer_writes_exactly_12_artifacts_and_12_sidecars(self):
        with tempfile.TemporaryDirectory() as td:
            destination = Path(td) / "canonical_artifacts"
            result = materialize_to_directory(self.bundle, self.expected, destination)
            self.assertEqual(12, result["artifact_count"])
            self.assertEqual(24, len(list(destination.iterdir())))
            verification = verify_artifact_directory(destination, self.expected)
            self.assertTrue(verification["pass"])
            for name in verification["filenames"]:
                sidecar = (destination / f"{name}.sha256").read_text(encoding="utf-8")
                self.assertRegex(sidecar, rf"^[0-9a-f]{{64}}  {name}\n$")

    def test_hash_mismatch_fails_before_destination_exists(self):
        with tempfile.TemporaryDirectory() as td:
            expected_doc = json.loads(self.expected.read_text(encoding="utf-8"))
            expected_doc["artifacts"]["cp0_13_generator_prompt_v1.json"]["sha256"] = "0" * 64
            bad_expected = Path(td) / "bad_expected.json"
            bad_expected.write_text(json.dumps(expected_doc), encoding="utf-8")
            destination = Path(td) / "canonical_artifacts"
            with self.assertRaisesRegex(ValueError, "expected identity mismatch"):
                materialize_to_directory(self.bundle, bad_expected, destination)
            self.assertFalse(destination.exists())


if __name__ == "__main__":
    unittest.main()
