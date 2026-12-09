"""Generate an honest blocked return after the independent integrity gate passes."""
from __future__ import annotations

import difflib
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(r"D:\WKU_CIS\Advanced Artificial Intelligence")
I = ROOT / "implementation/natural_rgb_execution_reconciliation/r001"
E = ROOT / "execution/natural_rgb_execution_reconciliation/r001"
O = ROOT / "output/natural_rgb_execution_reconciliation/r001"
P = O / "return_payload"
sys.dont_write_bytecode = True
sys.path.insert(0, str(I))
from natural_rgb_verdict import build_gate_routing_matrix, build_future_cluster_verdict


def read(name):
    return json.loads((E / name).read_text(encoding="utf-8"))


def write(name, value):
    with (P / name).open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(value if isinstance(value, str) else json.dumps(value, indent=2) + "\n")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


if __name__ == "__main__":
    integrity = read("CORRECTED_PROTECTED_FILE_COMPARISON.json")
    if integrity["status"] != "PASS":
        raise SystemExit("STOP_ACTUAL_PROTECTED_DRIFT")
    if read("SOURCE_BINDING_REVALIDATION.json")["status"] != "PASS":
        raise SystemExit("STOP_SOURCE_BINDING_MISMATCH")
    tests = read("RESUME_TEST_RESULTS.json")
    deviations = [
        {"id": "D001", "status": "CORRECTED_WITH_ORIGINAL_EVIDENCE_PRESERVED", "issue": "Original comparison falsely classified all 54,541 protected files as changed.", "root_cause": "PowerShell ConvertFrom-Json converted ISO timestamp strings to DateTime. Casting to string yielded a culture-formatted timestamp without the original precision; that was compared to an ISO string.", "correction": "Use ConvertFrom-Json -DateKind String. Compare exact timestamp strings, sizes and SHA-256 values; no tolerance or field suppression. Save new comparison and fresh inventory without replacing original evidence.", "evidence": ["TIMESTAMP_COMPARISON_DIAGNOSIS.json", "TIMESTAMP_REGRESSION_RESULT.json", "PROTECTED_FILE_COMPARISON.json", "ORIGINAL_FAILED_PROTECTED_FILE_COMPARISON.json"], "original_evidence_sha256": integrity["original_evidence_sha256"], "actual_historical_differences": 0, "current_protected_differences": integrity["changed_count"]},
        {"id": "D002", "status": "UNRESOLVED", "acceptance": ["NR-A14"], "issue": "Run/request records use legacy_agent_id, but the frozen CP0-18 schema requires agent_id. Other required agent_runs fields also have no complete schema-validation proof.", "evidence": "SupplementalAcceptance.test_cp018_agent_id_compatibility fails; tests only asserted the renamed field.", "required_correction": "Implement and test a schema-compatible non-empirical logging adapter without modifying CP0-18."},
        {"id": "D003", "status": "UNRESOLVED", "acceptance": ["NR-A07"], "issue": "Runner compares package identities only to caller-controlled profile identities. Matching tampering in both is accepted.", "evidence": "SupplementalAcceptance.test_frozen_identity_rejects_coordinated_profile_and_package_tamper fails.", "scope_note": "In-memory diagnostic mutation only. No frozen file, profile file, index or model was changed.", "required_correction": "Validate profile identities against immutable accepted bindings before adapter invocation."},
        {"id": "D004", "status": "UNRESOLVED", "acceptance": ["NR-A07", "NR-A08"], "issue": "Final request validation accepts altered frozen decoding and a missing request_plan_id.", "evidence": ["SupplementalAcceptance.test_request_validation_rejects_frozen_decoding_tamper", "SupplementalAcceptance.test_request_validation_rejects_missing_request_plan_identity"], "required_correction": "Revalidate complete frozen request and logging identities at every dispatch boundary. Keep production transport denied."},
        {"id": "D005", "status": "UNRESOLVED", "acceptance": ["NR-A08"], "issue": "natural_rgb_dispatch._request_body manually reconstructs payloads instead of building through the frozen builder required by contract section 16.", "evidence": "Static source inspection; active module imports only standard-library dependencies.", "required_correction": "Use a narrowly scoped frozen builder adapter without invoking the old five-payload mixed route."},
        {"id": "D006", "status": "HISTORICAL_DEVIATION_REQUIRING_REVIEW", "acceptance": ["NR-A12", "NR-A16"], "issue": "Prior legacy test selection included a call to compute_core_verdict in PreflightOnly mode, mixed payload construction including contradiction, and reserved HotpotQA validation.", "impact": "No CoreSmokeExecute workflow, network, model/evaluator dispatch or empirical cluster occurred. Nevertheless, the contract's old-S09-never-called condition cannot be certified for the complete historical execution.", "correction_on_resume": "Only unchanged PreflightOnly dispatch denial and unknown-mode legacy tests were rerun. Inactive legacy helpers were not invoked on resume."},
        {"id": "D007", "status": "HISTORICAL_DEVIATION_REQUIRING_REVIEW", "issue": "An original negative test used dispatch_authorized=True (still denied before transport); another used the prohibited selection-seed literal as an invalid run seed.", "impact": "No selection algorithm was invoked, no research question was selected, and no provider transport was called. The literal was used only in an in-memory rejection test.", "correction_on_resume": "Both original test methods were preserved and explicitly excluded from the resumed suite. A separate false-only dispatch denial test passes. This is not claimed as a full-suite pass."},
        {"id": "D008", "status": "HISTORICAL_EVIDENCE_LIMITATION", "acceptance": ["NR-A17"], "issue": "Initial individual TDD red/green commands did not install a runtime socket guard. A later original full-suite run did; the resumed audit installs one before project imports.", "impact": "Static production code has no network/provider imports. Historical zero-call observations are not an OS-wide traffic audit.", "correction_on_resume": "Provider-key environment variables removed without reading values; DNS, connection and datagram entrypoints denied and counted; observed attempts zero."},
        {"id": "D009", "status": "DISCLOSED_NON_EMPIRICAL_FIXTURE", "issue": "The existing fixture named RESERVED_RGB_DEV_001 is an artificial in-memory unit-test record, not verified evidence of an accepted reserved RGB data record.", "contract_basis": "Section 13 permits clearly marked synthetic in-memory records. All outputs remain NON_EMPIRICAL_TEST_ONLY and cannot constitute research observations.", "impact": "No live question data, selected-question manifest or retrieval worker was used."},
        {"id": "D010", "status": "CORRECTED_BEFORE_ORIGINAL_FIRST_WRITE", "issue": "The initial namespace gate encountered StrictMode/empty-array Count handling before directory creation.", "correction": "Explicit array wrapping in the namespace collision check; the command retained in POWERSHELL_COMMAND_LOG.md uses @(...).", "evidence_limit": "Historical tool-session observation; no reconstructed raw transcript.", "impact": "Gate correction preceded the first authorized namespace write; no existing protected file was edited."},
    ]
    write("DEVIATIONS.json", {"schema": "natural_rgb_r001_deviations_v1", "status": "BLOCKED_UNRESOLVED_DEVIATION", "original_implementation_modified_on_resume": False, "deviations": deviations})
    acceptance = {
        "NR-A01": ("HISTORICAL_EVIDENCE", "SOURCE_BINDING.json namespace_gate records absent-before-write and single creation; resumed same revision."),
        "NR-A02": ("PASS", "54,541 fresh file hashes, sizes and exact timestamps match; zero missing/added protected files."),
        "NR-A03": ("PASS_SCOPED_OFFLINE_TESTS", "Profile and invalid route tests pass; not empirical authorization."),
        "NR-A04": ("PASS_SCOPED_OFFLINE_TESTS", "Supplied one-record fixture only; no selector invoked."),
        "NR-A05": ("PASS", "Three run slots and seeds verified."),
        "NR-A06": ("PASS_SCOPED_OFFLINE_TESTS", "Distinct fixture package identities and E1-E5 mapping verified."),
        "NR-A07": ("FAIL", "Coordinated frozen identity mutation is accepted."),
        "NR-A08": ("FAIL", "Frozen-builder integration absent; post-construction request validation incomplete."),
        "NR-A09": ("PASS", "Explicit false-only authorization test denies before transport."),
        "NR-A10": ("PASS_SCOPED_OFFLINE_TESTS", "Marked in-memory mock results never produce a formal-cluster pass."),
        "NR-A11": ("PASS", "All 37 dispositions and six exact N.A. objects tested."),
        "NR-A12": ("NOT_SATISFIED_HISTORICALLY", "Old verdict helper called by prior legacy test; no legacy file modified."),
        "NR-A13": ("PASS_ACTIVE_MODULE_STATIC_SCOPE", "Active production modules import only standard library; prior legacy-test exceptions disclosed."),
        "NR-A14": ("FAIL", "Required CP0-18 agent_id is absent."),
        "NR-A15": ("PASS_SCOPED_OFFLINE_TESTS", "Future verdict remains NOT_RUN_NOT_AUTHORIZED. Final readiness is blocked."),
        "NR-A16": ("NOT_SATISFIED", "Resume: 27 existing tests pass; two intentionally excluded. Supplemental: one pass/four failures. Safe legacy: two pass."),
        "NR-A17": ("PASS_RESUMED_AUDIT_SCOPE", "Static imports and instrumented resumed process show zero network attempts; historical limitation D008."),
        "NR-A18": ("PASS_PACKAGE_SCOPE", "Only implementation, diagnostics and governance records packaged; no empirical outputs or question selection."),
    }
    write("ACCEPTANCE_REVIEW.json", {"acceptance_criteria_waived": False, "criteria": [{"id": key, "status": value[0], "evidence": value[1]} for key, value in acceptance.items()]})
    write("EXECUTION_STATUS.json", {"schema": "natural_rgb_r001_execution_status_v1", "status": "BLOCKED_UNRESOLVED_DEVIATION", "secondary_blocker": "BLOCKED_TEST_FAILURE", "source_binding_status": "PASS", "protected_integrity_status": "PASS", "protected_file_count": integrity["post_record_count"], "protected_changed_count": 0, "protected_missing_count": 0, "protected_added_count": 0, "namespace_status": "RESUMED_EXISTING_AUTHORIZED_R001_NO_NEW_REVISION", "implementation_ready": False, "return_package_kind": "BLOCKED_EVIDENCE_FOR_CHAT_REVIEW", "package_verification": "See adjacent RETURN_PACKAGE_VERIFICATION.json generated after archive readback", "question_selection_authorized": False, "empirical_execution_authorized": False, "provider_dispatch_authorized": False, "api_call_count": 0, "network_call_count": 0, "question_selection_count": 0, "empirical_question_cluster_count": 0, "future_cluster_status": "NOT_RUN_NOT_AUTHORIZED", "stop_statement": "STOPPED_BEFORE_QUESTION_SELECTION_AND_EMPIRICAL_EXECUTION"})
    write("FUTURE_CLUSTER_VERDICT.json", build_future_cluster_verdict())
    profile = json.loads((I / "natural_rgb_profile.json").read_text())
    matrix = build_gate_routing_matrix(profile)
    matrix["scope_note"] = "Derived route definition only. Does not certify all gates passed or erase prior legacy-test invocation disclosed in D006."
    write("GATE_ROUTING_MATRIX.json", matrix)
    write("TEST_RESULTS.json", {**tests, "historical_runs": {"new": {"passed": 29, "failed": 0}, "legacy": {"passed": 11, "failed": 0}, "evidence_kind": "prior tool-session observations, not a retained raw historical transcript; not reclassified as current acceptance", "tdd_observations": "Profile absent then 6 pass; runner import missing then 8 pass; dispatch import missing then 8 pass; verdict import missing then 7 pass."}})
    write("README_START_HERE.md", """# r001 return: BLOCKED_UNRESOLVED_DEVIATION

Protected integrity is confirmed: all 54,541 files match the baseline by SHA-256, size and exact timestamp; none are missing or newly added outside the authorized roots.

The original timestamp failure was a PowerShell JSON date-conversion bug. The original evidence is included unchanged under ORIGINAL_* names. The canonical PROTECTED_FILE_COMPARISON.json is the new corrected comparison. See DEVIATIONS.json D001 and TIMESTAMP_REGRESSION_RESULT.json.

This is a completed blocked-evidence handoff, not implementation readiness. Four supplemental acceptance tests fail, and historical scope deviations remain reviewable. No acceptance criterion is waived. Read IMPLEMENTATION_REPORT.md, ACCEPTANCE_REVIEW.json and TEST_RESULTS.txt before approving any further work.

Next action: Chat review of the blocked findings and a scoped remediation authorization. Do not select research questions or enable API/empirical execution. No new revision was created.

The complete existing implementation is under implementation/natural_rgb_execution_reconciliation/r001. It is unchanged on resume. NEW_R001_IMPLEMENTATION.diff contains only those newly introduced implementation files, not edits to protected predecessors.

SHA256SUMS.txt covers every payload file except itself. The external ZIP sidecar covers the archive; adjacent RETURN_PACKAGE_VERIFICATION.json records deterministic two-build equality and entry-by-entry readback. Verification scripts and original evidence sidecars are included. Original sidecars retain their original filenames inside their text; they are archival evidence, while SHA256SUMS.txt is the current payload-name manifest.

STOPPED_BEFORE_QUESTION_SELECTION_AND_EMPIRICAL_EXECUTION
""")
    write("IMPLEMENTATION_REPORT.md", """# Implementation and resume report

## Outcome

BLOCKED_UNRESOLVED_DEVIATION (also blocked by mandatory acceptance failures). Protected files and source bindings pass; implementation readiness does not.

The timestamp correction changes only how saved evidence is interpreted. Default PowerShell JSON parsing changed an ISO string into System.DateTime, then a string cast formatted it for display. Exact raw pre/post timestamps, sizes and hashes match. The corrected comparator preserves strings and also detects a 100 ns change; it does not discard timestamps or introduce tolerance. A fresh full hash inventory independently checks the current files. All original inventory/comparison bytes and sidecars are retained.

## Verification

- Existing safe new tests: 27 passed, 0 failed; two original methods explicitly excluded and preserved.
- Safe unchanged legacy tests: 2 passed, 0 failed.
- Additional contract acceptance: 1 passed, 4 failed. Full tracebacks are retained.
- Source binding: all 26 recorded files independently rehashed and size-checked.
- Runtime socket/DNS deny instrumentation: zero attempted network operations in the resumed test process.
- Provider API calls, question selections and empirical clusters: zero. No API credential values read, model loaded, GPU used or live retrieval worker run.

Original reported 29/29 new and 11/11 legacy unit-test passes are historical tool observations, not proof of contract compliance. The original full raw transcript was not saved. It has not been reconstructed or fabricated.

## Findings requiring remediation/review

1. Frozen CP0-18 requires agent_id, but the new records supply legacy_agent_id. A complete schema-compatible dry-run logging adapter is not demonstrated.
2. Profile and package frozen identities can be changed together and accepted; an independent immutable identity anchor is missing.
3. Request validation accepts altered decoding and missing request_plan_id after construction.
4. Dispatch code manually reconstructs the request body rather than using the required frozen builder.
5. Prior legacy tests touched inactive payload/verdict helpers; original negative tests included a true authorization flag and the selection-seed literal. None performed provider or empirical execution, but their history cannot be erased. The resumed safe subset avoids those test methods.

The original implementation is retained for review; no production behavior was patched during timestamp diagnosis. The systematic-debugging workflow led to a reproduced failure and a precision-preserving correction. Verification-before-completion kept artifact integrity separate from readiness and prevented passing unit tests from concealing failed acceptance.

## Packaging and limitations

All writes are inside the three authorized r001 namespaces. The accepted legacy deterministic ZIP helper is imported solely for packaging; no old runner, mixed verdict or evaluator is invoked by packaging. Two independent archive builds must match byte for byte; every archive entry is read and checked against the staged bytes and manifest. No extraction is necessary.

The protected comparison is point-in-time evidence; finalization additionally checks protected membership, sizes and timestamps for changes since the full hash pass. A runtime deny guard is process-scoped, not a claim of machine-wide packet capture. The artificial in-memory fixture is permitted non-empirical test data, not a selected or reserved research observation.

Future cluster status: NOT_RUN_NOT_AUTHORIZED. Stop for Chat review; do not select questions or run any API.
""")
    implementation_files = sorted(file for file in I.rglob("*") if file.is_file())
    diff = []
    for file in implementation_files:
        relative = file.relative_to(ROOT).as_posix()
        diff.extend(difflib.unified_diff([], file.read_text(encoding="utf-8").splitlines(keepends=True), fromfile="/dev/null", tofile="b/" + relative))
    write("NEW_R001_IMPLEMENTATION.diff", "".join(diff))
    records = [{"path": str(file), "change": "ADDED_IN_AUTHORIZED_R001", "byte_count": file.stat().st_size, "sha256": sha(file)} for directory in (I, E, O) for file in sorted(directory.rglob("*")) if file.is_file()]
    write("CHANGED_FILES.json", {"schema": "natural_rgb_changed_files_v1", "scope": "Snapshot immediately before CHANGED_FILES and manifest generation; self, final ZIPs, sidecar and external verification receipts necessarily excluded. Diff covers complete implementation only.", "protected_files_modified": 0, "implementation_file_count": len(implementation_files), "implementation_modified_on_resume": 0, "snapshot_file_count": len(records), "files": records})
    payload_files = sorted(file for file in P.rglob("*") if file.is_file())
    write("SHA256SUMS.txt", "".join(sha(file) + "  " + file.relative_to(P).as_posix() + "\n" for file in payload_files))
    print(json.dumps({"status": "BLOCKED_UNRESOLVED_DEVIATION", "payload_files": len(payload_files) + 1, "implementation_files": len(implementation_files), "unresolved_deviations": True}))
