from __future__ import annotations

import argparse
import hashlib
import json
import msvcrt
import os
import shutil
import urllib.parse
import urllib.request
import zipfile
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

import openrouter_a1 as a1


CONTRACT_ID = "cp0_02_03_a1_openrouter_provider_compatibility_r004"
SOURCE_RUN_ID = "a1_20260901T081251Z_50001a8a"
R003_MANIFEST_SHA256 = "af0d1717b9ae451aad491d18bcc8529f69ea9845b8fd36a8271a9f61a92c91eb"
LEDGER = (
    a1.PROJECT_ROOT
    / "execution"
    / "natural_rgb_first_formal_cluster"
    / "r001"
    / "budget_events.jsonl"
)
TRANSIENT = {408, 429, 500, 502, 503, 504, 524, 529}
MINIMUM_STORAGE_BYTES = 100 * 1024 * 1024
LEDGER_LOCK_BYTES = 0x7FFFFFFF


class StopGate(RuntimeError):
    def __init__(self, status: str, detail: str, *, verdict: str | None = None) -> None:
        super().__init__(detail)
        self.status = status
        self.detail = detail
        self.verdict = verdict or status


class RawHTTPStatusError(RuntimeError):
    def __init__(self, raw: Any) -> None:
        super().__init__(f"unexpected HTTP status {getattr(raw, 'status_code', None)}")
        self.status_code = getattr(raw, "status_code", None)
        self.response = getattr(raw, "http_response", raw)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def json_bytes(value: Any) -> bytes:
    prepared = a1.json_number_ready(value)
    return (
        json.dumps(
            prepared,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
        + "\n"
    ).encode("utf-8")


def write_json_new(path: Path, value: Any, *, secret: str) -> None:
    a1.assert_allowed_persistent_path(path)
    if path.exists():
        raise a1.OutputCollision(str(path))
    prepared = a1.json_number_ready(value)
    a1.assert_secret_free(prepared, secret=secret)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(
        (
            json.dumps(
                prepared,
                ensure_ascii=False,
                indent=2,
                sort_keys=True,
                allow_nan=False,
            )
            + "\n"
        ).encode("utf-8")
    )


def write_text_new(path: Path, text: str, *, secret: str) -> None:
    a1.assert_allowed_persistent_path(path)
    if path.exists():
        raise a1.OutputCollision(str(path))
    a1.assert_secret_free(text, secret=secret)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def append_jsonl_event(path: Path, value: Any, *, secret: str) -> None:
    a1.assert_allowed_persistent_path(path)
    prepared = a1.json_number_ready(value)
    a1.assert_secret_free(prepared, secret=secret)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("ab") as handle:
        handle.write(json_bytes(prepared))
        handle.flush()
        os.fsync(handle.fileno())


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for line in path.read_bytes().splitlines():
        if not line.strip():
            continue
        value = json.loads(line)
        if not isinstance(value, dict):
            raise ValueError(f"JSONL record is not an object: {path}")
        records.append(value)
    return records


def _read_jsonl_bytes(data: bytes, path: Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for line in data.splitlines():
        if not line.strip():
            continue
        value = json.loads(line)
        if not isinstance(value, dict):
            raise ValueError(f"JSONL record is not an object: {path}")
        records.append(value)
    return records


@contextmanager
def locked_ledger(path: Path):
    """Hold an exclusive Windows byte-range lock while reading/appending a ledger."""
    try:
        handle = path.open("r+b")
    except OSError as exc:
        raise StopGate(
            "NOT_EXECUTED_CP0_19_LEDGER_UNAVAILABLE", "CP0-19 ledger cannot be opened"
        ) from exc
    try:
        handle.seek(0)
        try:
            msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, LEDGER_LOCK_BYTES)
        except OSError as exc:
            raise StopGate(
                "NOT_EXECUTED_CP0_19_LEDGER_UNAVAILABLE",
                "CP0-19 ledger exclusive lock unavailable",
            ) from exc
        try:
            yield handle
        finally:
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, LEDGER_LOCK_BYTES)
    finally:
        handle.close()


def ensure_reconciliation(
    ledger: Path, event: dict[str, Any], *, expected_opening_hash: str | None = None
) -> dict[str, Any]:
    with locked_ledger(ledger) as handle:
        handle.seek(0)
        before = handle.read()
        if expected_opening_hash is not None and sha256_bytes(before) != expected_opening_hash:
            raise StopGate(
                "NOT_EXECUTED_CP0_19_LEDGER_UNAVAILABLE",
                "CP0-19 ledger changed after opening snapshot",
            )
        matches = [
            item
            for item in _read_jsonl_bytes(before, ledger)
            if item.get("event_id") == event["event_id"]
        ]
        if len(matches) > 1:
            raise StopGate(
                "NOT_EXECUTED_CP0_19_LEDGER_UNAVAILABLE",
                "duplicate r003 reconciliation event_id",
            )
        expected = a1.json_number_ready(event)
        if matches:
            if matches[0] != expected:
                raise StopGate(
                    "NOT_EXECUTED_CP0_19_LEDGER_UNAVAILABLE",
                    "r003 reconciliation event_id content mismatch",
                )
            return {
                "status": "ALREADY_PRESENT",
                "event_id": event["event_id"],
                "opening_ledger_sha256": sha256_bytes(before),
                "closing_ledger_sha256": sha256_bytes(before),
                "appended_event_count": 0,
            }
        handle.seek(0, os.SEEK_END)
        handle.write(json_bytes(expected))
        handle.flush()
        os.fsync(handle.fileno())
        handle.seek(0)
        after = handle.read()
        return {
            "status": "APPENDED",
            "event_id": event["event_id"],
            "opening_ledger_sha256": sha256_bytes(before),
            "closing_ledger_sha256": sha256_bytes(after),
            "appended_event_count": 1,
        }


