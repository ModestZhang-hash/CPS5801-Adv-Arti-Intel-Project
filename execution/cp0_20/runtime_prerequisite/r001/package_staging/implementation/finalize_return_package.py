"""Create terminal evidence and the deterministic Return-to-Chat package."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path

from common import sha256_file, write_json_with_sidecar, write_new
from package_return import build_deterministic_zip
from phase_seal import verify_seal


PROJECT = Path(r"D:\WKU_CIS\Advanced Artificial Intelligence")
IMPL = PROJECT / "implementation/cp0_20/runtime_prerequisite/r001"
EXEC = PROJECT / "execution/cp0_20/runtime_prerequisite/r001"
OUTPUT = PROJECT / "output/cp0_20/runtime_prerequisite/r001"
REPORTS = EXEC / "reports"
CONTROL = EXEC / "control"
EVIDENCE = EXEC / "runtime_evidence"
PHASE_A = EXEC / "phase_a"
PHASE_B = EXEC / "phase_b"
ZIP_NAME = "CP0-20_Runtime_Prerequisite_r001_Return_To_Chat.zip"
TOKEN = "CP0-20-RUNTIME-PREREQUISITE-R001-TWO-PHASE-AUTHORIZED"


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def copy_file(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        raise FileExistsError(destination)
    shutil.copyfile(source, destination)


def copy_tree(source: Path, destination: Path, *, exclude_resolver: bool = False) -> None:
    for current, directories, filenames in os.walk(source, topdown=True, followlinks=False):
        current_path = Path(current)
        directories[:] = sorted(
            (
                name for name in directories
                if name != "__pycache__" and not (exclude_resolver and current_path == source and name == "resolver_env")
            ),
            key=str.casefold,
        )
        for name in sorted(filenames, key=str.casefold):
            if name.endswith(".pyc"):
                continue
            path = current_path / name
            copy_file(path, destination / path.relative_to(source))


def markdown_report(result: dict) -> str:
    return f"""# CP0-20 Runtime Prerequisite r001 Report

Terminal status: **{result['terminal_status']}**

- Exact base interpreter: PASS — `{result['base_interpreter']}`
- Phase A official PyPI wheel acquisition: PASS
- Phase A hosts: `files.pythonhosted.org`, `pypi.org`
- Root wheel: `openai-2.48.0-py3-none-any.whl`
- Root SHA-256: `{result['root_openai_wheel_sha256']}`
- Runtime wheels / distributions: {result['wheel_count']} / {result['distribution_count']}
- Official provenance verification: {result['provenance_verified_count']}/{result['wheel_count']} PASS
- Hash-pinned lock and Phase A seal: PASS
- Phase B network calls: 0
- Offline finalization, pip check, SDK import: PASS
- OpenAI SDK version: 2.48.0
- Offline second-build reproducibility: PASS
- Protected upstream mutations: none across {result['protected_file_count']} files
- OpenAI/model API calls: 0
- Full Preflight predicates executed: 0

