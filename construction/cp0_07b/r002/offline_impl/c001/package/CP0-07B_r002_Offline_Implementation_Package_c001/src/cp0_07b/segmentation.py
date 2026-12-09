from __future__ import annotations

import re

from .chunking import PackUnit


PARAGRAPH_DELIMITER = re.compile(r"\n{2,}")


def char_to_utf8_offsets(text: str) -> list[int]:
    offsets = [0]
    total = 0
    for char in text:
        total += len(char.encode("utf-8"))
        offsets.append(total)
    return offsets


def segment_rgb(text: str, segmenter: object) -> tuple[list[PackUnit], list[tuple[int, int]]]:
    byte_offsets = char_to_utf8_offsets(text)
    boundaries = [0]
    delimiters = list(PARAGRAPH_DELIMITER.finditer(text))
    for delimiter in delimiters:
        boundaries.extend((delimiter.start(), delimiter.end()))
    boundaries.append(len(text))
    paragraphs: list[tuple[int, int]] = []
    units: list[PackUnit] = []
    paragraph_index = 0
    positions = [(0, delimiters[0].start())] if delimiters else [(0, len(text))]
    if delimiters:
        positions = []
        cursor = 0
        for delimiter in delimiters:
            positions.append((cursor, delimiter.start()))
            cursor = delimiter.end()
        positions.append((cursor, len(text)))
    for paragraph_start, paragraph_end in positions:
        if paragraph_start == paragraph_end:
            continue
        paragraph_text = text[paragraph_start:paragraph_end]
        paragraphs.append((paragraph_start, paragraph_end))
        for start, end in segmenter.span_tokenize(paragraph_text, realign_boundaries=True):
            if type(start) is not int or type(end) is not int or not (0 <= start < end <= len(paragraph_text)):
                raise ValueError("invalid sentence span")
            global_start = paragraph_start + start
            global_end = paragraph_start + end
            sentence = text[global_start:global_end]
            if text.encode("utf-8")[byte_offsets[global_start]:byte_offsets[global_end]].decode("utf-8") != sentence:
                raise ValueError("UTF-8 span reconstruction failure")
            units.append(PackUnit(sentence, len(units), paragraph_index, global_start, global_end, byte_offsets[global_start], byte_offsets[global_end]))
        paragraph_index += 1
    return units, paragraphs


def adapt_hotpotqa(sentences: list[str]) -> list[PackUnit]:
    if not isinstance(sentences, list) or any(not isinstance(sentence, str) for sentence in sentences):
        raise ValueError("sentences_normalized must be an ordered array of strings")
    units = []
    for ordinal, sentence in enumerate(sentences):
        if sentence == "":
            raise ValueError("empty HotpotQA sentence is prohibited")
        units.append(PackUnit(sentence, ordinal, None, 0, len(sentence), 0, len(sentence.encode("utf-8")), sentence_item_ordinal=ordinal))
    return units
