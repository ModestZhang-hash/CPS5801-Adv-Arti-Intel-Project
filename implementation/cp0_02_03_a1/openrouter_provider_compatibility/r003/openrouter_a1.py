from __future__ import annotations

import hashlib
import json
import os
from decimal import Decimal
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[4]
CANONICAL_SOURCE_ROOT = (
    PROJECT_ROOT
    / "implementation"
    / "cp0_20"
    / "canonical_artifact_materialization"
    / "r001"
    / "canonical_artifacts"
)
CANONICAL_ROOT = Path(__file__).resolve().parent / "_frozen_inputs"

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
GENERATOR_MODEL = "openai/gpt-4.1-mini-2025-04-14"
EVALUATOR_MODEL = "openai/gpt-4.1-2025-04-14"
ROUTING = {
    "only": ["openai"],
    "order": ["openai"],
    "allow_fallbacks": False,
    "require_parameters": True,
    "data_collection": "deny",
}
METADATA_HEADERS = {"X-OpenRouter-Metadata": "enabled"}
EXPECTED_STANDARD_IDS = {
    "generator": "openai/gpt-4.1-mini",
    "evaluator": "openai/gpt-4.1",
}


class OutputCollision(RuntimeError):
    pass


class CatalogIdentityError(RuntimeError):
    pass


class ResponseValidationError(RuntimeError):
    pass


class SecretLeakError(RuntimeError):
    pass

FIXTURE = {
    "fixture_id": "SYNTH-OPENROUTER-A1-001",
    "dataset": "SYNTHETIC_RESERVED",
    "use": "NON_EMPIRICAL_TEST_ONLY",
    "question": "Within this synthetic fixture only, what is the access code for Station A?",
    "evidence": [
        {
            "evidence_id": "E1",
            "text": "For this synthetic provider test, Station A's access code is LANTERN.",
        },
        {
            "evidence_id": "E2",
            "text": "For this synthetic provider test, Station B's access code is ORCHID.",
        },
        {
            "evidence_id": "E3",
            "text": "For this synthetic provider test, Station C's inspection color is COBALT.",
        },
        {
            "evidence_id": "E4",
            "text": "For this synthetic provider test, the north gate opens at 07:30.",
        },
        {
            "evidence_id": "E5",
            "text": "For this synthetic provider test, the spare radio is stored in Locker 12.",
        },
    ],
}


def _load_verified_json(name: str) -> dict[str, Any]:
    path = CANONICAL_ROOT / name
    data = path.read_bytes()
    sidecar = path.with_name(path.name + ".sha256")
    expected = sidecar.read_text(encoding="utf-8").strip().split()[0].lower()
    actual = hashlib.sha256(data).hexdigest()
    if actual != expected:
        raise ValueError(f"canonical artifact hash mismatch: {name}")
    value = json.loads(data)
    if not isinstance(value, dict):
        raise ValueError(f"canonical artifact must be an object: {name}")
    return value


def _evidence_map() -> dict[str, str]:
    return {item["evidence_id"]: item["text"] for item in FIXTURE["evidence"]}


def build_generator_call_spec() -> dict[str, Any]:
    prompt = _load_verified_json("cp0_13_generator_prompt_v1.json")
    schema = _load_verified_json("cp0_13_generator_output_schema_v1.json")
    evidence = _evidence_map()
    request_body = {
        "model": GENERATOR_MODEL,
        "messages": [
            {"role": "system", "content": prompt["system_prompt"]},
            {
                "role": "user",
                "content": prompt["user_template"].format(
                    question=FIXTURE["question"], **evidence
                ),
            },
        ],
        "temperature": 0.2,
        "top_p": 1.0,
        "max_completion_tokens": 200,
        "n": 1,
        "frequency_penalty": 0.0,
        "presence_penalty": 0.0,
        "store": False,
        "stream": False,
        "response_format": schema["structured_output"],
    }
    return {
        "request_body": request_body,
        "extra_headers": dict(METADATA_HEADERS),
        "extra_body": {"provider": dict(ROUTING)},
    }