def _sanitize_value(value: Any, *, secret: str) -> Any:
    blocked = {
        "authorization",
        "cookie",
        "cookies",
        "set-cookie",
        "api_key",
        "apikey",
        "headers",
        "request_headers",
    }
    if isinstance(value, dict):
        return {
            str(key): _sanitize_value(item, secret=secret)
            for key, item in value.items()
            if str(key).casefold() not in blocked
        }
    if isinstance(value, list):
        return [_sanitize_value(item, secret=secret) for item in value]
    if isinstance(value, str):
        return value.replace(secret, "[REDACTED]") if secret else value
    if value is None or isinstance(value, (bool, int, float)):
        return value
    return str(value)


def status_code(error: BaseException) -> int | None:
    value = getattr(error, "status_code", None)
    if isinstance(value, int):
        return value
    response = getattr(error, "response", None)
    value = getattr(response, "status_code", None)
    return value if isinstance(value, int) else None


def sanitize_exception(error: BaseException, *, secret: str) -> dict[str, Any]:
    response = getattr(error, "response", None)
    payload: Any = None
    if response is not None:
        try:
            payload = response.json()
        except Exception:
            text = getattr(response, "text", None)
            if isinstance(text, str):
                try:
                    payload = json.loads(text)
                except json.JSONDecodeError:
                    payload = {"message": text[:2000]}
    sanitized = _sanitize_value(payload, secret=secret)
    if not isinstance(sanitized, dict):
        sanitized = {"body": sanitized}
    error_value = sanitized.get("error")
    error_object = error_value if isinstance(error_value, dict) else {}
    metadata = sanitized.get("openrouter_metadata")
    request_id = sanitized.get("request_id") or sanitized.get("id")
    if request_id is None and isinstance(metadata, dict):
        request_id = metadata.get("request_id") or metadata.get("id")
    result = {
        "http_status": status_code(error),
        "exception_type": type(error).__name__,
        "openrouter_error_code": error_object.get("code"),
        "openrouter_error_type": error_object.get("type"),
        "request_id": request_id,
        "sanitized_error_body": sanitized,
        "openrouter_metadata": metadata if isinstance(metadata, dict) else None,
    }
    a1.assert_secret_free(result, secret=secret)
    return result


def http_json(url: str, *, key: str | None = None, timeout: int = 45) -> dict[str, Any]:
    headers = {"Accept": "application/json", "User-Agent": "cp0-a1-r004/1"}
    if key is not None:
        headers["Authorization"] = f"Bearer {key}"
    request = urllib.request.Request(url, headers=headers, method="GET")
    with urllib.request.urlopen(request, timeout=timeout) as response:
        payload = json.loads(response.read())
    if not isinstance(payload, dict):
        raise ValueError("HTTP JSON payload is not an object")
    return payload


def initial_result(execution_dir: Path, implementation_dir: Path) -> dict[str, Any]:
    return {
        "contract_id": CONTRACT_ID,
        "source_run_id": SOURCE_RUN_ID,
        "r003_acceptance_status": "REJECTED_AS_FINAL_GATE_RESULT",
        "r003_corrected_gate_classification": "AMENDMENT_DECISION_REQUIRED",
        "r003_root_cause": "REQUEST_IDENTIFIER_CONTRACT_MISMATCH",
        "execution_status": None,
        "verdict": None,
        "synthetic_only": True,
        "rgb_access_count": 0,
        "hotpotqa_access_count": 0,
        "required_call_count": 2,
        "required_call_success_count": 0,
        "billable_attempt_count": 0,
        "retry_used": False,
        "generator_request_model_id": a1.GENERATOR_MODEL,
        "generator_required_canonical_slug": a1.GENERATOR_CANONICAL_SLUG,
        "generator_observed_model": None,
        "generator_seed_field_present": False,
        "generator_dispatch_status": None,
        "generator_system_fingerprint": None,
        "generator_system_fingerprint_status": None,
        "generator_schema_pass": False,
        "generator_answer_assertion_pass": False,
        "evaluator_request_model_id": a1.EVALUATOR_MODEL,
        "evaluator_required_canonical_slug": a1.EVALUATOR_CANONICAL_SLUG,
        "evaluator_observed_model": None,
        "evaluator_seed_field_present": False,
        "evaluator_dispatch_status": None,
        "evaluator_system_fingerprint": None,
        "evaluator_system_fingerprint_status": None,
        "evaluator_structured_output_pass": False,
        "evidence_support_pass": False,
        "providers_observed": [],
        "fallback_observed": False,
        "a1_cost_usd": 0.0,
        "cp0_19_opening_cumulative_cost_usd": 0.0,
        "cp0_19_closing_cumulative_cost_usd": 0.0,
        "attempt_accounting_consistent": False,
        "ledger_accounting_consistent": False,
        "output_directory": str(execution_dir),
        "implementation_directory": str(implementation_dir),
        "storage_boundary": "PERSISTENT_RESEARCH_FILES_D_OR_E_ONLY",
        "minimal_deviation": None,
        "next_action": None,
    }


def validate_result_schema(result: dict[str, Any]) -> None:
    required = set(initial_result(Path(r"D:\schema\run"), Path(r"D:\schema\run")))
    missing = sorted(required - set(result))
    if missing:
        raise ValueError(f"result schema missing keys: {missing}")
    numeric_fields = {
        "a1_cost_usd",
        "cp0_19_opening_cumulative_cost_usd",
        "cp0_19_closing_cumulative_cost_usd",
    }
    integer_fields = {
        "rgb_access_count",
        "hotpotqa_access_count",
        "required_call_count",
        "required_call_success_count",
        "billable_attempt_count",
    }
    boolean_fields = {
        "synthetic_only",
        "retry_used",
        "generator_seed_field_present",
        "generator_schema_pass",
        "generator_answer_assertion_pass",
        "evaluator_seed_field_present",
        "evaluator_structured_output_pass",
        "evidence_support_pass",
        "fallback_observed",
        "attempt_accounting_consistent",
        "ledger_accounting_consistent",
    }
    for name in numeric_fields:
        if type(result[name]) not in {int, float}:
            raise ValueError(f"result field {name} must be a JSON number")
    for name in integer_fields:
        if type(result[name]) is not int or result[name] < 0:
            raise ValueError(f"result field {name} must be a non-negative integer")
    for name in boolean_fields:
        if type(result[name]) is not bool:
            raise ValueError(f"result field {name} must be boolean")
    if not isinstance(result["providers_observed"], list):
        raise ValueError("providers_observed must be an array")


