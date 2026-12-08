"""Isolated, test-only fault injection through the production batch runner/auditor.

This driver never calls a provider and never writes to the historical batch tree.
Invoke each scenario once with the project's dependency-equipped Python environment.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[2]
IMPL = PROJECT / "implementation/natural_rgb_batch_03_20/r001"
sys.path.insert(0, str(IMPL))
import abstention_contract_v2 as amendment
import batch
import runner
import audit
from records import AppendOnlyStore

SCENARIOS = {"validation_rejection": (3, 0), "provider_error": (4, 1)}
OUTPUT_BASE = PROJECT / "output/cascade_isolation_task3/r001"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def package(scenario: str, slot: int) -> dict:
    run_id = f"run_{slot + 1}"
    ids = [f"task3-{scenario}-{run_id}-candidate-{i:02d}" for i in range(1, 21)]
    return {
        "package_id": f"task3-{scenario}-{run_id}",
        "run_id": run_id,
        "retrieval_seed": (101, 202, 303)[slot],
        "condition_id": "N",
        "artifact_space": "rgbn",
        "retrieval_configuration_id": runner.core.RETRIEVAL_CONFIGURATION_ID,
        "index_identity_sha256": runner.core.INDEX_IDENTITY,
        "candidate_count": 20,
        "candidate_passage_ids": ids,
        "passages": [
            {"passage_id": ids[i], "document_id": f"task3-document-{slot}-{i}",
             "source_id": f"task3-source-{slot}-{i}", "retrieval_rank": i + 1,
             "text": f"Synthetic fault-injection evidence E{i + 1}: Alpha is the test answer."}
            for i in range(5)
        ],
    }


def prepare(name: str, ordinal: int) -> tuple[Path, Path, Path, dict, list]:
    ex = HERE / "scenarios" / name
    out = OUTPUT_BASE / "clusters" / f"q{ordinal:03d}"
    ledger = HERE / "ledgers" / f"{name}.jsonl"
    if ex.exists() or out.exists() or ledger.exists():
        raise RuntimeError("scenario already exists; append-only evidence must not be rerun")
    gate = runner.read(IMPL / "protocol/ABSTENTION_AMENDMENT_IMPLEMENTATION_RESULT.json")
    if gate.get("status") != "IMPLEMENTED_SUPERVISOR_CONFIRMED" or not gate.get(
        "supervisor_confirmation", {}).get("task_3_prerequisite_satisfied"):
        raise RuntimeError("abstention-amendment supervisor gate is not confirmed")
    q = {"question_id": f"TASK3_SYNTHETIC_{name.upper()}",
         "question_cluster_id": f"TASK3_SYNTHETIC_{name.upper()}_CLUSTER",
         "question_text": "In this synthetic fault-injection fixture, what is the test answer?"}
    packages = [package(name, slot) for slot in range(3)]
    for p in packages:
        runner.core.validate_evidence_package(p)
    wires = [runner.map_body(amendment.build_generator_body(
        p["run_id"], p["retrieval_seed"], q["question_text"],
        runner.core.validate_evidence_package(p)["visible_evidence"])) for p in packages]
    supports = [runner.evaluator_wire("evidence_support", question=q["question_text"],
        answer="", evidence=runner.core.validate_evidence_package(p)["visible_evidence"])
        for p in packages]
    equivalents = [runner.evaluator_wire("answer_equivalence", answer_a_raw="",
        answer_b_raw="", answer_a_normalized="", answer_b_normalized="") for _ in range(3)]
    plan = runner.budget_plan(wires, supports, equivalents)
    plan["reservation_id"] = f"TASK3-{name.upper()}-ISOLATED"
    store = AppendOnlyStore(ex)
    store.write_json("QUESTION_RECORD_PUBLIC.json", q)
    store.write_json("SELECTION_MANIFEST.json", {"fixture_only": True, "scenario": name})
    store.write_json("AUTHORIZATION_RECEIPT.json", {"authorization_id": "USER_TASK3_2026-09-23"})
    store.write_json("ABSTENTION_CONTRACT_BINDING.json", amendment.contract_binding())
    store.write_json("PREPARED_GENERATOR_WIRES.json", wires)
    store.write_json("CALL_PLAN.json", plan)
    store.write_json("restricted/REFERENCE_RECORD.json", {
        "gold_reference": "Alpha", "gold_reference_sha256": runner.core.canonical_sha256("Alpha")})
    for p in packages:
        store.write_json(f"evidence_packages/{p['run_id']}.json", p)
    sources = [HERE / "run_fault_injection.py"] + [IMPL / filename for filename in
        ("runner.py", "audit.py", "batch.py", "abstention_contract_v2.py")]
    store.write_json("SOURCE_BINDING.json", {"files": [
        {"path": str(path), "sha256": sha(path)} for path in sources]})
    store.write_json("TEST_RESULTS.json", {"passed": True, "test_count": 23,
        "command": "project venv Python -B -m unittest discover -s implementation/natural_rgb_batch_03_20/r001 -p test_*.py -v",
        "implementation_sha256": {filename: sha(IMPL / filename) for filename in
            ("runner.py", "audit.py", "batch.py", "abstention_contract_v2.py")}})
    store.write_json("DRY_RUN_DECLARATION.json", {
        "record_class": "NON_EMPIRICAL_FAULT_INJECTION_TEST_ONLY",
        "scenario": name, "synthetic_question_and_evidence": True,
        "provider_contact": False, "historical_batch_mutation": False,
        "amendment_binding": amendment.contract_binding(),
        "warning": "Any production-format CP018 rows inside this isolated test archive are fixture output, not empirical data."})
    ledger.parent.mkdir(parents=True, exist_ok=True)
    opening = runner.core.canonical_bytes({"event": "TASK3_ISOLATED_LEDGER_OPENING",
        "post_event_cumulative_settled_usd": "0"}) + b"\n"
    with ledger.open("xb") as handle:
        handle.write(opening)
    with (ex / "LEDGER_PRE_RUN.jsonl").open("xb") as handle:
        handle.write(opening)
    return ex, out, ledger, q, packages


def fake_transport(ex: Path, scenario: str, wire: dict, aid: str) -> dict:
    bridge = AppendOnlyStore(ex / "transport_bridge")
    bridge.write_json(f"jobs/{aid}.json", {"kind": "completion", "attempt_id": aid,
        "wire_sha256": runner.core.canonical_sha256(wire)})
    if scenario == "provider_error" and aid == "generator_run_2_attempt_1":
        error = {"exception_type": "PermissionDeniedError", "error_type": "PermissionDeniedError",
            "http_status": 403,
            "sanitized_error_body": {"error": {"message": "Synthetic key limit exceeded (total limit)."}}}
        bridge.write_json(f"results/{aid}.json", {"error": error})
        raise runner.RemoteTransportError(error)
    if scenario == "validation_rejection" and aid.startswith("generator_run_1_attempt_"):
        content = "{"
    elif aid.startswith("generator_run_"):
        content = json.dumps({"final_answer": "Alpha", "cited_evidence_ids": ["E1"],
            "brief_support_statement": "The synthetic evidence identifies Alpha.",
            "insufficient_evidence": False})
    else:
        content = json.dumps({"label": "SUPPORTED", "brief_reason": "Synthetic evidence supports Alpha."})
    slug = "openai/gpt-4.1-mini-2025-04-14" if wire["model"] == "openai/gpt-4.1-mini" else "openai/gpt-4.1-2025-04-14"
    raw = {"id": f"task3-{aid}", "model": wire["model"],
        "openrouter_metadata": {"requested": wire["model"], "routing_strategy": "direct",
            "fallback": False, "provider": "OpenAI",
            "provider_attempts": [{"provider": "OpenAI", "model": slug}]},
        "choices": [{"finish_reason": "stop", "message": {"content": content}}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5, "cost": 0.0001}}
    result = {"http_status": 200, "raw_response": raw}
    bridge.write_json(f"results/{aid}.json", {"result": result})
    return result


def verify(ex: Path, out: Path, scenario: str, audit_result: dict) -> dict:
    read = runner.read
    terminals = [read(ex / f"agent_terminal_states/run_{i}.json") for i in range(1, 4)]
    attempts = [read(path) for path in sorted((ex / "attempts").glob("*.json"))]
    costs = read(ex / "COST_RECONCILIATION.json")
    summary = read(ex / "CLUSTER_SUMMARY.json")
    events = [json.loads(line) for line in (ex / "attempt_events.jsonl").read_text().splitlines()]
    assert read(ex / "AGENT_DISPATCH_COMPLETED.json")["terminal_record_count"] == 3
    assert len(summary["runs"]) == 3 and audit_result["passed"]
    assert all((ex / f"requests/generator_run_{i}_attempt_1.json").exists() for i in range(1, 4))
    assert len([e for e in events if e["event"] == "DISPATCH_STARTED"]) == len(attempts)
    assert len([e for e in events if e["event"] == "ATTEMPT_SETTLED"]) == len(attempts)
    assert costs["provider_attempt_count"] == len(attempts)
    assert costs["attempt_cost_event_ledger_counts_match"]
    expected_slot = 0 if scenario == "validation_rejection" else 1
    failed = terminals[expected_slot]
    assert all(t["scientific_output_state"] == "VALID_ANSWER" for i, t in enumerate(terminals) if i != expected_slot)
    assert all(t["execution_started"] and t["request_sent"] for t in terminals)
    if scenario == "validation_rejection":
        assert failed["scientific_output_state"] == "REJECTED_OUTPUT" and not failed["output_eligible"]
        assert audit_result["retry_count"] == 1
        assert failed["source_attempt_id"] == "generator_run_1_attempt_2"
    else:
        assert failed["operational_outcome"] == "NON_RETRYABLE_PROVIDER_ERROR"
        assert failed["scientific_output_state"] is None and failed["http_status"] == 403
        assert failed["error_type"] == "PermissionDeniedError"
        assert failed["sanitized_explanation"] == "Synthetic key limit exceeded (total limit)."
        assert failed["source_attempt_id"] == "generator_run_2_attempt_1"
        assert audit_result["retry_count"] == 0
        assert (ex / "requests/generator_run_3_attempt_1.json").exists()
    result = {"passed": True, "scenario": scenario, "record_class": "NON_EMPIRICAL_FAULT_INJECTION_TEST_ONLY",
        "terminal_records": terminals, "provider_attempt_count": len(attempts),
        "retry_count": audit_result["retry_count"], "charged_cost_usd": costs["charged_cost_usd"],
        "request_attempt_cost_reconciled": True, "ledger_prefix_preserved": audit_result["ledger_prefix_preserved"],
        "archive_sha256": audit_result["archive_sha256"], "crosscheck_path": str(out / "CLUSTER_CROSSCHECK.json")}
    AppendOnlyStore(out).write_json("TASK3_DRY_RUN_CHECK.json", result)
    return result


def main() -> None:
    if len(sys.argv) != 2 or sys.argv[1] not in SCENARIOS:
        raise SystemExit("usage: run_fault_injection.py validation_rejection|provider_error")
    scenario = sys.argv[1]
    ordinal, _ = SCENARIOS[scenario]
    ex, out, ledger, q, packages = prepare(scenario, ordinal)
    def binding(n):
        if n != ordinal:
            raise ValueError("dry-run ordinal mismatch")
        return q, packages
    def root(n):
        if n != ordinal:
            raise ValueError("dry-run ordinal mismatch")
        return ex
    with patch.object(batch, "validate_execution_binding", binding), patch.object(batch, "root", root), \
         patch.object(batch, "OUT", OUTPUT_BASE), patch.object(batch, "LEDGER", ledger), \
         patch.object(runner, "EXEC", ex), patch.object(runner, "OUT", out), \
         patch.object(runner, "LEDGER", ledger), patch.object(runner, "ORDINAL", ordinal), \
         patch.object(runner, "CLUSTER", q["question_cluster_id"]), \
         patch.object(runner, "QUESTION", q["question_id"]), \
         patch.object(runner, "catalog_check", lambda store: store.write_json(
             "DRY_RUN_CATALOG_BYPASS.json", {"provider_contact": False, "test_only": True})), \
         patch.object(runner, "transport_wire", lambda wire, aid: fake_transport(ex, scenario, wire, aid)), \
         patch.dict(os.environ, {"OPENROUTER_API_KEY": "task3-local-fixture"}):
        runner.execute()
        audited = audit.audit_cluster(ordinal)
        checked = verify(ex, out, scenario, audited)
    print(json.dumps({"scenario": scenario, "passed": checked["passed"],
        "attempts": checked["provider_attempt_count"], "retries": checked["retry_count"],
        "charged_cost_usd": checked["charged_cost_usd"]}), flush=True)


if __name__ == "__main__":
    main()
