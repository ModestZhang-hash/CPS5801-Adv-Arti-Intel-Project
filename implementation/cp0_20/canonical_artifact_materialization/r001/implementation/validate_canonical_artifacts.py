"""Artifact, generator-output, and CP0-18 logging contract validation."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Iterable

from materialize_canonical_artifacts import canonical_json_bytes, load_json


def verify_artifact_directory(directory: Path, expected_path: Path) -> dict[str, Any]:
    directory = Path(directory)
    expected = load_json(Path(expected_path))["artifacts"]
    required = set(expected) | {f"{name}.sha256" for name in expected}
    actual = {item.name for item in directory.iterdir() if item.is_file()}
    errors: list[str] = []
    if actual != required:
        errors.append(f"file set mismatch: missing={sorted(required-actual)} extra={sorted(actual-required)}")

    for filename, identity in expected.items():
        path = directory / filename
        if not path.is_file():
            continue
        data = path.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        if data.startswith(b"\xef\xbb\xbf") or data.endswith(b"\n") or data.endswith(b"\r"):
            errors.append(f"encoding/newline contract violation: {filename}")
        try:
            if canonical_json_bytes(json.loads(data.decode("utf-8"))) != data:
                errors.append(f"non-canonical JSON: {filename}")
        except Exception as exc:
            errors.append(f"invalid JSON: {filename}: {exc}")
        if len(data) != identity["byte_count"] or digest != identity["sha256"]:
            errors.append(f"identity mismatch: {filename}")
        sidecar = directory / f"{filename}.sha256"
        expected_text = f"{digest}  {filename}\n".encode("ascii")
        if not sidecar.is_file() or sidecar.read_bytes() != expected_text:
            errors.append(f"sidecar mismatch: {filename}")

    return {"pass": not errors, "errors": errors, "artifact_count": len(expected), "filenames": list(expected)}


def validate_generator_output(record: Any) -> dict[str, Any]:
    required = {"final_answer", "cited_evidence_ids", "brief_support_statement", "insufficient_evidence"}
    errors: list[str] = []
    if not isinstance(record, dict) or set(record) != required:
        return {"valid": False, "errors": ["exact field set required"]}
    if not isinstance(record["final_answer"], str):
        errors.append("final_answer must be string")
    if not isinstance(record["brief_support_statement"], str):
        errors.append("brief_support_statement must be string")
    if not isinstance(record["insufficient_evidence"], bool):
        errors.append("insufficient_evidence must be boolean")
    citations = record["cited_evidence_ids"]
    if not isinstance(citations, list) or not all(isinstance(item, str) for item in citations):
        errors.append("cited_evidence_ids must be a string array")
        citations = []
    if any(item not in {"E1", "E2", "E3", "E4", "E5"} for item in citations):
        errors.append("citation outside E1-E5")
    if len(citations) != len(set(citations)):
        errors.append("duplicate citations prohibited")
    if record["insufficient_evidence"] is True:
        if record["final_answer"] != "" or citations:
            errors.append("insufficient output must have empty answer and citations")
    elif isinstance(record["final_answer"], str) and not record["final_answer"].strip():
        errors.append("substantive output requires a non-empty answer")
    return {"valid": not errors, "errors": errors}


def validate_log_record_fields(record_type: str, record: dict[str, Any], schema: dict[str, Any]) -> dict[str, Any]:
    registry = {**schema.get("protocol_record_types", {}), **schema.get("operational_record_types", {})}
    definition = registry.get(record_type)
    if not definition:
        return {"valid": False, "errors": ["unknown record type"]}
    prohibited = {name.casefold() for name in definition.get("secret_fields_prohibited", [])}
    errors = [f"secret field prohibited: {name}" for name in record if name.casefold() in prohibited]
    return {"valid": not errors, "errors": errors}


def validate_logging_contract(schema: dict[str, Any], storage: dict[str, Any]) -> dict[str, Any]:
    protocol = schema.get("protocol_record_types", {})
    operational = schema.get("operational_record_types", {})
    hash_binding = storage.get("hash_policy", {}).get("record_hash_binding", "")
    checks = {
        "protocol_record_type_count": len(protocol),
        "api_attempts_present": "api_attempts" in operational,
        "annotator_02_retained": storage.get("role_governance", {}).get("annotator_02_retained") is True,
        "self_hash_cycle_absent": "no mutable self-hash" in hash_binding,
        "append_only": storage.get("append_only") is True,
        "raw_immutable": storage.get("raw_immutable") is True,
        "overwrite_prohibited": storage.get("correction_policy", {}).get("overwrite_prohibited") is True,
    }
    checks["pass"] = (
        checks["protocol_record_type_count"] == 14
        and all(value is True for key, value in checks.items() if key not in {"protocol_record_type_count", "pass"})
    )
    return checks


def enforce_append_only(existing_ids: Iterable[str], record: dict[str, Any]) -> dict[str, Any]:
    existing = set(existing_ids)
    record_id = record.get("record_id")
    if record_id in existing:
        raise ValueError("overwrite of existing record prohibited")
    if record.get("correction"):
        prior = record.get("prior_record_id")
        if not prior or prior not in existing:
            raise ValueError("correction requires valid prior record reference")
    return {"valid": True, "record_id": record_id}
