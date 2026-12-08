from __future__ import annotations

import hashlib
import re
from typing import Any

from cp0_07b.chunking import HARD_MAX, PackUnit, pack_units, render_payload, split_oversized_unit
from cp0_07b.identity import payload_sha256
from cp0_07b.materializer import _hotpot_body, _offset_ends, _token_count, materialize_rgb_synthetic
from cp0_07b.serialization import canonical_json_bytes


SPACES = frozenset({"rgbn", "hqan", "rgbc"})
POLICY_ID = "chk-8a27143d59d1d3e0c31f5be6a2a1eb9a9ef450062514a8db2bb8d5fcb6467cb0"
COMPATIBILITY_POLICY = "hotpotqa_empty_sentence_compatibility_v1"
ALL_SENTENCES_EMPTY_CODE = "BLOCKED_HOTPOTQA_ALL_SENTENCES_EMPTY_DOCUMENT"
HEX64 = re.compile(r"^[0-9a-f]{64}$")
SOURCE_ID = re.compile(r"^src-(rgbn|hqan|rgbc)-[0-9a-f]{64}$")
IDENTITY_FIELDS = frozenset({
    "artifact_space", "chunking_policy_id", "document_id", "entity_type",
    "identifier_schema", "passage_ordinal", "passage_payload_sha256",
})


