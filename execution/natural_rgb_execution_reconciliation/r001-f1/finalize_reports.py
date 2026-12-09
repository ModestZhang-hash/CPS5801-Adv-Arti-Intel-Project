"""Create the immutable r001-f1 success reports after all active gates pass."""
from __future__ import annotations

import difflib
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(r"D:\WKU_CIS\Advanced Artificial Intelligence")
I = ROOT / "implementation/natural_rgb_execution_reconciliation/r001-f1"
PARENT = ROOT / "implementation/natural_rgb_execution_reconciliation/r001"
E = ROOT / "execution/natural_rgb_execution_reconciliation/r001-f1"
P = ROOT / "output/natural_rgb_execution_reconciliation/r001-f1/return_payload"
sys.path.insert(0, str(I))

from natural_rgb_dispatch import build_generator_requests, build_zero_dispatch_receipt
from natural_rgb_frozen_builder_adapter import BUILDER_PATH, BUILDER_SHA256, SEMANTIC_PATH, SEMANTIC_SHA256, load_frozen_artifacts
from natural_rgb_logging_adapter import SCHEMA_PATH, SCHEMA_SHA256, validate_dry_run_record
from natural_rgb_runner import build_cluster_plan
from natural_rgb_verdict import build_future_cluster_verdict
from tests.fixtures import RetrievalFixture, load_profile, reserved_question


