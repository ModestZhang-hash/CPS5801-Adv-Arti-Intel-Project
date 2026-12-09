import json
import tempfile
import unittest
from pathlib import Path

from cp0_07b.validation import run_synthetic_validation


PACKAGE = Path(__file__).resolve().parents[1]


class ValidationEntrypointTests(unittest.TestCase):
    def test_complete_synthetic_validation_writes_exact_authoritative_set(self):
        with tempfile.TemporaryDirectory() as directory:
            result = run_synthetic_validation(PACKAGE, Path(directory))
            self.assertEqual(result["status"], "PASS")
            self.assertEqual(sorted(path.name for path in Path(directory).iterdir()), [
                "synthetic_chunking_manifest.json",
                "synthetic_passage_inventory.jsonl",
                "synthetic_passage_lineage.jsonl",
                "synthetic_passages.jsonl",
            ])
            manifest = json.loads((Path(directory) / "synthetic_chunking_manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["fixture_count"], 3)
            self.assertGreater(manifest["passage_count"], 3)
            self.assertEqual(manifest["hard_maximum_embedding_tokens"], 192)


if __name__ == "__main__":
    unittest.main()