def _text_sha256(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8", "strict")).hexdigest()


def empty_sentence_ordinals(sentences: list[str]) -> list[int]:
    if not isinstance(sentences, list) or any(not isinstance(item, str) for item in sentences):
        raise ValueError("sentences_normalized must be an ordered array of strings")
    return [ordinal for ordinal, sentence in enumerate(sentences) if sentence == ""]


def build_production_identity(artifact_space: str, document_id: str, passage_ordinal: int, passage_payload_sha256: str) -> dict[str, object]:
    if artifact_space not in SPACES:
        raise ValueError("invalid production artifact_space")
    if not re.fullmatch(rf"doc-{artifact_space}-[0-9a-f]{{64}}", document_id):
        raise ValueError("invalid production document_id")
    if type(passage_ordinal) is not int or passage_ordinal < 0:
        raise ValueError("passage_ordinal must be a nonnegative JSON integer")
    if not HEX64.fullmatch(passage_payload_sha256):
        raise ValueError("passage_payload_sha256 must be full lowercase 64-hex")
    return {
        "artifact_space": artifact_space,
        "chunking_policy_id": POLICY_ID,
        "document_id": document_id,
        "entity_type": "passage",
        "identifier_schema": "cp0_06a_06_v1",
        "passage_ordinal": passage_ordinal,
        "passage_payload_sha256": passage_payload_sha256,
    }


def build_production_passage_id(identity: dict[str, object]) -> str:
    if set(identity) != IDENTITY_FIELDS:
        raise ValueError("passage identity has missing or prohibited fields")
    validated = build_production_identity(
        str(identity["artifact_space"]), str(identity["document_id"]),
        identity["passage_ordinal"], str(identity["passage_payload_sha256"]),
    )
    if identity != validated:
        raise ValueError("passage identity has a nonfrozen field value")
    return f"psg-{validated['artifact_space']}-" + hashlib.sha256(canonical_json_bytes(validated)).hexdigest()


def validate_document(record: dict[str, Any], expected_space: str) -> dict[str, Any]:
    required = {
        "artifact_space", "body_normalized", "body_text_sha256", "document_id",
        "document_payload_schema", "document_payload_sha256", "sentences_normalized",
        "title_normalized", "title_presence", "title_text_sha256",
    }
    if expected_space not in SPACES or not isinstance(record, dict) or not required.issubset(record) or record["artifact_space"] != expected_space:
        raise ValueError("canonical document schema or artifact-space mismatch")
    document_id = record["document_id"]
    payload_hash = record["document_payload_sha256"]
    if not isinstance(document_id, str) or not re.fullmatch(rf"doc-{expected_space}-[0-9a-f]{{64}}", document_id):
        raise ValueError("document ID mismatch")
    if not isinstance(payload_hash, str) or not HEX64.fullmatch(payload_hash):
        raise ValueError("document payload hash malformed")
    if expected_space in {"rgbn", "rgbc"}:
        body = record["body_normalized"]
        if (
            record["document_payload_schema"] != "rgb_evidence_body_v1" or not isinstance(body, str) or not body
            or record["sentences_normalized"] is not None or record["title_normalized"] is not None
            or record["title_presence"] != "absent_by_schema" or record["title_text_sha256"] is not None
        ):
            raise ValueError("RGB canonical document schema mismatch")
        payload = {"body": body, "payload_schema": "rgb_evidence_body_v1"}
        body_hash = _text_sha256(body)
    else:
        title = record["title_normalized"]
        sentences = record["sentences_normalized"]
        if (
            record["document_payload_schema"] != "hotpotqa_article_v1" or record["body_normalized"] is not None
            or not isinstance(title, str) or not title or record["title_presence"] != "present_nonempty"
            or not isinstance(sentences, list) or not sentences or any(not isinstance(item, str) for item in sentences)
        ):
            raise ValueError("HotpotQA canonical document schema mismatch")
        payload = {"payload_schema": "hotpotqa_article_v1", "sentences": sentences, "title": title}
        body_hash = hashlib.sha256(canonical_json_bytes({"payload_schema": "hotpotqa_sentence_array_v1", "sentences": sentences})).hexdigest()
        if record["title_text_sha256"] != _text_sha256(title):
            raise ValueError("HotpotQA title field hash mismatch")
    if record["body_text_sha256"] != body_hash:
        raise ValueError("body field hash mismatch")
    recomputed = payload_sha256(payload)
    if recomputed != payload_hash or document_id != f"doc-{expected_space}-{recomputed}":
        raise ValueError("document payload/hash/ID mismatch")
    return record


def validate_lineage(record: dict[str, Any], expected_space: str, document_id: str) -> str:
    required = {"artifact_space", "canonical_parent_source_id", "document_id", "document_lineage_sha256", "parent_source_count", "parent_source_ids"}
    if not isinstance(record, dict) or not required.issubset(record):
        raise ValueError("document lineage schema mismatch")
    parents = record["parent_source_ids"]
    canonical = record["canonical_parent_source_id"]
    lineage_hash = record["document_lineage_sha256"]
    if (
        record["artifact_space"] != expected_space or record["document_id"] != document_id
        or not isinstance(parents, list) or not parents
        or any(not isinstance(item, str) or not SOURCE_ID.fullmatch(item) or not item.startswith(f"src-{expected_space}-") for item in parents)
        or parents != sorted(parents) or len(parents) != len(set(parents))
        or type(record["parent_source_count"]) is not int or record["parent_source_count"] != len(parents)
        or canonical not in parents or not isinstance(lineage_hash, str) or not HEX64.fullmatch(lineage_hash)
    ):
        raise ValueError("document lineage reconciliation mismatch")
    frozen = {
        "artifact_space": expected_space, "canonical_parent_source_id": canonical,
        "document_id": document_id, "identifier_schema": "cp0_06a_06_v1", "parent_source_ids": parents,
    }
    if hashlib.sha256(canonical_json_bytes(frozen)).hexdigest() != lineage_hash:
        raise ValueError("document lineage hash mismatch")
    return lineage_hash


def _original_ordinals(units: list[PackUnit]) -> list[int]:
    result: list[int] = []
    for unit in units:
        ordinal = unit.sentence_item_ordinal
        if ordinal is None:
            raise RuntimeError("HotpotQA unit lost original sentence ordinal")
        if not result or result[-1] != ordinal:
            result.append(ordinal)
    return result


def materialize_hotpotqa_compatible(document: dict[str, Any], lineage_hash: str, tokenizer: Any) -> dict[str, object]:
    validate_document(document, "hqan")
    sentences = document["sentences_normalized"]
    empty_ordinals = empty_sentence_ordinals(sentences)
    if len(empty_ordinals) == len(sentences):
        raise RuntimeError(f"{ALL_SENTENCES_EMPTY_CODE}:{document['document_id']}")
    units = [
        PackUnit(sentence, ordinal, None, 0, len(sentence), 0, len(sentence.encode("utf-8")), sentence_item_ordinal=ordinal)
        for ordinal, sentence in enumerate(sentences) if sentence != ""
    ]
    title = document["title_normalized"]

    def payload_for(group_units: list[PackUnit]) -> dict[str, object]:
        return {"body": _hotpot_body(group_units), "payload_schema": "hotpotqa_passage_v1", "title": title}

    bounded: list[PackUnit] = []
    for unit in units:
        count_one = lambda candidate: _token_count(tokenizer, render_payload({"body": candidate, "payload_schema": "hotpotqa_passage_v1", "title": title}))
        if count_one(unit.text) > HARD_MAX:
            bounded.extend(split_oversized_unit(unit, count_one, HARD_MAX, _offset_ends(tokenizer, unit.text)))
        else:
            bounded.append(unit)
    groups = pack_units(bounded, lambda group_units: _token_count(tokenizer, render_payload(payload_for(group_units))))
    passages = []
    for ordinal, group in enumerate(groups):
        payload = payload_for(group.units)
        payload_hash = payload_sha256(payload)
        identity = build_production_identity("hqan", document["document_id"], ordinal, payload_hash)
        passages.append({
            "artifact_space": "hqan",
            "body_source_spans": [{"end_byte": unit.end_byte, "sentence_item_ordinal": unit.sentence_item_ordinal, "start_byte": unit.start_byte} for unit in group.units],
            "crossed_paragraph_boundary": group.crossed_paragraph_boundary,
            "document_id": document["document_id"],
            "document_lineage_sha256": lineage_hash,
            "embedding_input_text": render_payload(payload),
            "embedding_token_count": group.token_count,
            "original_sentence_ordinals": _original_ordinals(group.units),
            "oversized_sentence_split": any(unit.oversized_sentence_split for unit in group.units),
            "passage_id": build_production_passage_id(identity),
            "passage_identity": identity,
            "passage_ordinal": ordinal,
            "passage_payload_sha256": payload_hash,
            "payload": payload,
            "rebalanced_from_initial_packing": group.rebalanced_from_initial_packing,
            "short_tail_action": group.short_tail_action,
            "short_tail_retained": group.short_tail_retained,
        })
    if not passages:
        raise RuntimeError(f"{ALL_SENTENCES_EMPTY_CODE}:{document['document_id']}")
    return {"empty_sentence_ordinals": empty_ordinals, "passages": passages, "structural_whitespace": []}


def materialize_document(document: dict[str, Any], lineage_hash: str, tokenizer: Any, segmenter: Any | None) -> dict[str, object]:
    space = str(document["artifact_space"])
    validate_document(document, space)
    if not HEX64.fullmatch(lineage_hash):
        raise ValueError("invalid document lineage hash")
    if space == "hqan":
        return materialize_hotpotqa_compatible(document, lineage_hash, tokenizer)
    if segmenter is None:
        raise ValueError("RGB segmenter required")
    surrogate = "doc-testx-" + hashlib.sha256(document["document_id"].encode("ascii")).hexdigest()
    result = materialize_rgb_synthetic(document["body_normalized"], surrogate, lineage_hash, POLICY_ID, tokenizer, segmenter)
    output = []
    for ordinal, interim in enumerate(result["passages"]):
        payload_hash = payload_sha256(interim["payload"])
        identity = build_production_identity(space, document["document_id"], ordinal, payload_hash)
        record = {key: value for key, value in interim.items() if key not in {"artifact_space", "document_id", "passage_id", "passage_identity", "passage_ordinal", "passage_payload_sha256"}}
        record.update({
            "artifact_space": space, "document_id": document["document_id"],
            "document_lineage_sha256": lineage_hash, "passage_id": build_production_passage_id(identity),
            "passage_identity": identity, "passage_ordinal": ordinal, "passage_payload_sha256": payload_hash,
        })
        output.append(record)
    return {"empty_sentence_ordinals": [], "passages": output, "structural_whitespace": result["structural_whitespace"]}
