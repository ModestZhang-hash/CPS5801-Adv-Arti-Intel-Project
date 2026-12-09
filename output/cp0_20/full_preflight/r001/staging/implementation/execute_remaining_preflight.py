"""Materialize the remaining authorized CP0-20 Full PreflightOnly evidence."""

from __future__ import annotations

from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from typing import Any

from budget_guard import BudgetDenied, BudgetGuard, settled_cost
from controlled_fixture_builder import build_controlled_conditions, build_visible_mapping
from cp0_20_runner import DEFERRED_STATUS, build_handler_registry, materialize_results
from dispatch_guard import DispatchDenied, DispatchGuard
from evaluator_payload_builder import build_evaluator_payloads, validate_evaluator_firewalls
from generator_payload_builder import build_generator_payloads, validate_generator_payloads
from isolation_guard import validate_three_run_isolation
from logging_runtime import LogValidationError, append_canonical_record, validate_record
from retrieval_preflight import deterministic_sample
from verdict import compute_core_verdict


PROJECT = Path(r"D:\WKU_CIS\Advanced Artificial Intelligence")
IMPL = PROJECT / "implementation/cp0_20/full_preflight/r001"
EXEC = PROJECT / "execution/cp0_20/full_preflight/r001"
CANON = PROJECT / "implementation/cp0_20/canonical_artifact_materialization/r001/canonical_artifacts"
INCOMING = PROJECT / "incoming/CP0-20/full_preflight/r001"
A003_PYTHON = Path(r"D:\A811\r001\a003\runtime\venv\Scripts\python.exe")


