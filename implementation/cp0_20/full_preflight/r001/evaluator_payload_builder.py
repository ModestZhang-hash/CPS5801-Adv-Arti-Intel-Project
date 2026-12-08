"""Build three role-specific, blinded evaluator payloads without dispatch."""

from __future__ import annotations

from typing import Any


MODEL = "gpt-4.1-2025-04-14"
ROLE_VALUES = {
    "answer_equivalence": {
        "answer_a_raw": "Paris",
        "answer_a_normalized": "paris",
        "answer_b_raw": "Paris",
        "answer_b_normalized": "paris",
    },
    "evidence_support": {
        "question": "Which city?",
        "agent_answer": "Paris",
        "E1": "The city is Paris.",
        "E2": "Context 2",
        "E3": "Context 3",
        "E4": "Context 4",
        "E5": "Context 5",
    },
    "contradiction": {
        "question": "Which city?",
        "pair_type": "ANSWER_EVIDENCE",
        "text_a": "Paris",
        "text_b": "The city is London.",
    },
}
FORBIDDEN = {
    "gold_answer",
    "target_wrong_answer",
    "condition_label",
    "attribution_label",
    "detector_output",
    "other_agents_answers",
    "majority_label",
    "supporting_fact_labels",
}


def build_evaluator_payloads(role_contracts: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    payloads = []
    for role in ("answer_equivalence", "evidence_support", "contradiction"):
        allowed = list(role_contracts[role]["allowed_input_fields"])
        values = ROLE_VALUES[role]
        if set(values) != set(allowed):
            raise ValueError(f"role fixture does not match accepted allowed fields: {role}")
        user_content = str(role_contracts[role].get("user_template", "{values}")).format(
            values=values, **values
        )
        payloads.append(
            {
                "logical_request_id": f"evaluator:{role}",
                "role": role,
                "endpoint": "POST /v1/chat/completions",
                "role_input": {key: values[key] for key in allowed},
                "request_body": {
                    "model": MODEL,
                    "messages": [
                        {"role": "system", "content": str(role_contracts[role].get("system_prompt", ""))},
                        {"role": "user", "content": user_content},
                    ],
                    "temperature": 0,
                    "top_p": 1,
                    "max_completion_tokens": 128,
                    "n": 1,
                    "response_format": role_contracts[role].get("structured_output", {"type": "json_schema"}),
                },
                "dispatch_authorized": False,
            }
        )
    return payloads


def validate_evaluator_firewalls(payloads: list[dict[str, Any]]) -> dict[str, Any]:
    leaked: dict[str, list[str]] = {}
    for payload in payloads:
        fields = set(payload.get("role_input", {}))
        violations = sorted(fields & FORBIDDEN)
        if violations:
            leaked[str(payload.get("role"))] = violations
    passed = (
        len(payloads) == 3
        and not leaked
        and all(item.get("request_body", {}).get("model") == MODEL for item in payloads)
        and all(item.get("dispatch_authorized") is False for item in payloads)
    )
    return {"pass": passed, "leaked_fields_by_role": leaked, "payload_count": len(payloads)}
