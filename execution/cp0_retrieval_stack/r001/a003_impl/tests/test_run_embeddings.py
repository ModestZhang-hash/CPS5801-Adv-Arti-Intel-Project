import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from run_embeddings import build_passage_database, iter_database_passages, make_checkpoint


class EmbeddingRunnerTests(unittest.TestCase):
    def test_streamed_database_iteration_is_passage_id_ascending(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            archive_path = root / "passages.zip"
            member = "root/rgbn/passages.jsonl"
            records = [
                {
                    "passage_id": "p-b",
                    "passage_payload_sha256": "b" * 64,
                    "document_id": "d2",
                    "embedding_input_text": "second",
                    "embedding_token_count": 2,
                },
                {
                    "passage_id": "p-a",
                    "passage_payload_sha256": "a" * 64,
                    "document_id": "d1",
                    "embedding_input_text": "first",
                    "embedding_token_count": 1,
                },
            ]
            with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_STORED) as archive:
                archive.writestr(member, "".join(json.dumps(record) + "\n" for record in records))
            database = root / "passages.sqlite3"
            build_passage_database(archive_path, "/rgbn/passages.jsonl", database, expected_count=2)
            observed = list(iter_database_passages(database))
            self.assertEqual([row[0] for row in observed], ["p-a", "p-b"])

    def test_checkpoint_hash_binds_checkpoint_payload(self):
        left = make_checkpoint({"completed_rows": 32, "matrix_byte_count": 98304})
        right = make_checkpoint({"completed_rows": 33, "matrix_byte_count": 101376})
        self.assertEqual(len(left["checkpoint_sha256"]), 64)
        self.assertNotEqual(left["checkpoint_sha256"], right["checkpoint_sha256"])


if __name__ == "__main__":
    unittest.main()

