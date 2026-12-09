import hashlib
import math
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from retrieval_stack import (
    canonical_sha256,
    deterministic_uniform,
    exact_top_m,
    make_row_record,
    sample_without_replacement,
)


class RetrievalStackTests(unittest.TestCase):
    def test_canonical_hash_ignores_mapping_insertion_order(self):
        left = canonical_sha256({"b": 2, "a": 1})
        right = canonical_sha256({"a": 1, "b": 2})
        self.assertEqual(left, right)
        self.assertEqual(len(left), 64)

    def test_row_record_has_frozen_fields(self):
        self.assertEqual(
            make_row_record(0, "p1", "f" * 64, "d1"),
            {
                "row_index": 0,
                "passage_id": "p1",
                "passage_payload_sha256": "f" * 64,
                "document_id": "d1",
            },
        )

    def test_exact_top_m_breaks_equal_score_ties_by_passage_id(self):
        matrix = np.asarray([[1, 0], [1, 0], [0, 1], [-1, 0]], dtype=np.float32)
        query = np.asarray([1, 0], dtype=np.float32)
        row_map = [
            {"passage_id": "p-b"},
            {"passage_id": "p-a"},
            {"passage_id": "p-c"},
            {"passage_id": "p-d"},
        ]
        result = exact_top_m(matrix, query, row_map, 2)
        self.assertEqual([item["passage_id"] for item in result], ["p-a", "p-b"])
        self.assertEqual([item["cosine_similarity"] for item in result], [1.0, 1.0])

    def test_deterministic_uniform_matches_frozen_big_endian_formula(self):
        digest = hashlib.sha256(b"natural_retrieval_sampling_v1|101|0").digest()
        expected = int.from_bytes(digest[:8], "big", signed=False) / 2**64
        self.assertEqual(deterministic_uniform(101, 0), expected)
        self.assertGreaterEqual(expected, 0.0)
        self.assertLess(expected, 1.0)

    def test_sampling_is_stable_without_replacement_and_preserves_draw_order(self):
        candidates = [
            {"passage_id": f"p{i:02d}", "cosine_similarity": 1.0 - i / 100.0}
            for i in range(20)
        ]
        first = sample_without_replacement(candidates, seed=202, k=5, temperature=0.10)
        second = sample_without_replacement(candidates, seed=202, k=5, temperature=0.10)
        self.assertEqual(first, second)
        self.assertEqual(len(first), 5)
        self.assertEqual(len({item["passage_id"] for item in first}), 5)
        self.assertTrue(all(item in candidates for item in first))
        self.assertNotEqual(first, sorted(first, key=lambda item: -item["cosine_similarity"]))

    def test_sampling_rejects_duplicate_passage_ids(self):
        candidates = [
            {"passage_id": "same", "cosine_similarity": 0.5},
            {"passage_id": "same", "cosine_similarity": 0.4},
        ]
        with self.assertRaisesRegex(ValueError, "duplicate passage_id"):
            sample_without_replacement(candidates, seed=101, k=1, temperature=0.10)


if __name__ == "__main__":
    unittest.main()

