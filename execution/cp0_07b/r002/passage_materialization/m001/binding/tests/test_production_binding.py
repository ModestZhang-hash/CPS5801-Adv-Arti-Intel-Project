from __future__ import annotations

import copy
import unittest

from cp0_07b_m001.binding import (
    POLICY_ID,
    build_production_identity,
    build_production_passage_id,
    validate_document,
    validate_lineage,
)


RGB_HASH = "17c083f99aa6fa45e22f70175ef2e0297b91c55361d9153c99bea26cdb9c268d"
RGB_DOCUMENT_ID = "doc-rgbn-" + RGB_HASH
PASSAGE_HASH = "f87eefb08ed5a16a752639f99776044812fc8f466492ccc1a89b216a6e82f75b"
PASSAGE_ID = "psg-rgbn-813910cd18894a072a598cf1ac3160386fe641a9ab97b9936ec9106f3763f8c1"
LINEAGE_HASH = "31b9f3ecf723c4b18cab22e245cddd02336f61a3f66cfeb5c0c7f99425729e3f"


def rgb_document() -> dict[str, object]:
    return {
        "artifact_space": "rgbn",
        "body_normalized": "Alpha beta.",
        "body_text_sha256": "6d09c2dd9f6acb7404974f19cfc7e9036ac59abb930e505351a55e94b8b1701c",
        "document_id": RGB_DOCUMENT_ID,
        "document_payload_schema": "rgb_evidence_body_v1",
        "document_payload_sha256": RGB_HASH,
        "sentences_normalized": None,
        "title_normalized": None,
        "title_presence": "absent_by_schema",
        "title_text_sha256": None,
    }


def lineage() -> dict[str, object]:
    source = "src-rgbn-" + "b" * 64
    return {
        "artifact_space": "rgbn",
        "canonical_parent_source_id": source,
        "document_id": RGB_DOCUMENT_ID,
        "document_lineage_sha256": LINEAGE_HASH,
        "parent_source_count": 1,
        "parent_source_ids": [source],
    }


class ProductionBindingTests(unittest.TestCase):
    def test_production_identity_has_exact_fields_and_literal_id(self) -> None:
        identity = build_production_identity("rgbn", RGB_DOCUMENT_ID, 0, PASSAGE_HASH)
        self.assertEqual(identity, {
        "artifact_space": "rgbn",
        "chunking_policy_id": POLICY_ID,
        "document_id": RGB_DOCUMENT_ID,
        "entity_type": "passage",
        "identifier_schema": "cp0_06a_06_v1",
        "passage_ordinal": 0,
        "passage_payload_sha256": PASSAGE_HASH,
        })
        self.assertEqual(build_production_passage_id(identity), PASSAGE_ID)

    def test_production_identity_rejects_nonproduction_spaces(self) -> None:
        for space in ("testx", "RGBN", "hqa", ""):
            with self.subTest(space=space), self.assertRaises(ValueError):
                build_production_identity(space, RGB_DOCUMENT_ID, 0, PASSAGE_HASH)

    def test_document_validation_reconciles_payload_field_hash_and_id(self) -> None:
        self.assertEqual(validate_document(rgb_document(), "rgbn")["document_id"], RGB_DOCUMENT_ID)
        for field in ("document_payload_sha256", "body_text_sha256", "document_id"):
            broken = rgb_document()
            broken[field] = ("doc-rgbn-" if field == "document_id" else "") + "0" * 64
            with self.subTest(field=field), self.assertRaises(ValueError):
                validate_document(broken, "rgbn")

    def test_document_validation_rejects_cross_space_and_malformed_id(self) -> None:
        broken = rgb_document()
        broken["artifact_space"] = "rgbc"
        with self.assertRaises(ValueError):
            validate_document(broken, "rgbn")
        broken = rgb_document()
        broken["document_id"] = "doc-rgbn-short"
        with self.assertRaises(ValueError):
            validate_document(broken, "rgbn")

    def test_lineage_requires_exact_one_to_one_shape(self) -> None:
        self.assertEqual(validate_lineage(lineage(), "rgbn", RGB_DOCUMENT_ID), LINEAGE_HASH)
        for mutation in ("space", "document", "count", "duplicate", "hash"):
            broken = copy.deepcopy(lineage())
            if mutation == "space":
                broken["artifact_space"] = "rgbc"
            elif mutation == "document":
                broken["document_id"] = "doc-rgbn-" + "0" * 64
            elif mutation == "count":
                broken["parent_source_count"] = 2
            elif mutation == "duplicate":
                broken["parent_source_ids"] = broken["parent_source_ids"] * 2
                broken["parent_source_count"] = 2
            else:
                broken["document_lineage_sha256"] = "bad"
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                validate_lineage(broken, "rgbn", RGB_DOCUMENT_ID)


if __name__ == "__main__":
    unittest.main()
