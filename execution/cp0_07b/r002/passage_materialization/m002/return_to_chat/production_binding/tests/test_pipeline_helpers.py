from __future__ import annotations

import hashlib
import json
import unittest

from cp0_07b_m002.pipeline import StreamArrayHash, TokenStats, verify_hqan_source, verify_rgb_source


def canonical(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


class PipelineHelperTests(unittest.TestCase):
    def test_stream_array_hash_matches_complete_canonical_array(self) -> None:
        rows = [{"b": 2, "a": 1}, {"unicode": "雪"}]
        stream = StreamArrayHash()
        for row in rows:
            stream.add(row)
        self.assertEqual(stream.finish(), hashlib.sha256(canonical(rows)).hexdigest())

    def test_token_stats_uses_exact_median_and_nearest_rank_p95(self) -> None:
        stats = TokenStats()
        for value in (1, 2, 3, 4):
            stats.add(value)
        self.assertEqual(stats.result()["minimum_token_count"], 1)
        self.assertEqual(stats.result()["mean_token_count"], 2.5)
        self.assertEqual(stats.result()["median_token_count"], 2.5)
        self.assertEqual(stats.result()["p95_token_count"], 4)
        self.assertEqual(stats.result()["maximum_token_count"], 4)

    def test_hqan_source_verifier_preserves_gapped_original_ordinals(self) -> None:
        sentences = ["A.", "", "B."]
        passages = [{
            "body_source_spans": [
                {"start_byte": 0, "end_byte": 2, "sentence_item_ordinal": 0},
                {"start_byte": 0, "end_byte": 2, "sentence_item_ordinal": 2},
            ],
            "original_sentence_ordinals": [0, 2],
        }]
        verify_hqan_source(sentences, passages)
        broken = json.loads(json.dumps(passages))
        broken[0]["body_source_spans"][1]["sentence_item_ordinal"] = 1
        with self.assertRaises(RuntimeError):
            verify_hqan_source(sentences, broken)

    def test_rgb_source_verifier_accepts_only_exact_full_coverage(self) -> None:
        text = "Alpha.\n\nBeta."
        passages = [
            {"payload": {"body": "Alpha.", "payload_schema": "rgb_passage_v1"}, "body_source_spans": [{"start_byte": 0, "end_byte": 6}]},
            {"payload": {"body": "Beta.", "payload_schema": "rgb_passage_v1"}, "body_source_spans": [{"start_byte": 8, "end_byte": 13}]},
        ]
        structural = [{"start_byte": 6, "end_byte": 8, "text": "\n\n"}]
        verify_rgb_source(text, passages, structural)
        with self.assertRaises(RuntimeError):
            verify_rgb_source(text, passages, [])


if __name__ == "__main__":
    unittest.main()
