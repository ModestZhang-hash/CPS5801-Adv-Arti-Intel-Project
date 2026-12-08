"""Offline diagnostic audit only; never selects questions or invokes a provider."""
from __future__ import annotations

import ast
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import socket
import sys
import unittest

PROJECT = Path(r"D:\WKU_CIS\Advanced Artificial Intelligence")
IMPL = PROJECT / "implementation/natural_rgb_execution_reconciliation/r001"
OUT = Path(__file__).resolve().parent
LEGACY = PROJECT / "implementation/cp0_20/full_preflight/r001"
CANON = PROJECT / "implementation/cp0_20/canonical_artifact_materialization/r001/canonical_artifacts"
sys.dont_write_bytecode = True
sys.path.insert(0, str(IMPL))
network_attempts = []


def deny_network(*args, **kwargs):
    network_attempts.append("blocked socket operation; arguments not recorded")
    raise AssertionError("NETWORK_PROHIBITED")


socket.create_connection = deny_network
socket.socket.connect = deny_network
socket.socket.connect_ex = deny_network
socket.socket.sendto = deny_network
socket.getaddrinfo = deny_network

from natural_rgb_runner import PlanValidationError, build_cluster_plan
from natural_rgb_dispatch import (
    DispatchAuthorizationError, DispatchValidationError, build_generator_requests,
    build_zero_dispatch_receipt, dispatch_requests, _validate_requests,
)
from tests.fixtures import RetrievalFixture, frozen_generator_artifacts, load_profile, reserved_question


def plan():
    return build_cluster_plan(reserved_question(), load_profile(), RetrievalFixture())


class SupplementalAcceptance(unittest.TestCase):
    def test_cp018_agent_id_compatibility(self):
        schema = json.loads((CANON / "cp0_18_logging_schema_v1.json").read_text())
        self.assertIn("agent_id", schema["protocol_record_types"]["agent_runs"]["required_fields"])
        for run in plan()["runs"]:
            self.assertEqual(run.get("agent_id"), run["run_id"], "legacy_agent_id is not the frozen agent_id field")

    def test_frozen_identity_rejects_coordinated_profile_and_package_tamper(self):
        profile = load_profile()
        profile["frozen_identities"]["retrieval_configuration_id"] = "0" * 64
        profile["frozen_identities"]["rgbn_index_identity_sha256"] = "0" * 64
        adapter = RetrievalFixture()
        adapter.mutate = lambda package, call: dict(package, retrieval_configuration_id="0" * 64, index_identity_sha256="0" * 64)
        with self.assertRaises(PlanValidationError):
            build_cluster_plan(reserved_question(), profile, adapter)

    def test_request_validation_rejects_frozen_decoding_tamper(self):
        requests = build_generator_requests(plan(), frozen_generator_artifacts())
        requests[0]["request_body"]["temperature"] = 0.9
        with self.assertRaises(DispatchValidationError):
            _validate_requests(requests)

    def test_request_validation_rejects_missing_request_plan_identity(self):
        requests = build_generator_requests(plan(), frozen_generator_artifacts())
        requests[0].pop("request_plan_id")
        with self.assertRaises(DispatchValidationError):
            _validate_requests(requests)

    def test_false_dispatch_flag_never_reaches_transport(self):
        calls = []
        requests = build_generator_requests(plan(), frozen_generator_artifacts())
        with self.assertRaises(DispatchAuthorizationError):
            dispatch_requests(requests, lambda request: calls.append(request), dispatch_authorized=False)
        self.assertEqual(calls, [])


def flatten(suite):
    for test in suite:
        if isinstance(test, unittest.TestSuite):
            yield from flatten(test)
        else:
            yield test


def run_suite(suite):
    stream = io.StringIO()
    result = unittest.TextTestRunner(stream=stream, verbosity=2).run(suite)
    return {
        "run": result.testsRun,
        "passed": result.testsRun - len(result.failures) - len(result.errors) - len(result.skipped),
        "failed": len(result.failures), "errors": len(result.errors),
        "failures": [{"test": test.id(), "traceback": tb} for test, tb in result.failures + result.errors],
        "transcript": stream.getvalue(),
    }


def write_new(name, value):
    with (OUT / name).open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(value if isinstance(value, str) else json.dumps(value, indent=2) + "\n")