def validate_storage_headroom(paths: list[Path], *, minimum_bytes: int) -> None:
    if minimum_bytes < 1:
        raise ValueError("minimum storage headroom must be positive")
    checked: set[str] = set()
    for original in paths:
        path = original.resolve()
        while not path.exists() and path.parent != path:
            path = path.parent
        if not path.exists():
            raise StopGate(
                "NOT_EXECUTED_OUTPUT_STORAGE_UNAVAILABLE",
                f"storage volume cannot be resolved for {original}",
            )
        volume = path.anchor.casefold()
        if volume in checked:
            continue
        checked.add(volume)
        try:
            free = shutil.disk_usage(path).free
        except OSError as exc:
            raise StopGate(
                "NOT_EXECUTED_OUTPUT_STORAGE_UNAVAILABLE",
                f"storage headroom cannot be read for {path.anchor}",
            ) from exc
        if free < minimum_bytes:
            raise StopGate(
                "NOT_EXECUTED_OUTPUT_STORAGE_UNAVAILABLE",
                f"storage headroom below {minimum_bytes} bytes for {path.anchor}",
            )


def admit_billable_dispatch(
    *, opening: Decimal, running: Decimal, planned_upper_bound: Decimal
) -> None:
    if planned_upper_bound <= 0:
        raise StopGate(
            "NOT_EXECUTED_A1_COST_ADMISSION_FAILED",
            "billable dispatch upper bound is not positive",
        )
    if running + planned_upper_bound > Decimal("20"):
        raise StopGate(
            "NOT_EXECUTED_A1_COST_ADMISSION_FAILED",
            "CP0-19 hard pilot ceiling would be exceeded",
        )
    if running - opening + planned_upper_bound > Decimal("0.05"):
        raise StopGate(
            "NOT_EXECUTED_A1_HARD_COST_CEILING_REACHED",
            "A1 hard cost ceiling would be exceeded",
        )


def fingerprint_failure_status(*, response_received: bool) -> str:
    return "MISSING_FIELD" if response_received else "NOT_OBSERVED_REQUEST_FAILED"


def observed_fingerprint_status(path: Path) -> str:
    if not path.is_file():
        return fingerprint_failure_status(response_received=False)
    try:
        response = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return "NOT_OBSERVED_RESPONSE_UNREADABLE"
    if not isinstance(response, dict) or "system_fingerprint" not in response:
        return fingerprint_failure_status(response_received=True)
    value = response["system_fingerprint"]
    if value is None:
        return "NULL_ALLOWED_NOT_IDENTITY_EVIDENCE"
    if isinstance(value, str) and value:
        return "PRESENT"
    return "INVALID_FIELD"


def validate_run_paths(execution_dir: Path, implementation_dir: Path) -> str:
    a1.assert_allowed_persistent_path(execution_dir)
    a1.assert_allowed_persistent_path(implementation_dir)
    if not execution_dir.is_dir() or not implementation_dir.is_dir():
        raise StopGate("NOT_EXECUTED_OUTPUT_NAMESPACE_UNAVAILABLE", "r004 run directory missing")
    if execution_dir.name != implementation_dir.name:
        raise StopGate("NOT_EXECUTED_OUTPUT_NAMESPACE_UNAVAILABLE", "RUN_ID mismatch")
    if not execution_dir.name.startswith("a1_"):
        raise StopGate("NOT_EXECUTED_OUTPUT_NAMESPACE_UNAVAILABLE", "invalid RUN_ID")
    for name in ("TEMP", "TMP", "TMPDIR"):
        value = os.environ.get(name)
        if not value:
            raise StopGate("NOT_EXECUTED_OUTPUT_STORAGE_UNAVAILABLE", f"{name} is unset")
        a1.assert_allowed_persistent_path(Path(value))
    return execution_dir.name


def merged_metadata(response: dict[str, Any], generation: dict[str, Any] | None) -> dict[str, Any]:
    result: dict[str, Any] = {}
    embedded = response.get("openrouter_metadata")
    embedded_is_authoritative = isinstance(embedded, dict)
    if embedded_is_authoritative:
        result.update(embedded)
    for key in ("provider", "provider_name"):
        if key in response:
            result[key] = response[key]
    if isinstance(generation, dict):
        data = generation.get("data", generation)
        if isinstance(data, dict):
            identity_keys = {
                "provider",
                "provider_name",
                "model",
                "model_slug",
                "permaslug",
                "provider_attempts",
                "attempts",
                "requested",
                "routing_strategy",
                "fallback",
            }
            for key in (
                "provider",
                "provider_name",
                "model",
                "model_slug",
                "permaslug",
                "total_cost",
                "provider_attempts",
                "attempts",
                "requested",
                "routing_strategy",
                "fallback",
            ):
                if (
                    key in data
                    and key not in result
                    and not (embedded_is_authoritative and key in identity_keys)
                ):
                    result[key] = data[key]
    return result


def generation_metadata(generation_id: Any, *, key: str) -> tuple[dict[str, Any] | None, str]:
    if not isinstance(generation_id, str) or not generation_id:
        return None, "NOT_REQUESTED_NO_GENERATION_ID"
    url = a1.OPENROUTER_BASE_URL + "/generation?" + urllib.parse.urlencode({"id": generation_id})
    try:
        return http_json(url, key=key), "AVAILABLE"
    except Exception as exc:
        return None, f"UNAVAILABLE_{type(exc).__name__}"