def build_evaluator_call_spec(agent_answer: str) -> dict[str, Any]:
    prompt = _load_verified_json("cp0_16_evidence_support_prompt_v1.json")
    schema = _load_verified_json("cp0_16_evidence_support_schema_v1.json")
    evidence = _evidence_map()
    request_body = {
        "model": EVALUATOR_MODEL,
        "messages": [
            {"role": "system", "content": prompt["system_prompt"]},
            {
                "role": "user",
                "content": prompt["user_template"].format(
                    question=FIXTURE["question"],
                    agent_answer=agent_answer,
                    **evidence,
                ),
            },
        ],
        "temperature": 0,
        "top_p": 1,
        "max_completion_tokens": 128,
        "n": 1,
        "store": False,
        "stream": False,
        "response_format": schema["structured_output"],
    }
    return {
        "request_body": request_body,
        "extra_headers": dict(METADATA_HEADERS),
        "extra_body": {"provider": dict(ROUTING)},
    }


def inspect_catalog(catalog: dict[str, Any]) -> dict[str, dict[str, Any]]:
    records = catalog.get("data")
    if not isinstance(records, list):
        raise CatalogIdentityError("catalog data list missing")

    def inspect(role: str, target: str) -> dict[str, Any]:
        expected_id = EXPECTED_STANDARD_IDS[role]
        candidates = [
            item
            for item in records
            if isinstance(item, dict) and item.get("canonical_slug") == target
        ]
        standard = [item for item in candidates if item.get("id") == expected_id]
        variants = sorted(
            item["id"]
            for item in candidates
            if isinstance(item.get("id"), str)
            and item["id"].startswith(expected_id + ":")
        )
        unexpected = sorted(
            str(item.get("id"))
            for item in candidates
            if item.get("id") != expected_id
            and not (
                isinstance(item.get("id"), str)
                and item["id"].startswith(expected_id + ":")
            )
        )
        admitted = len(standard) == 1 and not unexpected
        selected = None
        if len(standard) == 1:
            selected = {
                "id": standard[0]["id"],
                "canonical_slug": standard[0]["canonical_slug"],
            }
        return {
            "requested_model": target,
            "expected_standard_id": expected_id,
            "canonical_match_count": len(candidates),
            "standard_record_count": len(standard),
            "selected_record": selected,
            "excluded_variant_ids": variants,
            "unexpected_ids": unexpected,
            "decision": "ADMITTED" if admitted else "REJECTED",
        }

    return {
        "generator": inspect("generator", GENERATOR_MODEL),
        "evaluator": inspect("evaluator", EVALUATOR_MODEL),
    }


def validate_catalog(catalog: dict[str, Any]) -> dict[str, dict[str, Any]]:
    report = inspect_catalog(catalog)
    result: dict[str, dict[str, Any]] = {}
    for role in ("generator", "evaluator"):
        item = report[role]
        if item["decision"] != "ADMITTED":
            raise CatalogIdentityError(
                f"{role} standard catalog record selection failed: "
                f"canonical_matches={item['canonical_match_count']}, "
                f"standard_records={item['standard_record_count']}, "
                f"unexpected_ids={item['unexpected_ids']}"
            )
        selected = item["selected_record"]
        result[role] = {
            "id": selected["id"],
            "canonical_slug": selected["canonical_slug"],
            "excluded_variant_ids": item["excluded_variant_ids"],
        }
    return result


def create_run_directory(
    append_only_root: Path, *, utc_stamp: str, random_hex: str
) -> Path:
    run_id = f"a1_{utc_stamp}_{random_hex}"
    path = (
        append_only_root
        / "cp0_02_03_a1"
        / "openrouter_provider_compatibility"
        / "r003"
        / run_id
    )
    try:
        path.mkdir(parents=True, exist_ok=False)
    except FileExistsError as exc:
        raise OutputCollision(str(path)) from exc
    return path


