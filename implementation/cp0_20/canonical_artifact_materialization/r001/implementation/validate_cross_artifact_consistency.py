"""Cross-artifact semantic checks plus exact CP0-19 accounting helpers."""

from __future__ import annotations

from decimal import Decimal
from typing import Any


EVALUATOR_MODEL = "gpt-4.1-2025-04-14"
GENERATOR_MODEL = "gpt-4.1-mini-2025-04-14"


def validate_evaluator_visibility(prompt: dict[str, Any], supplied: dict[str, Any]) -> dict[str, Any]:
    allowed = set(prompt.get("allowed_input_fields", []))
    present = set(supplied)
    forbidden = set(prompt.get("forbidden_input_classes", []))
    errors: list[str] = []
    if present != allowed:
        errors.append(f"input field set mismatch: missing={sorted(allowed-present)} extra={sorted(present-allowed)}")
    leaked = sorted(present & forbidden)
    if leaked:
        errors.append(f"forbidden fields supplied: {leaked}")
    return {"valid": not errors, "errors": errors}


def _check(checks: list[dict[str, Any]], check_id: str, passed: bool, detail: str) -> None:
    checks.append({"id": check_id, "pass": bool(passed), "detail": detail})


def validate_all_consistency(payloads: dict[str, Any]) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []
    required_names = {
        "cp0_13_generator_output_schema_v1.json", "cp0_13_generator_prompt_v1.json",
        "cp0_16_answer_equivalence_prompt_v1.json", "cp0_16_answer_equivalence_schema_v1.json",
        "cp0_16_contradiction_prompt_v1.json", "cp0_16_contradiction_schema_v1.json",
        "cp0_16_evidence_support_prompt_v1.json", "cp0_16_evidence_support_schema_v1.json",
        "cp0_18_logging_schema_v1.json", "cp0_18_logging_storage_contract_v1.json",
        "cp0_19_budget_ledger_contract_v1.json", "cp0_19_frozen_price_table_20260812.json",
    }
    _check(checks, "artifact_set", set(payloads) == required_names, "exact frozen 12 filenames")
    if set(payloads) != required_names:
        return {"pass": False, "checks": checks}

    generator_prompt = payloads["cp0_13_generator_prompt_v1.json"]
    generator_schema = payloads["cp0_13_generator_output_schema_v1.json"]
    _check(
        checks, "cp0_13_semantic_rules",
        generator_prompt.get("semantic_validation_rules") == generator_schema.get("semantic_validation_rules"),
        "prompt and output schema semantic rules are identical",
    )
    _check(
        checks, "cp0_13_visibility",
        generator_prompt.get("visible_evidence_handles") == ["E1", "E2", "E3", "E4", "E5"],
        "generator sees ordinal handles E1-E5 only",
    )

    expected_labels = {
        "answer_equivalence": ["EQUIVALENT", "DIFFERENT", "UNCERTAIN"],
        "evidence_support": ["SUPPORTED", "INSUFFICIENT", "CONTRADICTED", "UNCERTAIN"],
        "contradiction": ["CONTRADICTED", "NOT_CONTRADICTED", "UNCERTAIN"],
    }
    for stem, labels in expected_labels.items():
        prompt = payloads[f"cp0_16_{stem}_prompt_v1.json"]
        schema = payloads[f"cp0_16_{stem}_schema_v1.json"]
        actual = schema["structured_output"]["json_schema"]["schema"]["properties"]["label"]["enum"]
        _check(checks, f"cp0_16_{stem}_labels", actual == labels, f"exact labels: {labels}")
        _check(
            checks, f"cp0_16_{stem}_model",
            prompt.get("model") == EVALUATOR_MODEL,
            f"model must be {EVALUATOR_MODEL}",
        )
        _check(
            checks, f"cp0_16_{stem}_firewall",
            not (set(prompt.get("allowed_input_fields", [])) & set(prompt.get("forbidden_input_classes", []))),
            "allowed and forbidden input classes are disjoint",
        )

    log_schema = payloads["cp0_18_logging_schema_v1.json"]
    storage = payloads["cp0_18_logging_storage_contract_v1.json"]
    _check(checks, "cp0_18_protocol_count", len(log_schema.get("protocol_record_types", {})) == 14, "14 frozen Protocol v2.2 types")
    _check(checks, "cp0_18_api_attempts", "api_attempts" in log_schema.get("operational_record_types", {}), "api_attempts retained")
    _check(checks, "cp0_18_immutable", storage.get("append_only") is True and storage.get("raw_immutable") is True, "append-only raw immutable")
    _check(checks, "cp0_18_annotator_02", storage.get("role_governance", {}).get("annotator_02_retained") is True, "annotator_02 retained")

    ledger = payloads["cp0_19_budget_ledger_contract_v1.json"]
    price = payloads["cp0_19_frozen_price_table_20260812.json"]
    _check(
        checks, "cp0_19_thresholds",
        ledger.get("thresholds") == {
            "hard_pilot_ceiling_cumulative_usd": "20.00",
            "per_question_cluster_anomaly_usd": "1.00",
            "soft_warning_cumulative_usd": "10.00",
        },
        "thresholds remain 20.00 / 1.00 / 10.00",
    )
    _check(
        checks, "cp0_19_models",
        set(price.get("rates", {})) == {GENERATOR_MODEL, EVALUATOR_MODEL},
        "frozen generator and evaluator model IDs",
    )
    _check(checks, "cp0_19_frozen", price.get("auto_update") is False, "price table auto-update disabled")
    return {"pass": all(item["pass"] for item in checks), "checks": checks}


