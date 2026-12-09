from __future__ import annotations

import hashlib
import json
import os
import secrets
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

from openai import OpenAI

import openrouter_a1 as a1


CONTRACT_ID = "cp0_02_03_a1_openrouter_provider_compatibility_r003"
EXECUTION_ROOT = a1.PROJECT_ROOT / "execution"
LEDGER = (
    EXECUTION_ROOT
    / "natural_rgb_first_formal_cluster"
    / "r001"
    / "budget_events.jsonl"
)
TRANSIENT = {408, 429, 500, 502, 503, 504, 524, 529}


class StopGate(RuntimeError):
    def __init__(self, status: str, detail: str, *, verdict: str | None = None) -> None:
        super().__init__(detail)
        self.status = status
        self.detail = detail
        self.verdict = verdict or status


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def decimal_text(value: Decimal) -> str:
    return format(value, "f")


def json_ready(value: Any) -> Any:
    if isinstance(value, Decimal):
        return decimal_text(value)
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        return {str(key): json_ready(item) for key, item in value.items()}
    if isinstance(value, list):
        return [json_ready(item) for item in value]
    return value


def write_json(path: Path, value: Any, *, secret: str) -> None:
    prepared = json_ready(value)
    a1.assert_secret_free(prepared, secret=secret)
    path.write_text(
        json.dumps(prepared, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def http_json(url: str, *, key: str | None = None, timeout: int = 45) -> dict[str, Any]:
    headers = {"Accept": "application/json", "User-Agent": "cp0-a1-r003/1"}
    if key is not None:
        headers["Authorization"] = f"Bearer {key}"
    request = urllib.request.Request(url, headers=headers, method="GET")
    with urllib.request.urlopen(request, timeout=timeout) as response:
        payload = json.loads(response.read())
    if not isinstance(payload, dict):
        raise ValueError("HTTP JSON payload is not an object")
    return payload


def contract_text(run_id: str) -> str:
    return f"""# CP0-02/03-A1 OpenRouter Provider Compatibility Amendment r003

- Contract ID: `{CONTRACT_ID}`
- Run ID: `{run_id}`
- Synthetic-only: true
- Supersedes: `cp0_02_03_a1_openrouter_provider_compatibility_r002`
- r002 status: `AMENDMENT_DECISION_REQUIRED / STOPPED_AT_MODEL_CATALOG_GATE`
- Prior r001 status: `SUPERSEDED_BEFORE_EXECUTION / NOT_EXECUTED`

This append-only execution contract preserves the approved r002 request except for the
authorized Step B identity correction. It permits one synthetic
generator call, one evidence-support evaluator call, exact dated OpenAI model slugs,
OpenAI-only upstream routing, no fallback, strict Structured Outputs, metadata enabled,
one shared transient retry at most, three billable attempts absolutely, and CP0-19
budget inheritance. RGB and HotpotQA content access are prohibited.

## Authorized r003 Step B correction

The model catalog gate uses `canonical_slug` to prove each exact dated model identity,
then requires exactly one standard, suffix-free catalog record with id
`openai/gpt-4.1-mini` or `openai/gpt-4.1`. Records whose ids begin with the same standard
id plus `:` are excluded service variants (including `:batch`); their presence does not
create identity ambiguity. Any missing/duplicate standard record or unexpected id is
terminal. Catalog ids are audit selectors only: billable requests continue to send the
exact dated model slug and never substitute an alias or variant id.

The execution rules are immutable after the first network request. Outputs are confined
to this run directory. A verdict terminates the gate immediately.
"""


def initial_result(run_dir: Path) -> dict[str, Any]:
    return {
        "contract_id": CONTRACT_ID,
        "supersedes_contract": "cp0_02_03_a1_openrouter_provider_compatibility_r002",
        "supersedes_unexecuted_contract": "cp0_02_03_a1_openrouter_provider_compatibility_r001",
        "execution_status": None,
        "verdict": None,
        "synthetic_only": True,
        "rgb_access_count": 0,
        "hotpotqa_access_count": 0,
        "normal_billable_call_count": 0,
        "billable_attempt_count": 0,
        "retry_used": False,
        "generator_model_requested": a1.GENERATOR_MODEL,
        "generator_catalog_id": None,
        "generator_canonical_slug": None,
        "generator_seed_field_present": False,
        "evaluator_model_requested": a1.EVALUATOR_MODEL,
        "evaluator_catalog_id": None,
        "evaluator_canonical_slug": None,
        "providers_observed": [],
        "fallback_observed": False,
        "generator_system_fingerprint": None,
        "generator_system_fingerprint_status": None,
        "evaluator_system_fingerprint": None,
        "evaluator_system_fingerprint_status": None,
        "generator_schema_pass": False,
        "generator_answer_assertion_pass": False,
        "evaluator_structured_output_pass": False,
        "evidence_support_pass": False,
        "a1_cost_usd": Decimal("0"),
        "cp0_19_opening_cumulative_cost_usd": None,
        "cp0_19_closing_cumulative_cost_usd": None,
        "output_directory": str(run_dir),
        "next_action": None,
        "minimal_deviation": None,
    }


def status_code(error: BaseException) -> int | None:
    value = getattr(error, "status_code", None)
    if isinstance(value, int):
        return value
    response = getattr(error, "response", None)
    value = getattr(response, "status_code", None)
    return value if isinstance(value, int) else None


def dispatch(
    client: OpenAI,
    call: dict[str, Any],
    *,
    role: str,
    counters: dict[str, Any],
) -> tuple[dict[str, Any], int]:
    while True:
        if counters["attempts"] >= 3:
            raise StopGate("FAIL_OPENROUTER_INCOMPATIBLE", "absolute billable attempt cap reached")
        counters["attempts"] += 1
        attempt_number = counters["attempts"]
        try:
            raw = client.chat.completions.with_raw_response.create(
                **call["request_body"],
                extra_headers=call["extra_headers"],
                extra_body=call["extra_body"],
                timeout=60,
            )
            if raw.status_code != 200:
                raise RuntimeError(f"unexpected HTTP status {raw.status_code}")
            payload = raw.parse(to=dict)
            if not isinstance(payload, dict):
                raise a1.ResponseValidationError("SDK raw response did not parse to an object")
            return payload, attempt_number
        except Exception as exc:
            code = status_code(exc)
            counters["errors"].append(
                {"role": role, "attempt_number": attempt_number, "status_code": code, "type": type(exc).__name__}
            )
            if code in TRANSIENT and not counters["retry_used"] and counters["attempts"] < 3:
                counters["retry_used"] = True
                continue
            if code == 402:
                raise StopGate("NOT_EXECUTED_INSUFFICIENT_CREDIT", "OpenRouter returned HTTP 402") from exc
            if code in {401, 403}:
                raise StopGate("NOT_EXECUTED_CREDENTIAL_REJECTED", f"OpenRouter returned HTTP {code}") from exc
            if code is None:
                raise StopGate("NOT_EXECUTED_NETWORK_POLICY_BLOCKED", type(exc).__name__) from exc
            raise StopGate("FAIL_OPENROUTER_INCOMPATIBLE", f"{role} dispatch failed with HTTP {code}") from exc


def generation_metadata(generation_id: Any, *, key: str) -> dict[str, Any] | None:
    if not isinstance(generation_id, str) or not generation_id:
        return None
    url = a1.OPENROUTER_BASE_URL + "/generation?" + urllib.parse.urlencode({"id": generation_id})
    try:
        return http_json(url, key=key)
    except Exception:
        return None


def merged_metadata(response: dict[str, Any], generation: dict[str, Any] | None) -> dict[str, Any]:
    result: dict[str, Any] = {}
    embedded = response.get("openrouter_metadata")
    if isinstance(embedded, dict):
        result.update(embedded)
    if isinstance(generation, dict):
        data = generation.get("data", generation)
        if isinstance(data, dict):
            for key in ("provider", "provider_name", "model", "model_slug", "total_cost", "provider_attempts", "attempts"):
                if key in data:
                    result[key] = data[key]
    return result


def append_ledger_events(
    *, run_id: str, opening: Decimal, attempts: list[dict[str, Any]], run_dir: Path
) -> dict[str, Any]:
    before = LEDGER.read_bytes()
    running = opening
    lines: list[bytes] = []
    for attempt in attempts:
        running += Decimal(attempt["settled_cost_usd"])
        event = {
            "event": "PROVIDER_PREFLIGHT_ATTEMPT_SETTLED",
            "cost_center": "provider_preflight",
            "contract_id": CONTRACT_ID,
            "run_id": run_id,
            "role": attempt["role"],
            "attempt_number": attempt["attempt_number"],
            "amount_usd": attempt["settled_cost_usd"],
            "post_event_cumulative_settled_usd": decimal_text(running),
            "timestamp_utc": utc_now(),
            "evidence_directory": str(run_dir),
        }
        lines.append((json.dumps(event, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8"))
    if lines:
        with LEDGER.open("ab") as handle:
            for line in lines:
                handle.write(line)
            handle.flush()
            os.fsync(handle.fileno())
    after = LEDGER.read_bytes()
    return {
        "ledger_path": str(LEDGER),
        "opening_ledger_sha256": hashlib.sha256(before).hexdigest(),
        "closing_ledger_sha256": hashlib.sha256(after).hexdigest(),
        "appended_event_count": len(lines),
        "opening_cumulative_usd": decimal_text(opening),
        "closing_cumulative_usd": decimal_text(running),
    }


def manifest(run_dir: Path) -> Path:
    rows = []
    for path in sorted(item for item in run_dir.iterdir() if item.is_file() and item.name != "SHA256SUMS"):
        rows.append(f"{hashlib.sha256(path.read_bytes()).hexdigest()} *{path.name}")
    target = run_dir / "SHA256SUMS"
    target.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return target


def main() -> int:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run_id = f"a1_{stamp}_{secrets.token_hex(4)}"
    run_dir = a1.create_run_directory(EXECUTION_ROOT, utc_stamp=stamp, random_hex=run_id[-8:])
    result = initial_result(run_dir)
    secret = ""
    attempts: list[dict[str, Any]] = []
    provider_metadata: dict[str, Any] = {}
    receipt: dict[str, Any] | None = None
    opening = Decimal("0")

    contract = run_dir / f"CP0-02_03-A1_OpenRouter_Provider_Compatibility_Amendment_r003_{stamp[:8]}.md"
    contract.write_text(contract_text(run_id), encoding="utf-8")
    write_json(run_dir / "OpenRouter_A1_Synthetic_Fixture.json", a1.FIXTURE, secret=secret)
    generator_call = a1.build_generator_call_spec()
    evaluator_template = a1.build_evaluator_call_spec("<GENERATOR_ANSWER_RUNTIME_VALUE>")
    write_json(run_dir / "sanitized_generator_request.json", generator_call, secret=secret)
    write_json(run_dir / "sanitized_evaluator_request.json", evaluator_template, secret=secret)
    (run_dir / "adapter_diff.patch").write_text(
        "--- independent-openrouter-a1-r002\n+++ independent-openrouter-a1-r003\n"
        "+catalog identity selects one suffix-free standard id and excludes variants\n"
        "+base_url=https://openrouter.ai/api/v1\n+credential=OPENROUTER_API_KEY only\n"
        "+metadata header enabled\n+provider routing injected through extra_body\n",
        encoding="utf-8",
    )

    try:
        if not EXECUTION_ROOT.is_dir():
            raise StopGate("NOT_EXECUTED_APPEND_ONLY_ROOT_UNRESOLVED", "execution root is unavailable")
        state = a1.read_budget_state(LEDGER)
        try:
            with LEDGER.open("ab"):
                pass
        except OSError as exc:
            raise StopGate("NOT_EXECUTED_CP0_19_LEDGER_UNAVAILABLE", type(exc).__name__) from exc
        opening = state["opening_cumulative_usd"]
        result["cp0_19_opening_cumulative_cost_usd"] = opening
        estimate = a1.estimate_normal_path_cost(
            generator_call["request_body"], evaluator_template["request_body"]
        )
        admission = a1.admit_budget(opening=opening, normal_estimate=estimate)
        if admission["decision"] != "ADMITTED":
            raise StopGate("NOT_EXECUTED_A1_COST_ADMISSION_FAILED", admission["decision"])

        tests = subprocess.run(
            [sys.executable, "-m", "unittest", "tests.test_openrouter_a1", "-v"],
            cwd=Path(__file__).parent,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=False,
        )
        (run_dir / "narrow_test_output.txt").write_text(tests.stdout, encoding="utf-8")
        if tests.returncode != 0:
            raise StopGate("NOT_EXECUTED_LOCAL_ADMISSION_FAILED", "narrow adapter tests failed")

        try:
            secret = os.environ["OPENROUTER_API_KEY"]
        except KeyError as exc:
            raise StopGate("NOT_EXECUTED_MISSING_OPENROUTER_API_KEY", "credential is absent") from exc
        if not secret:
            raise StopGate("NOT_EXECUTED_MISSING_OPENROUTER_API_KEY", "credential is empty")

        try:
            catalog = http_json(a1.OPENROUTER_BASE_URL + "/models")
        except Exception as exc:
            raise StopGate("NOT_EXECUTED_NETWORK_POLICY_BLOCKED", f"model catalog: {type(exc).__name__}") from exc
        catalog_report = a1.inspect_catalog(catalog)
        write_json(run_dir / "openrouter_model_catalog_assertions.json", catalog_report, secret=secret)
        assertions = a1.validate_catalog(catalog)
        result["generator_catalog_id"] = assertions["generator"]["id"]
        result["generator_canonical_slug"] = assertions["generator"]["canonical_slug"]
        result["evaluator_catalog_id"] = assertions["evaluator"]["id"]
        result["evaluator_canonical_slug"] = assertions["evaluator"]["canonical_slug"]

        client = OpenAI(base_url=a1.OPENROUTER_BASE_URL, api_key=secret)
        counters = {"attempts": 0, "retry_used": False, "errors": []}
        generator_response, generator_attempt = dispatch(client, generator_call, role="generator", counters=counters)
        a1.assert_secret_free(generator_response, secret=secret)
        write_json(run_dir / "sanitized_generator_response.json", generator_response, secret=secret)
        parsed_generator = a1.validate_generator_response(generator_response)
        result["generator_schema_pass"] = True
        result["generator_system_fingerprint"] = parsed_generator["system_fingerprint"]
        result["generator_system_fingerprint_status"] = parsed_generator["system_fingerprint_status"]
        if parsed_generator["normalized_answer"] != "lantern":
            raise StopGate("FAIL_OPENROUTER_INCOMPATIBLE", "synthetic generator answer assertion failed")
        result["generator_answer_assertion_pass"] = True
        generator_generation = generation_metadata(generator_response.get("id"), key=secret)
        generator_meta = merged_metadata(generator_response, generator_generation)
        identity = a1.validate_provider_identity(
            requested_model=a1.GENERATOR_MODEL,
            response_model=generator_response.get("model"),
            openrouter_metadata=generator_meta,
        )
        generator_cost = a1.select_billed_cost(generator_response, generator_generation)
        attempts.append({"role": "generator", "attempt_number": generator_attempt, "settled_cost_usd": decimal_text(generator_cost)})
        provider_metadata["generator"] = generator_meta
        result["providers_observed"] = identity["providers_observed"]
        result["fallback_observed"] = identity["fallback_observed"]
        result["normal_billable_call_count"] = 1

        if sum(Decimal(item["settled_cost_usd"]) for item in attempts) >= Decimal("0.05"):
            raise StopGate("NOT_EXECUTED_A1_HARD_COST_CEILING_REACHED", "generator consumed A1 hard ceiling")

        evaluator_call = a1.build_evaluator_call_spec(parsed_generator["final_answer"])
        write_json(run_dir / "sanitized_evaluator_request.json", evaluator_call, secret=secret)
        evaluator_response, evaluator_attempt = dispatch(client, evaluator_call, role="evaluator", counters=counters)
        a1.assert_secret_free(evaluator_response, secret=secret)
        write_json(run_dir / "sanitized_evaluator_response.json", evaluator_response, secret=secret)
        parsed_evaluator = a1.validate_evaluator_response(evaluator_response)
        result["evaluator_structured_output_pass"] = True
        result["evaluator_system_fingerprint"] = parsed_evaluator["system_fingerprint"]
        result["evaluator_system_fingerprint_status"] = parsed_evaluator["system_fingerprint_status"]
        if parsed_evaluator["label"] != "SUPPORTED":
            raise StopGate("FAIL_OPENROUTER_INCOMPATIBLE", "evidence-support evaluator did not return SUPPORTED")
        result["evidence_support_pass"] = True
        evaluator_generation = generation_metadata(evaluator_response.get("id"), key=secret)
        evaluator_meta = merged_metadata(evaluator_response, evaluator_generation)
        identity_eval = a1.validate_provider_identity(
            requested_model=a1.EVALUATOR_MODEL,
            response_model=evaluator_response.get("model"),
            openrouter_metadata=evaluator_meta,
        )
        evaluator_cost = a1.select_billed_cost(evaluator_response, evaluator_generation)
        attempts.append({"role": "evaluator", "attempt_number": evaluator_attempt, "settled_cost_usd": decimal_text(evaluator_cost)})
        provider_metadata["evaluator"] = evaluator_meta
        result["providers_observed"] = list(dict.fromkeys(result["providers_observed"] + identity_eval["providers_observed"]))
        result["fallback_observed"] = result["fallback_observed"] or identity_eval["fallback_observed"]
        result["normal_billable_call_count"] = 2
        result["billable_attempt_count"] = counters["attempts"]
        result["retry_used"] = counters["retry_used"]
        result["execution_status"] = "EXECUTED"
        result["verdict"] = "PASS_OPENROUTER_COMPATIBLE"
        result["next_action"] = "RESUME_EXISTING_SEALED_NATURAL_ONLY_RGB_CLUSTER_FROM_CURRENT_CONTROL_STATE"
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
    finally:
        if 'counters' in locals():
            result["billable_attempt_count"] = counters["attempts"]
            result["retry_used"] = counters["retry_used"]
        a1_cost = sum((Decimal(item["settled_cost_usd"]) for item in attempts), Decimal("0"))
        result["a1_cost_usd"] = a1_cost
        try:
            receipt = append_ledger_events(run_id=run_id, opening=opening, attempts=attempts, run_dir=run_dir)
            result["cp0_19_closing_cumulative_cost_usd"] = Decimal(receipt["closing_cumulative_usd"])
            write_json(run_dir / "cp0_19_ledger_append_receipt.json", receipt, secret=secret)
        except Exception as exc:
            if result["verdict"] == "PASS_OPENROUTER_COMPATIBLE":
                result["execution_status"] = "NOT_EXECUTED_CP0_19_LEDGER_UNAVAILABLE"
                result["verdict"] = "NOT_EXECUTED_CP0_19_LEDGER_UNAVAILABLE"
                result["minimal_deviation"] = type(exc).__name__
        if provider_metadata:
            write_json(run_dir / "openrouter_provider_metadata.json", provider_metadata, secret=secret)
        write_json(run_dir / "openrouter_cost_accounting.json", {"attempts": attempts, "a1_cost_usd": a1_cost, "opening_cumulative_usd": opening, "closing_cumulative_usd": result["cp0_19_closing_cumulative_cost_usd"]}, secret=secret)
        write_json(run_dir / "OpenRouter_A1_Preflight_Result.json", result, secret=secret)
        return_text = "\n".join([
            "# OpenRouter A1 Preflight Return To Chat",
            "",
            f"- execution status: {result['execution_status']}",
            f"- verdict: {result['verdict']}",
            f"- normal billable calls: {result['normal_billable_call_count']}",
            f"- billable attempts: {result['billable_attempt_count']}",
            f"- A1 cost USD: {decimal_text(Decimal(result['a1_cost_usd']))}",
            f"- next action: {result['next_action']}",
        ]) + "\n"
        a1.assert_secret_free(return_text, secret=secret)
        (run_dir / "OpenRouter_A1_Preflight_Return_To_Chat.md").write_text(return_text, encoding="utf-8")
        target = manifest(run_dir)
        print(json.dumps({"result": json_ready(result), "manifest": str(target)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
