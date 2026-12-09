import unittest

from retrieval_preflight import deterministic_sample, exact_top_m_records


class RetrievalAlgorithmTests(unittest.TestCase):
    def test_top_m_uses_score_descending_then_id_ascending(self):
        records = [
            {"passage_id": "b", "cosine_similarity": 0.5},
            {"passage_id": "a", "cosine_similarity": 0.5},
            {"passage_id": "c", "cosine_similarity": 0.4},
        ]
        self.assertEqual(["a", "b"], [x["passage_id"] for x in exact_top_m_records(records, 2)])

    def test_sampling_is_exact_replay_without_replacement(self):
        records = [{"passage_id": str(i), "cosine_similarity": 1 - i / 100} for i in range(20)]
        first = deterministic_sample(records, seed=101, k=5, temperature=0.1)
        second = deterministic_sample(records, seed=101, k=5, temperature=0.1)
        self.assertEqual(first, second)
        self.assertEqual(5, len({x["passage_id"] for x in first}))

    def test_candidate_shortage_is_rejected(self):
        with self.assertRaises(ValueError):
            deterministic_sample([{"passage_id": "a", "cosine_similarity": 1.0}], seed=101, k=5, temperature=0.1)


if __name__ == "__main__":
    unittest.main()
