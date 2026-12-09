import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from embed_pipeline import BATCH_SIZE, embed_text_batch, pool_cls


class FakeTokenizer:
    def __init__(self, token_count: int):
        self.token_count = token_count

    def __call__(self, texts, **kwargs):
        batch = len(texts)
        ids = torch.arange(self.token_count).repeat(batch, 1)
        return {"input_ids": ids, "attention_mask": torch.ones_like(ids)}


class FakeModel:
    def __init__(self, hidden_size: int = 4):
        self.device = torch.device("cpu")
        self.hidden_size = hidden_size

    def __call__(self, input_ids, attention_mask):
        batch, tokens = input_ids.shape
        hidden = torch.zeros((batch, tokens, self.hidden_size), dtype=torch.float32)
        hidden[:, 0, :] = torch.tensor([3.0, 4.0, 0.0, 0.0])
        hidden[:, 1:, :] = 99.0
        return SimpleNamespace(last_hidden_state=hidden)


class EmbedPipelineTests(unittest.TestCase):
    def test_formal_batch_size_is_frozen(self):
        self.assertEqual(BATCH_SIZE, 32)

    def test_pooling_uses_final_hidden_state_token_zero_only(self):
        hidden = torch.arange(2 * 3 * 4, dtype=torch.float32).reshape(2, 3, 4)
        self.assertTrue(torch.equal(pool_cls(hidden), hidden[:, 0, :]))

    def test_embed_text_batch_is_float32_unit_norm_cls(self):
        output = embed_text_batch(
            FakeModel(), FakeTokenizer(token_count=3), ["a", "b"], max_tokens=192
        )
        self.assertEqual(output.dtype, np.dtype("<f4"))
        self.assertEqual(output.shape, (2, 4))
        np.testing.assert_array_equal(output, np.asarray([[0.6, 0.8, 0, 0]] * 2, dtype="<f4"))
        np.testing.assert_allclose(np.linalg.norm(output, axis=1), 1.0, rtol=0, atol=1e-7)

    def test_embed_text_batch_rejects_over_limit_without_truncation(self):
        with self.assertRaisesRegex(ValueError, "token limit"):
            embed_text_batch(FakeModel(), FakeTokenizer(token_count=193), ["a"], max_tokens=192)


if __name__ == "__main__":
    unittest.main()