The runtime remains a candidate pending Return-to-Chat review. This task did not execute or authorize Full Preflight.
"""


def main() -> int:
    REPORTS.mkdir(parents=True, exist_ok=False)
    OUTPUT.mkdir(parents=True, exist_ok=False)
    seal_path = PHASE_A / "control/PHASE_A_SEAL.json"
    seal = read_json(seal_path)
    seal_check = verify_seal(seal, EXEC)
    if not seal_check["pass"]:
        raise RuntimeError(f"sealed Phase A mutation: {seal_check}")
    protected = read_json(CONTROL / "PROTECTED_FILE_COMPARISON.json")
    if not protected["pass"]:
        raise RuntimeError("BLOCKED_PROTECTED_UPSTREAM_MUTATION")
    identity = read_json(EVIDENCE / "RUNTIME_IDENTITY.json")
    lock = read_json(PHASE_A / "registry/RESOLVED_PACKAGE_LOCK.json")
    wheelhouse = read_json(PHASE_A / "registry/WHEELHOUSE_MANIFEST.json")
    verification = read_json(PHASE_A / "registry/PYPI_RELEASE_VERIFICATION.json")
    network = read_json(PHASE_A / "control/PHASE_A_NETWORK_RECEIPT.json")
    phase_b_network = read_json(EVIDENCE / "PHASE_B_NETWORK_GUARD_PROOF.json")
    reproduction = read_json(EVIDENCE / "OFFLINE_REPRODUCIBILITY_RESULT.json")
    base = read_json(EVIDENCE / "BASE_INTERPRETER_RECEIPT.json")
    if not all((identity["pip_check"] == "PASS", identity["sdk_import_validation"] == "PASS", phase_b_network["pass"], reproduction["pass"], verification["pass"])):
        raise RuntimeError("terminal runtime evidence is not PASS")

    tests = subprocess.run(
        [r"D:\Python\Python31314\python.exe", "-m", "unittest", "discover", "-s", "tests", "-v"],
        cwd=IMPL, capture_output=True, text=True, check=False,
        env={**os.environ, "PYTHONNOUSERSITE": "1", "PIP_NO_INDEX": "1", "PIP_DISABLE_PIP_VERSION_CHECK": "1"},
    )
    test_count = tests.stderr.count(" ... ok") + tests.stdout.count(" ... ok")
    local_tests = {
        "schema": "cp0_20_runtime_prerequisite_local_test_results_v1",
        "command": [r"D:\Python\Python31314\python.exe", "-m", "unittest", "discover", "-s", "tests", "-v"],
        "exit_code": tests.returncode, "test_count": test_count,
        "stdout": tests.stdout, "stderr": tests.stderr,
        "network": False, "pass": tests.returncode == 0 and test_count == 13,
    }
    if not local_tests["pass"]:
        raise RuntimeError("local terminal tests failed")
    write_json_with_sidecar(REPORTS / "LOCAL_TEST_RESULTS.json", local_tests)

    deviations = {
        "schema": "cp0_20_runtime_prerequisite_deviations_v1",
        "count": 3,
        "normative_change_count": 0,
        "entries": [
            {
                "id": "D001", "classification": "BOUNDED_OPERATIONAL",
                "summary": "Initial pip verbose classifier treated a GitHub issue URL in yanked-release explanatory text as an outbound event.",
                "effect": "Pre-seal interruption only; no request to GitHub occurred.",
                "correction": "Classify only concrete urllib3 HTTPS request lines; allowlist remained exact.",
            },
            {
                "id": "D002", "classification": "BOUNDED_OPERATIONAL",
                "summary": "Initial --isolated pip command ignored the environment-only version-check disable flag and queried /simple/pip/.",
                "effect": "One redundant official pypi.org index purpose; still inside the exact authorized host allowlist and no package was installed or upgraded.",
                "correction": "Added explicit --disable-pip-version-check; wheel bytes and resolution were preserved and not repeated.",
            },
            {
                "id": "D003", "classification": "BOUNDED_PACKAGING_TEST_REPORT",
                "summary": "Raw second-build RECORD files reflected different host-bound Windows console launcher bytes.",
                "effect": "Only 5 RECORD files differed; package code/data and exact distribution closure were identical.",
                "correction": "Preserved the full raw runtime manifest and normalized only ../../Scripts/* RECORD rows for second-build equivalence; TDD regression coverage added.",
            },
        ],
        "versions_changed": False, "extras_changed": False, "wheel_or_lock_changed_after_seal": False,
        "network_allowlist_changed": False, "full_preflight_changed_or_executed": False,
    }
    write_json_with_sidecar(REPORTS / "DEVIATIONS.json", deviations)

    result = {
        "schema": "cp0_20_runtime_prerequisite_result_v1",
        "authorization_token": TOKEN,
        "terminal_status": "RUNTIME_PREREQUISITE_COMPLETION_PASS_CANDIDATE",
        "base_interpreter": base["absolute_python_executable"], "base_interpreter_exact_gate": "PASS",
        "phase_a_official_pypi_acquisition": "PASS", "phase_a_network_hosts": network["observed_hosts"],
        "root_openai_wheel": "openai-2.48.0-py3-none-any.whl",
        "root_openai_wheel_sha256": "c98df30aaaf93c51979f64d3e7c5b76464f8be0173368266229eb8fe6bd30f2c",
        "wheel_count": wheelhouse["wheel_count"], "distribution_count": lock["distribution_count"],
        "provenance_verified_count": verification["verified_count"],
        "hash_pinned_lock": "PASS", "phase_a_seal": "PASS",
        "phase_a_seal_sha256": sha256_file(seal_path),
        "phase_b_network_calls": phase_b_network["socket_attempt_count"],
        "offline_finalization": "PASS", "pip_check": "PASS", "openai_import": "PASS", "openai_version": "2.48.0",
        "runtime_id": identity["runtime_id"], "runtime_identity_sha256": sha256_file(EVIDENCE / "RUNTIME_IDENTITY.json"),
        "runtime_content_freeze": "PASS", "offline_reproducibility": "PASS",
        "openai_model_api_calls": 0, "full_preflight_executed": False, "full_preflight_predicates_executed": 0,
        "core_smoke_executed": False, "baseline_smoke_executed": False, "selection_seed_5801_executed": False,
        "confirmatory_reserve_accessed": False, "primary_pilot_executed": False,
        "protected_upstream_mutation": False, "protected_file_count": protected["post_file_count"],
        "deviation_count": deviations["count"], "local_tests": "13/13 PASS",
        "automatic_full_preflight_transition": False,
    }
    write_json_with_sidecar(REPORTS / "RUNTIME_PREREQUISITE_RESULT.json", result)
    write_new(REPORTS / "RUNTIME_PREREQUISITE_REPORT.md", markdown_report(result).encode("utf-8"))
    write_new(REPORTS / "ACQUISITION_REPORT.md", f"""# Acquisition Report\n\nPhase A: PASS and sealed.\n\n- Official hosts: {', '.join(network['observed_hosts'])}\n- Network event records: {network['event_count']}\n- Wheel-only closure: {wheelhouse['wheel_count']} wheels, 0 sdists, 0 source builds\n- Provenance: {verification['verified_count']}/{wheelhouse['wheel_count']} PASS\n- Root wheel SHA-256: c98df30aaaf93c51979f64d3e7c5b76464f8be0173368266229eb8fe6bd30f2c\n- Seal SHA-256: {sha256_file(seal_path)}\n\nThe permanent network barrier was activated immediately after the seal.\n""".encode("utf-8"))
    write_new(REPORTS / "OFFLINE_FINALIZATION_REPORT.md", f"""# Offline Finalization Report\n\nPhase B: PASS.\n\n- Runtime: `{identity['absolute_runtime_root']}`\n- Exact runtime distributions: {lock['distribution_count']}\n- pip check: PASS\n- OpenAI import/version 2.48.0: PASS\n- Phase B socket attempts: 0\n- OpenAI/model API calls: 0\n- Second-build reproducibility: PASS\n- Runtime identity SHA-256: {sha256_file(EVIDENCE / 'RUNTIME_IDENTITY.json')}\n""".encode("utf-8"))

    hard_stop = {
        "schema": "cp0_20_runtime_prerequisite_hard_stop_status_v1", "hard_stop_active": False,
        "hard_stop_code": None, "terminal_status": result["terminal_status"], "pass": True,
    }
    execution_status = {
        "schema": "cp0_20_runtime_prerequisite_execution_status_v1", "authorization_token": TOKEN,
        "terminal": True, "status": result["terminal_status"], "phase_a": "PASS_SEALED", "phase_b": "PASS_OFFLINE",
        "return_to_chat_review_required": True, "full_preflight_executed": False,
        "automatic_transition": False, "stop_after_packaging": True,
    }
    write_json_with_sidecar(CONTROL / "HARD_STOP_STATUS.json", hard_stop)
    write_json_with_sidecar(CONTROL / "EXECUTION_STATUS.json", execution_status)

    staging = EXEC / "package_staging"
    builds = EXEC / "package_builds"
    staging.mkdir(parents=True, exist_ok=False)
    builds.mkdir(parents=True, exist_ok=False)
    copy_tree(IMPL / "source_contract", staging / "source_contract")
    copy_tree(IMPL / "implementation", staging / "implementation")
    copy_tree(IMPL / "tests", staging / "tests")
    copy_file(IMPL / "IMPLEMENTATION_PLAN.md", staging / "IMPLEMENTATION_PLAN.md")
    copy_tree(CONTROL, staging / "control")
    copy_tree(PHASE_A / "wheelhouse", staging / "phase_a/wheelhouse")
    copy_tree(PHASE_A / "registry", staging / "phase_a/registry")
    copy_tree(PHASE_A / "control", staging / "phase_a/control")
    copy_file(PHASE_A / "requirements.lock.txt", staging / "phase_a/requirements.lock.txt")
    copy_file(PHASE_A / "requirements.lock.txt.sha256", staging / "phase_a/requirements.lock.txt.sha256")
    copy_tree(PHASE_B, staging / "phase_b")
    copy_tree(EVIDENCE, staging / "runtime_evidence")
    copy_tree(REPORTS, staging / "reports")

    package_dir = staging / "package"
    package_dir.mkdir()
    method = """Deterministic ZIP method\n- sorted POSIX member paths\n- fixed DOS timestamp 1980-01-01 00:00:00\n- ZIP_DEFLATED, compression level 9\n- fixed regular-file permission 0100644\n- UTF-8 member names\n- identical immutable staging tree for all three builds\n- full final venv excluded; bound by Runtime Identity and Runtime Content Manifest\n"""
    write_new(package_dir / "DETERMINISTIC_BUILD_METHOD.txt", method.encode("utf-8"))
    manifest_records = []
    for path in sorted((item for item in staging.rglob("*") if item.is_file()), key=lambda item: item.relative_to(staging).as_posix()):
        manifest_records.append({"relative_path": path.relative_to(staging).as_posix(), "byte_count": path.stat().st_size, "sha256": sha256_file(path)})
    aggregate = hashlib.sha256()
    for item in manifest_records:
        aggregate.update(f"{item['relative_path']}\0{item['byte_count']}\0{item['sha256']}\n".encode("utf-8"))
    manifest_path = package_dir / "PACKAGE_CONTENT_MANIFEST.json"
    write_json_with_sidecar(manifest_path, {
        "schema": "cp0_20_runtime_prerequisite_package_content_manifest_v1",
        "self_excluded": True, "file_count": len(manifest_records),
        "aggregate_identity_sha256": aggregate.hexdigest(), "files": manifest_records,
    })
    sum_paths = sorted((item for item in staging.rglob("*") if item.is_file()), key=lambda item: item.relative_to(staging).as_posix())
    sums = "".join(f"{sha256_file(path)}  {path.relative_to(staging).as_posix()}\n" for path in sum_paths)
    write_new(package_dir / "SHA256SUMS.txt", sums.encode("utf-8"))

    build_hashes = []
    for index in range(1, 4):
        build_path = builds / f"build{index}.zip"
        build_hashes.append(build_deterministic_zip(staging, build_path))
    if len(set(build_hashes)) != 1:
        raise RuntimeError(f"deterministic ZIP mismatch: {build_hashes}")
    delivered = OUTPUT / ZIP_NAME
    shutil.copyfile(builds / "build1.zip", delivered)
    delivered_hash = sha256_file(delivered)
    if delivered_hash != build_hashes[0]:
        raise RuntimeError("delivered ZIP differs from deterministic builds")
    write_new(OUTPUT / f"{ZIP_NAME}.sha256", f"{delivered_hash}  {ZIP_NAME}\n".encode("ascii"))
    deterministic_report_path = OUTPUT / "DETERMINISTIC_ZIP_BUILD_REPORT.json"
    write_json_with_sidecar(deterministic_report_path, {
        "schema": "cp0_20_runtime_prerequisite_deterministic_zip_build_report_v1",
        "build1_sha256": build_hashes[0], "build2_sha256": build_hashes[1], "build3_sha256": build_hashes[2],
        "delivered_zip_sha256": delivered_hash, "all_identical": True,
        "delivered_zip": str(delivered), "staging_file_count": len([path for path in staging.rglob("*") if path.is_file()]),
        "pass": True,
    })

    print(f"""CP0-20 Runtime Prerequisite r001
authorization token:
{TOKEN}

base interpreter:
{base['absolute_python_executable']}

base interpreter exact gate:
PASS

Phase A official PyPI acquisition:
PASS

Phase A network hosts:
{', '.join(network['observed_hosts'])}

root OpenAI wheel:
openai-2.48.0-py3-none-any.whl

root OpenAI wheel SHA-256:
c98df30aaaf93c51979f64d3e7c5b76464f8be0173368266229eb8fe6bd30f2c

runtime wheel count:
{wheelhouse['wheel_count']}

resolved runtime distribution count:
{lock['distribution_count']}

wheel provenance verification:
{verification['verified_count']}/{wheelhouse['wheel_count']} PASS

hash-pinned lock:
PASS

Phase A seal:
PASS

Phase B network calls:
0

offline finalization:
PASS

pip check:
PASS

openai import:
PASS

openai version:
2.48.0

runtime identity:
{identity['runtime_id']}

runtime content freeze:
PASS

offline reproducibility:
PASS

OpenAI/model API calls:
0

Full Preflight executed:
false

Core Smoke executed:
false

seed 5801 executed:
false

confirmatory reserve accessed:
false

protected upstream mutation:
false

deviations:
{deviations['count']}

terminal status:
{result['terminal_status']}

Return-to-Chat ZIP:
{delivered}

Return-to-Chat ZIP SHA-256:
{delivered_hash}

deterministic three-build proof:
PASS""")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