def cost_decision(
    *,
    role: str,
    request_body: dict[str, Any],
    response: dict[str, Any] | None,
    generation: dict[str, Any] | None,
    error: dict[str, Any] | None,
) -> tuple[Decimal, str]:
    candidates: list[Decimal] = []
    if isinstance(response, dict):
        usage = response.get("usage")
        if isinstance(usage, dict) and usage.get("cost") is not None:
            candidates.append(Decimal(str(usage["cost"])))
    if isinstance(generation, dict):
        data = generation.get("data", generation)
        if isinstance(data, dict) and data.get("total_cost") is not None:
            candidates.append(Decimal(str(data["total_cost"])))
    if candidates:
        return max(candidates), "CONFIRMED_BILLED"
    if isinstance(error, dict):
        body = error.get("sanitized_error_body")
        metadata = error.get("openrouter_metadata")
        explicitly_not_billed = (
            isinstance(body, dict) and body.get("billed") is False
        ) or (isinstance(metadata, dict) and metadata.get("billed") is False)
        if explicitly_not_billed:
            return Decimal("0"), "CONFIRMED_NOT_BILLED"
    return a1.conservative_attempt_cost(role, request_body), "CONSERVATIVE_UNVERIFIED"


def _ledger_attempt_count(ledger: Path, run_id: str) -> int:
    return sum(
        1
        for item in read_jsonl(ledger)
        if item.get("event") == "PROVIDER_PREFLIGHT_ATTEMPT_SETTLED"
        and item.get("run_id") == run_id
    )


def settle_attempt(
    *,
    execution_dir: Path,
    ledger: Path,
    run_id: str,
    attempt: dict[str, Any],
    ledger_state: dict[str, Any],
    secret: str,
) -> None:
    attempt_index = int(attempt["attempt_index"])
    role = str(attempt["role"])
    attempt_path = execution_dir / "attempts" / a1.attempt_filename(attempt_index, role)
    cost_events_path = execution_dir / "openrouter_cost_events.jsonl"
    a1.assert_allowed_persistent_path(attempt_path)
    a1.assert_allowed_persistent_path(cost_events_path)
    if attempt_path.exists():
        raise a1.OutputCollision(str(attempt_path))
    prepared_attempt = a1.json_number_ready(attempt)
    a1.assert_secret_free(prepared_attempt, secret=secret)
    event = a1.cost_event(
        attempt_index=attempt_index,
        role=role,
        cost=Decimal(str(attempt["cost_usd"])),
        billing_status=str(attempt["billing_status"]),
    )
    event.update(
        {
            "timestamp_utc": attempt["timestamp_utc"],
            "request_model_id": attempt["request_model_id"],
            "run_id": run_id,
        }
    )
    event = a1.json_number_ready(event)
    a1.assert_secret_free(event, secret=secret)
    cost = Decimal(str(attempt["cost_usd"]))
    new_running = ledger_state["running"] + cost
    ledger_event = {
        "event": "PROVIDER_PREFLIGHT_ATTEMPT_SETTLED",
        "event_id": hashlib.sha256(
            f"{CONTRACT_ID}{run_id}{attempt_index}".encode("utf-8")
        ).hexdigest(),
        "cost_center": "provider_preflight",
        "contract_id": CONTRACT_ID,
        "run_id": run_id,
        "role": role,
        "attempt_index": attempt_index,
        "amount_usd": cost,
        "billing_status": attempt["billing_status"],
        "post_event_cumulative_settled_usd": new_running,
        "timestamp_utc": attempt["timestamp_utc"],
        "evidence_directory": str(execution_dir),
    }
    ledger_event = a1.json_number_ready(ledger_event)
    a1.assert_secret_free(ledger_event, secret=secret)
    with locked_ledger(ledger) as handle:
        handle.seek(0)
        current = handle.read()
        if sha256_bytes(current) != ledger_state["current_hash"]:
            raise StopGate(
                "NOT_EXECUTED_CP0_19_LEDGER_UNAVAILABLE",
                "CP0-19 ledger changed concurrently",
            )
        records = _read_jsonl_bytes(current, ledger)
        if any(item.get("event_id") == ledger_event["event_id"] for item in records):
            raise StopGate(
                "NOT_EXECUTED_CP0_19_LEDGER_UNAVAILABLE",
                "duplicate r004 attempt ledger event_id",
            )
        handle.seek(0, os.SEEK_END)
        handle.write(json_bytes(ledger_event))
        handle.flush()
        os.fsync(handle.fileno())
        handle.seek(0)
        ledger_state["current_hash"] = sha256_bytes(handle.read())
    ledger_state["running"] = new_running
    ledger_state["attempt_events_appended"] += 1
    write_json_new(attempt_path, prepared_attempt, secret=secret)
    append_jsonl_event(cost_events_path, event, secret=secret)