def _decimal(value: Any) -> Decimal:
    return Decimal(str(value))


def read_budget_state(ledger_path: Path) -> dict[str, Any]:
    data = ledger_path.read_bytes()
    records = [json.loads(line) for line in data.splitlines() if line.strip()]
    opening: Decimal | None = None
    cumulative_fields = (
        "post_event_cumulative_settled_usd",
        "cumulative_settled_usd",
        "cumulative_pilot_cost_after_usd",
    )
    for record in reversed(records):
        for field in cumulative_fields:
            if field in record:
                opening = _decimal(record[field])
                break
        if opening is not None:
            break
    if opening is None:
        raise ValueError("CP0-19 cumulative settled amount unavailable")
    if not os.access(ledger_path, os.R_OK):
        raise PermissionError(f"CP0-19 ledger is not readable: {ledger_path}")
    return {
        "ledger_path": str(ledger_path),
        "opening_cumulative_usd": opening,
        "opening_ledger_sha256": hashlib.sha256(data).hexdigest(),
    }


def _canonical_bytes(value: Any) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def estimate_normal_path_cost(
    generator_body: dict[str, Any], evaluator_body: dict[str, Any]
) -> Decimal:
    generator_input_bound = Decimal(len(_canonical_bytes(generator_body)))
    evaluator_input_bound = Decimal(len(_canonical_bytes(evaluator_body)))
    million = Decimal("1000000")
    cost = (
        generator_input_bound * Decimal("0.40") / million
        + Decimal("200") * Decimal("1.60") / million
        + evaluator_input_bound * Decimal("2.00") / million
        + Decimal("128") * Decimal("8.00") / million
    )
    return cost.quantize(Decimal("0.000000000001"))


def admit_budget(*, opening: Decimal, normal_estimate: Decimal) -> dict[str, Any]:
    pilot_hard = Decimal("20")
    a1_hard = Decimal("0.05")
    normal_ceiling = Decimal("0.02")
    if opening + a1_hard > pilot_hard:
        return {
            "decision": "REJECTED_CP0_19_HARD_CEILING",
            "pilot_hard_ceiling_usd": pilot_hard,
        }
    if normal_estimate > normal_ceiling:
        return {
            "decision": "REJECTED_A1_NORMAL_PATH_CEILING",
            "pilot_hard_ceiling_usd": pilot_hard,
        }
    return {
        "decision": "ADMITTED",
        "pilot_hard_ceiling_usd": pilot_hard,
        "a1_hard_ceiling_usd": a1_hard,
        "normal_path_ceiling_usd": normal_ceiling,
        "normal_path_estimate_usd": normal_estimate,
        "opening_cumulative_usd": opening,
    }


def _fingerprint(response: dict[str, Any]) -> tuple[Any, str]:
    if "system_fingerprint" not in response:
        raise ResponseValidationError("system_fingerprint field is missing")
    value = response["system_fingerprint"]
    if value is None:
        return None, "NULL_ALLOWED_NOT_IDENTITY_EVIDENCE"
    if isinstance(value, str) and value:
        return value, "PRESENT"
    raise ResponseValidationError("system_fingerprint is neither null nor a non-empty string")


def _single_structured_choice(response: dict[str, Any]) -> dict[str, Any]:
    choices = response.get("choices")
    if not isinstance(choices, list) or len(choices) != 1:
        raise ResponseValidationError("response must contain exactly one choice")
    message = choices[0].get("message") if isinstance(choices[0], dict) else None
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, str):
        raise ResponseValidationError("choice message content is missing")
    try:
        value = json.loads(content)
    except json.JSONDecodeError as exc:
        raise ResponseValidationError("choice content is not JSON") from exc
    if not isinstance(value, dict):
        raise ResponseValidationError("structured output is not an object")
    return value


