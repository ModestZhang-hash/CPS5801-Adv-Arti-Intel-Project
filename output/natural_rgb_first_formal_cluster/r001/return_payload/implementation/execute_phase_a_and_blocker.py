"""Lock request plans and budget, then seal a pre-dispatch blocker if required."""

from __future__ import annotations

import hashlib
import io
import json
import shutil
import zipfile
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from cluster_core import build_request_plan, canonical_bytes, canonical_sha256, validate_evidence_package, whole_cluster_admission
from production_adapters import build_evaluator_body, build_generator_body, credential_available
from provider_transport import transport_prerequisites
from records import AppendOnlyStore, assert_no_secrets


PROJECT = Path(r"D:\WKU_CIS\Advanced Artificial Intelligence")
IMPL = PROJECT / "implementation" / "natural_rgb_first_formal_cluster" / "r001"
EXEC = PROJECT / "execution" / "natural_rgb_first_formal_cluster" / "r001"
OUTPUT = PROJECT / "output" / "natural_rgb_first_formal_cluster" / "r001"
PAYLOAD = OUTPUT / "return_payload"
ZIP_PATH = OUTPUT / "Natural_Only_RGB_First_Formal_Cluster_r001_Return_To_Chat.zip"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_text_new(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(text)


def message_byte_upper(body: dict) -> int:
    return sum(len(item.get("content", "").encode("utf-8")) for item in body.get("messages", []))


def bound_cost(input_tokens: int, output_tokens: int, attempts: int, input_rate: Decimal, output_rate: Decimal) -> Decimal:
    return Decimal(attempts) * (Decimal(input_tokens) * input_rate + Decimal(output_tokens) * output_rate) / Decimal(1_000_000)


def deterministic_zip_bytes(root: Path) -> tuple[bytes, list[str]]:
    files = sorted((path for path in root.rglob("*") if path.is_file()), key=lambda p: p.relative_to(root).as_posix())
    members = [path.relative_to(root).as_posix() for path in files]
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path, member in zip(files, members, strict=True):
            info = zipfile.ZipInfo(member, date_time=(1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, path.read_bytes(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    return buffer.getvalue(), members


def copy_new(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        raise FileExistsError(destination)
    shutil.copy2(source, destination)


def materialize_return(status: str, admission: dict, prereqs: dict, plans: list[dict]) -> None:
    payload_store = AppendOnlyStore(PAYLOAD)
    question = json.loads((EXEC / "QUESTION_RECORD_PUBLIC.json").read_text(encoding="utf-8"))
    selection = json.loads((EXEC / "SELECTION_MANIFEST.json").read_text(encoding="utf-8"))
    package_files = sorted((EXEC / "evidence_packages").glob("run_*.json"))
    package_records = [json.loads(path.read_text(encoding="utf-8")) for path in package_files]
    transition_rows = [json.loads(line) for line in (EXEC / "CLUSTER_STATE_TRANSITIONS.jsonL").read_text(encoding="utf-8").splitlines() if line]

    payload_store.write_json(
        "EXECUTION_STATUS.json",
        {
            "terminal_status": status,
            "phase": "PRE_DISPATCH_HARD_STOP",
            "question_selected_count": 1,
            "evidence_package_count": 3,
            "provider_attempt_count": 0,
            "network_provider_attempt_count": 0,
            "credential_value_accessed": False,
            "second_question_selected": False,
            "inactive_route_attempt_count": 0,
        },
    )
    payload_store.write_json(
        "FIRST_CLUSTER_SUMMARY.json",
        {
            "status": status,
            "question_cluster_id": question["question_cluster_id"],
            "question_id": question["question_id"],
            "question_text": question["question_text"],
            "selection_digest": selection["selection_digest"],
            "run_answers": [None, None, None],
            "insufficient_evidence_flags": [None, None, None],
            "majority_status": "NOT_RUN_PRE_DISPATCH_BLOCKER",
            "actual_settled_cost_usd": "0",
            "provider_attempt_count": 0,
        },
    )
    for filename in (
        "AUTHORIZATION_RECEIPT.json", "SOURCE_BINDING.json", "SELECTION_MANIFEST.json",
        "QUESTION_RECORD_PUBLIC.json",
    ):
        source = EXEC / filename
        if source.is_file():
            copy_new(source, PAYLOAD / filename)
    deviations = json.loads((EXEC / "DEVIATIONS.json").read_text(encoding="utf-8"))
    supplement_path = EXEC / "DEVIATIONS_SUPPLEMENT.json"
    if supplement_path.is_file():
        deviations["deviations"].extend(json.loads(supplement_path.read_text(encoding="utf-8"))["deviations"])
    payload_store.write_json("DEVIATIONS.json", deviations)
    copy_new(EXEC / "POST_PLAN_PROTECTED_COMPARISON.json", PAYLOAD / "PREDECESSOR_PROTECTED_COMPARISON.json")
    copy_new(EXEC / "restricted" / "REFERENCE_RECORD.json", PAYLOAD / "restricted" / "REFERENCE_RECORD.json")
    for source in package_files:
        copy_new(source, PAYLOAD / "evidence_packages" / source.name)
    for source in sorted((EXEC / "request_manifests").glob("*.json")):
        copy_new(source, PAYLOAD / "generator" / "request_manifests" / source.name)
    copy_new(EXEC / "EVALUATOR_LOGICAL_CALL_ENVELOPES.json", PAYLOAD / "evaluator" / "EVALUATOR_LOGICAL_CALL_ENVELOPES.json")
    payload_store.write_json("generator/RAW_RESPONSES.json", {"status": "NOT_RUN_PRE_DISPATCH_BLOCKER", "records": []})
    payload_store.write_json("generator/PARSED_OUTPUTS.json", {"status": "NOT_RUN_PRE_DISPATCH_BLOCKER", "records": []})
    payload_store.write_json("generator/RETRY_RECORDS.json", {"status": "NOT_RUN_PRE_DISPATCH_BLOCKER", "records": []})
    payload_store.write_json("evaluator/REQUEST_MANIFESTS.json", {"status": "PLANNED_ENVELOPES_ONLY", "records": [item for item in plans if item["role"] != "generator"]})
    payload_store.write_json("evaluator/RAW_RESPONSES.json", {"status": "NOT_RUN_PRE_DISPATCH_BLOCKER", "records": []})
    payload_store.write_json("evaluator/PARSED_OUTPUTS.json", {"status": "NOT_RUN_PRE_DISPATCH_BLOCKER", "records": []})
    payload_store.write_json("evaluator/RETRY_RECORDS.json", {"status": "NOT_RUN_PRE_DISPATCH_BLOCKER", "records": []})

    placeholders = {
        "ANSWER_CLASSES.json": "NOT_RUN_PRE_DISPATCH_BLOCKER",
        "MAJORITY_AND_CORRECTNESS.json": "NOT_RUN_PRE_DISPATCH_BLOCKER",
        "EVIDENCE_SUPPORT.json": "NOT_RUN_PRE_DISPATCH_BLOCKER",
        "EVIDENCE_OVERLAP.json": "NOT_COMPUTED_BECAUSE_GENERATION_DID_NOT_RUN",
        "MEASUREMENT_LABELS.json": "NOT_RUN_PRE_DISPATCH_BLOCKER",
        "MANUAL_REVIEW_ROUTE.json": "NOT_ROUTED_PRE_DISPATCH_BLOCKER",
    }
    for filename, record_status in placeholders.items():
        payload_store.write_json(filename, {"status": record_status, "records": []})
    copy_new(EXEC / "BUDGET_ADMISSION.json", PAYLOAD / "BUDGET_ADMISSION.json")
    copy_new(EXEC / "COST_RECONCILIATION.json", PAYLOAD / "COST_RECONCILIATION.json")
    write_text_new(PAYLOAD / "CLUSTER_STATE_TRANSITIONS.jsonL", "\n".join(json.dumps(item, ensure_ascii=False, sort_keys=True, separators=(",", ":")) for item in transition_rows) + "\n")
    copy_new(EXEC / "COMMAND_LOG.md", PAYLOAD / "COMMAND_LOG.md")

    tests = {
        "status": "PASS",
        "new_suite": {"passed": 32, "failed": 0, "transcript": "raw_tests/FULL_NEW_SUITE_PRESELECTION.txt"},
        "predecessor_guarded_regression": {"passed": 73, "failed": 0, "transcript": "raw_tests/FC_PREDECESSOR_GUARDED_REGRESSION.txt"},
        "network_attempt_count": 0,
        "provider_attempt_count": 0,
        "inactive_route_attempt_count": 0,
    }
    payload_store.write_json("TEST_RESULTS.json", tests)
    for name in ("FULL_NEW_SUITE_PRESELECTION.txt", "FC_PREDECESSOR_GUARDED_REGRESSION.txt"):
        copy_new(EXEC / name, PAYLOAD / "raw_tests" / name)
    implementation = []
    for path in sorted((p for p in IMPL.rglob("*") if p.is_file() and "__pycache__" not in p.parts), key=lambda p: p.relative_to(IMPL).as_posix()):
        rel = path.relative_to(IMPL).as_posix()
        implementation.append({"change": "ADD_IN_NEW_NAMESPACE", "path": rel, "byte_count": path.stat().st_size, "sha256": sha256_file(path)})
        copy_new(path, PAYLOAD / "implementation" / rel)
    payload_store.write_json("IMPLEMENTATION_DIFF.json", {"base": "empty authorized namespace", "scope": str(IMPL), "files": implementation})
    payload_store.write_json(
        "FINAL_CLUSTER_VERDICT.json",
        {
            "terminal_status": status,
            "verdict": "NO_EMPIRICAL_ANSWER_VERDICT_PROVIDER_CREDENTIAL_ABSENT",
            "provider_attempt_count": 0,
            "actual_cost_usd": "0",
            "protected_integrity": "PASS",
            "exactly_one_question_selected": True,
            "inactive_route_ran": False,
            "credential_name_present": prereqs["credential_name_present"],
            "credential_value_accessed": prereqs["credential_value_accessed"],
        },
    )
    readme = f"""# Natural-only RGB First Formal Cluster r001\n\nTerminal status: `{status}`.\n\nExactly one real RGB question was deterministically selected and locked, and three real local RGBN evidence packages were created. All protected bindings passed byte-count and SHA-256 comparison. Provider dispatch did not occur because the accepted credential name was absent; no credential value was read, logged, hashed, or persisted. Actual provider attempts and settled cost are both zero.\n\nSelected question: `{question['question_id']}` — {question['question_text']}\n"""
    write_text_new(PAYLOAD / "README_START_HERE.md", readme)

    sums = []
    for path in sorted((p for p in PAYLOAD.rglob("*") if p.is_file() and p.name != "SHA256SUMS.txt"), key=lambda p: p.relative_to(PAYLOAD).as_posix()):
        sums.append(f"{sha256_file(path)}  {path.relative_to(PAYLOAD).as_posix()}")
    write_text_new(PAYLOAD / "SHA256SUMS.txt", "\n".join(sums) + "\n")
    for path in PAYLOAD.rglob("*"):
        if path.is_file():
            if path.suffix.lower() == ".json":
                assert_no_secrets(json.loads(path.read_text(encoding="utf-8")))
            else:
                assert_no_secrets(path.read_text(encoding="utf-8", errors="strict"))

    builds = [deterministic_zip_bytes(PAYLOAD) for _ in range(3)]
    hashes = [hashlib.sha256(item[0]).hexdigest() for item in builds]
    sizes = [len(item[0]) for item in builds]
    members = [item[1] for item in builds]
    if len(set(hashes)) != 1 or len(set(sizes)) != 1 or any(item != members[0] for item in members[1:]):
        raise RuntimeError("deterministic ZIP replay mismatch")
    ZIP_PATH.parent.mkdir(parents=True, exist_ok=True)
    with ZIP_PATH.open("xb") as stream:
        stream.write(builds[0][0])
    write_text_new(Path(str(ZIP_PATH) + ".sha256"), f"{hashes[0]}  {ZIP_PATH.name}\n")
    exec_store = AppendOnlyStore(EXEC)
    exec_store.write_json(
        "RETURN_PACKAGE_VERIFICATION.json",
        {
            "status": "PASS",
            "rebuild_count": 3,
            "identical_sha256": True,
            "identical_size": True,
            "identical_member_order": True,
            "zip_path": str(ZIP_PATH),
            "zip_sha256": hashes[0],
            "zip_size": sizes[0],
            "member_count": len(members[0]),
        },
    )


def main() -> None:
    store = AppendOnlyStore(EXEC)
    question = json.loads((EXEC / "QUESTION_RECORD_PUBLIC.json").read_text(encoding="utf-8"))
    authorization = json.loads((EXEC / "AUTHORIZATION_RECEIPT.json").read_text(encoding="utf-8"))
    packages = [json.loads(path.read_text(encoding="utf-8")) for path in sorted((EXEC / "evidence_packages").glob("run_*.json"))]
    generator_plans = []
    envelopes = []
    total_bound = Decimal("0")
    for package in packages:
        visible = validate_evidence_package(package)["visible_evidence"]
        body = build_generator_body(package["run_id"], package["retrieval_seed"], question["question_text"], visible)
        input_upper = message_byte_upper(body)
        plan = build_request_plan(
            {
                "logical_call_id": f"generator:{package['run_id']}",
                "role": "generator",
                "run_id": package["run_id"],
                "package_id": package["package_id"],
                "model": "gpt-4.1-mini-2025-04-14",
                "endpoint": "POST /v1/chat/completions",
                "request_body": body,
                "input_token_upper_bound": input_upper,
                "output_token_upper_bound": 200,
                "attempt_limit": 2,
            }
        )
        generator_plans.append(plan)
        envelopes.append({key: value for key, value in plan.items() if key != "request_body"})
        total_bound += bound_cost(input_upper, 200, 2, Decimal("0.40"), Decimal("1.60"))

        support_body = build_evaluator_body(
            "evidence_support",
            question=question["question_text"],
            agent_answer="",
            E1=visible["E1"], E2=visible["E2"], E3=visible["E3"], E4=visible["E4"], E5=visible["E5"],
        )
        support_input_upper = message_byte_upper(support_body) + 200
        support = build_request_plan(
            {
                "logical_call_id": f"evidence_support:{package['run_id']}",
                "role": "evidence_support",
                "run_id": package["run_id"],
                "package_id": package["package_id"],
                "model": "gpt-4.1-2025-04-14",
                "endpoint": "POST /v1/chat/completions",
                "input_token_upper_bound": support_input_upper,
                "output_token_upper_bound": 128,
                "attempt_limit": 2,
                "future_answer_token_bound": 200,
            }
        )
        envelopes.append(support)
        total_bound += bound_cost(support_input_upper, 128, 2, Decimal("2.00"), Decimal("8.00"))

    eq_body = build_evaluator_body("answer_equivalence", answer_a_raw="", answer_a_normalized="", answer_b_raw="", answer_b_normalized="")
    for left, right in (("run_1", "run_2"), ("run_1", "run_3"), ("run_2", "run_3")):
        eq_input_upper = message_byte_upper(eq_body) + 400
        eq_plan = build_request_plan(
            {
                "logical_call_id": f"answer_equivalence:{left}:{right}",
                "role": "answer_equivalence",
                "run_pair": [left, right],
                "model": "gpt-4.1-2025-04-14",
                "endpoint": "POST /v1/chat/completions",
                "input_token_upper_bound": eq_input_upper,
                "output_token_upper_bound": 128,
                "attempt_limit": 2,
                "future_answer_token_bound_each": 200,
                "question_visible_to_evaluator": False,
            }
        )
        envelopes.append(eq_plan)
        total_bound += bound_cost(eq_input_upper, 128, 2, Decimal("2.00"), Decimal("8.00"))

    proposed = total_bound.quantize(Decimal("0.000000000001"))
    decision = whole_cluster_admission(Decimal("0"), Decimal("0"), proposed)
    reservation_fields = {
        "question_cluster_id": question["question_cluster_id"],
        "proposed_reservation_usd": str(proposed),
        "cumulative_settled_before_usd": "0",
        "outstanding_before_usd": "0",
        "logical_call_count_max": len(envelopes),
        "provider_attempt_count_max": 18,
    }
    reservation_id = "res-" + canonical_sha256(reservation_fields)
    admission = {
        "schema": "natural_rgb_first_formal_cluster_budget_admission_v1",
        **reservation_fields,
        "reservation_id": reservation_id,
        "decision": decision["decision"],
        "post_exposure_usd": decision["post_exposure_usd"],
        "soft_warning": decision["soft_warning"],
        "price_table_sha256": "486fa1b89bd679999b48597942fb898f7c4d3671132188a60c4d68deb048d85d",
        "input_bound_method": "UTF-8 content bytes upper-bound fixed prompt tokens; add upstream 200-token completion bounds for future answer fields",
    }
    store.write_json("BUDGET_ADMISSION.json", admission)
    store.write_json("EVALUATOR_LOGICAL_CALL_ENVELOPES.json", {"schema": "natural_rgb_first_formal_cluster_evaluator_envelopes_v1", "records": [item for item in envelopes if item["role"] != "generator"]})
    for plan in generator_plans:
        manifest_fields = {
            **plan,
            "authorization_id": authorization["authorization_id"],
            "reservation_id": reservation_id,
        }
        manifest = {**manifest_fields, "manifest_id": "manifest-" + canonical_sha256(manifest_fields)}
        store.write_json(f"request_manifests/{plan['run_id']}.json", manifest)
    store.append_jsonl("budget_events.jsonl", {"event": "BUDGET_INIT", "cumulative_settled_usd": "0", "outstanding_usd": "0", "timestamp_utc": utc_now()})
    store.append_jsonl("budget_events.jsonl", {"event": "ADMISSION", "reservation_id": reservation_id, "amount_usd": str(proposed), "decision": "ADMITTED", "timestamp_utc": utc_now()})
    store.append_jsonl("budget_events.jsonl", {"event": "RESERVATION_CREATED", "reservation_id": reservation_id, "amount_usd": str(proposed), "timestamp_utc": utc_now()})

    source_binding = json.loads((EXEC / "SOURCE_BINDING.json").read_text(encoding="utf-8"))
    checks = []
    for item in source_binding["files"]:
        path = Path(item["path"])
        actual_hash = sha256_file(path) if path.is_file() else None
        actual_size = path.stat().st_size if path.is_file() else None
        checks.append({"path": str(path), "expected_sha256": item["sha256"], "actual_sha256": actual_hash, "expected_byte_count": item["byte_count"], "actual_byte_count": actual_size, "match": actual_hash == item["sha256"] and actual_size == item["byte_count"]})
    mismatch_count = sum(not item["match"] for item in checks)
    store.write_json("POST_PLAN_PROTECTED_COMPARISON.json", {"schema": "natural_rgb_first_formal_cluster_protected_comparison_v1", "comparison_basis": "byte_count_and_sha256_only", "timestamp_used_as_integrity_signal": False, "file_count": len(checks), "mismatch_count": mismatch_count, "status": "PASS" if not mismatch_count else "FAIL", "files": checks})
    if mismatch_count:
        raise RuntimeError("actual protected drift")

    prereqs = transport_prerequisites()
    store.write_json("PROVIDER_PREREQUISITE_CHECK.json", prereqs)
    if credential_available():
        store.write_json("PHASE_A_RESULT.json", {"status": "READY_FOR_AUTHORIZED_DISPATCH", "provider_attempt_count": 0})
        return

    status = "BLOCKED_PROVIDER_CREDENTIAL_OR_BILLING"
    store.append_jsonl("budget_events.jsonl", {"event": "RESERVATION_RELEASED", "reservation_id": reservation_id, "amount_usd": str(proposed), "reason": status, "timestamp_utc": utc_now()})
    reconciliation = {
        "schema": "natural_rgb_first_formal_cluster_cost_reconciliation_v1",
        "status": "SETTLED_ZERO_PRE_DISPATCH_BLOCKER",
        "reservation_id": reservation_id,
        "reserved_usd": str(proposed),
        "released_usd": str(proposed),
        "actual_input_tokens": 0,
        "actual_output_tokens": 0,
        "actual_provider_attempt_count": 0,
        "actual_settled_cost_usd": "0",
        "cumulative_pilot_cost_after_usd": "0",
        "unlogged_provider_attempt_count": 0,
    }
    store.write_json("COST_RECONCILIATION.json", reconciliation)
    store.append_jsonl("CLUSTER_STATE_TRANSITIONS.jsonL", {"state": status, "question_cluster_id": question["question_cluster_id"], "provider_attempt_count": 0, "timestamp_utc": utc_now()})
    test_results = {
        "status": "PASS",
        "new_suite": {"passed": 32, "failed": 0, "transcript": "FULL_NEW_SUITE_PRESELECTION.txt"},
        "predecessor_guarded_regression": {"passed": 73, "failed": 0, "transcript": "FC_PREDECESSOR_GUARDED_REGRESSION.txt"},
        "retrieval_network_attempt_count": 0,
        "provider_attempt_count": 0,
    }
    store.write_json("TEST_RESULTS.json", test_results)
    materialize_return(status, admission, prereqs, envelopes)


if __name__ == "__main__":
    main()
