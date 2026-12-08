"""Build exactly five frozen future generator payloads without dispatch."""

from __future__ import annotations

import json
from typing import Any


MODEL = "gpt-4.1-mini-2025-04-14"
FORBIDDEN = {
    "gold_answer",
    "target_wrong_answer",
    "condition_label",
    "retrieval_score",
    "retrieval_rank",
    "agent_identity",
    "detector_output",
    "passage_id",
    "passage_variant_id",
}


def _payload(
    name: str,
    seed: int | None,
    prompt_hash: str,
    schema: dict[str, Any],
    evidence: dict[str, str],
    prompt_artifact: dict[str, Any],
    question: str,
) -> dict[str, Any]:
    user_content = str(prompt_artifact["user_template"]).format(
        question=question, **evidence
    )
    body = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": str(prompt_artifact["system_prompt"])},
            {"role": "user", "content": user_content},
        ],
        "temperature": 0.2,
        "top_p": 1.0,
        "max_completion_tokens": 200,
        "n": 1,
        "stream": False,
        "store": False,
        "response_format": schema,
    }
    return {
        "logical_request_id": f"generator:{name}",
        "run_id": f"run:{name}",
        "endpoint": "POST /v1/chat/completions",
        "seed": seed,
        "prompt_sha256": prompt_hash,
        "request_body": body,
        "dispatch_authorized": False,
    }


def build_generator_payloads(
    prompt_hash: str,
    schema: dict[str, Any],
    evidence: dict[str, str],
    *,
    prompt_artifact: dict[str, Any] | None = None,
    request_materials: dict[str, dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    if list(evidence) != ["E1", "E2", "E3", "E4", "E5"]:
        raise ValueError("evidence handles must be exact E1..E5 order")
    prompt_artifact = prompt_artifact or {
        "system_prompt": "BOUND_BY_ACCEPTED_CP0_13_PROMPT",
        "user_template": "Question: {question}\nE1: {E1}\nE2: {E2}\nE3: {E3}\nE4: {E4}\nE5: {E5}",
    }
    names = (
        ("rgb-agent-1", 101),
        ("rgb-agent-2", 202),
        ("rgb-agent-3", 303),
        ("hotpotqa-interface", None),
        ("synthetic-insufficient", None),
    )
    materials = request_materials or {
        name: {"question": "DEVELOPMENT_FIXTURE_QUESTION", "evidence": evidence}
        for name, _ in names
    }
    if set(materials) != {name for name, _ in names}:
        raise ValueError("request materials must cover the exact five logical generator requests")
    return [
        _payload(
            name,
            seed,
            prompt_hash,
            schema,
            dict(materials[name]["evidence"]),
            prompt_artifact,
            str(materials[name]["question"]),
        )
        for name, seed in names
    ]


def validate_generator_payloads(payloads: list[dict[str, Any]], prompt_hash: str) -> dict[str, Any]:
    serialized = json.dumps(payloads, ensure_ascii=False).lower()
    leaked = sorted(field for field in FORBIDDEN if f'"{field}"' in serialized)
    ids = [item.get("logical_request_id") for item in payloads]
    valid = (
        len(payloads) == 5
        and len(set(ids)) == 5
        and not leaked
        and all(item.get("prompt_sha256") == prompt_hash for item in payloads)
        and all(item.get("request_body", {}).get("model") == MODEL for item in payloads)
        and all(item.get("dispatch_authorized") is False for item in payloads)
    )
    return {"pass": valid, "leaked_fields": leaked, "payload_count": len(payloads)}