def authoritative_cost(
    price_table: dict[str, Any], model: str, input_tokens: int,
    cached_input_tokens: int | None, output_tokens: int,
) -> Decimal:
    cached = 0 if cached_input_tokens is None else cached_input_tokens
    if any(not isinstance(value, int) or value < 0 for value in (input_tokens, cached, output_tokens)):
        raise ValueError("token counts must be non-negative integers")
    if cached > input_tokens:
        raise ValueError("cached input tokens cannot exceed input tokens")
    if model not in price_table.get("rates", {}):
        raise ValueError(f"model absent from frozen price table: {model}")
    rates = price_table["rates"][model]
    million = Decimal(1_000_000)
    uncached = input_tokens - cached
    return (
        Decimal(uncached) / million * Decimal(rates["input_usd_per_1m"])
        + Decimal(cached) / million * Decimal(rates["cached_input_usd_per_1m"])
        + Decimal(output_tokens) / million * Decimal(rates["output_usd_per_1m"])
    )


def soft_warning_required(ledger: dict[str, Any], cumulative: Decimal) -> bool:
    return cumulative >= Decimal(ledger["thresholds"]["soft_warning_cumulative_usd"])


def cluster_anomaly_required(ledger: dict[str, Any], cluster_cost: Decimal) -> bool:
    return cluster_cost > Decimal(ledger["thresholds"]["per_question_cluster_anomaly_usd"])


def admission_decision(
    ledger: dict[str, Any], settled: Decimal, reserved: Decimal,
    proposed: Decimal | None,
) -> dict[str, Any]:
    ceiling = Decimal(ledger["thresholds"]["hard_pilot_ceiling_cumulative_usd"])
    if proposed is None:
        return {"admit": False, "reason": "proposed whole-scope upper bound is unproven"}
    exposure = settled + reserved + proposed
    return {"admit": exposure <= ceiling, "exposure": str(exposure), "ceiling": str(ceiling)}


def validate_historical_price_binding(recorded_hash: str, selected_hash: str) -> bool:
    if recorded_hash != selected_hash:
        raise ValueError("retroactive repricing of historical events prohibited")
    return True
