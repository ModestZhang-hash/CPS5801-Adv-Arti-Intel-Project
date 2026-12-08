from __future__ import annotations

import hashlib
import json
import unittest

from cp0_07b_m002.binding import (
    ALL_SENTENCES_EMPTY_CODE,
    POLICY_ID,
    build_production_identity,
    build_production_passage_id,
    empty_sentence_ordinals,
    materialize_hotpotqa_compatible,
    validate_document,
)


LINEAGE = "a" * 64


def canonical(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def hqan_document(sentences: list[str], title: str = "Fixture Title") -> dict[str, object]:
    payload = {"payload_schema": "hotpotqa_article_v1", "sentences": sentences, "title": title}
    payload_hash = hashlib.sha256(canonical(payload)).hexdigest()
    body_hash = hashlib.sha256(canonical({"payload_schema": "hotpotqa_sentence_array_v1", "sentences": sentences})).hexdigest()
    return {
        "artifact_space": "hqan",
        "body_normalized": None,
        "body_text_sha256": body_hash,
        "document_id": "doc-hqan-" + payload_hash,
        "document_payload_schema": "hotpotqa_article_v1",
        "document_payload_sha256": payload_hash,
        "sentences_normalized": sentences,
        "title_normalized": title,
        "title_presence": "present_nonempty",
        "title_text_sha256": hashlib.sha256(title.encode("utf-8")).hexdigest(),
    }


class WordTokenizer:
    """Complete local tokenizer boundary used by c001 packing in these fixtures."""

    def __call__(self, text: str, *, add_special_tokens: bool, return_offsets_mapping: bool = False, **_: object) -> dict[str, object]:
        spans = []
        cursor = 0
        for word in text.split():
            start = text.index(word, cursor)
            end = start + len(word)
            spans.append((start, end))
            cursor = end
        if return_offsets_mapping:
            return {"offset_mapping": spans}
        overhead = 2 if add_special_tokens else 0
        return {"input_ids": list(range(len(spans) + overhead))}


class EmptySentenceCompatibilityTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tokenizer = WordTokenizer()

    def materialize(self, sentences: list[str]) -> dict[str, object]:
        document = hqan_document(sentences)
        validate_document(document, "hqan")
        return materialize_hotpotqa_compatible(document, LINEAGE, self.tokenizer)

    def test_trailing_empty_sentence_is_audit_only(self) -> None:
        result = self.materialize(["A sentence.", ""])
        self.assertEqual(result["empty_sentence_ordinals"], [1])
        self.assertEqual(result["passages"][0]["payload"]["body"], "A sentence.")

    def test_leading_empty_sentence_preserves_original_ordinal(self) -> None:
        result = self.materialize(["", "A sentence."])
        self.assertEqual(result["passages"][0]["original_sentence_ordinals"], [1])

    def test_middle_empty_sentence_preserves_gap_in_ordinals(self) -> None:
        result = self.materialize(["A.", "", "B."])
        self.assertEqual(result["passages"][0]["original_sentence_ordinals"], [0, 2])

    def test_multiple_separated_empty_sentences_are_all_recorded(self) -> None:
        result = self.materialize(["A.", "", "B.", "", "C."])
        self.assertEqual(result["empty_sentence_ordinals"], [1, 3])
        self.assertEqual(result["passages"][0]["original_sentence_ordinals"], [0, 2, 4])

    def test_consecutive_empty_sentences_are_recorded_without_units(self) -> None:
        result = self.materialize(["A.", "", "", "B."])
        self.assertEqual(result["empty_sentence_ordinals"], [1, 2])
        self.assertEqual(result["passages"][0]["original_sentence_ordinals"], [0, 3])

    def test_empty_between_nonempty_does_not_inject_separator(self) -> None:
        result = self.materialize(["A", "", "B"])
        passage = result["passages"][0]
        self.assertEqual(passage["payload"]["body"], "A B")
        self.assertNotIn("A  B", passage["embedding_input_text"])

    def test_multiple_trailing_empty_sentences_do_not_create_passage(self) -> None:
        result = self.materialize(["A.", "", ""])
        self.assertEqual(len(result["passages"]), 1)
        self.assertEqual(result["passages"][0]["payload"]["body"], "A.")

    def test_complete_structural_ordinal_inventory_is_preserved(self) -> None:
        result = self.materialize(["", "A.", "", "B.", ""])
        self.assertEqual(result["empty_sentence_ordinals"], [0, 2, 4])
        included = [ordinal for passage in result["passages"] for ordinal in passage["original_sentence_ordinals"]]
        self.assertEqual(included, [1, 3])

    def test_empty_item_has_zero_token_contribution(self) -> None:
        with_empty = self.materialize(["A.", "", "B."])["passages"][0]
        without_empty = self.materialize(["A.", "B."])["passages"][0]
        self.assertEqual(with_empty["embedding_token_count"], without_empty["embedding_token_count"])

    def test_no_standalone_empty_passage_is_emitted(self) -> None:
        result = self.materialize(["", "A.", ""])
        self.assertTrue(all(passage["payload"]["body"] for passage in result["passages"]))

    def test_parent_document_id_remains_complete_payload_identity(self) -> None:
        document = hqan_document(["A.", "", "B."])
        result = self.materialize(["A.", "", "B."])
        self.assertTrue(all(passage["document_id"] == document["document_id"] for passage in result["passages"]))
        self.assertEqual(validate_document(document, "hqan")["document_payload_sha256"], document["document_id"].removeprefix("doc-hqan-"))

    def test_passage_identity_depends_on_unchanged_parent_document_id(self) -> None:
        payload_hash = "b" * 64
        first = build_production_identity("hqan", "doc-hqan-" + "1" * 64, 0, payload_hash)
        second = build_production_identity("hqan", "doc-hqan-" + "2" * 64, 0, payload_hash)
        self.assertNotEqual(build_production_passage_id(first), build_production_passage_id(second))

    def test_all_sentences_empty_raises_required_hard_stop(self) -> None:
        document = hqan_document(["", ""])
        with self.assertRaisesRegex(RuntimeError, ALL_SENTENCES_EMPTY_CODE):
            materialize_hotpotqa_compatible(document, LINEAGE, self.tokenizer)

    def test_empty_sentence_ordinal_function_rejects_nonstring_members(self) -> None:
        self.assertEqual(empty_sentence_ordinals(["A", "", "B"]), [1])
        with self.assertRaises(ValueError):
            empty_sentence_ordinals(["A", None])

    def test_nonempty_input_matches_literal_c001_body_and_ordinals(self) -> None:
        result = self.materialize(["First sentence.", "Second sentence."])
        passage = result["passages"][0]
        self.assertEqual(passage["payload"]["body"], "First sentence. Second sentence.")
        self.assertEqual(passage["original_sentence_ordinals"], [0, 1])
        self.assertEqual(passage["embedding_input_text"], "Fixture Title\n\nFirst sentence. Second sentence.")


if __name__ == "__main__":
    unittest.main()
