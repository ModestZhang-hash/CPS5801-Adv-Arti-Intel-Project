"""Frozen CP0-18 record-registry validation for non-empirical run records only."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re

SCHEMA_PATH = Path(r"D:\WKU_CIS\Advanced Artificial Intelligence\implementation\cp0_20\canonical_artifact_materialization\r001\canonical_artifacts\cp0_18_logging_schema_v1.json")
SCHEMA_SHA256 = "2f0a2bf958552bfc95f4d654d50efda4036cf53e961416b0268535484393af15"
PROFILE_ID = "natural_rgb_measurement_pre_pilot_v1"
MODEL = "gpt-4.1-mini-2025-04-14"
PROMPT_HASH = "cc95ea29f34a131720fe150da78e9349c049cbb7262568d33585b2ce6d72ce4b"
RUN_SEEDS = {"run_1": 101, "run_2": 202, "run_3": 303}
NOT_RUN = "NOT_RUN_NOT_AUTHORIZED"
NULL_FIELDS = ("matched_pair_id", "raw_output_uri", "retry_reason", "latency", "input_tokens", "output_tokens", "timestamp")
SECRET_KEYS = {"api_key", "authorization", "proxy_authorization", "cookie", "set_cookie", "access_token", "bearer_token"}


def _no_secrets(value):
    if isinstance(value, dict):
        for key, child in value.items():
            if str(key).lower().replace("-", "_") in SECRET_KEYS:
                raise ValueError("secret field prohibited")
            _no_secrets(child)
    elif isinstance(value, list):
        for child in value:
            _no_secrets(child)
    elif isinstance(value, str) and re.search(r"(?i)\bbearer\s+\S+|\bsk-[a-zA-Z0-9_-]{16,}", value):
        raise ValueError("credential-shaped content prohibited")


def validate_dry_run_record(record: dict) -> dict:
    raw_schema = SCHEMA_PATH.read_bytes()
    if hashlib.sha256(raw_schema).hexdigest() != SCHEMA_SHA256:
        raise ValueError("frozen CP0-18 schema hash mismatch")
    schema = json.loads(raw_schema)
    if schema["schema_kind"] != "record_registry" or not isinstance(record, dict):
        raise ValueError("CP0-18 record registry/object required")
    rule = schema["protocol_record_types"]["agent_runs"]
    missing = set(rule["required_fields"]) - record.keys()
    if missing:
        raise ValueError("missing CP0-18 agent_runs fields: " + ", ".join(sorted(missing)))
    if not rule["additional_fields_allowed"] and set(record) - set(rule["required_fields"]):
        raise ValueError("additional fields forbidden by frozen registry")
    _no_secrets(record)
    run_id = record.get("run_id")
    if run_id not in RUN_SEEDS:
        raise ValueError("unknown run slot")
    expected = {
        "agent_id": run_id, "legacy_agent_id": run_id,
        "legacy_agent_id_compatibility": "schema-compatible run-slot identity; not an independent agent",
        "profile_id": PROFILE_ID, "condition_id": "N",
        "question_cluster_id": record.get("question_id"),
        "replicate_id": "NON_EMPIRICAL_TEST_ONLY",
        "seed": RUN_SEEDS[run_id], "retrieval_seed": RUN_SEEDS[run_id],
        "package_id": record.get("evidence_package_id"),
        "model_version": MODEL, "prompt_hash": PROMPT_HASH,
        "parse_status": NOT_RUN, "abstention_status": NOT_RUN,
        "output_consistency_status": NOT_RUN, "cost": "0",
        "actual_cost_usd": "0", "api_attempt_count": 0,
        "record_class": "NON_EMPIRICAL_TEST_ONLY",
        "timestamp_status": "NOT_RECORDED_NON_EMPIRICAL",
        **{field: None for field in NULL_FIELDS},
    }
    for field, value in expected.items():
        if field not in record or type(record[field]) is not type(value) or record[field] != value:
            raise ValueError("dry-run record identity mismatch: " + field)
    for field in ("question_id", "evidence_package_id", "evidence_package_record_id"):
        if not isinstance(record.get(field), str) or not record[field].strip():
            raise ValueError("stable record identity missing: " + field)
    if record.get("dispatch_authorized") is not False or record.get("empirical_execution") is not False:
        raise ValueError("dry-run record authorization mismatch")
    encoded = json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    return {"status": "PASS", "schema_sha256": SCHEMA_SHA256, "schema_kind": "record_registry", "required_field_count": len(rule["required_fields"]), "additional_fields_allowed": rule["additional_fields_allowed"], "canonical_record_sha256": hashlib.sha256(encoded).hexdigest(), "validation_scope": "frozen required-field/additional-field registry plus derived non-empirical value, linkage and secret rules; no unprovided JSON Schema types inferred"}


def complete_dry_run_record(run: dict, question_id: str) -> dict:
    record = {**run, "profile_id": PROFILE_ID, "question_id": question_id,
              "question_cluster_id": question_id, "condition_id": "N",
              "replicate_id": "NON_EMPIRICAL_TEST_ONLY", "agent_id": run["run_id"],
              "seed": run["retrieval_seed"], "package_id": run["evidence_package_id"],
              "model_version": MODEL, "prompt_hash": PROMPT_HASH,
              "parse_status": NOT_RUN, "abstention_status": NOT_RUN,
              "output_consistency_status": NOT_RUN, "cost": "0",
              "timestamp_status": "NOT_RECORDED_NON_EMPIRICAL",
              **{field: None for field in NULL_FIELDS}}
    validate_dry_run_record(record)
    return record