if __name__ == "__main__":
    loader = unittest.TestLoader()
    excluded = {
        "test_dispatch_is_denied_before_transport_for_default_and_true_flag": "contains dispatch_authorized=True; not repeated",
        "test_profile_tampering_fails_before_retrieval": "contains prohibited selection-seed literal in a negative test; not repeated",
    }
    selected = []
    exclusions = []
    for module in ("profile", "runner", "dispatch", "verdict"):
        for test in flatten(loader.loadTestsFromName("tests.test_natural_rgb_" + module)):
            reason = excluded.get(test._testMethodName)
            if reason:
                exclusions.append({"test": test.id(), "reason": reason})
            else:
                selected.append(test)
    regression = run_suite(unittest.TestSuite(selected))
    sys.path.append(str(LEGACY))
    spec = importlib.util.spec_from_file_location("resume_legacy_dispatch_tests", LEGACY / "tests/test_dispatch_guard.py")
    legacy_module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(legacy_module)
    legacy = run_suite(unittest.TestSuite([
        legacy_module.DispatchGuardTests("test_preflight_denies_before_callback"),
        legacy_module.DispatchGuardTests("test_unknown_mode_fails_closed"),
    ]))
    acceptance = run_suite(loader.loadTestsFromTestCase(SupplementalAcceptance))
    imports = []
    for file in sorted(IMPL.rglob("*.py")):
        tree = ast.parse(file.read_text(encoding="utf-8"), filename=str(file))
        names = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                names.append(node.module)
        imports.append({"file": str(file.relative_to(IMPL)), "imports": names})
    binding = json.loads((OUT / "SOURCE_BINDING.json").read_text())
    bound = [binding["contract"], binding["accepted_dependency_registry"], *binding["canonical_artifacts"], *binding["cp0_20_reference_implementation"], *binding["a003_binding"]["identity_files"]]
    verified = []
    for item in bound:
        content = Path(item["path"]).read_bytes()
        actual = hashlib.sha256(content).hexdigest()
        verified.append({"path": item["path"], "sha256": actual, "byte_count": len(content), "matches": actual == item["sha256"] and len(content) == item["byte_count"]})
    binding_ok = all(item["matches"] for item in verified)
    write_new("SOURCE_BINDING_REVALIDATION.json", {"status": "PASS" if binding_ok else "FAIL", "files": verified})
    receipt = build_zero_dispatch_receipt(build_generator_requests(plan(), frozen_generator_artifacts()), 0)
    receipt.update(question_selection_count=0, formal_cluster_count=0, fixture_provenance="artificial preexisting unit-test fixture; not evidence of an accepted reserved RGB question", acceptance_status="BLOCKED_UNRESOLVED_DEVIATION")
    write_new("RESUME_DRY_RUN_RECEIPT.json", receipt)
    proof = {"scope": "this offline audit process only; not operating-system-wide traffic monitoring", "network_guard": "socket connection, datagram and DNS entrypoints replaced with deny functions before project imports", "network_attempt_count": len(network_attempts), "network_call_count": 0, "provider_api_call_count": 0, "provider_transport_call_count": 0, "question_selection_count": 0, "formal_cluster_count": 0, "dispatch_authorized": False, "credentials": "provider key environment variables removed in parent command; values never read", "production_module_imports": imports, "mock_only_test_calls": "explicit marked in-memory transport; no provider SDK imported"}
    write_new("RESUME_ZERO_API_CALL_PROOF.json", proof)
    report = {"status": "BLOCKED_UNRESOLVED_DEVIATION", "safe_new_regression": regression, "safe_legacy_regression": legacy, "supplemental_contract_acceptance": acceptance, "excluded_tests": exclusions, "source_binding_verified": binding_ok, "network_attempt_count": len(network_attempts), "note": "Passing unit tests do not waive failed contract acceptance. Original implementation/tests remain unchanged."}
    write_new("RESUME_TEST_RESULTS.json", report)
    write_new("RESUME_TEST_RESULTS.txt", "SAFE NEW REGRESSION\n" + regression["transcript"] + "\nSAFE LEGACY REGRESSION\n" + legacy["transcript"] + "\nSUPPLEMENTAL CONTRACT ACCEPTANCE\n" + acceptance["transcript"])
    print(json.dumps({"status": report["status"], "new": [regression["passed"], regression["failed"]], "legacy": [legacy["passed"], legacy["failed"]], "acceptance": [acceptance["passed"], acceptance["failed"]], "binding": binding_ok, "network_attempts": len(network_attempts)}))
    sys.exit(0 if acceptance["failed"] == 0 and binding_ok and not network_attempts else 2)
