"""Execute the authorized online acquisition, offline dry-run, and Phase-A seal."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import sys
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

from common import canonical_json_bytes, normalize_name, sha256_file, write_json_with_sidecar, write_new
from dependency_graph import build_dependency_graph
from lock_builder import build_hash_pinned_lock
from phase_seal import build_seal
from pypi_acquisition import ALLOWED_HOSTS, assert_allowed_url, download_command
from wheel_verifier import parse_wheel, verify_pypi_release


PROJECT = Path(r"D:\WKU_CIS\Advanced Artificial Intelligence")
EXECUTION = PROJECT / "execution/cp0_20/runtime_prerequisite/r001"
PHASE_A = EXECUTION / "phase_a"
RESOLVER_PYTHON = PHASE_A / "resolver_env/Scripts/python.exe"
WHEELHOUSE = PHASE_A / "wheelhouse"
REGISTRY = PHASE_A / "registry"
CONTROL = PHASE_A / "control"
ROOT_FILENAME = "openai-2.48.0-py3-none-any.whl"
ROOT_SHA256 = "c98df30aaaf93c51979f64d3e7c5b76464f8be0173368266229eb8fe6bd30f2c"
ROOT_SIZE = 1_648_520


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z")


def sanitized_environment(*, offline: bool) -> dict[str, str]:
    env = os.environ.copy()
    for name in (
        "PIP_INDEX_URL", "PIP_EXTRA_INDEX_URL", "PIP_TRUSTED_HOST", "PIP_CONFIG_FILE",
        "OPENAI_API_KEY", "OPENAI_ORG_ID", "OPENAI_PROJECT_ID",
    ):
        env.pop(name, None)
    env.update({
        "PIP_DISABLE_PIP_VERSION_CHECK": "1",
        "PIP_NO_CACHE_DIR": "1",
        "PYTHONNOUSERSITE": "1",
        "PIP_NO_INDEX": "1" if offline else "0",
    })
    return env


def run(command: list[str], *, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(command, capture_output=True, text=True, env=env, check=False)
    if result.returncode:
        raise RuntimeError(f"command failed ({result.returncode}): {command!r}\n{result.stdout}\n{result.stderr}")
    return result


def request_release_json(name: str, version: str, events: list[dict[str, object]]) -> dict[str, object]:
    url = f"https://pypi.org/pypi/{normalize_name(name)}/{version}/json"
    host = assert_allowed_url(url)
    request = urllib.request.Request(url, headers={"User-Agent": "CP0-20-runtime-prerequisite-r001/1"})
    started = utc_now()
    with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310 - strict allowlist above
        final_url = response.geturl()
        final_host = assert_allowed_url(final_url)
        if final_host != host:
            raise RuntimeError(f"unexpected cross-host redirect: {host} -> {final_host}")
        payload = json.load(response)
        status = response.status
    events.append({
        "timestamp_utc": started,
        "process": str(RESOLVER_PYTHON),
        "host": host,
        "url_path": urlparse(url).path,
        "purpose": f"official PyPI release verification for {normalize_name(name)}=={version}",
        "status": status,
    })
    return payload


def main() -> int:
    if not RESOLVER_PYTHON.is_file():
        raise RuntimeError(f"resolver interpreter absent: {RESOLVER_PYTHON}")
    download_log_path = CONTROL / "PIP_DOWNLOAD_COMMAND_LOG.txt"
    resume_after_log_classification_correction = WHEELHOUSE.is_dir() and download_log_path.is_file()
    if resume_after_log_classification_correction:
        if (CONTROL / "PHASE_A_SEAL.json").exists():
            raise RuntimeError("sealed Phase A cannot be resumed or mutated")
        if not (REGISTRY / "RESOLVER_ENVIRONMENT_RECEIPT.json").is_file():
            raise RuntimeError("incomplete resolver receipt prevents bounded resume")
    else:
        WHEELHOUSE.mkdir(parents=True, exist_ok=False)
        REGISTRY.mkdir(parents=True, exist_ok=False)
        CONTROL.mkdir(parents=True, exist_ok=False)

    online_env = sanitized_environment(offline=False)
    pip_identity = run([str(RESOLVER_PYTHON), "-m", "pip", "--version"], env=online_env).stdout.strip()
    config_debug = run([str(RESOLVER_PYTHON), "-m", "pip", "--isolated", "config", "debug"], env=online_env)
    resolver_receipt = {
        "schema": "cp0_20_phase_a_resolver_receipt_v1",
        "resolver_python": str(RESOLVER_PYTHON.resolve()),
        "resolver_python_sha256": sha256_file(RESOLVER_PYTHON),
        "pip_identity": pip_identity,
        "effective_pip_config_debug": config_debug.stdout.splitlines(),
        "isolated_mode": True,
        "explicit_index_url": "https://pypi.org/simple",
        "extra_index": None,
        "trusted_host_bypass": False,
        "proxy_environment_present": sorted(name for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY") if os.environ.get(name)),
        "proxy_values_recorded": False,
        "unapproved_index_environment_neutralized": True,
        "pip_version_upgrade_performed": False,
    }
    resolver_receipt_path = REGISTRY / "RESOLVER_ENVIRONMENT_RECEIPT.json"
    if resume_after_log_classification_correction:
        download_log = download_log_path.read_text(encoding="utf-8")
        acquired_at = dt.datetime.fromtimestamp(download_log_path.stat().st_mtime, dt.timezone.utc).isoformat().replace("+00:00", "Z")
        correction_path = CONTROL / "BOUNDED_SELF_CORRECTION_001.json"
        write_json_with_sidecar(correction_path, {
            "schema": "cp0_20_bounded_self_correction_v1",
            "classification": "ALLOWLIST_LOG_CLASSIFIER_FALSE_POSITIVE",
            "trigger_text_host": "github.com",
            "trigger_context": "pip yanked-release explanatory text; not an outbound request",
            "evidence_method": "network events now extracted only from urllib3 HTTPS request lines containing host, method, path, protocol, and status",
            "normative_policy_changed": False,
            "network_allowlist_changed": False,
            "wheel_bytes_replaced": False,
            "dependency_resolution_repeated": False,
            "within_bounded_operational_scope": True,
        })
    else:
        write_json_with_sidecar(resolver_receipt_path, resolver_receipt)
        command = download_command(RESOLVER_PYTHON, WHEELHOUSE)
        acquired_at = utc_now()
        download = run(command + ["-vv"], env=online_env)
        download_log = download.stdout + "\n" + download.stderr
        write_new(download_log_path, download_log.encode("utf-8"))

    network_events: list[dict[str, object]] = []
    request_lines = sorted(set(re.findall(r'https://([^/:\s]+):443 "(GET|HEAD) ([^\s]+) HTTP/[^\"]+" (\d{3})', download_log)))
    for host_text, method, path, status_text in request_lines:
        url = f"https://{host_text}{path}"
        host = assert_allowed_url(url)
        network_events.append({
            "timestamp_utc": acquired_at,
            "process": str(RESOLVER_PYTHON),
            "host": host,
            "url_path": urlparse(url).path,
            "purpose": "pip wheel index or file acquisition",
            "status": int(status_text),
            "method": method,
            "source": "pip_urllib3_request_log",
        })

    wheels = sorted(WHEELHOUSE.glob("*.whl"), key=lambda path: path.name.casefold())
    all_files = sorted((path for path in WHEELHOUSE.iterdir() if path.is_file()), key=lambda path: path.name.casefold())
    if not wheels or wheels != all_files:
        raise RuntimeError("BLOCKED_OFFICIAL_WHEEL_CLOSURE_UNAVAILABLE: non-wheel or empty wheelhouse")
    root = WHEELHOUSE / ROOT_FILENAME
    if not root.is_file() or root.stat().st_size != ROOT_SIZE or sha256_file(root) != ROOT_SHA256:
        raise RuntimeError("BLOCKED_OPENAI_ROOT_WHEEL_IDENTITY_MISMATCH")

    distributions = [parse_wheel(path) for path in wheels]
    if len({item["normalized_name"] for item in distributions}) != len(distributions):
        raise RuntimeError("duplicate competing wheel versions")
    verification_records = []
    for wheel, distribution in zip(wheels, distributions, strict=True):
        release = request_release_json(distribution["normalized_name"], distribution["version"], network_events)
        record = verify_pypi_release(wheel, release)
        record["canonical_project_name"] = distribution["canonical_project_name"]
        record["normalized_name"] = distribution["normalized_name"]
        record["version"] = distribution["version"]
        record["metadata_requires_python"] = distribution["requires_python"]
        record["metadata_requires_dist"] = distribution["requires_dist"]
        verification_records.append(record)

    graph = build_dependency_graph(distributions, "openai", extras=())
    lock_entries = []
    for item in distributions:
        name = item["normalized_name"]
        lock_entries.append({
            **item,
            "direct_or_transitive": "direct" if name == "openai" else "transitive",
            "parent_requirements": graph["parent_requirements"][name],
            "resolved_requirement_specifiers": [value.split(": ", 1)[1] for value in graph["parent_requirements"][name]],
        })
    lock_entries.sort(key=lambda item: item["normalized_name"])
    lock_document = {
        "schema": "cp0_20_resolved_package_lock_v1",
        "target": {"python": "3.13.14", "platform": "win_amd64", "implementation": "CPython", "free_threaded": False, "extras": []},
        "root_requirement": "openai==2.48.0",
        "distribution_count": len(lock_entries),
        "entries": lock_entries,
    }
    wheel_records = [
        {"wheel_filename": path.name, "byte_count": path.stat().st_size, "sha256": sha256_file(path)}
        for path in wheels
    ]
    aggregate = hashlib.sha256()
    for item in wheel_records:
        aggregate.update(f"{item['wheel_filename']}\0{item['byte_count']}\0{item['sha256']}\n".encode("utf-8"))
    manifest = {
        "schema": "cp0_20_wheelhouse_manifest_v1",
        "wheel_only": True,
        "sdist_count": 0,
        "source_build_count": 0,
        "wheel_count": len(wheel_records),
        "aggregate_identity_sha256": aggregate.hexdigest(),
        "wheels": wheel_records,
    }
    verification_document = {
        "schema": "cp0_20_pypi_release_verification_v1",
        "official_host": "pypi.org",
        "verified_count": len(verification_records),
        "wheel_count": len(wheels),
        "pass": len(verification_records) == len(wheels) and all(item["pass"] for item in verification_records),
        "records": sorted(verification_records, key=lambda item: item["normalized_name"]),
    }

    graph_path = REGISTRY / "DEPENDENCY_GRAPH.json"
    lock_path = REGISTRY / "RESOLVED_PACKAGE_LOCK.json"
    manifest_path = REGISTRY / "WHEELHOUSE_MANIFEST.json"
    verification_path = REGISTRY / "PYPI_RELEASE_VERIFICATION.json"
    write_json_with_sidecar(graph_path, graph)
    write_json_with_sidecar(lock_path, lock_document)
    write_json_with_sidecar(manifest_path, manifest)
    write_json_with_sidecar(verification_path, verification_document)
    requirements_path = PHASE_A / "requirements.lock.txt"
    write_new(requirements_path, build_hash_pinned_lock(lock_entries).encode("utf-8"))
    write_new(requirements_path.with_name(requirements_path.name + ".sha256"), f"{sha256_file(requirements_path)}  {requirements_path.name}\n".encode("ascii"))

    offline_env = sanitized_environment(offline=True)
    dry_report = CONTROL / "OFFLINE_RESOLVABILITY_REPORT.json"
    dry_command = [
        str(RESOLVER_PYTHON), "-m", "pip", "--isolated", "install", "--dry-run", "--ignore-installed",
        "--no-index", "--find-links", str(WHEELHOUSE), "--require-hashes", "-r", str(requirements_path),
        "--report", str(dry_report),
    ]
    dry_result = run(dry_command, env=offline_env)
    write_new(CONTROL / "OFFLINE_RESOLVABILITY_COMMAND_LOG.txt", (dry_result.stdout + "\n" + dry_result.stderr).encode("utf-8"))
    write_json_with_sidecar(CONTROL / "OFFLINE_RESOLVABILITY_GATE.json", {
        "schema": "cp0_20_offline_resolvability_gate_v1", "pass": True, "network": False,
        "environment": {"PIP_NO_INDEX": "1", "PIP_DISABLE_PIP_VERSION_CHECK": "1", "PYTHONNOUSERSITE": "1"},
        "command": dry_command,
    })

    forbidden = sorted({event["host"] for event in network_events if event["host"] not in ALLOWED_HOSTS})
    if forbidden:
        raise RuntimeError(f"BLOCKED_ACQUISITION_NETWORK_POLICY: {forbidden}")
    network_receipt_path = CONTROL / "PHASE_A_NETWORK_RECEIPT.json"
    write_json_with_sidecar(network_receipt_path, {
        "schema": "cp0_20_phase_a_network_receipt_v1",
        "policy": "task-initiated URLs restricted to exact HTTPS allowlist",
        "allowlisted_hosts": sorted(ALLOWED_HOSTS),
        "observed_hosts": sorted({event["host"] for event in network_events}),
        "event_count": len(network_events),
        "events": network_events,
        "non_allowlisted_event_count": 0,
        "openai_api_calls": 0,
        "pass": True,
    })

    seal_inputs = [
        EXECUTION / "runtime_evidence/BASE_INTERPRETER_RECEIPT.json", resolver_receipt_path,
        graph_path, lock_path, manifest_path, verification_path, requirements_path,
        network_receipt_path, dry_report, CONTROL / "OFFLINE_RESOLVABILITY_GATE.json",
        *wheels,
    ]
    if resume_after_log_classification_correction:
        seal_inputs.append(CONTROL / "BOUNDED_SELF_CORRECTION_001.json")
    seal = build_seal(seal_inputs, EXECUTION)
    seal.update({
        "created_utc": utc_now(),
        "resolver_pip_identity": pip_identity,
        "network_barrier_status": "ACTIVE_PERMANENT_FOR_REMAINDER_OF_TASK",
        "mutation_after_seal_prohibited": ["phase_a/wheelhouse", "phase_a/requirements.lock.txt", "phase_a/registry"],
    })
    seal_path = CONTROL / "PHASE_A_SEAL.json"
    write_json_with_sidecar(seal_path, seal)
    print(json.dumps({
        "status": "PHASE_A_PASS_SEALED", "wheel_count": len(wheels),
        "distribution_count": len(lock_entries), "observed_hosts": sorted({event["host"] for event in network_events}),
        "root_sha256": sha256_file(root), "phase_a_seal_sha256": sha256_file(seal_path),
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
