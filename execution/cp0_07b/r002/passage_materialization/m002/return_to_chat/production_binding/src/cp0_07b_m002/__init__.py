"""M002 thin production binding around the immutable accepted c001 core."""

from .binding import (
    ALL_SENTENCES_EMPTY_CODE,
    COMPATIBILITY_POLICY,
    POLICY_ID,
    build_production_identity,
    build_production_passage_id,
    empty_sentence_ordinals,
    materialize_document,
    materialize_hotpotqa_compatible,
    validate_document,
    validate_lineage,
)

__all__ = [
    "ALL_SENTENCES_EMPTY_CODE", "COMPATIBILITY_POLICY", "POLICY_ID",
    "build_production_identity", "build_production_passage_id",
    "empty_sentence_ordinals", "materialize_document",
    "materialize_hotpotqa_compatible", "validate_document", "validate_lineage",
]
