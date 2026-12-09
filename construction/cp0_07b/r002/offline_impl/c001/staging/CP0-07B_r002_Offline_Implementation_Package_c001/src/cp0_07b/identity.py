from __future__ import annotations

import hashlib
import re

from .serialization import canonical_json_bytes


HEX64 = re.compile(r"^[0-9a-f]{64}$")
POLICY = re.compile(r"^chk-[0-9a-f]{64}$")
DOCUMENT = re.compile(r"^doc-testx-[0-9a-f]{64}$")
IDENTITY_FIELDS = {
    "artifact_space", "chunking_policy_id", "document_id", "entity_type",
    "identifier_schema", "passage_ordinal", "passage_payload_sha256",
}


def payload_sha256(payload: dict[str, object]) -> str:
    return hashlib.sha256(canonical_json_bytes(payload)).hexdigest()


def build_passage_identity(artifact_space: str, chunking_policy_id: str, document_id: str, passage_ordinal: int, passage_payload_sha256: str) -> dict[str, object]:
    if artifact_space != "testx":
        raise ValueError("production artifact spaces are blocked in SyntheticOnly mode")
    if not POLICY.fullmatch(chunking_policy_id):
        raise ValueError("invalid full chunking_policy_id")
    if not DOCUMENT.fullmatch(document_id):
        raise ValueError("invalid synthetic document_id")
    if type(passage_ordinal) is not int or passage_ordinal < 0:
        raise ValueError("passage_ordinal must be a nonnegative JSON integer")
    if not HEX64.fullmatch(passage_payload_sha256):
        raise ValueError("passage_payload_sha256 must be full lowercase 64-hex")
    return {
        "artifact_space": artifact_space,
        "chunking_policy_id": chunking_policy_id,
        "document_id": document_id,
        "entity_type": "passage",
        "identifier_schema": "cp0_06a_06_v1",
        "passage_ordinal": passage_ordinal,
        "passage_payload_sha256": passage_payload_sha256,
    }


def build_passage_id(identity: dict[str, object]) -> str:
    if set(identity) != IDENTITY_FIELDS:
        raise ValueError("passage identity has missing or prohibited fields")
    validated = build_passage_identity(
        str(identity["artifact_space"]), str(identity["chunking_policy_id"]),
        str(identity["document_id"]), identity["passage_ordinal"],
        str(identity["passage_payload_sha256"]),
    )
    return "psg-testx-" + hashlib.sha256(canonical_json_bytes(validated)).hexdigest()