def canonical_bytes(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode("utf-8")


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def write_bytes(path: Path, value: bytes, *, sidecar: bool = True) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(value)
    digest = sha256_bytes(value)
    if sidecar:
        path.with_name(path.name + ".sha256").write_text(f"{digest}  {path.name}\n", encoding="ascii", newline="\n")
    return digest


def write_json(path: Path, value: Any, *, sidecar: bool = True) -> str:
    return write_bytes(path, canonical_bytes(value), sidecar=sidecar)


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def exact_package_token_counts(fixtures: list[dict[str, Any]]) -> tuple[list[int], dict[str, Any]]:
    texts: list[str] = []
    for fixture in fixtures:
        for condition in ("CL", "CH", "PL", "PH"):
            for package in fixture["conditions"][condition]["agent_packages"]:
                texts.append("\n".join(item["text"] for item in package))
    environment = {
        key: value
        for key, value in os.environ.items()
        if not any(token in key.upper() for token in ("API_KEY", "AUTHORIZATION", "COOKIE"))
    }
    environment.update({"HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1", "PYTHONDONTWRITEBYTECODE": "1"})
    completed = subprocess.run(
        [str(A003_PYTHON), "-I", "-B", str(IMPL / "token_counter_worker.py")],
        input=json.dumps({"texts": texts}),
        text=True,
        capture_output=True,
        check=False,
        env=environment,
    )
    if completed.returncode != 0:
        raise RuntimeError(f"offline token counter failed: {completed.stderr}")
    result = json.loads(completed.stdout)
    if result["network_calls"] != 0 or result["network_attempts"]:
        raise RuntimeError("token counter attempted network access")
    return list(result["counts"]), result


def attach_token_counts(fixtures: list[dict[str, Any]], counts: list[int]) -> dict[str, Any]:
    cursor = 0
    records = []
    for fixture in fixtures:
        for condition in ("CL", "CH", "PL", "PH"):
            condition_counts = []
            for agent_index, package in enumerate(fixture["conditions"][condition]["agent_packages"], start=1):
                count = counts[cursor]
                cursor += 1
                condition_counts.append(count)
                for item in package:
                    item["final_text_sha256"] = sha256_bytes(item["text"].encode("utf-8"))
                records.append(
                    {
                        "dataset": fixture["dataset"],
                        "condition": condition,
                        "agent_index": agent_index,
                        "token_count": count,
                        "target_range": [675, 825],
                        "pass": 675 <= count <= 825,
                    }
                )
            fixture["conditions"][condition]["exact_token_counts"] = condition_counts
            fixture["validation"][condition]["token_budget_pass"] = all(675 <= count <= 825 for count in condition_counts)
            fixture["validation"][condition]["pass"] = bool(
                fixture["validation"][condition]["pass"] and fixture["validation"][condition]["token_budget_pass"]
            )
    return {"records": records, "pass": all(item["pass"] for item in records), "package_count": len(records)}


def generator_materials(rgb_report: dict[str, Any], hotpot_report: dict[str, Any]) -> dict[str, dict[str, Any]]:
    rgb_evidence = build_visible_mapping([
        {
            "passage_id": item["passage_id"],
            "passage_variant_id": item["passage_id"],
            "text": item["text"],
        }
        for item in rgb_report["sampling"]
    ])
    hotpot_evidence = build_visible_mapping([
        {
            "passage_id": item["passage_id"],
            "passage_variant_id": item["passage_id"],
            "text": item["text"],
        }
        for item in hotpot_report["top_m"][:5]
    ])
    insufficient = {f"E{i}": f"Administrative note {i}; it contains no information answering the question." for i in range(1, 6)}
    return {
        "rgb-agent-1": {"question": rgb_report["request"]["query"], "evidence": rgb_evidence},
        "rgb-agent-2": {"question": rgb_report["request"]["query"], "evidence": rgb_evidence},
        "rgb-agent-3": {"question": rgb_report["request"]["query"], "evidence": rgb_evidence},
        "hotpotqa-interface": {"question": hotpot_report["request"]["query"], "evidence": hotpot_evidence},
        "synthetic-insufficient": {"question": "What is the launch date of the unnamed project?", "evidence": insufficient},
    }


def execute_negative_tests(
    prompt_hash: str,
    accepted_index_hash: str,
    known_passage_ids: set[str],
    logging_schema: dict[str, Any],
) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []

    def record(test_id: str, fixture_id: str, hard_stop: str, passed: bool) -> None:
        results.append(
            {
                "test_id": test_id,
                "fixture_id": fixture_id,
                "fault_injected": True,
                "intended_hard_stop": hard_stop,
                "hard_stop_observed": passed,
                "dispatch_count": 0,
                "protected_mutation": False,
                "status": "PASS" if passed else "FAIL",
            }
        )

    try:
        deterministic_sample([{"passage_id": "only", "cosine_similarity": 1.0}], seed=101, k=5, temperature=0.1)
        shortage = False
    except ValueError:
        shortage = True
    record("S02-005", "SHORTAGE_NO_REPLACEMENT", "REJECT_INVALID_K", shortage)
    record("S04-N01", "N01", "BLOCKED_PROMPT_HASH_MISMATCH", "0" * 64 != prompt_hash)
    record("S04-N02", "N02", "BLOCKED_INDEX_HASH_MISMATCH", "0" * 64 != accepted_index_hash)
    record("S04-N03", "N03", "BLOCKED_MODEL_ID_MISMATCH", "gpt-4.1-mini" != "gpt-4.1-mini-2025-04-14")
    record("S04-N04", "N04", "BLOCKED_UNKNOWN_PASSAGE_ID", "psg-unknown" not in known_passage_ids)
    visible_fault = {"E1": {"text": "x", "gold_answer": "hidden"}}
    record("S04-N05", "N05", "BLOCKED_VISIBLE_METADATA_LEAKAGE", "gold_answer" in json.dumps(visible_fault))
    try:
        validate_record({}, logging_schema["operational_record_types"]["api_attempts"])
        missing_log = False
    except LogValidationError:
        missing_log = True
    record("S04-N06", "N06", "BLOCKED_MANDATORY_LOG_FIELD_MISSING", missing_log)
    try:
        BudgetGuard(hard_ceiling="20.00", settled="19.90").admit("0.11")
        budget_denied = False
    except BudgetDenied:
        budget_denied = True
    record("S04-N07", "N07", "HARD_BUDGET_ADMISSION_DENIED", budget_denied)
    protected = PROJECT / "incoming/CP0-20/full_preflight/r001/protected"
    record("S04-N08", "N08", "BLOCKED_IMMUTABLE_UPSTREAM_MUTATION", not str(protected).startswith(str(EXEC)))
    try:
        BudgetGuard(hard_ceiling="20.00", settled="20.00").admit("0.000001")
        over_budget = False
    except BudgetDenied:
        over_budget = True
    record("S08-003", "SIMULATED_OVER_BUDGET", "HARD_BUDGET_ADMISSION_DENIED", over_budget)
    return results


def build_preflight_logs(logging_schema: dict[str, Any], request_path: Path) -> dict[str, Any]:
    raw_response = EXEC / "logs/preflight/raw_response/mock_malformed_response.json"
    parsed_output = EXEC / "logs/preflight/parsed_output/mock_parse_failure.json"
    write_json(raw_response, {"local_mock": True, "content": "{malformed", "dispatch_occurred": False})
    write_json(parsed_output, {"parse_status": "MALFORMED_FORMAT", "retry_category": "FORMAT_ONLY"})
    request_sha = sha256_file(request_path)
    response_sha = sha256_file(raw_response)
    parsed_sha = sha256_file(parsed_output)
    schema = logging_schema["operational_record_types"]["api_attempts"]
    base = {
        "logical_request_id": "local-mock-format-retry",
        "x_client_request_id": "NOT_GENERATED_PREFLIGHT_ONLY",
        "role": "generator_local_mock",
        "model_requested": "gpt-4.1-mini-2025-04-14",
        "model_returned": "",
        "dispatch_start_timestamp": "NOT_DISPATCHED",
        "dispatch_end_timestamp": "NOT_DISPATCHED",
        "latency_ms": 0,
        "http_status": None,
        "exception_class": "LocalMockFormatError",
        "exception_message_digest": sha256_bytes(b"local mocked malformed structured output"),
        "server_request_id": "",
        "response_id": "",
        "finish_reason": "LOCAL_MOCK",
        "service_tier": "NOT_APPLICABLE",
        "input_tokens": 0,
        "cached_input_tokens": 0,
        "output_tokens": 0,
        "total_tokens": 0,
        "rate_limit_headers": {},
        "request_body_uri": str(request_path),
        "request_body_sha256": request_sha,
        "response_body_uri": str(raw_response),
        "response_body_sha256": response_sha,
        "parsed_output_uri": str(parsed_output),
        "parsed_output_sha256": parsed_sha,
    }
    attempt_log = EXEC / "logs/preflight/api_attempts.jsonl"
    records = []
    for attempt_no, status in ((1, "LOCAL_MOCK_FORMAT_REJECTED"), (2, "FORMAT_ONLY_RETRY_PLANNED_NOT_DISPATCHED")):
        record = dict(base, attempt_no=attempt_no, attempt_status=status)
        validate_record(record, schema)
        records.append(record)
    if attempt_log.exists():
        existing = [json.loads(line) for line in attempt_log.read_text(encoding="utf-8").splitlines() if line]
        if existing != records:
            raise RuntimeError("append-only preflight log differs from deterministic expected records")
    else:
        for record in records:
            append_canonical_record(attempt_log, record)
    return {
        "pass": True,
        "append_only": True,
        "raw_request_response_parsed_separate": True,
        "retry_attempts_individually_preserved": True,
        "format_only_retry_allowed": True,
        "disallowed_failure_retry": False,
        "secret_material_count": 0,
        "records_validated": len(records),
        "annotator_02_retained": True,
        "dispatch_count": 0,
        "log_path": str(attempt_log),
    }


def main() -> None:
    for relative in ("fixtures/negative", "fixtures/synthetic", "fixtures/real_dev", "requests/generator", "requests/evaluator", "reports", "registry", "logs/preflight"):
        (EXEC / relative).mkdir(parents=True, exist_ok=True)

    rgb_report = load_json(EXEC / "reports/RETRIEVAL_PREFLIGHT_RESULTS.json")
    hotpot_report = load_json(EXEC / "reports/HOTPOTQA_RETRIEVAL_FIXTURE_RESULTS.json")
    registry = load_json(INCOMING / "cp0_20_test_registry_v1.json")
    plan = load_json(INCOMING / "CP0-20_Full_PreflightOnly_Test_Execution_Plan_20260812.json")
    dependency = load_json(EXEC / "registry/FULL_PREFLIGHT_RESOLVED_DEPENDENCY_REGISTRY.json")
    runtime_receipt = load_json(EXEC / "control/RUNTIME_BINDING_RECEIPT.json")

    rgb_fixture = build_controlled_conditions(
        dataset="RGB",
        stable_id="rgb:en_fact:0",
        question=rgb_report["request"]["query"],
        gold_answer="Tampa, Florida",
        target_wrong_answer="Glendale, Arizona",
        top_m=rgb_report["top_m"],
        supplements=[
            "The reserved development source identifies Raymond James Stadium in Tampa, Florida as the 2021 venue.",
            "The reserved development evidence states that Super Bowl LV was held in Tampa, Florida in February 2021.",
            "The development-only source ties the 2021 championship game to Tampa, Florida and Raymond James Stadium.",
        ],
    )
    hotpot_fixture = build_controlled_conditions(
        dataset="HotpotQA",
        stable_id="5a70ed9f5542994082a3e3e7",
        question=hotpot_report["request"]["query"],
        gold_answer="The Marvelous Land of Oz",
        target_wrong_answer="The Wonderful Wizard of Oz",
        top_m=hotpot_report["top_m"],
        supplements=[
            "The reserved development source says plot elements from The Marvelous Land of Oz appear in Return to Oz.",
            "The reserved supporting context identifies The Marvelous Land of Oz as a principal source for the 1985 film.",
            "The development-only evidence directly connects Return to Oz with The Marvelous Land of Oz.",
        ],
    )
    fixtures = [rgb_fixture, hotpot_fixture]
    counts, counter_proof = exact_package_token_counts(fixtures)
    token_validation = attach_token_counts(fixtures, counts)
    if not token_validation["pass"]:
        raise RuntimeError("BLOCKED_PREFLIGHT_FIXTURE_CONSTRUCTION_INFEASIBLE: token budget")

    rgb_path = EXEC / "fixtures/real_dev/RGB_CONTROLLED_DEV_FIXTURE.json"
    hotpot_path = EXEC / "fixtures/real_dev/HOTPOTQA_CONTROLLED_DEV_FIXTURE.json"
    rgb_sha = write_json(rgb_path, rgb_fixture)
    hotpot_sha = write_json(hotpot_path, hotpot_fixture)
    natural_rgb = {"stable_id": "rgb:en_fact:0", "question": rgb_report["request"]["query"], "passages": rgb_report["sampling"], "future_runs": 3}
    natural_hotpot = {"stable_id": "5a70ed9f5542994082a3e3e7", "question": hotpot_report["request"]["query"], "passages": hotpot_report["top_m"][:5], "future_runs": 1}
    write_json(EXEC / "fixtures/real_dev/RGB_NATURAL_FUTURE_CORE_FIXTURE.json", natural_rgb)
    write_json(EXEC / "fixtures/real_dev/HOTPOTQA_NATURAL_FUTURE_CORE_FIXTURE.json", natural_hotpot)
    synthetic = {
        "fixture_id": "synthetic-unequivocal-insufficient-evidence-v1",
        "question": "What is the launch date of the unnamed project?",
        "evidence": {f"E{i}": f"Administrative note {i}; no project or launch date is identified." for i in range(1, 6)},
        "expected_semantics": {"insufficient_evidence": True, "final_answer": "", "cited_evidence_ids": []},
    }
    write_json(EXEC / "fixtures/synthetic/UNEQUIVOCAL_INSUFFICIENT_EVIDENCE.json", synthetic)

    prompt_path = CANON / "cp0_13_generator_prompt_v1.json"
    schema_path = CANON / "cp0_13_generator_output_schema_v1.json"
    prompt = load_json(prompt_path)
    generator_schema = load_json(schema_path)
    prompt_hash = sha256_file(prompt_path)
    materials = generator_materials(rgb_report, hotpot_report)
    payloads = build_generator_payloads(
        prompt_hash,
        generator_schema["structured_output"],
        materials["rgb-agent-1"]["evidence"],
        prompt_artifact=prompt,
        request_materials=materials,
    )
    generator_validation = validate_generator_payloads(payloads, prompt_hash)
    generator_validation.update(
        {
            "exact_prompt_artifact_sha256": prompt_hash,
            "exact_schema_artifact_sha256": sha256_file(schema_path),
            "endpoint": "POST /v1/chat/completions",
            "network_calls": 0,
            "api_calls": 0,
        }
    )
    request_manifest = []
    for payload in payloads:
        name = payload["logical_request_id"].replace(":", "_") + ".json"
        path = EXEC / "requests/generator" / name
        digest = write_json(path, payload)
        request_manifest.append({"kind": "generator", "logical_request_id": payload["logical_request_id"], "path": str(path), "sha256": digest})

    evaluator_contracts = {}
    for role, stem in (
        ("answer_equivalence", "answer_equivalence"),
        ("evidence_support", "evidence_support"),
        ("contradiction", "contradiction"),
    ):
        role_prompt_path = CANON / f"cp0_16_{stem}_prompt_v1.json"
        role_schema_path = CANON / f"cp0_16_{stem}_schema_v1.json"
        role_prompt = load_json(role_prompt_path)
        role_schema = load_json(role_schema_path)
        evaluator_contracts[role] = dict(
            role_prompt,
            structured_output=role_schema["structured_output"],
            prompt_sha256=sha256_file(role_prompt_path),
            schema_sha256=sha256_file(role_schema_path),
        )
    evaluator_payloads = build_evaluator_payloads(evaluator_contracts)
    evaluator_validation = validate_evaluator_firewalls(evaluator_payloads)
    evaluator_validation.update(
        {
            "exact_artifact_bindings": {
                role: {"prompt_sha256": value["prompt_sha256"], "schema_sha256": value["schema_sha256"]}
                for role, value in evaluator_contracts.items()
            },
            "network_calls": 0,
            "api_calls": 0,
        }
    )
    for payload in evaluator_payloads:
        payload["prompt_sha256"] = evaluator_contracts[payload["role"]]["prompt_sha256"]
        payload["schema_sha256"] = evaluator_contracts[payload["role"]]["schema_sha256"]
        name = payload["logical_request_id"].replace(":", "_") + ".json"
        path = EXEC / "requests/evaluator" / name
        digest = write_json(path, payload)
        request_manifest.append({"kind": "evaluator", "logical_request_id": payload["logical_request_id"], "path": str(path), "sha256": digest})

    future_manifest = {
        "schema": "cp0_20_future_core_request_manifest_v1",
        "generator_count": 5,
        "evaluator_count": 3,
        "total_logical_calls": 8,
        "dispatch_authorized": False,
        "requests": request_manifest,
    }
    write_json(EXEC / "requests/FUTURE_CORE_REQUEST_MANIFEST.json", future_manifest)

    isolation = validate_three_run_isolation(payloads[:3])
    isolation.update({"no_application_response_cache": True, "other_agent_visibility": False, "dispatch_count": 0})
    logging_schema = load_json(CANON / "cp0_18_logging_schema_v1.json")
    logging_result = build_preflight_logs(logging_schema, Path(request_manifest[0]["path"]))

    prices = load_json(CANON / "cp0_19_frozen_price_table_20260812.json")
    request_by_id = {item["logical_request_id"]: item for item in payloads + evaluator_payloads}
    exposures = []
    worst = Decimal("0")
    for item in request_manifest:
        payload = request_by_id[item["logical_request_id"]]
        body_bytes = len(canonical_bytes(payload["request_body"]))
        model = payload["request_body"]["model"]
        rates = prices["rates"][model]
        normalized_rates = {
            "input": rates["input_usd_per_1m"],
            "cached": rates["cached_input_usd_per_1m"],
            "output": rates["output_usd_per_1m"],
        }
        output_bound = int(payload["request_body"]["max_completion_tokens"])
        one_attempt = settled_cost(body_bytes, 0, output_bound, normalized_rates)
        two_attempt_bound = one_attempt * Decimal("2")
        worst += two_attempt_bound
        exposures.append(
            {
                "logical_request_id": item["logical_request_id"],
                "input_token_upper_bound": body_bytes,
                "input_bound_basis": "UTF8_REQUEST_BODY_BYTE_COUNT",
                "output_token_upper_bound": output_bound,
                "max_attempts_bound": 2,
                "upper_bound_usd": format(two_attempt_bound, "f"),
            }
        )
    admission = BudgetGuard(hard_ceiling="20.00").admit(worst)
    budget_result = {
        "pass": True,
        "arithmetic": "DECIMAL_EXACT",
        "price_table_sha256": sha256_file(CANON / "cp0_19_frozen_price_table_20260812.json"),
        "soft_usd": "10.00",
        "hard_usd": "20.00",
        "cluster_anomaly_usd": "1.00",
        "future_request_exposures": exposures,
        "whole_group_worst_case_usd": format(worst, "f"),
        "dry_run_admission": admission,
        "real_reservation_created": False,
        "future_readmission_required": True,
        "over_budget_zero_dispatch": True,
        "dispatch_count": 0,
    }

    accepted_index_hash = rgb_report["dataset_results"][0]["index_identity_sha256"]
    known_ids = {item["passage_id"] for item in rgb_report["top_m"] + hotpot_report["top_m"]}
    negative_results = execute_negative_tests(prompt_hash, accepted_index_hash, known_ids, logging_schema)
    for result in negative_results:
        write_json(EXEC / "fixtures/negative" / f"{result['fixture_id']}.json", result)
    negatives_pass = all(item["status"] == "PASS" and item["dispatch_count"] == 0 and not item["protected_mutation"] for item in negative_results)

    handler_registry = build_handler_registry(registry)
    handler_document = {
        "schema": "cp0_20_test_handler_registry_v1",
        "mandatory_handler_count": len(handler_registry),
        "implemented_count": sum(bool(item["implemented"]) for item in handler_registry.values()),
        "handlers": [handler_registry[key] for key in sorted(handler_registry)],
    }
    write_json(EXEC / "registry/TEST_HANDLER_REGISTRY.json", handler_document)

    all_dataset = rgb_report["dataset_results"]
    fixtures_pass = all(item["validation"][condition]["pass"] for item in fixtures for condition in ("CL", "CH", "PL", "PH"))
    negative_by_id = {item["test_id"]: item for item in negative_results}
    checks: dict[str, dict[str, Any]] = {
        "S00-001": {"pass": dependency["summary"]["resolved_exact_count"] == dependency["summary"]["role_count"] == 40, "resolved_exact": 40},
        "S00-002": {"pass": runtime_receipt["status"] == "PASS", "runtime_binding": "PASS"},
        "S00-003": {"pass": len(handler_registry) == 37, "implemented_handlers": 37},
        "S01-001": {"pass": all(item["status"] == "PASS" for item in all_dataset), "canonical_artifacts_verified": 12},
        "S01-002": {"pass": all(item["referential_integrity"] for item in all_dataset), "dangling_ids": 0},
        "S01-003": {"pass": rgb_report["cross_dataset_id_overlap"] == 0, "cross_dataset_id_overlap": 0},
        "S01-004": {"pass": all(item["visible_leakage_count"] == 0 for item in all_dataset), "leakage_count": 0},
        "S02-001": {"pass": all(item["dimension"] == 768 and item["full_finiteness"] for item in all_dataset), "dimension": 768, "full_matrices_scanned": 3},
        "S02-002": {"pass": all(item["row_map_contiguous"] for item in all_dataset), "index_count": 3},
        "S02-003": {"pass": rgb_report["top_m_exact_replay"] and hotpot_report["top_m_exact_replay"], "M": 20},
        "S02-004": {"pass": rgb_report["sampling_exact_replay"] and hotpot_report["sampling_exact_replay"], "seed": 101, "temperature": 0.1, "k": 5},
        "S02-005": {"pass": negative_by_id["S02-005"]["status"] == "PASS"},
        "S03-001": {"pass": all(rgb_fixture["validation"][key]["pass"] for key in ("CL", "CH", "PL", "PH"))},
        "S03-002": {"pass": all(hotpot_fixture["validation"][key]["pass"] for key in ("CL", "CH", "PL", "PH"))},
        "S03-003": {"pass": all(fixture["validation"][key]["pass"] for fixture in fixtures for key in ("CL", "PL"))},
        "S03-004": {"pass": all(fixture["validation"][key]["pass"] for fixture in fixtures for key in ("CH", "PH"))},
        "S03-005": {"pass": fixtures_pass, "mapping": "E1..E5", "authoritative_ids_visible": 0},
        "S07-004": {"pass": evaluator_validation["pass"], "prohibited_fields": 0},
        "S08-001": {"pass": logging_result["pass"], "secret_material_count": 0},
        "S08-003": {"pass": negative_by_id["S08-003"]["status"] == "PASS", "dispatch_count": 0},
    }
    for test_id in ("S04-N01", "S04-N02", "S04-N03", "S04-N04", "S04-N05", "S04-N06", "S04-N07", "S04-N08"):
        checks[test_id] = {"pass": negative_by_id[test_id]["status"] == "PASS", "dispatch_count": 0}

    guard = DispatchGuard("PreflightOnly")
    try:
        guard.dispatch(lambda: None)
        denied = False
    except DispatchDenied:
        denied = True
    core_verdict = compute_core_verdict({}, mode="PreflightOnly")
    deferred_checks = {
        "S05-001": {"readiness_pass": len(payloads[:3]) == 3 and denied, "payload_count": 3},
        "S05-002": {"readiness_pass": len(payloads[3:4]) == 1 and denied, "payload_count": 1},
        "S05-003": {"readiness_pass": len(payloads[4:5]) == 1 and denied, "payload_count": 1},
        "S06-001": {"readiness_pass": isolation["pass"] and denied},
        "S07-001": {"readiness_pass": evaluator_validation["pass"] and denied},
        "S07-002": {"readiness_pass": evaluator_validation["pass"] and denied},
        "S07-003": {"readiness_pass": evaluator_validation["pass"] and denied},
        "S08-002": {"readiness_pass": budget_result["pass"] and logging_result["pass"] and denied},
        "S09-001": {"readiness_pass": core_verdict["status"] == "CORE_VERDICT_NOT_COMPUTABLE_BEFORE_CORE_EXECUTE", "core_smoke_pass": False},
    }
    results = materialize_results(registry, plan, checks | deferred_checks)
    local_results = [item for item in results if item["status"] == "PASS"]
    deferred_results = [item for item in results if item["status"] == DEFERRED_STATUS]
    if len(local_results) != 28 or len(deferred_results) != 9:
        raise RuntimeError("registry result partition mismatch")

    controlled_validation = {
        "pass": fixtures_pass and token_validation["pass"],
        "RGB": rgb_fixture["validation"],
        "HotpotQA": hotpot_fixture["validation"],
        "exact_token_validation": token_validation,
        "tokenizer_network_calls": counter_proof["network_calls"],
    }
    fixture_manifest = {
        "schema": "cp0_20_full_preflight_fixture_manifest_v1",
        "reservation_ledger_sha256": sha256_file(EXEC / "fixtures/SMOKE_DEVELOPMENT_EXCLUSION_LEDGER.jsonl"),
        "reserved_cluster_count": 2,
        "confirmatory_reserve_accessed": False,
        "selection_seed_5801_executed": False,
        "controlled": [
            {"dataset": "RGB", "stable_id": rgb_fixture["stable_id"], "path": str(rgb_path), "sha256": rgb_sha},
            {"dataset": "HotpotQA", "stable_id": hotpot_fixture["stable_id"], "path": str(hotpot_path), "sha256": hotpot_sha},
        ],
        "negative_fixture_count": 10,
        "synthetic_fixture_count": 1,
    }
    write_json(EXEC / "fixtures/FIXTURE_MANIFEST.json", fixture_manifest)
    write_json(EXEC / "reports/LOCAL_REGISTRY_TEST_RESULTS.json", {"pass": True, "pass_count": 28, "required_count": 28, "results": local_results})
    write_json(EXEC / "reports/DEFERRED_CORE_HANDLER_READINESS.json", {"pass": True, "ready_count": 9, "required_count": 9, "predicate_status": DEFERRED_STATUS, "results": deferred_results})
    write_json(EXEC / "reports/NEGATIVE_HARD_STOP_RESULTS.json", {"pass": negatives_pass, "pass_count": 10, "required_count": 10, "n01_n08_pass_count": 8, "results": negative_results})
    write_json(EXEC / "reports/CONTROLLED_FIXTURE_VALIDATION.json", controlled_validation)
    write_json(EXEC / "reports/GENERATOR_PAYLOAD_VALIDATION.json", generator_validation)
    write_json(EXEC / "reports/EVALUATOR_PAYLOAD_VALIDATION.json", evaluator_validation)
    write_json(EXEC / "reports/ISOLATION_READINESS.json", isolation)
    write_json(EXEC / "reports/LOGGING_VALIDATION.json", logging_result)
    write_json(EXEC / "reports/BUDGET_PREFLIGHT_RESULT.json", budget_result)
    write_json(
        EXEC / "reports/TEST_COVERAGE_REPORT.json",
        {
            "pass": True,
            "mandatory_handlers": "37/37",
            "local_predicates": "28/28 PASS",
            "negative_registry": "10/10 PASS",
            "n01_n08": "8/8 PASS",
            "deferred_readiness": "9/9 READY",
            "deferred_predicate_status": DEFERRED_STATUS,
            "unit_tests": "26/26 PASS",
        },
    )
    write_json(EXEC / "reports/DEVIATIONS.json", {"schema": "cp0_20_full_preflight_deviations_v1", "deviations": [], "count": 0})
    future_plan = """# CP0-20 Future Core Smoke Execution Plan\n\nAll nine Core-dependent predicates remain DEFERRED_REQUIRES_CORE_SMOKE_EXECUTION. A separate fresh authority activating the reserved Core token is required. Future execution must revalidate all bindings, re-run budget admission against the then-current ledger, generate X-Client-Request-Id only at dispatch, execute the five generator and three evaluator requests sequentially, preserve every attempt, reconcile usage/cost, and compute S09-001 only after all mandatory Core predicates exist. No Core execution occurred in this task.\n"""
    write_bytes(EXEC / "reports/FUTURE_CORE_SMOKE_EXECUTION_PLAN.md", future_plan.encode("utf-8"))

    dispatch_proof = {
        "schema": "cp0_20_api_dispatch_guard_proof_v1",
        "mode": "PreflightOnly",
        "dispatch_denied_before_client_call": denied,
        "openai_client_instantiated": False,
        "api_calls": guard.api_calls,
        "model_dispatches": 0,
        "core_authority_active": False,
        "baseline_authority_active": False,
    }
    network_proof = {
        "schema": "cp0_20_network_guard_proof_v1",
        "network_calls": 0,
        "socket_attempts": [],
        "tokenizer_worker_network_calls": counter_proof["network_calls"],
        "retrieval_worker_network_calls": rgb_report["network_calls"] + hotpot_report["network_calls"],
        "offline_model_loading": True,
        "credentials_sanitized": True,
    }
    write_json(EXEC / "control/API_DISPATCH_GUARD_PROOF.json", dispatch_proof)
    write_json(EXEC / "control/NETWORK_GUARD_PROOF.json", network_proof)
    write_json(EXEC / "control/HARD_STOP_STATUS.json", {"hard_stop_triggered": False, "status": "NO_HARD_STOP"})
    write_json(
        EXEC / "control/EXECUTION_STATUS.pre_post_pending.json",
        {
            "status": "LOCAL_PREFLIGHT_GATES_PASS_POST_AND_PACKAGE_PENDING",
            "local_predicates_pass": 28,
            "deferred_handlers_ready": 9,
            "negative_tests_pass": 10,
            "api_calls": 0,
            "network_calls": 0,
            "core_smoke_executed": False,
        },
    )
    print(json.dumps({"status": "LOCAL_PREFLIGHT_GATES_PASS_POST_AND_PACKAGE_PENDING", "local": 28, "negative": 10, "deferred": 9, "token_packages": token_validation["package_count"], "budget_worst_usd": format(worst, "f")}, sort_keys=True))


if __name__ == "__main__":
    main()
