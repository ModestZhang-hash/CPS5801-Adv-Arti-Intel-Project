"""Build, validate, freeze, and reproduce the runtime with the network barrier active."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from common import normalize_name, sha256_file, write_json_with_sidecar, write_new
from offline_runtime_builder import offline_install_command
from phase_seal import verify_seal
from runtime_manifest import build_content_manifest, build_reproducible_package_manifest
from runtime_validator import compare_distribution_sets, probe_sdk


PROJECT = Path(r"D:\WKU_CIS\Advanced Artificial Intelligence")
IMPLEMENTATION = PROJECT / "implementation/cp0_20/runtime_prerequisite/r001"
EXECUTION = PROJECT / "execution/cp0_20/runtime_prerequisite/r001"
RUNTIME = PROJECT / "runtime/cp0_20/openai_2_48_0_py31314_win_amd64_r001"
BASE_PYTHON = Path(r"D:\Python\Python31314\python.exe")
WHEELHOUSE = EXECUTION / "phase_a/wheelhouse"
LOCKFILE = EXECUTION / "phase_a/requirements.lock.txt"
SEAL_PATH = EXECUTION / "phase_a/control/PHASE_A_SEAL.json"
LOCK_DOCUMENT_PATH = EXECUTION / "phase_a/registry/RESOLVED_PACKAGE_LOCK.json"
WHEELHOUSE_MANIFEST_PATH = EXECUTION / "phase_a/registry/WHEELHOUSE_MANIFEST.json"
EVIDENCE = EXECUTION / "runtime_evidence"
PHASE_B = EXECUTION / "phase_b"
GUARD_DIR = IMPLEMENTATION / "implementation/network_guard"
GUARD_LOG = PHASE_B / "NETWORK_ATTEMPT_LOG.jsonl"


def offline_environment() -> dict[str, str]:
    env = os.environ.copy()
    for name in list(env):
        upper = name.upper()
        if upper in {"HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY", "PIP_INDEX_URL", "PIP_EXTRA_INDEX_URL", "PIP_TRUSTED_HOST", "PIP_CONFIG_FILE"}:
            env.pop(name, None)
        elif "OPENAI" in upper or "API_KEY" in upper or "AUTHORIZATION" in upper or upper.endswith("_TOKEN"):
            env.pop(name, None)
    env.update({
        "PIP_NO_INDEX": "1",
        "PIP_DISABLE_PIP_VERSION_CHECK": "1",
        "PIP_NO_CACHE_DIR": "1",
        "PYTHONNOUSERSITE": "1",
        "PYTHONPATH": str(GUARD_DIR),
        "CP020_NETWORK_GUARD_LOG": str(GUARD_LOG),
    })
    return env


def run(command: list[str], *, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(command, capture_output=True, text=True, env=env, check=False)
    if result.returncode:
        raise RuntimeError(f"command failed ({result.returncode}): {command!r}\n{result.stdout}\n{result.stderr}")
    if GUARD_LOG.exists() and GUARD_LOG.stat().st_size:
        raise RuntimeError("BLOCKED_PHASE_B_NETWORK_VIOLATION")
    return result


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def distribution_inventory(python: Path, env: dict[str, str]) -> dict[str, str]:
    code = """