def dispatch_role(
    *,
    client: Any,
    call: dict[str, Any],
    role: str,
    required_canonical_slug: str,
    execution_dir: Path,
    ledger: Path,
    run_id: str,
    counters: dict[str, Any],
    ledger_state: dict[str, Any],
    secret: str,
) -> tuple[dict[str, Any], dict[str, Any], str]:
    while True:
        if counters["attempts"] >= 3:
            raise StopGate("FAIL_OPENROUTER_INCOMPATIBLE", "absolute billable attempt cap reached")
        planned_upper_bound = a1.conservative_attempt_cost(role, call["request_body"])
        admit_billable_dispatch(
            opening=ledger_state["opening"],
            running=ledger_state["running"],
            planned_upper_bound=planned_upper_bound,
        )
        counters["attempts"] += 1
        index = counters["attempts"]
        is_retry = counters.get("pending_retry_of") is not None
        retry_of = counters.pop("pending_retry_of", None)
        timestamp = utc_now()
        generation_status = "NOT_REQUESTED_REQUEST_FAILED"
        response_received = False
        try:
            raw = client.chat.completions.with_raw_response.create(
                **call["request_body"],
                extra_headers=call["extra_headers"],
                extra_body=call["extra_body"],
                timeout=60,
            )
            if raw.status_code < 200 or raw.status_code >= 300:
                raise RawHTTPStatusError(raw)
            response_received = True
            response = raw.http_response.json()
            response_name = (
                "sanitized_generator_response.json"
                if role == "generator"
                else "sanitized_evaluator_response.json"
            )
            write_json_new(execution_dir / response_name, response, secret=secret)
            if not isinstance(response, dict):
                raise a1.ResponseValidationError("SDK raw response did not parse to an object")
            a1.assert_secret_free(response, secret=secret)
            generation, generation_status = generation_metadata(response.get("id"), key=secret)
            cost, billing_status = cost_decision(
                role=role,
                request_body=call["request_body"],
                response=response,
                generation=generation,
                error=None,
            )
            metadata = merged_metadata(response, generation)
            attempt = {
                "attempt_index": index,
                "role": role,
                "is_retry": is_retry,
                "retry_of_attempt_index": retry_of,
                "timestamp_utc": timestamp,
                "request_model_id": call["request_body"]["model"],
                "expected_canonical_slug": required_canonical_slug,
                "http_status": raw.status_code,
                "openrouter_error_code": None,
                "openrouter_error_type": None,
                "sanitized_error_body": None,
                "response_model": response.get("model"),
                "generation_id": response.get("id"),
                "generation_metadata_status": generation_status,
                "provider_observed": metadata.get("provider") or metadata.get("provider_name"),
                "fallback_observed": bool(metadata.get("fallback")),
                "cost_usd": cost,
                "billing_status": billing_status,
            }
            settle_attempt(
                execution_dir=execution_dir,
                ledger=ledger,
                run_id=run_id,
                attempt=attempt,
                ledger_state=ledger_state,
                secret=secret,
            )
            return response, metadata, billing_status
        except StopGate:
            raise
        except Exception as exc:
            error_info = sanitize_exception(exc, secret=secret)
            if response_received:
                error_info["http_status"] = 200
                error_info["sanitized_error_body"] = {
                    "message": str(exc).replace(secret, "[REDACTED]") if secret else str(exc)
                }
            cost, billing_status = cost_decision(
                role=role,
                request_body=call["request_body"],
                response=None,
                generation=None,
                error=error_info,
            )
            attempt = {
                "attempt_index": index,
                "role": role,
                "is_retry": is_retry,
                "retry_of_attempt_index": retry_of,
                "timestamp_utc": timestamp,
                "request_model_id": call["request_body"]["model"],
                "expected_canonical_slug": required_canonical_slug,
                "http_status": error_info["http_status"],
                "openrouter_error_code": error_info["openrouter_error_code"],
                "openrouter_error_type": error_info["openrouter_error_type"],
                "sanitized_error_body": error_info["sanitized_error_body"],
                "response_model": None,
                "generation_id": error_info["request_id"],
                "generation_metadata_status": generation_status,
                "provider_observed": None,
                "fallback_observed": None,
                "cost_usd": cost,
                "billing_status": billing_status,
            }
            error_name = (
                "sanitized_generator_error.json"
                if role == "generator"
                else "sanitized_evaluator_error.json"
            )
            error_path = execution_dir / error_name
            if not error_path.exists():
                write_json_new(error_path, error_info, secret=secret)
            settle_attempt(
                execution_dir=execution_dir,
                ledger=ledger,
                run_id=run_id,
                attempt=attempt,
                ledger_state=ledger_state,
                secret=secret,
            )
            if isinstance(exc, a1.ResponseValidationError):
                raise
            code = error_info["http_status"]
            if code in TRANSIENT and not counters["retry_used"] and counters["attempts"] < 3:
                counters["retry_used"] = True
                counters["pending_retry_of"] = index
                continue
            if code == 402:
                raise StopGate("NOT_EXECUTED_INSUFFICIENT_CREDIT", "OpenRouter returned HTTP 402") from exc
            if code in {401, 403}:
                raise StopGate("NOT_EXECUTED_CREDENTIAL_REJECTED", f"OpenRouter returned HTTP {code}") from exc
            if code is None:
                raise StopGate("NOT_EXECUTED_NETWORK_POLICY_BLOCKED", type(exc).__name__) from exc
            if billing_status == "CONSERVATIVE_UNVERIFIED":
                raise StopGate(
                    "STOPPED_AT_ACCOUNTING_EVIDENCE_GATE",
                    f"HTTP {code} attempt billing is unverified",
                    verdict="AMENDMENT_DECISION_REQUIRED",
                ) from exc
            raise StopGate(
                "FAIL_OPENROUTER_INCOMPATIBLE",
                f"{role} dispatch failed with HTTP {code}",
            ) from exc


def verify_manifest(manifest_path: Path) -> None:
    root = manifest_path.parent
    for line in manifest_path.read_text(encoding="utf-8").splitlines():
        if not line.strip() or " *" not in line:
            raise ValueError("invalid manifest line")
        expected, relative = line.split(" *", 1)
        path = root / Path(relative)
        if not path.is_file() or sha256_bytes(path.read_bytes()) != expected:
            raise ValueError(f"manifest verification failed: {relative}")


