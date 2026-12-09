import unittest

from cp0_07b.chunking import PackUnit, pack_units, render_payload, split_oversized_unit


def word_count(text):
    return len(text.split())


def unit(words, ordinal, paragraph=0):
    text = " ".join([f"w{ordinal}"] * words)
    return PackUnit(text=text, source_ordinal=ordinal, paragraph_index=paragraph, start_char=0, end_char=len(text), start_byte=0, end_byte=len(text.encode("utf-8")))


class PackingTests(unittest.TestCase):
    def test_rgb_renderer_is_body_only(self):
        self.assertEqual(render_payload({"body": "Body.", "payload_schema": "rgb_passage_v1"}), "Body.")

    def test_hotpot_renderer_uses_exact_two_lf_separator(self):
        self.assertEqual(render_payload({"title": "Title", "body": "Body.", "payload_schema": "hotpotqa_passage_v1"}), "Title\n\nBody.")

    def test_greedy_closes_at_target_when_next_unit_would_exceed(self):
        groups = pack_units([unit(100, 0), unit(70, 1)], lambda units: word_count(" ".join(u.text for u in units)))
        self.assertEqual([[u.source_ordinal for u in group.units] for group in groups], [[0], [1]])

    def test_below_minimum_may_cross_target_up_to_hard_max(self):
        groups = pack_units([unit(50, 0), unit(130, 1)], lambda units: word_count(" ".join(u.text for u in units)))
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0].token_count, 180)

    def test_hard_maximum_is_never_crossed(self):
        groups = pack_units([unit(50, 0), unit(150, 1)], lambda units: word_count(" ".join(u.text for u in units)))
        self.assertEqual([group.token_count for group in groups], [50, 150])

    def test_paragraph_closes_at_or_above_minimum(self):
        groups = pack_units([unit(64, 0, 0), unit(64, 1, 1)], lambda units: word_count(" ".join(u.text for u in units)), paragraph_preferred=True)
        self.assertEqual([[u.source_ordinal for u in group.units] for group in groups], [[0], [1]])

    def test_paragraph_crosses_when_below_minimum(self):
        groups = pack_units([unit(30, 0, 0), unit(30, 1, 1)], lambda units: word_count(" ".join(u.text for u in units)), paragraph_preferred=True)
        self.assertEqual(len(groups), 1)
        self.assertTrue(groups[0].crossed_paragraph_boundary)

    def test_short_tail_whole_backward_merge(self):
        groups = pack_units([unit(140, 0), unit(30, 1)], lambda units: word_count(" ".join(u.text for u in units)))
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0].short_tail_action, "merged_backward")

    def test_short_tail_first_valid_rebalance(self):
        groups = pack_units([unit(80, 0), unit(80, 1), unit(40, 2)], lambda units: word_count(" ".join(u.text for u in units)))
        self.assertEqual([group.token_count for group in groups], [80, 120])
        self.assertEqual(groups[-1].short_tail_action, "rebalanced")

    def test_oversized_split_reconstructs_exact_text_without_overlap(self):
        original = unit(25, 0)
        segments = split_oversized_unit(original, lambda text: len(text.split()), 10, [len(" ".join(original.text.split()[:i])) for i in range(1, 26)])
        self.assertEqual("".join(segment.text for segment in segments), original.text)
        self.assertTrue(all(segment.oversized_sentence_split for segment in segments))
        self.assertTrue(all(len(segment.text.split()) <= 10 for segment in segments))

    def test_oversized_no_progress_is_hard_stop(self):
        with self.assertRaisesRegex(RuntimeError, "BLOCKED_OVERSIZED_SENTENCE_EXACT_SPAN_SPLIT_FAILED"):
            split_oversized_unit(unit(25, 0), lambda text: 999, 10, [])


if __name__ == "__main__":
    unittest.main()
