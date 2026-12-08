"""Thin m001 production execution binding around the immutable c001 core."""

from .binding import (
    POLICY_ID,
    build_production_identity,
    build_production_passage_id,
    materialize_document,
    validate_document,
    validate_lineage,
)

__all__ = [
    "POLICY_ID",
    "build_production_identity",
    "build_production_passage_id",
    "materialize_document",
    "validate_document",
    "validate_lineage",
]