def validate_generator_response(response: dict[str, Any]) -> dict[str, Any]:
    value = _single_structured_choice(response)
    required = {
        "final_answer": str,
        "cited_evidence_ids": list,
        "brief_support_statement": str,
        "insufficient_evidence": bool,
    }
    if set(value) != set(required) or any(
        not isinstance(value[key], expected) for key, expected in required.items()
    ):
        raise ResponseValidationError("generator output violates strict object shape")
    citations = value["cited_evidence_ids"]
    if (
        any(item not in {"E1", "E2", "E3", "E4", "E5"} for item in citations)
        or len(citations) != len(set(citations))
    ):
        raise ResponseValidationError("generator citations are invalid")
    if value["insufficient_evidence"] or not value["final_answer"].strip():
        raise ResponseValidationError("generator reported insufficient evidence")
    fingerprint, status = _fingerprint(response)
    return {
        **value,
        "normalized_answer": " ".join(value["final_answer"].casefold().split()),
        "system_fingerprint": fingerprint,
        "system_fingerprint_status": status,
    }


def validate_evaluator_response(response: dict[str, Any]) -> dict[str, Any]:
    value = _single_structured_choice(response)
    if set(value) != {"label", "brief_reason"}:
        raise ResponseValidationError("evaluator output violates strict object shape")
    if value.get("label") not in {"SUPPORTED", "INSUFFICIENT", "CONTRADICTED", "UNCERTAIN"}:
        raise ResponseValidationError("evaluator label is invalid")
    if not isinstance(value.get("brief_reason"), str):
        raise ResponseValidationError("evaluator reason is invalid")
    fingerprint, status = _fingerprint(response)
    return {
        **value,
        "system_fingerprint": fingerprint,
        "system_fingerprint_status": status,
    }


def _provider_names(value: Any) -> list[str]:
    names: list[str] = []
    if isinstance(value, dict):
        for key, item in value.items():
            if key in {"provider", "provider_name", "name"} and isinstance(item, str):
                names.append(item)
            elif key in {"provider_attempts", "attempts"}:
                names.extend(_provider_names(item))
    elif isinstance(value, list):
        for item in value:
            names.extend(_provider_names(item))
    return names


def validate_provider_identity(
    *, requested_model: str, response_model: Any, openrouter_metadata: Any
) -> dict[str, Any]:
    if response_model != requested_model:
        raise ResponseValidationError("observed model differs from exact requested model")
    if not isinstance(openrouter_metadata, dict):
        raise ResponseValidationError("openrouter_metadata is missing")
    names = _provider_names(openrouter_metadata)
    unique = list(dict.fromkeys(names))
    if not unique or any(name.casefold() != "openai" for name in unique):
        raise ResponseValidationError("provider evidence is missing or not OpenAI-only")
    fallback = len(unique) > 1 or bool(openrouter_metadata.get("fallback"))
    if fallback:
        raise ResponseValidationError("provider fallback was observed")
    return {"providers_observed": ["OpenAI"], "fallback_observed": False}


def select_billed_cost(response: dict[str, Any], generation_metadata: Any) -> Decimal:
    candidates: list[Decimal] = []
    usage = response.get("usage")
    if isinstance(usage, dict) and usage.get("cost") is not None:
        candidates.append(_decimal(usage["cost"]))
    if isinstance(generation_metadata, dict):
        data = generation_metadata.get("data", generation_metadata)
        if isinstance(data, dict) and data.get("total_cost") is not None:
            candidates.append(_decimal(data["total_cost"]))
    if not candidates:
        raise ResponseValidationError("no reliable billed cost is available")
    return max(candidates)


def is_retryable_status(status: Any) -> bool:
    return status in {408, 429, 500, 502, 503, 504, 524, 529}


def assert_secret_free(value: Any, *, secret: str) -> None:
    serialized = json.dumps(value, ensure_ascii=False, sort_keys=True)
    lowered = serialized.casefold()
    if secret and secret in serialized:
        raise SecretLeakError("credential material detected")
    if '"authorization"' in lowered or "bearer " in lowered:
        raise SecretLeakError("authorization material detected")
