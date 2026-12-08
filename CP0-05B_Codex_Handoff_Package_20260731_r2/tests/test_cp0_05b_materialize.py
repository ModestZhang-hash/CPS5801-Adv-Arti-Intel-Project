from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "cp0_05b_materialize.py"
SPEC = importlib.util.spec_from_file_location("cp0_05b_materialize", MODULE_PATH)
MOD = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(MOD)

class TestCanonicalization(unittest.TestCase):
    def test_canonical_json_is_stable(self):
        a = {"b": 2, "a": 1}
        b = {"a": 1, "b": 2}
        self.assertEqual(MOD.canonical_json_bytes(a), MOD.canonical_json_bytes(b))

    def test_flatten_leaf_strings(self):
        value = ["a", ["b", "c"]]
        self.assertEqual(
            list(MOD.flatten_leaf_strings(value)),
            [((0,), "a"), ((1, 0), "b"), ((1, 1), "c")],
        )

    def test_structural_leakage_scan(self):
        found = set()
        MOD.structural_key_scan({"title": "x", "question": "forbidden"}, found)
        self.assertIn("question", found)

class TestRgbExtraction(unittest.TestCase):
    def test_rgb_policy_routing(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            records = {
                "rgb_en_refine": {
                    "id": "r1", "query": "q", "answer": "a",
                    "positive": ["p1"], "negative": ["n1"]
                },
                "rgb_en_int": {
                    "id": "i1", "query": "q", "answer": "a",
                    "positive": ["p2"], "negative": ["n2"]
                },
                "rgb_en_fact": {
                    "id": "f1", "query": "q", "answer": "a", "fakeanswer": "b",
                    "positive": ["p3"], "negative": ["n3"], "positive_wrong": ["w1"]
                },
            }
            paths = {}
            for artifact_id, record in records.items():
                path = root / f"{artifact_id}.json"
                path.write_text(json.dumps(record) + "\n", encoding="utf-8")
                paths[artifact_id] = path

            result = MOD.extract_rgb(paths, root, "2026-07-31T00:00:00Z")
            natural_texts = [r["text"] for r in result["natural"]["units"]]
            controlled_texts = [r["text"] for r in result["controlled"]["units"]]

            self.assertEqual(set(natural_texts), {"p1", "n1", "p2", "p3", "n3"})
            self.assertEqual(controlled_texts, ["w1"])
            self.assertNotIn("n2", natural_texts)

if __name__ == "__main__":
    unittest.main()
