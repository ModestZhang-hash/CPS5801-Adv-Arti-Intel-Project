from __future__ import annotations

import json
from collections.abc import Iterable


def canonical_json_bytes(value: object) -> bytes:
    try:
        return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise ValueError(f"value is not canonical-JSON serializable: {exc}") from exc


def physical_json_bytes(value: object) -> bytes:
    return canonical_json_bytes(value) + b"\n"


def physical_jsonl_bytes(values: Iterable[object]) -> bytes:
    rows = [canonical_json_bytes(value) for value in values]
    return b"\n".join(rows) + (b"\n" if rows else b"")