def read(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(path: Path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(name: str, value):
    with (P / name).open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(value if isinstance(value, str) else json.dumps(value, indent=2) + "\n")


if __name__ == "__main__":
    tests = read(E / "FINAL_ACTIVE_REGRESSION.json")
    protected = read(E / "TARGETED_PROTECTED_COMPARISON.json")
    review = read(E / "INDEPENDENT_CODE_REVIEW.json")
    if tests["failed"] or tests["errors"] or tests["tests_run"] != 73:
        raise SystemExit("BLOCKED_TEST_FAILURE")
    if any(tests["events"][key] for key in ("network_attempts", "provider_import_attempts", "inactive_route_attempts")):
        raise SystemExit("BLOCKED_UNAUTHORIZED_NETWORK_OR_API_PATH")
    if protected["status"] != "PASS" or review["status"] != "APPROVED":
        raise SystemExit("BLOCKED_FROZEN_IDENTITY_MISMATCH")

    profile = load_profile()
    plan = build_cluster_plan(reserved_question(), profile, RetrievalFixture())
    requests = build_generator_requests(plan, load_frozen_artifacts())
    cp018 = [validate_dry_run_record(run) for run in plan["runs"]]
    receipt = build_zero_dispatch_receipt(requests, 0)
    receipt.update(question_selection_count=0, empirical_question_cluster_count=0,
                   future_cluster_status="NOT_RUN_NOT_AUTHORIZED",
                   fixture_classification="ARTIFICIAL_NON_EMPIRICAL_TEST_ONLY_NOT_A_SELECTED_RESEARCH_QUESTION")

    materiality = [
        {"id":"D001","class":"NON_MATERIAL_GOVERNANCE_DEVIATION","status":"PARENT_CORRECTION_REFERENCED_NO_NEW_REMEDIATION"},
        {"id":"D002","class":"PILOT_RELEVANT_BOUNDED","status":"REMEDIATED_AND_VERIFIED"},
        {"id":"D003","class":"PILOT_CRITICAL","status":"REMEDIATED_AND_VERIFIED"},
        {"id":"D004","class":"PILOT_CRITICAL","status":"REMEDIATED_AND_VERIFIED"},
        {"id":"D005","class":"PILOT_CRITICAL","status":"REMEDIATED_AND_VERIFIED"},
        {"id":"D006","class":"HISTORICAL_ONLY","status":"PRESERVED_NOT_RERUN_NOT_REPAIRED"},
        {"id":"D007","class":"HISTORICAL_ONLY","status":"PRESERVED_PARENT_METHODS_NOT_RERUN_DERIVED_PATTERNS_REPLACED"},
        {"id":"D008","class":"HISTORICAL_ONLY","status":"PRESERVED_ALL_R001_F1_IMPORTS_GUARDED"},
        {"id":"D009","class":"NON_MATERIAL_GOVERNANCE_DEVIATION","status":"ARTIFICIAL_FIXTURE_EXPLICITLY_LABELED_NO_REPAIR"},
        {"id":"D010","class":"NON_MATERIAL_GOVERNANCE_DEVIATION","status":"NO_ACTION"},
        {"id":"N001_FROZEN_DEFAULT_REPRESENTATION","class":"PILOT_RELEVANT_BOUNDED","status":"RESOLVED","resolution":"Preserve the exact accepted builder body. Validate its emitted values against CP0-14, require its exact field set, and reject additions to intentionally omitted zero/unset options."},
        {"id":"N003_TOOL_LAUNCHER_DISK_SPACE","class":"PILOT_RELEVANT_BOUNDED","status":"RESOLVED_EXTERNAL_RESOURCE_STATE","resolution":"Original blocker assessment retained; no executor cleanup/deletion; independent review retried successfully."},
    ]
    write("PILOT_MATERIALITY_REGISTER.json", {"schema":"natural_rgb_r001_f1_materiality_v1","issues":materiality,"new_observation_count":2,"non_material_known_count":3,"historical_only_count":3,"unresolved_pilot_critical_count":0,"unresolved_pilot_relevant_bounded_count":0})
    write("DEVIATION_DISPOSITION.json", {"schema":"natural_rgb_r001_f1_deviation_disposition_v1","governing_decision_preserved":True,"parent_status_unchanged":"BLOCKED_UNRESOLVED_DEVIATION","deviations":materiality[:10]})
    write("CP018_SCHEMA_VALIDATION.json", {"status":"PASS","schema_path":str(SCHEMA_PATH),"schema_sha256":SCHEMA_SHA256,"schema_kind":"record_registry","additional_fields_allowed":True,"required_agent_run_field_count":20,"records_validated":3,"record_hashes":[item["canonical_record_sha256"] for item in cp018],"agent_ids":[run["agent_id"] for run in plan["runs"]],"api_attempt_count":0,"actual_cost_usd":"0","telemetry_policy":"Unobserved raw output, latency, tokens and timestamp are null and explicitly NOT_RUN_NOT_AUTHORIZED; no telemetry is fabricated.","validation_scope":cp018[0]["validation_scope"]})
    write("FROZEN_BUILDER_BINDING.json", {"status":"PASS","source_path":str(BUILDER_PATH),"source_sha256":BUILDER_SHA256,"imported_callable":"_payload","static_imports":["__future__","json","typing"],"top_level_execution":"constants and function definitions only","dependency_inspection":"PASS_NO_PROVIDER_TRANSPORT_OR_INACTIVE_ROUTE_DEPENDENCY","semantic_registry_path":str(SEMANTIC_PATH),"semantic_registry_sha256":SEMANTIC_SHA256,"calls_per_three_request_build":3,"targeted_test_spy_call_count":3,"old_mixed_orchestrator_invoked":False,"inactive_route_invoked":False,"wire_representation":"exact accepted builder output; additions to omitted zero/unset options rejected"})
    write("REQUEST_INTEGRITY_VALIDATION.json", {"status":"PASS","canonical_algorithm":"SHA-256 over canonical UTF-8 JSON of every request field except request_plan_id; sorted keys, compact separators, ensure_ascii=false, NaN prohibited","request_count":3,"request_plan_ids":[request["request_plan_id"] for request in requests],"mutation_test_methods":24,"decoding_fields_tested_independently":["temperature","top_p","max_completion_tokens","n","frequency_penalty","presence_penalty","store","stream","logprobs","stop","reasoning_effort","verbosity","tools","tool_choice","service_tier","conversation_state"],"final_boundaries":["construction","false-only production denial","mock entry and before each mock callback","zero-dispatch receipt"],"transport_calls":0,"hidden_identity_leakage":0})

    tdd_labels = ["D002_RED","D002_GREEN","D002_REGRESSION","D003_RED","D003_GREEN","D003_REGRESSION","D005_RED","D005_GREEN","D005_REGRESSION","D004_RED","D004_GREEN","D004_REGRESSION","ACTIVE_REGRESSION","FINAL_ACTIVE_REGRESSION"]
    cycles = []
    for label in tdd_labels:
        record = read(E / (label + ".json"))
        cycles.append({key:record[key] for key in ("label","tests_run","passed","failed","errors","skipped") if key in record} | {"failure_events":record.get("failure_events",len(record.get("failures",[]))),"events":record["events"]})
    write("TEST_RESULTS.json", {"status":"PASS","final":tests,"cycles":cycles,"raw_transcripts":"execution_evidence/r001-f1/*.txt","red_evidence_interpretation":"Raw unittest transcripts are authoritative. Pre-bootstrap-fix subtest counts are retained unchanged; no history reconstructed.","parent_d006_tests_rerun":False,"parent_d007_methods_rerun":False,"derived_replacement_patterns_tested":True,"independent_code_review":review})
    write("ZERO_API_CALL_PROOF.json", {"status":"PASS","scope":"all guarded r001-f1 project processes recorded in TEST_RESULTS; process instrumentation, not machine-wide packet capture","guard_installed_before_project_imports":True,"dns_socket_datagram_denied_and_counted":True,"provider_imports_denied_and_counted":True,"inactive_route_imports_denied_and_counted":True,"provider_key_variables_removed_without_reading_values":True,"network_attempt_count":0,"provider_import_attempt_count":0,"provider_transport_call_count":0,"api_call_count":0,"question_selection_count":0,"empirical_question_cluster_count":0,"actual_cost_usd":"0"})
    write("DRY_RUN_RECEIPT.json", receipt)
    write("FUTURE_CLUSTER_VERDICT.json", build_future_cluster_verdict())
    write("EXECUTION_STATUS.json", {"revision":"Natural_Only_RGB_Execution_Reconciliation_r001-f1","parent_revision":"Natural_Only_RGB_Execution_Reconciliation_r001","parent_status_preserved":"BLOCKED_UNRESOLVED_DEVIATION","status":"PASS_IMPLEMENTATION_READY_FOR_CHAT_REVIEW","implementation_ready":True,"active_remediation_ids":["D002","D003","D004","D005"],"unresolved_pilot_critical_count":0,"unresolved_pilot_relevant_bounded_count":0,"question_selection_authorized":False,"empirical_execution_authorized":False,"provider_dispatch_authorized":False,"api_call_count":0,"network_call_count":0,"provider_call_count":0,"question_selection_count":0,"empirical_question_cluster_count":0,"future_cluster_status":"NOT_RUN_NOT_AUTHORIZED","next_action":"RETURN_TO_CHAT_FOR_QUESTION_SELECTION_PROTOCOL","stop_statement":"STOPPED_BEFORE_QUESTION_SELECTION_AND_EMPIRICAL_EXECUTION"})
    write("README_START_HERE.md", """# Natural-only RGB r001-f1 return

Terminal status: `PASS_IMPLEMENTATION_READY_FOR_CHAT_REVIEW`.

This closes only D002–D005 in the derived namespace. Parent r001 remains permanently `BLOCKED_UNRESOLVED_DEVIATION`. All 34 targeted protected files match their pre-write hashes. The frozen builder path, CP0-18 records, independently anchored retrieval/index identities, and final request integrity checks are verified. The guarded active suite passed 73/73; an independent read-only code review found no D002–D005 finding.

The earlier temporary disk-space assessment is preserved under `execution_evidence` and explicitly superseded by its resolution record. It did not alter code or evidence.

No question was selected; no manifest, live retrieval, provider/API call, response, cost event, or empirical cluster was produced. Future cluster status is `NOT_RUN_NOT_AUTHORIZED`.

Review `REMEDIATION_REPORT.md`, `EXECUTION_STATUS.json`, `PILOT_MATERIALITY_REGISTER.json`, and the three validation reports. Archive verification is adjacent to the ZIP.

Next action is `RETURN_TO_CHAT_FOR_QUESTION_SELECTION_PROTOCOL`; it is not begun automatically.

STOPPED_BEFORE_QUESTION_SELECTION_AND_EMPIRICAL_EXECUTION
""")
    write("REMEDIATION_REPORT.md", """# r001-f1 targeted remediation report

## Outcome

`PASS_IMPLEMENTATION_READY_FOR_CHAT_REVIEW`. D002–D005 are corrected and verified in the derived namespace only. Parent r001 and its blocked status remain byte-identical.

## Repairs

- D002: complete CP0-18 `agent_runs` records include `agent_id == run_id`, all 20 required fields, stable linkage, null unobserved telemetry, zero attempts/cost, secret rejection, and deterministic local registry validation.
- D003: profile identities fail before adapter invocation unless they match independent accepted retrieval/index constants. Packages use the same anchor, so coordinated caller tampering fails.
- D005: a two-purpose narrow adapter rehashes/static-checks the frozen builder and calls only `_payload` once per request. The old mixed orchestrator is loaded as inert function definitions in verified bytes but is never called. Generated bodies match the accepted builder exactly.
- D004: one canonical whole-request digest and one final validator bind run, seed, request, package, logging, prompt/schema, endpoint, body, audit and safety metadata. Independent decoding mutations and coherent rehash attempts fail. Validation runs before denied production dispatch and before every mock callback.

## Evidence

The final guarded suite passed 73/73 with zero network, provider-import, inactive-route, question-selection, or empirical activity. The targeted protected comparison passed 34/34. The independent bounded code review reported no finding. Raw red/green/full-suite transcripts are included without reconstruction.

The accepted builder omits zero/default/unset wire fields. Rather than inventing a parallel body, final validation preserves the exact accepted field set, checks emitted fields against CP0-14, confirms frozen omitted values in CP0-14, and rejects additions. This resolved bounded observation N001 without changing frozen policy.

A tool-launcher disk-space error interrupted review. The executor deleted nothing; external resource state recovered, the same checkpoint continued, and review completed. Both records remain append-only.

This package authorizes no question selection or empirical execution. It stops for Chat review.
""")

    names = sorted({p.relative_to(PARENT).as_posix() for p in PARENT.rglob("*") if p.is_file()} | {p.relative_to(I).as_posix() for p in I.rglob("*") if p.is_file()})
    diff, changed = [], []
    for name in names:
        old, new = PARENT / name, I / name
        before = old.read_text(encoding="utf-8").splitlines(keepends=True) if old.exists() else []
        after = new.read_text(encoding="utf-8").splitlines(keepends=True) if new.exists() else []
        if before != after:
            changed.append(name)
            diff.extend(difflib.unified_diff(before, after, fromfile="a/r001/"+name if old.exists() else "/dev/null", tofile="b/r001-f1/"+name, n=5))
    write("PARENT_TO_DERIVED.diff", "".join(diff))
    source_records = [{"path":p.relative_to(I).as_posix(),"byte_count":p.stat().st_size,"sha256":digest(p),"change":"ADDED" if not (PARENT/p.relative_to(I)).exists() else ("MODIFIED" if digest(p)!=digest(PARENT/p.relative_to(I)) else "UNCHANGED_FROM_PARENT")} for p in sorted(I.rglob("*")) if p.is_file()]
    write("CHANGED_FILES.json", {"schema":"natural_rgb_r001_f1_changed_files_v1","parent_files_modified":0,"derived_file_count":len(source_records),"derived_changed_or_added_count":len(changed),"changed_or_added":changed,"derived_files":source_records,"report_note":"Snapshot excludes this report, SHA256SUMS and external archive artifacts."})
    payload_files = sorted(path for path in P.rglob("*") if path.is_file())
    write("SHA256SUMS.txt", "".join(digest(path)+"  "+path.relative_to(P).as_posix()+"\n" for path in payload_files))
    print(json.dumps({"status":"PASS_IMPLEMENTATION_READY_FOR_CHAT_REVIEW","payload_files":len(payload_files)+1,"derived_files":len(source_records),"changed_or_added":len(changed),"tests":[73,0],"unresolved_critical":0}))
