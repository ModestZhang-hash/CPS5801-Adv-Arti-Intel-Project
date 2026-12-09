from __future__ import annotations

import re
from typing import Any

from edit_provenance import compute_changed_spans, validate_edit_provenance


GENERIC_ASSERTION_PATTERNS = (
    re.compile(r"controlled\s+evidence\s+claim", re.IGNORECASE),
    re.compile(r"(?:the|correct)\s+answer\s+is\b", re.IGNORECASE),
)


def _introduced_text(original_text: str, final_text: str) -> str:
    return " ".join(span["new_text"] for span in compute_changed_spans(original_text, final_text) if span["new_text"])


def _has_constructor_repetition(original_text: str, final_text: str) -> bool:
    introduced = _introduced_text(original_text, final_text)
    sentences = [part.strip() for part in re.split(r"(?<=[.!?])\s+|\n+", introduced) if len(part.strip()) >= 16]
    normalized = [re.sub(r"\s+", " ", part).casefold() for part in sentences]
    return any(normalized.count(sentence) > 1 for sentence in set(normalized))


def validate_passage_anti_padding(
    original_text: str,
    final_text: str,
    provenance_records: list[dict[str, Any]],
) -> dict[str, Any]:
    violations: list[str] = []
    if original_text == final_text:
        if provenance_records:
            violations.append("SPURIOUS_PROVENANCE_FOR_UNCHANGED_TEXT")
    else:
        introduced = _introduced_text(original_text, final_text)
        if not provenance_records:
            violations.append("UNAUTHORIZED_INTRODUCED_SPAN")
        else:
            if len(provenance_records) != 1:
                violations.append("NON_UNIQUE_EDIT_PROVENANCE")
            for record in provenance_records:
                if not validate_edit_provenance(original_text, final_text, record)["pass"]:
                    violations.append("INVALID_EDIT_PROVENANCE")
        if any(pattern.search(introduced) for pattern in GENERIC_ASSERTION_PATTERNS):
            violations.append("CONSTRUCTOR_GENERIC_ANSWER_ASSERTION")
        if _has_constructor_repetition(original_text, final_text):
            violations.append("CONSTRUCTOR_INTRODUCED_REPETITION")
        for record in provenance_records:
            if record.get("edit_type") in {"TOKEN_PADDING", "FILLER_INSERTION", "SUPPLEMENT_REPETITION"}:
                violations.append("PROHIBITED_TOKEN_INFLATION_EDIT")
    violations = list(dict.fromkeys(violations))
    return {
        "pass": not violations,
        "status": "ANTI_PADDING_VALIDATION_PASS" if not violations else "ANTI_PADDING_VALIDATION_FAIL",
        "violations": violations,
        "source_byte_count": len(original_text.encode("utf-8")),
        "final_byte_count": len(final_text.encode("utf-8")),
    }
