from __future__ import annotations

from typing import Callable

from .chunking import HARD_MAX, PackUnit, pack_units, render_payload, split_oversized_unit
from .identity import build_passage_id, build_passage_identity, payload_sha256
from .segmentation import adapt_hotpotqa, segment_rgb


def _token_count(tokenizer, text: str) -> int:
    return len(tokenizer(text, add_special_tokens=True, truncation=False, padding=False, return_attention_mask=False, return_token_type_ids=False)["input_ids"])


def _offset_ends(tokenizer, text: str) -> list[int]:
    encoded = tokenizer(text, add_special_tokens=False, truncation=False, padding=False, return_offsets_mapping=True)
    return [int(end) for start, end in encoded["offset_mapping"] if int(end) > int(start)]


def _hotpot_body(units: list[PackUnit]) -> str:
    pieces: list[str] = []
    prior_ordinal = None
    for unit in units:
        if pieces and unit.source_ordinal != prior_ordinal:
            pieces.append(" ")
        pieces.append(unit.text)
        prior_ordinal = unit.source_ordinal
    return "".join(pieces)


def _finalize(groups, payload_for: Callable[[list[PackUnit]], dict[str, object]], document_id: str, lineage_sha: str, policy_id: str) -> list[dict[str, object]]:
    passages = []
    for ordinal, group in enumerate(groups):
        payload = payload_for(group.units)
        p_hash = payload_sha256(payload)
        identity = build_passage_identity("testx", policy_id, document_id, ordinal, p_hash)
        visible = render_payload(payload)
        passages.append({
            "artifact_space": "testx",
            "body_source_spans": [{"end_byte": unit.end_byte, "sentence_item_ordinal": unit.sentence_item_ordinal, "start_byte": unit.start_byte} for unit in group.units],
            "crossed_paragraph_boundary": group.crossed_paragraph_boundary,
            "document_id": document_id,
            "document_lineage_sha256": lineage_sha,
            "embedding_input_text": visible,
            "embedding_token_count": group.token_count,
            "oversized_sentence_split": any(unit.oversized_sentence_split for unit in group.units),
            "passage_id": build_passage_id(identity),
            "passage_identity": identity,
            "passage_ordinal": ordinal,
            "passage_payload_sha256": p_hash,
            "payload": payload,
            "rebalanced_from_initial_packing": group.rebalanced_from_initial_packing,
            "short_tail_action": group.short_tail_action,
            "short_tail_retained": group.short_tail_retained,
        })
    return passages


def materialize_rgb_synthetic(text: str, document_id: str, lineage_sha: str, policy_id: str, tokenizer, segmenter) -> dict[str, object]:
    units, _ = segment_rgb(text, segmenter)
    bounded: list[PackUnit] = []
    for unit in units:
        count_one = lambda candidate: _token_count(tokenizer, candidate)
        if count_one(unit.text) > HARD_MAX:
            bounded.extend(split_oversized_unit(unit, count_one, HARD_MAX, _offset_ends(tokenizer, unit.text)))
        else:
            bounded.append(unit)

    def payload_for(group_units: list[PackUnit]) -> dict[str, object]:
        return {"body": text[group_units[0].start_char:group_units[-1].end_char], "payload_schema": "rgb_passage_v1"}

    groups = pack_units(bounded, lambda group_units: _token_count(tokenizer, render_payload(payload_for(group_units))), paragraph_preferred=True)
    passages = _finalize(groups, payload_for, document_id, lineage_sha, policy_id)
    spans = sorted((item["body_source_spans"][0]["start_byte"], item["body_source_spans"][-1]["end_byte"]) for item in passages)
    encoded = text.encode("utf-8")
    structural = []
    cursor = 0
    for start, end in spans:
        if cursor < start:
            gap = encoded[cursor:start].decode("utf-8")
            if not gap.isspace():
                raise RuntimeError("non-whitespace RGB source gap")
            structural.append({"end_byte": start, "start_byte": cursor, "text": gap})
        cursor = end
    if cursor < len(encoded):
        gap = encoded[cursor:].decode("utf-8")
        if not gap.isspace():
            raise RuntimeError("non-whitespace RGB source gap")
        structural.append({"end_byte": len(encoded), "start_byte": cursor, "text": gap})
    return {"passages": passages, "structural_whitespace": structural}


def materialize_hotpotqa_synthetic(title: str, sentences: list[str], document_id: str, lineage_sha: str, policy_id: str, tokenizer) -> dict[str, object]:
    if not isinstance(title, str) or not title:
        raise ValueError("title_normalized must be nonempty string")
    units = adapt_hotpotqa(sentences)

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
    return {"passages": _finalize(groups, payload_for, document_id, lineage_sha, policy_id), "structural_whitespace": []}
