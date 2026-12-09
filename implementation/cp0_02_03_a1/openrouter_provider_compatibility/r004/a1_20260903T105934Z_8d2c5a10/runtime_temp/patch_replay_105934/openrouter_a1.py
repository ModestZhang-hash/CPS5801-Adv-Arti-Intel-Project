from __future__ import annotations

import hashlib
import json
import os
import zipfile
from decimal import Decimal
from pathlib import Path
from typing import Any

from openai import OpenAI


def _find_project_root(path: Path) -> Path:
    for parent in path.resolve().parents:
        if parent.name == "implementation":
            return parent.parent
    raise RuntimeError("project root is not discoverable from adapter path")


PROJECT_ROOT = _find_project_root(Path(__file__))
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
GENERATOR_MODEL = "openai/gpt-4.1-mini"
EVALUATOR_MODEL = "openai/gpt-4.1"
GENERATOR_CANONICAL_SLUG = "openai/gpt-4.1-mini-2025-04-14"
EVALUATOR_CANONICAL_SLUG = "openai/gpt-4.1-2025-04-14"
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
        "max_tokens": 200,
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
        "max_tokens": 128,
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
        all_standard = [
            item
            for item in records
            if isinstance(item, dict) and item.get("id") == expected_id
        ]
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
        admitted = len(all_standard) == 1 and len(standard) == 1 and not unexpected
        selected = None
        if len(standard) == 1:
            selected = {
                "id": standard[0]["id"],
                "canonical_slug": standard[0]["canonical_slug"],
            }
        return {
            "requested_model": expected_id,
            "required_canonical_slug": target,
            "expected_standard_id": expected_id,
            "canonical_match_count": len(candidates),
            "global_standard_record_count": len(all_standard),
            "standard_record_count": len(standard),
            "selected_record": selected,
            "excluded_variant_ids": variants,
            "unexpected_ids": unexpected,
            "decision": "ADMITTED" if admitted else "REJECTED",
        }

    return {
        "generator": inspect("generator", GENERATOR_CANONICAL_SLUG),
        "evaluator": inspect("evaluator", EVALUATOR_CANONICAL_SLUG),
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
                f"global_standard_records={item['global_standard_record_count']}, "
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
        / "r004"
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
            if key in {"provider", "provider_name"} and isinstance(item, str):
                names.append(item)
            elif key in {"provider_attempts", "attempts"}:
                names.extend(_provider_names(item))
    elif isinstance(value, list):
        for item in value:
            names.extend(_provider_names(item))
    return names


def validate_provider_identity(
    *,
    requested_model: str,
    required_canonical_slug: str,
    response_model: Any,
    openrouter_metadata: Any,
) -> dict[str, Any]:
    if response_model not in {requested_model, required_canonical_slug}:
        raise ResponseValidationError("observed model is neither request id nor required canonical slug")
    if not isinstance(openrouter_metadata, dict):
        raise ResponseValidationError("openrouter_metadata is missing")
    requested = openrouter_metadata.get("requested")
    if isinstance(requested, dict):
        requested = requested.get("model") or requested.get("id")
    if requested != requested_model:
        raise ResponseValidationError("openrouter_metadata.requested differs from request model id")
    strategy = openrouter_metadata.get("routing_strategy")
    if strategy is None:
        strategy = openrouter_metadata.get("strategy")
    if strategy is None:
        raise ResponseValidationError("routing strategy evidence is missing")
    if not isinstance(strategy, str) or strategy.casefold() != "direct":
        raise ResponseValidationError("routing strategy is not explicitly direct")

    if "fallback" in openrouter_metadata:
        if openrouter_metadata["fallback"] is not False:
            raise ResponseValidationError("provider fallback was observed")
    else:
        attempt_number = openrouter_metadata.get("attempt")
        if type(attempt_number) is not int or attempt_number != 1:
            raise ResponseValidationError("fallback evidence is missing")

    attempts = openrouter_metadata.get("provider_attempts")
    if not isinstance(attempts, list):
        endpoints = openrouter_metadata.get("endpoints")
        available = endpoints.get("available") if isinstance(endpoints, dict) else None
        if isinstance(available, list):
            attempts = [
                endpoint
                for endpoint in available
                if isinstance(endpoint, dict) and endpoint.get("selected") is True
            ]
    if not isinstance(attempts, list) or len(attempts) != 1:
        raise ResponseValidationError("exactly one selected provider attempt is required")
    attempt = attempts[0]
    if not isinstance(attempt, dict):
        raise ResponseValidationError("selected provider attempt is invalid")
    attempt_provider = attempt.get("provider") or attempt.get("provider_name")
    top_provider = openrouter_metadata.get("provider") or openrouter_metadata.get(
        "provider_name"
    )
    if not isinstance(top_provider, str) or top_provider.casefold() != "openai":
        raise ResponseValidationError("selected provider evidence is missing or not OpenAI")
    if not isinstance(attempt_provider, str) or attempt_provider.casefold() != "openai":
        raise ResponseValidationError("provider attempt evidence is missing or not OpenAI")
    attempt_model = attempt.get("model")
    if attempt_model is not None and attempt_model != required_canonical_slug:
        raise ResponseValidationError("selected endpoint model is not the required canonical slug")
    names = _provider_names({"provider": top_provider, "provider_attempts": attempts})
    unique = list(dict.fromkeys(names))
    if any(name.casefold() != "openai" for name in unique):
        raise ResponseValidationError("provider evidence is missing or not OpenAI-only")
    return {"providers_observed": ["OpenAI"], "fallback_observed": False}


def create_openrouter_client(api_key: str) -> OpenAI:
    if not api_key:
        raise ValueError("OPENROUTER_API_KEY is empty")
    return OpenAI(base_url=OPENROUTER_BASE_URL, api_key=api_key, max_retries=0)


def attempt_filename(attempt_index: int, role: str) -> str:
    if attempt_index < 1:
        raise ValueError("attempt index must be positive")
    if role not in {"generator", "evidence_support_evaluator"}:
        raise ValueError("attempt role is invalid")
    return f"attempt_{attempt_index:03d}_{role}.json"


def conservative_attempt_cost(role: str, request_body: dict[str, Any]) -> Decimal:
    if role == "generator":
        input_rate, output_rate, output_bound = Decimal("0.40"), Decimal("1.60"), Decimal("200")
    elif role == "evidence_support_evaluator":
        input_rate, output_rate, output_bound = Decimal("2.00"), Decimal("8.00"), Decimal("128")
    else:
        raise ValueError("attempt role is invalid")
    input_token_upper_bound = Decimal(len(_canonical_bytes(request_body)))
    estimate = (
        input_token_upper_bound * input_rate + output_bound * output_rate
    ) / Decimal("1000000")
    return estimate.quantize(Decimal("0.000000000001"))


def json_number_ready(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        return {str(key): json_number_ready(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_number_ready(item) for item in value]
    return value


def cost_event(
    *, attempt_index: int, role: str, cost: Decimal, billing_status: str
) -> dict[str, Any]:
    if billing_status not in {
        "CONFIRMED_BILLED",
        "CONFIRMED_NOT_BILLED",
        "CONSERVATIVE_UNVERIFIED",
    }:
        raise ValueError("billing status is invalid")
    return {
        "attempt_index": attempt_index,
        "role": role,
        "cost_usd": cost,
        "billing_status": billing_status,
    }


def build_r003_reconciliation_event(
    source_run_id: str, r003_manifest_sha256: str
) -> dict[str, Any]:
    event_id = hashlib.sha256(
        (
            "A1_R003_ATTEMPT_RECONCILIATION"
            + source_run_id
            + r003_manifest_sha256
        ).encode("utf-8")
    ).hexdigest()
    return {
        "event": "A1_R003_ATTEMPT_RECONCILIATION",
        "event_id": event_id,
        "source_run_id": source_run_id,
        "reported_http_status": 404,
        "reported_cost_usd": 0.0,
        "billing_evidence_status": "UNVERIFIED_ZERO_REPORTED_DUE_TO_MISSING_R003_ERROR_ARTIFACT",
        "cumulative_cost_change_usd": 0.0,
    }


def assert_allowed_persistent_path(path: Path) -> None:
    drive = path.drive.rstrip(":\\/").upper()
    if drive not in {"D", "E"}:
        raise ValueError(f"persistent research path is outside D/E boundary: {path}")


def build_manifest(run_dir: Path) -> Path:
    assert_allowed_persistent_path(run_dir)
    excluded = {"SHA256SUMS", "r004_handoff.zip", "r004_handoff.zip.sha256"}
    rows: list[str] = []
    for path in sorted(item for item in run_dir.rglob("*") if item.is_file()):
        relative = path.relative_to(run_dir).as_posix()
        if relative in excluded:
            continue
        rows.append(f"{hashlib.sha256(path.read_bytes()).hexdigest()} *{relative}")
    target = run_dir / "SHA256SUMS"
    if target.exists():
        raise OutputCollision(str(target))
    target.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return target


def build_handoff_zip(run_dir: Path, manifest_path: Path) -> Path:
    assert_allowed_persistent_path(run_dir)
    archive = run_dir / "r004_handoff.zip"
    if archive.exists():
        raise OutputCollision(str(archive))
    entries = ["SHA256SUMS"]
    for line in manifest_path.read_text(encoding="utf-8").splitlines():
        if not line.strip() or " *" not in line:
            raise ValueError("manifest line is invalid")
        entries.append(line.split(" *", 1)[1])
    with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_DEFLATED) as bundle:
        for relative in sorted(entries):
            if Path(relative).is_absolute() or ".." in Path(relative).parts:
                raise ValueError("unsafe ZIP entry")
            bundle.write(run_dir / Path(relative), arcname=Path(relative).as_posix())
    return archive


def undispatched_evaluator_state() -> dict[str, Any]:
    return {
        "evaluator_dispatch_status": "NOT_DISPATCHED_DUE_TO_GENERATOR_FAILURE",
        "artifact_names": [],
    }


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
