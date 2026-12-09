import hashlib
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from validation_tools import independent_top_m, select_sha256_sample, validate_matrix


class ValidationToolsTests(unittest.TestCase):
    def test_select_sha256_sample_uses_digest_then_passage_id(self):
        passage_ids = ["p3", "p1", "p2", "p0"]
        expected = sorted(
            passage_ids,
            key=lambda value: (hashlib.sha256(value.encode("utf-8")).digest(), value),
        )[:3]
        self.assertEqual(select_sha256_sample(passage_ids, 3), expected)

    def test_independent_top_m_uses_score_then_passage_id(self):
        matrix = np.asarray([[1, 0], [1, 0], [0, 1]], dtype="<f4")
        query = np.asarray([1, 0], dtype="<f4")
        row_map = [
            {"passage_id": "z"},
            {"passage_id": "a"},
            {"passage_id": "m"},
        ]
        result = independent_top_m(matrix, query, row_map, 2, block_rows=1)
        self.assertEqual([item["passage_id"] for item in result], ["a", "z"])
        self.assertEqual([item["cosine_similarity"] for item in result], [1.0, 1.0])

    def test_validate_matrix_reports_global_norms(self):
        matrix = np.asarray([[1, 0], [0, 1], [0.6, 0.8]], dtype="<f4")
        result = validate_matrix(matrix, block_rows=2, unit_tolerance=1e-6)
        self.assertEqual(result["row_count"], 3)
        self.assertEqual(result["invalid_row_count"], 0)
        self.assertAlmostEqual(result["norm_minimum"], 1.0)
        self.assertAlmostEqual(result["norm_mean"], 1.0)
        self.assertAlmostEqual(result["norm_maximum"], 1.0)


if __name__ == "__main__":
    unittest.main()
