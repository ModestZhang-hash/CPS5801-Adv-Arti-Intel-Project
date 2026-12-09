import unittest
from pathlib import Path

from cp0_07b.materializer import materialize_hotpotqa_synthetic, materialize_rgb_synthetic
from cp0_07b.resources import load_frozen_tokenizer, load_rgb_segmenter


PACKAGE = Path(__file__).resolve().parents[1]
POLICY = "chk-" + "a" * 64
DOCUMENT = "doc-testx-" + "b" * 64
LINEAGE = "c" * 64


class MaterializerIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tokenizer = load_frozen_tokenizer(PACKAGE)
        cls.segmenter = load_rgb_segmenter(PACKAGE)

    def test_rgb_materialization_preserves_source_and_accounts_structural_whitespace(self):
        text = "Dr. Jones stayed.\n\nThen snow 雪 fell."
        result = materialize_rgb_synthetic(text, DOCUMENT, LINEAGE, POLICY, self.tokenizer, self.segmenter)
        reconstructed = "".join(item["payload"]["body"] for item in result["passages"])
        structural = "".join(item["text"] for item in result["structural_whitespace"])
        self.assertEqual(reconstructed + structural, text)
        self.assertTrue(all(item["embedding_token_count"] <= 192 for item in result["passages"]))
        self.assertEqual([item["passage_ordinal"] for item in result["passages"]], list(range(len(result["passages"]))))

    def test_hotpot_materialization_preserves_sentence_order_and_budgets_title(self):
        sentences = ["First sentence.", "Second sentence."]
        result = materialize_hotpotqa_synthetic("Synthetic Title", sentences, DOCUMENT, LINEAGE, POLICY, self.tokenizer)
        self.assertEqual(result["passages"][0]["payload"]["body"], "First sentence. Second sentence.")
        self.assertEqual(result["passages"][0]["embedding_input_text"], "Synthetic Title\n\nFirst sentence. Second sentence.")
        self.assertTrue(all(item["embedding_token_count"] <= 192 for item in result["passages"]))

    def test_actual_tokenizer_oversized_sentence_splits_without_loss(self):
        text = " ".join(["evidence"] * 500) + "."
        result = materialize_rgb_synthetic(text, DOCUMENT, LINEAGE, POLICY, self.tokenizer, self.segmenter)
        self.assertEqual("".join(item["payload"]["body"] for item in result["passages"]), text)
        self.assertGreater(len(result["passages"]), 1)
        self.assertTrue(all(item["embedding_token_count"] <= 192 for item in result["passages"]))


if __name__ == "__main__":
    unittest.main()
