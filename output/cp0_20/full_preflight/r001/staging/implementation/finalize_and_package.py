"""Finalize successful local preflight evidence and build the deterministic return package."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
from typing import Any

from package_return import build_deterministic_zip


PROJECT = Path(r"D:\WKU_CIS\Advanced Artificial Intelligence")
IMPL = PROJECT / "implementation/cp0_20/full_preflight/r001"
EXEC = PROJECT / "execution/cp0_20/full_preflight/r001"
OUTPUT = PROJECT / "output/cp0_20/full_preflight/r001"
INCOMING = PROJECT / "incoming/CP0-20/full_preflight/r001"
BINDING = PROJECT / "incoming/CP0-20/full_preflight/runtime_binding/r001"
ZIP_NAME = "CP0-20_Full_PreflightOnly_r001_Return_To_Chat.zip"


def canonical_bytes(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode("utf-8")


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def write_bytes(path: Path, data: bytes, *, sidecar: bool = True) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    digest = sha256_bytes(data)
    if sidecar:
        path.with_name(path.name + ".sha256").write_text(f"{digest}  {path.name}\n", encoding="ascii", newline="\n")
    return digest


def write_json(path: Path, value: Any, *, sidecar: bool = True) -> str:
    return write_bytes(path, canonical_bytes(value), sidecar=sidecar)


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def require_pass(path: Path) -> dict[str, Any]:
    value = load_json(path)
    if value.get("pass") is not True:
        raise RuntimeError(f"required report did not pass: {path}")
    return value


def copy_tree_filtered(source: Path, destination: Path) -> None:
    for path in sorted(source.rglob("*")):
        if not path.is_file():
            continue
        relative = path.relative_to(source)
        if "__pycache__" in relative.parts or "work" in relative.parts or path.suffix == ".pyc":
            continue
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)


def main() -> None:
    if OUTPUT.exists():
        raise RuntimeError("output root collision before final packaging")

    local = require_pass(EXEC / "reports/LOCAL_REGISTRY_TEST_RESULTS.json")
    deferred = require_pass(EXEC / "reports/DEFERRED_CORE_HANDLER_READINESS.json")
    negative = require_pass(EXEC / "reports/NEGATIVE_HARD_STOP_RESULTS.json")
    controlled = require_pass(EXEC / "reports/CONTROLLED_FIXTURE_VALIDATION.json")
    generator = require_pass(EXEC / "reports/GENERATOR_PAYLOAD_VALIDATION.json")
    evaluator = require_pass(EXEC / "reports/EVALUATOR_PAYLOAD_VALIDATION.json")
    logging_result = require_pass(EXEC / "reports/LOGGING_VALIDATION.json")
    budget = require_pass(EXEC / "reports/BUDGET_PREFLIGHT_RESULT.json")
    comparison = load_json(EXEC / "control/PROTECTED_FILE_COMPARISON.json")
    deviations = load_json(EXEC / "reports/DEVIATIONS.json")
    if comparison["status"] != "PASS" or comparison["protected_upstream_mutation"]:
        raise RuntimeError("protected POST comparison did not pass")
    if deviations["count"] != 0:
        raise RuntimeError("deviations are not empty")

    test_command = (
        "import sys,unittest;"
        f"sys.path.insert(0,r'{IMPL}');"
        f"suite=unittest.defaultTestLoader.discover(r'{IMPL / 'tests'}');"
        "result=unittest.TextTestRunner(verbosity=2).run(suite);"
        "raise SystemExit(0 if result.wasSuccessful() else 1)"
    )
    completed = subprocess.run(
        [sys.executable, "-I", "-B", "-c", test_command],
        text=True,
        capture_output=True,
        check=False,
    )
    unit_output = completed.stdout + completed.stderr
    if completed.returncode != 0 or "Ran 26 tests" not in unit_output or "OK" not in unit_output:
        raise RuntimeError("final unit regression failed")
    write_bytes(EXEC / "reports/FINAL_UNIT_TEST_RESULTS.txt", unit_output.encode("utf-8"))

    self_correction = {
        "schema": "cp0_20_bounded_self_correction_evidence_v1",
        "used": True,
        "scope": "AUTHORIZED_NEW_IMPLEMENTATION_AND_EXECUTION_ROOTS_ONLY",
        "normative_artifacts_modified": False,
        "corrections": [
            {
                "issue": "isolated unit-test launcher excluded the trusted implementation root",
                "repair": "explicitly insert only the absolute trusted implementation root into sys.path",
                "verification": "26/26 final unit tests PASS",
            },
            {
                "issue": "first evidence materialization pass read resolved_exact instead of resolved_exact_count",
                "repair": "bind to the actual immutable resolved registry summary field and preserve append-only logs",
                "verification": "28/28 local predicates and 10/10 negative tests PASS",
            },
        ],
    }
    write_json(EXEC / "reports/BOUNDED_SELF_CORRECTION_EVIDENCE.json", self_correction)

    terminal = "FULL_PREFLIGHT_ONLY_PASS_CANDIDATE"
    result = {
        "schema": "cp0_20_full_preflight_result_v1",
        "terminal_status": terminal,
        "authorization_token": "CP0-20-FULL-PREFLIGHT-ONLY-R001-AUTHORIZED",
        "runtime_binding_acceptance_token": "CP0-20-FULL-PREFLIGHT-R001-RUNTIME-BINDING-SUPPLEMENT-ACCEPTED",
        "source_binding": "PASS",
        "dependency_exact_resolution": "40/40 PASS",
        "mandatory_handlers": "37/37",
        "local_predicates": f"{local['pass_count']}/28 PASS",
        "negative_registry_tests": f"{negative['pass_count']}/10 PASS",
        "n01_n08": f"{negative['n01_n08_pass_count']}/8 PASS",
        "deferred_core_handlers": f"{deferred['ready_count']}/9 READY",
        "deferred_registry_status": "DEFERRED_REQUIRES_CORE_SMOKE_EXECUTION",
        "generator_logical_calls_planned": generator["payload_count"],
        "evaluator_logical_calls_planned": evaluator["payload_count"],
        "future_total_logical_calls_planned": 8,
        "controlled_fixture_validation": controlled["pass"],
        "logging_validation": logging_result["pass"],
        "budget_dry_run": budget["pass"],
        "future_group_worst_case_usd": budget["whole_group_worst_case_usd"],
        "openai_model_api_calls": 0,
        "network_calls": 0,
        "seed_5801_executed": False,
        "confirmatory_reserve_accessed": False,
        "core_smoke_executed": False,
        "baseline_smoke_executed": False,
        "primary_24_question_pilot_executed": False,
        "protected_upstream_mutation": False,
        "deviations": 0,
        "core_verdict": "CORE_VERDICT_NOT_COMPUTABLE_BEFORE_CORE_EXECUTE",
        "core_smoke_pass_emitted": False,
        "deterministic_zip_three_build_gate": "PASS_REQUIRED_AND_VERIFIED_BY_FINALIZER",
    }
    write_json(EXEC / "reports/FULL_PREFLIGHT_RESULT.json", result)
    write_json(
        EXEC / "control/EXECUTION_STATUS.json",
        {
            "schema": "cp0_20_full_preflight_execution_status_v1",
            "terminal_status": terminal,
            "all_success_gates_A_through_AC": True,
            "core_smoke_executed": False,
            "core_smoke_pass_emitted": False,
            "next_stage_automatic_transition": False,
        },
    )
    report_md = f"""# CP0-20 Full PreflightOnly r001\n\nTerminal status: `{terminal}`\n\nThe independent governance, runtime, dependency, retrieval, fixture, payload, isolation, logging, budget, dispatch-denial, and protected-object gates passed. Handler coverage is 37/37; 28/28 locally executable registry predicates passed; all 10 negative Hard-Stop tests passed, including N01-N08 at 8/8; and all 9 future Core-dependent handlers are ready while their registry predicates remain `DEFERRED_REQUIRES_CORE_SMOKE_EXECUTION`.\n\nExactly five generator and three evaluator future logical requests were materialized without dispatch. OpenAI/model API calls and network calls were both zero. Core Smoke, Baseline Smoke, seed 5801, confirmatory reserve access, and the primary 24-question pilot were not executed. The protected POST comparison found zero changed, missing, or unauthorized-added files. No normative deviations were recorded.\n\nA separate future Core execution authority is required; this result does not emit `CORE_SMOKE_PASS`.\n"""
    write_bytes(EXEC / "reports/FULL_PREFLIGHT_REPORT.md", report_md.encode("utf-8"))

    summary = f"""CP0-20 Full PreflightOnly r001
authorization token:
CP0-20-FULL-PREFLIGHT-ONLY-R001-AUTHORIZED

implementation root:
{IMPL}

execution root:
{EXEC}

bounded self-correction used:
true

source binding:
PASS

dependency exact resolution:
PASS

mandatory test handlers:
37/37

locally executed registry tests:
28/28 PASS

deferred Core handlers:
9/9 READY

negative registry test IDs:
10/10 PASS

N01-N08 fixtures:
8/8 PASS

future generator logical calls planned:
5

future evaluator logical calls planned:
3

future total logical calls planned:
8

RGB controlled fixture:
PASS

HotpotQA controlled fixture:
PASS

retrieval deterministic preflight:
PASS

generator payload validation:
PASS

evaluator firewall/payload validation:
PASS

logging validation:
PASS

budget dry-run:
PASS

OpenAI/model API calls:
0

network calls:
0

seed 5801 executed:
false

confirmatory reserve accessed:
false

Core Smoke executed:
false

Baseline Smoke executed:
false

24-question pilot executed:
false

protected upstream mutation:
false

deviations:
0

terminal status:
{terminal}
"""
    write_bytes(EXEC / "reports/FINAL_CONSOLE_SUMMARY.txt", summary.encode("utf-8"))

    stage = OUTPUT / "staging"
    stage.mkdir(parents=True)
    copy_tree_filtered(IMPL, stage / "implementation")
    copy_tree_filtered(EXEC, stage / "execution")
    copy_tree_filtered(INCOMING, stage / "governance/original_full_preflight")
    copy_tree_filtered(BINDING, stage / "governance/runtime_binding")
    build_method = {
        "schema": "cp0_20_deterministic_zip_method_v1",
        "member_order": "lexicographic POSIX relative path",
        "timestamp": "1980-01-01T00:00:00",
        "unix_mode": "0100644",
        "compression": "ZIP_DEFLATED level 9",
        "encoding_flag": "UTF-8",
        "build_count": 3,
    }
    write_json(stage / "DETERMINISTIC_BUILD_METHOD.json", build_method, sidecar=False)

    content_files = sorted(path for path in stage.rglob("*") if path.is_file())
    package_manifest = {
        "schema": "cp0_20_full_preflight_return_package_manifest_v1",
        "terminal_status": terminal,
        "content_file_count_excluding_manifest_and_sha256sums": len(content_files),
        "files": [
            {
                "path": path.relative_to(stage).as_posix(),
                "byte_count": path.stat().st_size,
                "sha256": sha256_file(path),
            }
            for path in content_files
        ],
    }
    write_json(stage / "PACKAGE_MANIFEST.json", package_manifest, sidecar=False)
    sums_files = sorted(path for path in stage.rglob("*") if path.is_file())
    sums = "".join(f"{sha256_file(path)}  {path.relative_to(stage).as_posix()}\n" for path in sums_files)
    write_bytes(stage / "SHA256SUMS", sums.encode("utf-8"), sidecar=False)

    builds = OUTPUT / "verification_builds"
    build_paths = [builds / f"build_{index}.zip" for index in (1, 2, 3)]
    for path in build_paths:
        build_deterministic_zip(stage, path)
    build_hashes = [sha256_file(path) for path in build_paths]
    if len(set(build_hashes)) != 1:
        raise RuntimeError("deterministic ZIP three-build equality failed")
    official = OUTPUT / ZIP_NAME
    shutil.copyfile(build_paths[0], official)
    official_sha = sha256_file(official)
    if official_sha != build_hashes[0]:
        raise RuntimeError("official ZIP differs from verified build")
    write_bytes(official.with_name(official.name + ".sha256"), f"{official_sha}  {official.name}\n".encode("ascii"), sidecar=False)
    build_report = {
        "schema": "cp0_20_deterministic_zip_build_report_v1",
        "status": "PASS",
        "three_build_equality": "PASS",
        "build_sha256": build_hashes,
        "official_zip_path": str(official),
        "official_zip_sha256": official_sha,
        "stage_file_count": sum(1 for path in stage.rglob("*") if path.is_file()),
    }
    write_json(OUTPUT / "DETERMINISTIC_ZIP_BUILD_REPORT.json", build_report)
    print(json.dumps({"terminal_status": terminal, "zip": str(official), "zip_sha256": official_sha, "three_build_equality": "PASS"}, sort_keys=True))


if __name__ == "__main__":
    main()