import importlib.metadata,json,re
norm=lambda x: re.sub(r'[-_.]+','-',x).lower()
print(json.dumps({norm(d.metadata['Name']):d.version for d in importlib.metadata.distributions() if d.metadata.get('Name')},sort_keys=True))
"""
    return json.loads(run([str(python), "-c", code], env=env).stdout)


def activation_scripts(root: Path) -> list[dict[str, object]]:
    scripts = root / "Scripts"
    records = []
    for path in sorted(scripts.glob("activate*"), key=lambda item: item.name.casefold()):
        if path.is_file():
            records.append({"relative_path": path.relative_to(root).as_posix(), "byte_count": path.stat().st_size, "sha256": sha256_file(path), "host_bound": True})
    return records


def build_one(root: Path, env: dict[str, str], label: str) -> dict[str, object]:
    if root.exists():
        raise RuntimeError(f"append-only namespace collision: {root}")
    run([str(BASE_PYTHON), "-m", "venv", str(root)], env=env)
    python = root / "Scripts/python.exe"
    install_command = offline_install_command(python, WHEELHOUSE, LOCKFILE)
    install_command[3:3] = ["--isolated", "--disable-pip-version-check"]
    install = run(install_command, env=env)
    write_new(PHASE_B / f"{label}_OFFLINE_INSTALL_COMMAND_LOG.txt", (install.stdout + "\n" + install.stderr).encode("utf-8"))
    pip_check = run([str(python), "-m", "pip", "--isolated", "--disable-pip-version-check", "check"], env=env)
    write_new(PHASE_B / f"{label}_PIP_CHECK_LOG.txt", (pip_check.stdout + "\n" + pip_check.stderr).encode("utf-8"))
    distributions = distribution_inventory(python, env)
    sdk = probe_sdk(python, env)
    if not sdk.get("pass"):
        raise RuntimeError(f"BLOCKED_RUNTIME_VALIDATION: {sdk}")
    site_manifest = build_reproducible_package_manifest(root / "Lib/site-packages")
    return {
        "python": str(python), "install_command": install_command, "pip_check_pass": True,
        "pip_check_output": pip_check.stdout.strip(), "distributions": distributions,
        "sdk_probe": sdk, "site_packages_manifest": site_manifest,
    }


def main() -> int:
    PHASE_B.mkdir(parents=True, exist_ok=False)
    if GUARD_LOG.exists():
        raise RuntimeError("pre-existing Phase-B guard log collision")
    seal = read_json(SEAL_PATH)
    seal_verification = verify_seal(seal, EXECUTION)
    if not seal_verification["pass"]:
        raise RuntimeError(f"Phase A seal mismatch: {seal_verification}")
    write_json_with_sidecar(PHASE_B / "PHASE_A_SEAL_REVERIFICATION.json", {**seal_verification, "seal_sha256": sha256_file(SEAL_PATH), "network_barrier_active": True})

    env = offline_environment()
    lock = read_json(LOCK_DOCUMENT_PATH)
    expected = {entry["normalized_name"]: entry["version"] for entry in lock["entries"]}
    first = build_one(RUNTIME, env, "FINAL_RUNTIME")
    bootstrap_names = {"pip", "setuptools", "wheel"}
    actual_runtime = {name: version for name, version in first["distributions"].items() if name not in bootstrap_names}
    bootstrap = {name: version for name, version in first["distributions"].items() if name in bootstrap_names}
    closure = compare_distribution_sets(expected, actual_runtime)
    if not closure["pass"]:
        raise RuntimeError(f"BLOCKED_RUNTIME_VALIDATION: {closure}")

    installed_path = EVIDENCE / "INSTALLED_DISTRIBUTIONS.json"
    write_json_with_sidecar(installed_path, {
        "schema": "cp0_20_installed_distributions_v1", "expected": expected,
        "runtime_distributions": actual_runtime, "bootstrap_distributions": bootstrap,
        "comparison": closure, "pip_check_pass": True,
    })

    full_manifest = build_content_manifest(RUNTIME)
    full_manifest.update({
        "site_packages_aggregate_identity_sha256": first["site_packages_manifest"]["aggregate_identity_sha256"],
        "activation_scripts": activation_scripts(RUNTIME),
        "activation_scripts_note": "host-bound absolute paths; identified separately and excluded from second-build package-content equivalence",
        "reproducible_package_content_normalization": "dist-info/RECORD rows referring to ../../Scripts/* host-bound launchers are normalized only for second-build equivalence",
        "pyvenv_cfg": (RUNTIME / "pyvenv.cfg").read_text(encoding="utf-8"),
    })
    content_path = EVIDENCE / "RUNTIME_CONTENT_MANIFEST.json"
    write_json_with_sidecar(content_path, full_manifest)

    repro_root = PHASE_B / "repro_env"
    second = build_one(repro_root, env, "SECOND_BUILD")
    second_runtime = {name: version for name, version in second["distributions"].items() if name not in bootstrap_names}
    distribution_equivalence = compare_distribution_sets(expected, second_runtime)
    content_equivalent = first["site_packages_manifest"]["aggregate_identity_sha256"] == second["site_packages_manifest"]["aggregate_identity_sha256"]
    reproducibility = {
        "schema": "cp0_20_offline_reproducibility_v1",
        "network": False, "same_base_python": True, "same_sealed_wheelhouse": True, "same_hash_pinned_lock": True,
        "pip_check_pass": second["pip_check_pass"], "sdk_probe": second["sdk_probe"],
        "distribution_comparison": distribution_equivalence,
        "first_site_packages_aggregate_sha256": first["site_packages_manifest"]["aggregate_identity_sha256"],
        "second_site_packages_aggregate_sha256": second["site_packages_manifest"]["aggregate_identity_sha256"],
        "installed_package_content_equivalent": content_equivalent,
        "activation_scripts_excluded_as_host_bound": True,
        "pass": distribution_equivalence["pass"] and content_equivalent and second["pip_check_pass"] and second["sdk_probe"]["pass"],
    }
    if not reproducibility["pass"]:
        raise RuntimeError(f"BLOCKED_OFFLINE_RUNTIME_REPRODUCIBILITY: {reproducibility}")
    write_json_with_sidecar(EVIDENCE / "OFFLINE_REPRODUCIBILITY_RESULT.json", reproducibility)
    shutil.rmtree(repro_root)
    if repro_root.exists():
        raise RuntimeError("disposable reproducibility environment deletion failed")

    network_attempts = []
    if GUARD_LOG.exists():
        network_attempts = [json.loads(line) for line in GUARD_LOG.read_text(encoding="utf-8").splitlines() if line.strip()]
    network_proof_path = EVIDENCE / "PHASE_B_NETWORK_GUARD_PROOF.json"
    write_json_with_sidecar(network_proof_path, {
        "schema": "cp0_20_phase_b_network_guard_proof_v1",
        "network_barrier_active_before_final_venv_creation": True,
        "seal_reverified_before_final_venv_creation": True,
        "pip_no_index_environment": "1", "all_install_commands_include_no_index": True,
        "all_install_commands_include_require_hashes": True,
        "proxy_environment_removed": True, "index_environment_removed": True,
        "socket_guard": "sitecustomize blocks socket.create_connection/socket.connect/socket.connect_ex",
        "socket_attempt_count": len(network_attempts), "socket_attempts": network_attempts,
        "task_initiated_http_after_seal": 0, "api_openai_com_calls": 0,
        "packet_level_capture_available": False,
        "claim_scope": "defense-in-depth command/environment/socket instrumentation; no packet-level overclaim",
        "pass": len(network_attempts) == 0,
    })

    base_receipt = read_json(EVIDENCE / "BASE_INTERPRETER_RECEIPT.json")
    pip_version = first["distributions"].get("pip")
    identity_path = EVIDENCE / "RUNTIME_IDENTITY.json"
    identity = {
        "schema": "cp0_20_runtime_identity_v1",
        "runtime_id": "cp0_20_openai_sdk_runtime_py31314_win_amd64_openai2.48.0_r001",
        "absolute_runtime_root": str(RUNTIME),
        "base_python_path": str(BASE_PYTHON), "base_python_sha256": sha256_file(BASE_PYTHON),
        "python_version": "3.13.14", "platform": "Windows x64", "free_threaded": False,
        "pip_bootstrap_version": pip_version, "openai_version": "2.48.0",
        "openai_root_wheel_sha256": "c98df30aaaf93c51979f64d3e7c5b76464f8be0173368266229eb8fe6bd30f2c",
        "package_lock_sha256": sha256_file(LOCK_DOCUMENT_PATH),
        "wheelhouse_manifest_sha256": sha256_file(WHEELHOUSE_MANIFEST_PATH),
        "phase_a_seal_sha256": sha256_file(SEAL_PATH),
        "installed_distributions_sha256": sha256_file(installed_path),
        "runtime_content_manifest_sha256": sha256_file(content_path),
        "pip_check": "PASS", "sdk_import_validation": "PASS", "phase_b_network_calls": 0,
        "openai_api_calls": 0, "offline_reproducibility": "PASS",
        "governance_status": "PENDING_RETURN_TO_CHAT_REVIEW",
    }
    write_json_with_sidecar(identity_path, identity)

    write_json_with_sidecar(EVIDENCE / "RUNTIME_BINDING_FOR_FULL_PREFLIGHT.json", {
        "schema": "cp0_20_runtime_binding_for_full_preflight_v1",
        "full_preflight_r001_contract_unchanged": True,
        "full_preflight_predicates_executed": 0,
        "scope": "runtime-prerequisite candidate only",
        "full_preflight_contract_sha256": "f075a4aca13260e6d4b4b2bf73ae1d3e87eabdf78912e8b5cfc8c80c69d669ea",
        "runtime_identity_sha256": sha256_file(identity_path),
        "full_preflight_must_independently_reverify_runtime": True,
        "automatic_transition": False,
    })
    commands = f"""CP0-20 Runtime Prerequisite r001 offline reproduction (same host class)\n\nBase interpreter: {BASE_PYTHON}\nBase requirement: exact CPython 3.13.14 Windows AMD64 standard-GIL\nWheelhouse: {WHEELHOUSE}\nLock: {LOCKFILE}\n\n1. {BASE_PYTHON} -m venv <NEW_RUNTIME_ROOT>\n2. Set PIP_NO_INDEX=1 and PIP_DISABLE_PIP_VERSION_CHECK=1.\n3. <NEW_RUNTIME_ROOT>\\Scripts\\python.exe -m pip --isolated --disable-pip-version-check install --no-index --find-links \"{WHEELHOUSE}\" --require-hashes -r \"{LOCKFILE}\"\n4. <NEW_RUNTIME_ROOT>\\Scripts\\python.exe -m pip --isolated --disable-pip-version-check check\n5. Run local import/version validation only; never instantiate OpenAI and never send an API request.\n\nNetwork requirement for every step: zero.\n"""
    write_new(EVIDENCE / "OFFLINE_REPRODUCTION_COMMANDS.txt", commands.encode("utf-8"))
    print(json.dumps({
        "status": "PHASE_B_PASS", "pip_check": "PASS", "openai_version": first["sdk_probe"]["openai_version"],
        "runtime_distribution_count": len(actual_runtime), "phase_b_network_calls": len(network_attempts),
        "reproducibility": "PASS", "runtime_content_sha256": sha256_file(content_path),
        "runtime_identity_sha256": sha256_file(identity_path),
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
