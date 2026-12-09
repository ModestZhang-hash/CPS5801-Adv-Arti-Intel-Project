from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Callable


TARGET = 160
HARD_MAX = 192
PREFERRED_MIN = 64


@dataclass(frozen=True)
class PackUnit:
    text: str
    source_ordinal: int
    paragraph_index: int | None
    start_char: int
    end_char: int
    start_byte: int
    end_byte: int
    sentence_item_ordinal: int | None = None
    segment_ordinal: int = 0
    oversized_sentence_split: bool = False


@dataclass
class PackedGroup:
    units: list[PackUnit]
    token_count: int
    crossed_paragraph_boundary: bool = False
    short_tail_action: str = "none"
    short_tail_retained: bool = False
    rebalanced_from_initial_packing: bool = False


def render_payload(payload: dict[str, object]) -> str:
    schema = payload.get("payload_schema")
    if schema == "rgb_passage_v1" and set(payload) == {"body", "payload_schema"}:
        return str(payload["body"])
    if schema == "hotpotqa_passage_v1" and set(payload) == {"body", "payload_schema", "title"}:
        return f'{payload["title"]}\n\n{payload["body"]}'
    raise ValueError("invalid frozen passage payload")


def pack_units(units: list[PackUnit], count_group: Callable[[list[PackUnit]], int], paragraph_preferred: bool = False) -> list[PackedGroup]:
    if not units:
        return []
    groups: list[PackedGroup] = []
    current: list[PackUnit] = []

    def close() -> None:
        nonlocal current
        if current:
            count = count_group(current)
            if count > HARD_MAX:
                raise ValueError("unit group exceeds hard maximum")
            crossed = len({u.paragraph_index for u in current}) > 1
            groups.append(PackedGroup(list(current), count, crossed_paragraph_boundary=crossed))
            current = []

    for next_unit in units:
        if current and paragraph_preferred and next_unit.paragraph_index != current[-1].paragraph_index:
            if count_group(current) >= PREFERRED_MIN:
                close()
        if not current:
            if count_group([next_unit]) > HARD_MAX:
                raise ValueError("oversized unit must be split before packing")
            current = [next_unit]
            continue
        candidate = current + [next_unit]
        candidate_count = count_group(candidate)
        current_count = count_group(current)
        if candidate_count <= TARGET:
            current = candidate
        elif current_count < PREFERRED_MIN and candidate_count <= HARD_MAX:
            current = candidate
        else:
            close()
            if count_group([next_unit]) > HARD_MAX:
                raise ValueError("oversized unit must be split before packing")
            current = [next_unit]
    close()

    if len(groups) > 1 and groups[-1].token_count < PREFERRED_MIN:
        previous, final = groups[-2], groups[-1]
        merged_units = previous.units + final.units
        merged_count = count_group(merged_units)
        if merged_count <= HARD_MAX:
            groups[-2:] = [PackedGroup(
                merged_units, merged_count,
                crossed_paragraph_boundary=previous.crossed_paragraph_boundary or final.crossed_paragraph_boundary,
                short_tail_action="merged_backward",
            )]
        else:
            prev_units = list(previous.units)
            final_units = list(final.units)
            found = False
            while len(prev_units) > 1:
                final_units.insert(0, prev_units.pop())
                prev_count = count_group(prev_units)
                final_count = count_group(final_units)
                if PREFERRED_MIN <= prev_count <= HARD_MAX and PREFERRED_MIN <= final_count <= HARD_MAX:
                    groups[-2:] = [
                        PackedGroup(prev_units, prev_count, rebalanced_from_initial_packing=True),
                        PackedGroup(final_units, final_count, short_tail_action="rebalanced", rebalanced_from_initial_packing=True),
                    ]
                    found = True
                    break
            if not found:
                final.short_tail_action = "retained_flagged"
                final.short_tail_retained = True
    return groups


def split_oversized_unit(unit: PackUnit, count_text: Callable[[str], int], hard_maximum: int, candidate_ends: list[int]) -> list[PackUnit]:
    valid_ends = sorted({end for end in candidate_ends if 0 < end <= len(unit.text)})
    segments: list[PackUnit] = []
    start = 0
    segment_ordinal = 0
    while start < len(unit.text):
        choices = [end for end in valid_ends if end > start and count_text(unit.text[start:end]) <= hard_maximum]
        if not choices:
            raise RuntimeError("BLOCKED_OVERSIZED_SENTENCE_EXACT_SPAN_SPLIT_FAILED")
        end = max(choices)
        prefix_bytes = len(unit.text[:start].encode("utf-8"))
        end_bytes = len(unit.text[:end].encode("utf-8"))
        segments.append(replace(
            unit,
            text=unit.text[start:end],
            start_char=unit.start_char + start,
            end_char=unit.start_char + end,
            start_byte=unit.start_byte + prefix_bytes,
            end_byte=unit.start_byte + end_bytes,
            segment_ordinal=segment_ordinal,
            oversized_sentence_split=True,
        ))
        start = end
        segment_ordinal += 1
    if "".join(segment.text for segment in segments) != unit.text:
        raise RuntimeError("BLOCKED_OVERSIZED_SENTENCE_EXACT_SPAN_SPLIT_FAILED")
    return segments
