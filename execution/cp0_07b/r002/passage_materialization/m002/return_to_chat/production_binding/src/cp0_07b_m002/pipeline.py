from __future__ import annotations

import hashlib
import math

from cp0_07b.serialization import canonical_json_bytes


class StreamArrayHash:
    def __init__(self) -> None:
        self._hash = hashlib.sha256()
        self._hash.update(b"[")
        self._count = 0
        self._finished = False

    def add(self, value: object) -> None:
        if self._finished:
            raise RuntimeError("stream array hash already finished")
        if self._count:
            self._hash.update(b",")
        self._hash.update(canonical_json_bytes(value))
        self._count += 1

    def finish(self) -> str:
        if not self._finished:
            self._hash.update(b"]")
            self._finished = True
        return self._hash.hexdigest()


class TokenStats:
    def __init__(self) -> None:
        self.histogram = [0] * 193
        self.count = 0
        self.total = 0

    def add(self, value: int) -> None:
        if type(value) is not int or not 1 <= value <= 192:
            raise RuntimeError("BLOCKED_HARD_MAXIMUM_VIOLATION")
        self.histogram[value] += 1
        self.count += 1
        self.total += value

    def _at(self, one_based_rank: int) -> int:
        seen = 0
        for value, frequency in enumerate(self.histogram):
            seen += frequency
            if seen >= one_based_rank:
                return value
        raise RuntimeError("token histogram rank is unavailable")

    def result(self) -> dict[str, object]:
        if not self.count:
            raise RuntimeError("cannot summarize zero passages")
        if self.count % 2:
            median: int | float = self._at((self.count + 1) // 2)
        else:
            median = (self._at(self.count // 2) + self._at(self.count // 2 + 1)) / 2
        return {
            "maximum_token_count": self._at(self.count),
            "mean_token_count": round(self.total / self.count, 6),
            "median_token_count": median,
            "minimum_token_count": self._at(1),
            "p95_token_count": self._at(math.ceil(0.95 * self.count)),
            "passage_count": self.count,
        }


def verify_hqan_source(sentences: list[str], passages: list[dict[str, object]]) -> None:
    expected_ordinals = [index for index, sentence in enumerate(sentences) if sentence != ""]
    reconstructed = {index: bytearray() for index in expected_ordinals}
    seen_ordinals: list[int] = []
    for passage in passages:
        span_ordinals: list[int] = []
        for span in passage["body_source_spans"]:
            ordinal = span["sentence_item_ordinal"]
            if ordinal not in reconstructed:
                raise RuntimeError("BLOCKED_SOURCE_PRESERVATION_FAILURE")
            source = sentences[ordinal].encode("utf-8")
            start, end = span["start_byte"], span["end_byte"]
            if type(start) is not int or type(end) is not int or not 0 <= start < end <= len(source):
                raise RuntimeError("BLOCKED_SOURCE_PRESERVATION_FAILURE")
            reconstructed[ordinal].extend(source[start:end])
            if not span_ordinals or span_ordinals[-1] != ordinal:
                span_ordinals.append(ordinal)
            if not seen_ordinals or seen_ordinals[-1] != ordinal:
                seen_ordinals.append(ordinal)
        if passage["original_sentence_ordinals"] != span_ordinals:
            raise RuntimeError("BLOCKED_SOURCE_PRESERVATION_FAILURE")
    if seen_ordinals != expected_ordinals:
        raise RuntimeError("BLOCKED_SOURCE_PRESERVATION_FAILURE")
    if any(bytes(reconstructed[index]) != sentences[index].encode("utf-8") for index in expected_ordinals):
        raise RuntimeError("BLOCKED_SOURCE_PRESERVATION_FAILURE")


def verify_rgb_source(text: str, passages: list[dict[str, object]], structural: list[dict[str, object]]) -> None:
    source = text.encode("utf-8")
    intervals: list[tuple[int, int, bytes]] = []
    for passage in passages:
        spans = passage["body_source_spans"]
        if not spans:
            raise RuntimeError("BLOCKED_SOURCE_PRESERVATION_FAILURE")
        start, end = spans[0]["start_byte"], spans[-1]["end_byte"]
        payload = passage["payload"]["body"].encode("utf-8")
        if source[start:end] != payload:
            raise RuntimeError("BLOCKED_SOURCE_PRESERVATION_FAILURE")
        intervals.append((start, end, payload))
    for item in structural:
        start, end = item["start_byte"], item["end_byte"]
        payload = item["text"].encode("utf-8")
        if source[start:end] != payload or not item["text"].isspace():
            raise RuntimeError("BLOCKED_SOURCE_PRESERVATION_FAILURE")
        intervals.append((start, end, payload))
    cursor = 0
    for start, end, payload in sorted(intervals):
        if start != cursor or end <= start or source[start:end] != payload:
            raise RuntimeError("BLOCKED_SOURCE_PRESERVATION_FAILURE")
        cursor = end
    if cursor != len(source):
        raise RuntimeError("BLOCKED_SOURCE_PRESERVATION_FAILURE")
