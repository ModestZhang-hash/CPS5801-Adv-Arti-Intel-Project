"""Canonical append-only logging and schema/secret enforcement."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


class LogValidationError(RuntimeError):
    pass


SECRET_MARKERS = ("api_key", "authorization", "bearer ", "cookie", "set_cookie")


def validate_record(record: dict[str, Any], schema: dict[str, Any]) -> dict[str, Any]:
    missing = [field for field in schema.get("required_fields", []) if field not in record]
    if missing:
        raise LogValidationError(f"missing mandatory fields: {missing}")
    forbidden = {str(field).lower() for field in schema.get("secret_fields_prohibited", [])}
    keys = {str(key).lower() for key in record}
    serialized = json.dumps(record, ensure_ascii=False).lower()
    violations = sorted(keys & forbidden)
    if violations or any(marker in serialized for marker in SECRET_MARKERS):
        raise LogValidationError("secret material prohibited")
    return {"pass": True, "field_count": len(record)}


def append_canonical_record(path: str | Path, record: dict[str, Any]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    with path.open("a", encoding="utf-8", newline="\n") as stream:
        stream.write(payload + "\n")

