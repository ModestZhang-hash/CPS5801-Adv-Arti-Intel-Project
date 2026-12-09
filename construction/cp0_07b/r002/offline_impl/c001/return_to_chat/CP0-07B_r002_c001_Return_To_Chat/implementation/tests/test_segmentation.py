import re
import unittest

from cp0_07b.segmentation import adapt_hotpotqa, char_to_utf8_offsets, segment_rgb


class FakeSegmenter:
    def span_tokenize(self, text, realign_boundaries=True):
        self.realign_boundaries = realign_boundaries
        return [(match.start(), match.end()) for match in re.finditer(r"[^\s].*?(?:[.!?](?=\s|$)|$)", text, re.DOTALL)]


class SegmentationTests(unittest.TestCase):
    def test_utf8_offset_table_handles_cjk_emoji_and_accent(self):
        self.assertEqual(char_to_utf8_offsets("Aé雪🙂"), [0, 1, 3, 6, 10])

    def test_rgb_single_lf_stays_in_one_paragraph(self):
        units, paragraphs = segment_rgb("Alpha.\nBeta.", FakeSegmenter())
        self.assertEqual(paragraphs, [(0, 12)])
        self.assertEqual([unit.paragraph_index for unit in units], [0, 0])

    def test_rgb_two_or_more_lf_split_maximal_delimiter(self):
        units, paragraphs = segment_rgb("Alpha.\n\n\nBeta.", FakeSegmenter())
        self.assertEqual(paragraphs, [(0, 6), (9, 14)])
        self.assertEqual([unit.paragraph_index for unit in units], [0, 1])

    def test_rgb_offsets_reconstruct_exact_source(self):
        text = "Élan. 雪 falls."
        units, _ = segment_rgb(text, FakeSegmenter())
        encoded = text.encode("utf-8")
        for unit in units:
            self.assertEqual(encoded[unit.start_byte:unit.end_byte].decode("utf-8"), unit.text)

    def test_empty_paragraph_blocks_are_not_sentences(self):
        units, _ = segment_rgb("\n\nAlpha.\n\n", FakeSegmenter())
        self.assertEqual([unit.text for unit in units], ["Alpha."])

    def test_segmenter_is_called_with_realign_boundaries(self):
        segmenter = FakeSegmenter()
        segment_rgb("Alpha.", segmenter)
        self.assertTrue(segmenter.realign_boundaries)

    def test_hotpotqa_preserves_order_and_does_not_segment(self):
        units = adapt_hotpotqa(["Dr. Smith stayed.", "Second sentence."])
        self.assertEqual([unit.text for unit in units], ["Dr. Smith stayed.", "Second sentence."])
        self.assertEqual([unit.sentence_item_ordinal for unit in units], [0, 1])

    def test_hotpotqa_rejects_null_or_nonstring_sentence(self):
        with self.assertRaises(ValueError):
            adapt_hotpotqa(["ok", None])


if __name__ == "__main__":
    unittest.main()