def scan_delivery_secrets(root: Path, *, secret: str) -> None:
    secret_patterns = (
        b"sk-or-" + b"v1-",
        b"Authorization:" + b" Bearer",
    )
    for path in sorted(item for item in root.rglob("*") if item.is_file()):
        if path.name in {"r004_handoff.zip", "r004_handoff.zip.sha256"}:
            continue
        data = path.read_bytes()
        if secret and secret.encode("utf-8") in data:
            raise a1.SecretLeakError(f"credential detected in {path}")
        lowered = data.lower()
        if any(pattern.lower() in lowered for pattern in secret_patterns):
            raise a1.SecretLeakError(f"secret pattern detected in {path}")


def finalize(
    *,
    execution_dir: Path,
    implementation_dir: Path,
    run_id: str,
    result: dict[str, Any],
    ledger_state: dict[str, Any],
    reconciliation: dict[str, Any] | None,
    controller_attempt_count: int,
    secret: str,
) -> dict[str, Any]:
    cost_events_path = execution_dir / "openrouter_cost_events.jsonl"
    if not cost_events_path.exists():
        write_text_new(cost_events_path, "", secret=secret)
    accounting_errors: list[str] = []
    try:
        cost_events = read_jsonl(cost_events_path)
    except Exception as exc:
        cost_events = []
        accounting_errors.append(f"cost events unreadable: {type(exc).__name__}")
    attempts: list[dict[str, Any]] = []
    attempts_dir = execution_dir / "attempts"
    if attempts_dir.exists():
        for path in sorted(attempts_dir.glob("attempt_*.json")):
            try:
                value = json.loads(path.read_text(encoding="utf-8"))
                if not isinstance(value, dict):
                    raise ValueError("attempt is not an object")
                attempts.append(value)
            except Exception as exc:
                accounting_errors.append(
                    f"attempt unreadable {path.name}: {type(exc).__name__}"
                )
    try:
        a1_cost = sum(
            (Decimal(str(item["cost_usd"])) for item in cost_events), Decimal("0")
        )
    except Exception as exc:
        a1_cost = Decimal("0")
        accounting_errors.append(f"cost total invalid: {type(exc).__name__}")
    result["billable_attempt_count"] = controller_attempt_count
    result["a1_cost_usd"] = float(a1_cost)
    result["cp0_19_closing_cumulative_cost_usd"] = float(ledger_state["running"])
    result["attempt_accounting_consistent"] = (
        not accounting_errors
        and len(attempts) == len(cost_events) == controller_attempt_count
    )
    try:
        ledger_count: int | None = _ledger_attempt_count(LEDGER, run_id)
        closing_ledger_hash: str | None = sha256_bytes(LEDGER.read_bytes())
    except Exception as exc:
        ledger_count = None
        closing_ledger_hash = None
        accounting_errors.append(f"ledger unreadable: {type(exc).__name__}")
    result["ledger_accounting_consistent"] = (
        ledger_count is not None and ledger_count == controller_attempt_count
    )
    if result["verdict"] == "PASS_OPENROUTER_COMPATIBLE" and any(
        item.get("billing_status") == "CONSERVATIVE_UNVERIFIED" for item in attempts
    ):
        result["execution_status"] = "STOPPED_AT_ACCOUNTING_EVIDENCE_GATE"
        result["verdict"] = "AMENDMENT_DECISION_REQUIRED"
        result["minimal_deviation"] = "one or more attempt costs are conservative and unverified"
        result["next_action"] = None
    if not (
        result["attempt_accounting_consistent"] and result["ledger_accounting_consistent"]
    ):
        result["execution_status"] = "NOT_EXECUTED_CP0_19_LEDGER_UNAVAILABLE"
        result["verdict"] = "NOT_EXECUTED_CP0_19_LEDGER_UNAVAILABLE"
        detail = "attempt/cost/ledger/controller count mismatch"
        if accounting_errors:
            detail += "; " + "; ".join(accounting_errors)
        result["minimal_deviation"] = detail
        result["next_action"] = None

    write_json_new(
        execution_dir / "openrouter_cost_accounting.json",
        {
            "attempts": cost_events,
            "a1_cost_usd": a1_cost,
            "opening_cumulative_usd": ledger_state["opening"],
            "closing_cumulative_usd": ledger_state["running"],
        },
        secret=secret,
    )
    write_json_new(
        execution_dir / "cp0_19_ledger_append_receipt.json",
        {
            "ledger_path": str(LEDGER),
            "opening_ledger_sha256": ledger_state["opening_hash"],
            "closing_ledger_sha256": closing_ledger_hash,
            "opening_cumulative_usd": ledger_state["opening"],
            "closing_cumulative_usd": ledger_state["running"],
            "reconciliation": reconciliation,
            "attempt_event_count": ledger_count,
            "attempt_events_appended_by_this_process": ledger_state["attempt_events_appended"],
        },
        secret=secret,
    )
    validate_result_schema(result)
    write_json_new(execution_dir / "OpenRouter_A1_Preflight_Result.json", result, secret=secret)
    return_text = "\n".join(
        [
            "# OpenRouter A1 r004 Preflight Return To Chat",
            "",
            f"- execution status: {result['execution_status']}",
            f"- verdict: {result['verdict']}",
            f"- required calls succeeded: {result['required_call_success_count']}/2",
            f"- billable attempts: {result['billable_attempt_count']}",
            f"- retry used: {str(result['retry_used']).lower()}",
            f"- A1 cost USD: {result['a1_cost_usd']}",
            f"- next action: {result['next_action']}",
        ]
    ) + "\n"
    write_text_new(
        execution_dir / "OpenRouter_A1_Preflight_Return_To_Chat.md",
        return_text,
        secret=secret,
    )
    scan_delivery_secrets(execution_dir, secret=secret)
    manifest = a1.build_manifest(execution_dir)
    verify_manifest(manifest)
    archive = a1.build_handoff_zip(execution_dir, manifest)
    with zipfile.ZipFile(archive) as bundle:
        names = bundle.namelist()
        if len(names) != len(set(names)) or any(
            Path(name).is_absolute() or ".." in Path(name).parts for name in names
        ):
            raise ValueError("unsafe or duplicate ZIP entries")
        if "r004_handoff.zip" in names or "r004_handoff.zip.sha256" in names:
            raise ValueError("ZIP self-reference detected")
        for name in names:
            data = bundle.read(name)
            if secret and secret.encode("utf-8") in data:
                raise a1.SecretLeakError(f"credential detected in ZIP entry {name}")
            if (b"sk-or-" + b"v1-") in data.lower():
                raise a1.SecretLeakError(f"OpenRouter key pattern detected in ZIP entry {name}")
    archive_hash = sha256_bytes(archive.read_bytes())
    write_text_new(
        execution_dir / "r004_handoff.zip.sha256",
        f"{archive_hash} *r004_handoff.zip\n",
        secret=secret,
    )
    if sha256_bytes(archive.read_bytes()) != archive_hash:
        raise ValueError("ZIP hash verification failed")
    return {
        "result": result,
        "manifest": str(manifest),
        "handoff_zip": str(archive),
        "handoff_zip_sha256": archive_hash,
        "implementation_directory": str(implementation_dir),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--execution-dir", type=Path, required=True)
    parser.add_argument("--implementation-dir", type=Path, required=True)
    args = parser.parse_args()
    execution_dir = args.execution_dir.resolve()
    implementation_dir = args.implementation_dir.resolve()
    run_id = validate_run_paths(execution_dir, implementation_dir)
    result = initial_result(execution_dir, implementation_dir)
    secret = ""
    reconciliation: dict[str, Any] | None = None
    opening = Decimal("0")
    ledger_state = {
        "opening": opening,
        "running": opening,
        "opening_hash": None,
        "current_hash": None,
        "attempt_events_appended": 0,
    }
    counters = {"attempts": 0, "retry_used": False}

    generator_call = a1.build_generator_call_spec()
    evaluator_template = a1.build_evaluator_call_spec("<GENERATOR_ANSWER_RUNTIME_VALUE>")

    try:
        try:
            secret = os.environ["OPENROUTER_API_KEY"]
        except KeyError as exc:
            raise StopGate(
                "NOT_EXECUTED_MISSING_OPENROUTER_API_KEY",
                "OPENROUTER_API_KEY is absent or empty",
            ) from exc
        if not secret:
            raise StopGate(
                "NOT_EXECUTED_MISSING_OPENROUTER_API_KEY",
                "OPENROUTER_API_KEY is absent or empty",
            )
        codex_log_root = Path(os.environ.get("CODEX_HOME") or (Path.home() / ".codex"))
        validate_storage_headroom(
            [a1.PROJECT_ROOT, Path(os.environ["TEMP"]), codex_log_root],
            minimum_bytes=MINIMUM_STORAGE_BYTES,
        )
        if not LEDGER.is_file() or not os.access(LEDGER, os.R_OK | os.W_OK):
            raise StopGate(
                "NOT_EXECUTED_CP0_19_LEDGER_UNAVAILABLE",
                "CP0-19 ledger is not readable and appendable",
            )
        state = a1.read_budget_state(LEDGER)
        opening = Decimal(str(state["opening_cumulative_usd"]))
        ledger_state.update(
            {
                "opening": opening,
                "running": opening,
                "opening_hash": state["opening_ledger_sha256"],
                "current_hash": state["opening_ledger_sha256"],
            }
        )
        result["cp0_19_opening_cumulative_cost_usd"] = float(opening)
        estimate = a1.estimate_normal_path_cost(
            generator_call["request_body"], evaluator_template["request_body"]
        )
        admission = a1.admit_budget(opening=opening, normal_estimate=estimate)
        if admission["decision"] != "ADMITTED":
            raise StopGate("NOT_EXECUTED_A1_COST_ADMISSION_FAILED", admission["decision"])

        write_json_new(
            execution_dir / "OpenRouter_A1_Synthetic_Fixture.json", a1.FIXTURE, secret=""
        )
        write_json_new(
            execution_dir / "sanitized_generator_request.json", generator_call, secret=""
        )
        write_json_new(
            execution_dir / "sanitized_evaluator_request.json", evaluator_template, secret=""
        )

        reconciliation_event = a1.build_r003_reconciliation_event(
            SOURCE_RUN_ID, R003_MANIFEST_SHA256
        )
        reconciliation = ensure_reconciliation(
            LEDGER,
            reconciliation_event,
            expected_opening_hash=ledger_state["current_hash"],
        )
        ledger_state["current_hash"] = sha256_bytes(LEDGER.read_bytes())

        try:
            catalog = http_json(a1.OPENROUTER_BASE_URL + "/models")
        except Exception as exc:
            raise StopGate(
                "NOT_EXECUTED_NETWORK_POLICY_BLOCKED",
                f"model catalog: {type(exc).__name__}",
            ) from exc
        catalog_report = a1.inspect_catalog(catalog)
        write_json_new(
            execution_dir / "openrouter_model_catalog_assertions.json",
            catalog_report,
            secret=secret,
        )
        assertions = a1.validate_catalog(catalog)
        client = a1.create_openrouter_client(secret)

        result["generator_dispatch_status"] = "DISPATCHED"
        generator_response, generator_metadata_value, generator_billing = dispatch_role(
            client=client,
            call=generator_call,
            role="generator",
            required_canonical_slug=a1.GENERATOR_CANONICAL_SLUG,
            execution_dir=execution_dir,
            ledger=LEDGER,
            run_id=run_id,
            counters=counters,
            ledger_state=ledger_state,
            secret=secret,
        )
        parsed_generator = a1.validate_generator_response(generator_response)
        identity = a1.validate_provider_identity(
            requested_model=assertions["generator"]["id"],
            required_canonical_slug=assertions["generator"]["canonical_slug"],
            response_model=generator_response.get("model"),
            openrouter_metadata=generator_metadata_value,
        )
        result["generator_observed_model"] = generator_response.get("model")
        result["generator_system_fingerprint"] = parsed_generator["system_fingerprint"]
        result["generator_system_fingerprint_status"] = parsed_generator[
            "system_fingerprint_status"
        ]
        result["generator_schema_pass"] = True
        if parsed_generator["normalized_answer"] != "lantern":
            raise StopGate(
                "FAIL_OPENROUTER_INCOMPATIBLE",
                "synthetic generator answer assertion failed",
            )
        result["generator_answer_assertion_pass"] = True
        result["required_call_success_count"] = 1
        result["providers_observed"] = identity["providers_observed"]
        result["fallback_observed"] = identity["fallback_observed"]
        if ledger_state["running"] - opening >= Decimal("0.05"):
            raise StopGate(
                "NOT_EXECUTED_A1_HARD_COST_CEILING_REACHED",
                "generator consumed A1 hard ceiling",
            )

        evaluator_call = a1.build_evaluator_call_spec(parsed_generator["final_answer"])
        result["evaluator_dispatch_status"] = "DISPATCHED"
        evaluator_response, evaluator_metadata_value, evaluator_billing = dispatch_role(
            client=client,
            call=evaluator_call,
            role="evidence_support_evaluator",
            required_canonical_slug=a1.EVALUATOR_CANONICAL_SLUG,
            execution_dir=execution_dir,
            ledger=LEDGER,
            run_id=run_id,
            counters=counters,
            ledger_state=ledger_state,
            secret=secret,
        )
        parsed_evaluator = a1.validate_evaluator_response(evaluator_response)
        identity_evaluator = a1.validate_provider_identity(
            requested_model=assertions["evaluator"]["id"],
            required_canonical_slug=assertions["evaluator"]["canonical_slug"],
            response_model=evaluator_response.get("model"),
            openrouter_metadata=evaluator_metadata_value,
        )
        result["evaluator_observed_model"] = evaluator_response.get("model")
        result["evaluator_system_fingerprint"] = parsed_evaluator["system_fingerprint"]
        result["evaluator_system_fingerprint_status"] = parsed_evaluator[
            "system_fingerprint_status"
        ]
        result["evaluator_structured_output_pass"] = True
        if parsed_evaluator["label"] != "SUPPORTED":
            raise StopGate(
                "FAIL_OPENROUTER_INCOMPATIBLE",
                "evidence-support evaluator did not return SUPPORTED",
            )
        result["evidence_support_pass"] = True
        result["required_call_success_count"] = 2
        result["providers_observed"] = list(
            dict.fromkeys(
                result["providers_observed"] + identity_evaluator["providers_observed"]
            )
        )
        result["fallback_observed"] = (
            result["fallback_observed"] or identity_evaluator["fallback_observed"]
        )
        result["execution_status"] = "EXECUTED"
        result["verdict"] = "PASS_OPENROUTER_COMPATIBLE"
        result["next_action"] = (
            "RESUME_EXISTING_SEALED_NATURAL_ONLY_RGB_CLUSTER_FROM_CURRENT_CONTROL_STATE"
        )
        if generator_billing == "CONSERVATIVE_UNVERIFIED" or evaluator_billing == "CONSERVATIVE_UNVERIFIED":
            result["execution_status"] = "STOPPED_AT_ACCOUNTING_EVIDENCE_GATE"
            result["verdict"] = "AMENDMENT_DECISION_REQUIRED"
            result["minimal_deviation"] = "successful response cost evidence unavailable"
            result["next_action"] = None
    except a1.CatalogIdentityError as exc:
        result["execution_status"] = "STOPPED_AT_MODEL_CATALOG_GATE"
        result["verdict"] = "AMENDMENT_DECISION_REQUIRED"
        result["minimal_deviation"] = str(exc)
    except a1.ResponseValidationError as exc:
        result["execution_status"] = "STOPPED_AT_RESPONSE_CONTRACT_GATE"
        result["verdict"] = "AMENDMENT_DECISION_REQUIRED"
        result["minimal_deviation"] = str(exc)
    except StopGate as exc:
        result["execution_status"] = exc.status
        result["verdict"] = exc.verdict
        result["minimal_deviation"] = exc.detail
    except Exception as exc:
        result["execution_status"] = "NOT_EXECUTED_LOCAL_REPAIR_OR_TEST_FAILURE"
        result["verdict"] = "NOT_EXECUTED_LOCAL_REPAIR_OR_TEST_FAILURE"
        result["minimal_deviation"] = type(exc).__name__
    finally:
        result["billable_attempt_count"] = counters["attempts"]
        result["retry_used"] = counters["retry_used"]
        if result["generator_dispatch_status"] == "DISPATCHED" and result[
            "required_call_success_count"
        ] == 0:
            result.update(a1.undispatched_evaluator_state())
        if result["generator_system_fingerprint_status"] is None:
            if result["generator_dispatch_status"] == "DISPATCHED":
                result["generator_system_fingerprint_status"] = observed_fingerprint_status(
                    execution_dir / "sanitized_generator_response.json"
                )
        if result["evaluator_system_fingerprint_status"] is None:
            if result["evaluator_dispatch_status"] == "DISPATCHED":
                result["evaluator_system_fingerprint_status"] = observed_fingerprint_status(
                    execution_dir / "sanitized_evaluator_response.json"
                )
            elif result["evaluator_dispatch_status"] is not None:
                result["evaluator_system_fingerprint_status"] = "NOT_OBSERVED_NOT_DISPATCHED"
        payload = finalize(
            execution_dir=execution_dir,
            implementation_dir=implementation_dir,
            run_id=run_id,
            result=result,
            ledger_state=ledger_state,
            reconciliation=reconciliation,
            controller_attempt_count=counters["attempts"],
            secret=secret,
        )
        print(json.dumps(a1.json_number_ready(payload), ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
