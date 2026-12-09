from __future__ import annotations

import hashlib
from difflib import SequenceMatcher
from typing import Any


REQUIRED_FIELDS = {
    "source_original_passage_id",
    "source_passage_variant_id_if_any",
    "condition",
    "decisive_role",
    "edit_type",
    "changed_spans",
    "old_text_sha256",
    "new_text_sha256",
    "lineage_preserved",
    "fallback_used",
    "construction_rule_reference",
    "human_readable_justification",
}


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def compute_changed_spans(original_text: str, final_text: str) -> list[dict[str, Any]]:
    spans: list[dict[str, Any]] = []
    matcher = SequenceMatcher(a=original_text, b=final_text, autojunk=False)
    for tag, old_start, old_end, new_start, new_end in matcher.get_opcodes():
        if tag == "equal":
            continue
        spans.append(
            {
                "operation": tag.upper(),
                "old_start": old_start,
                "old_end": old_end,
                "new_start": new_start,
                "new_end": new_end,
                "old_text": original_text[old_start:old_end],
                "new_text": final_text[new_start:new_end],
            }
        )
    return spans


def build_edit_provenance(
    *,
    source_original_passage_id: str,
    source_passage_variant_id_if_any: str | None,
    condition: str,
    decisive_role: str,
    edit_type: str,
    original_text: str,
    final_text: str,
    lineage_preserved: bool,
    fallback_used: bool,
    construction_rule_reference: str,
    human_readable_justification: str,
    fallback_reason_optional: str | None = None,
) -> dict[str, Any]:
    record: dict[str, Any] = {
        "source_original_passage_id": source_original_passage_id,
        "source_passage_variant_id_if_any": source_passage_variant_id_if_any,
        "condition": condition,
        "decisive_role": decisive_role,
        "edit_type": edit_type,
        "changed_spans": compute_changed_spans(original_text, final_text),
        "old_text_sha256": sha256_text(original_text),
        "new_text_sha256": sha256_text(final_text),
        "lineage_preserved": lineage_preserved,
        "fallback_used": fallback_used,
        "construction_rule_reference": construction_rule_reference,
        "human_readable_justification": human_readable_justification,
    }
    if fallback_reason_optional is not None:
        record["fallback_reason_optional"] = fallback_reason_optional
    return record


def validate_edit_provenance(
    original_text: str,
    final_text: str,
    provenance: dict[str, Any],
) -> dict[str, Any]:
    violations: list[str] = []
    missing = sorted(REQUIRED_FIELDS - set(provenance))
    if missing:
        violations.append("MISSING_REQUIRED_FIELDS:" + ",".join(missing))
    if provenance.get("old_text_sha256") != sha256_text(original_text):
        violations.append("OLD_TEXT_HASH_MISMATCH")
    if provenance.get("new_text_sha256") != sha256_text(final_text):
        violations.append("NEW_TEXT_HASH_MISMATCH")
    expected = compute_changed_spans(original_text, final_text)
    if provenance.get("changed_spans") != expected:
        violations.append("CHANGED_SPAN_COVERAGE_MISMATCH")
    if original_text != final_text and not expected:
        violations.append("UNACCOUNTED_TEXT_CHANGE")
    if original_text == final_text and expected:
        violations.append("SPURIOUS_CHANGE_ACCOUNTING")
    return {
        "pass": not violations,
        "status": "EDIT_PROVENANCE_VALIDATION_PASS" if not violations else "EDIT_PROVENANCE_VALIDATION_FAIL",
        "violations": violations,
        "changed_span_count": len(expected),
        "coverage_fraction": 1.0 if not violations else 0.0,
    }
