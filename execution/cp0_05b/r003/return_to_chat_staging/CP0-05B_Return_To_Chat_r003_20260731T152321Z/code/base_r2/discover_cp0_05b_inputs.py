#!/usr/bin/env python3
"""Automatic CP0-05B local-path and runtime discovery.

This helper may run under any available local Python 3 bootstrap interpreter.
It does not use that bootstrap interpreter as the research runtime. It finds,
probes, and records the separately frozen CP0-04-compatible runtime.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import subprocess
import sys
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

HARD_STOPS = {
    "BLOCKED_REQUIRED_INPUT_NOT_FOUND",
    "BLOCKED_INPUT_HASH_CONFLICT",
    "BLOCKED_AMBIGUOUS_CANONICAL_INPUT",
    "BLOCKED_RUNTIME_ENVIRONMENT_NOT_FOUND",
    "BLOCKED_AMBIGUOUS_RUNTIME_ENVIRONMENT",
    "BLOCKED_DISCOVERY_REPORT_INTEGRITY_FAILURE",
}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def write_sidecar(path: Path) -> None:
    path.with_name(path.name + ".sha256").write_text(
        f"{sha256_file(path)}  {path.name}\n", encoding="utf-8", newline="\n"
    )


def normalize_path_text(path: Path | str) -> str:
    return str(path).replace("/", "\\").lower()


def path_score(path: Path, hints: list[str], package_root: Path) -> int:
    value = normalize_path_text(path)
    score = 0
    for hint in hints:
        normalized = hint.replace("/", "\\").lower().strip("\\")
        if normalized and value.endswith(normalized):
            score += 1000
    if "cp0-04b_local_execution" in value:
        score += 500
    if "\\raw\\" in value:
        score += 200
    if "\\manifests\\" in value:
        score += 150
    if "\\references\\cp0_04\\" in value:
        score += 50
    if "\\incoming\\" in value:
        score -= 300
    if "handoff_package" in value and package_root not in path.parents:
        score -= 150
    if "return_to_chat" in value:
        score -= 50
    return score


def collect_manifest_hints(package_root: Path) -> dict[str, list[str]]:
    by_hash: dict[str, list[str]] = {}
    reference_root = package_root / "references" / "cp0_04"
    for name in ("rgb_raw_dataset_manifest.json", "hotpotqa_h1_raw_dataset_manifest.json"):
        path = reference_root / name
        if not path.is_file():
            continue
        data = load_json(path)
        for entry in data.get("included_files", []):
            digest = entry.get("sha256")
            local_path = entry.get("local_raw_path")
            receipt_path = entry.get("manual_receipt_source_path")
            if digest:
                by_hash.setdefault(digest, [])
                if local_path:
                    by_hash[digest].append(local_path)
                if receipt_path:
                    by_hash[digest].append(receipt_path)
    return by_hash


def bounded_walk(project_root: Path, prune_names: set[str]):
    for current, dirs, files in os.walk(project_root):
        dirs[:] = [d for d in dirs if d.lower() not in prune_names]
        current_path = Path(current)
        low = normalize_path_text(current_path)
        # Prior CP0-05B output revisions are never upstream inputs.
        if "\\execution\\cp0_05b\\r" in low:
            dirs[:] = []
            continue
        yield current_path, files


def discover_artifacts(
    project_root: Path,
    package_root: Path,
    registry: dict[str, Any],
    policy: dict[str, Any],
) -> tuple[dict[str, str], dict[str, Any]]:
    entries = registry["allowlisted_inputs"]
    target_names = {entry["relative_filename"].lower() for entry in entries}
    target_sizes = {
        entry.get("expected_bytes")
        for entry in entries
        if entry.get("expected_bytes") is not None
    }
    prune = {x.lower() for x in policy.get("scan_prune_directory_names", [])}
    inventory: list[dict[str, Any]] = []
    candidate_paths: list[Path] = []

    for current, files in bounded_walk(project_root, prune):
        for filename in files:
            path = current / filename
            try:
                size = path.stat().st_size
            except OSError:
                continue
            filename_match = filename.lower() in target_names
            size_match = size in target_sizes
            if filename_match or size_match:
                candidate_paths.append(path)
                inventory.append(
                    {
                        "path": str(path),
                        "filename": filename,
                        "byte_size": size,
                        "filename_match": filename_match,
                        "expected_size_match": size_match,
                    }
                )

    manifest_hints = collect_manifest_hints(package_root)
    resolved: dict[str, str] = {}
    artifact_results: list[dict[str, Any]] = []
    missing: list[str] = []
    hash_conflicts: list[dict[str, Any]] = []

    for entry in entries:
        artifact_id = entry["artifact_id"]
        expected_name = entry["relative_filename"].lower()
        expected_size = entry.get("expected_bytes")
        expected_hash = entry["sha256"]
        candidates: list[dict[str, Any]] = []
        for path in candidate_paths:
            try:
                size = path.stat().st_size
            except OSError:
                continue
            if path.name.lower() != expected_name and not (
                expected_size is not None and size == expected_size
            ):
                continue
            if expected_size is not None and size != expected_size:
                continue
            try:
                digest = sha256_file(path)
            except OSError as exc:
                candidates.append({"path": str(path), "error": str(exc)})
                continue
            score = path_score(path, manifest_hints.get(expected_hash, []), package_root)
            candidates.append(
                {
                    "path": str(path),
                    "byte_size": size,
                    "sha256": digest,
                    "sha256_match": digest == expected_hash,
                    "selection_score": score,
                }
            )

        valid = [c for c in candidates if c.get("sha256_match")]
        invalid = [
            c for c in candidates if c.get("sha256") and not c.get("sha256_match")
        ]
        if not valid:
            if candidates or invalid:
                hash_conflicts.append(
                    {
                        "artifact_id": artifact_id,
                        "expected_sha256": expected_hash,
                        "candidates": candidates,
                    }
                )
            else:
                missing.append(artifact_id)
            artifact_results.append(
                {
                    "artifact_id": artifact_id,
                    "status": "NOT_RESOLVED",
                    "candidates": candidates,
                }
            )
            continue

        valid.sort(key=lambda c: (-int(c["selection_score"]), c["path"].lower()))
        selected = valid[0]
        resolved[artifact_id] = selected["path"]
        artifact_results.append(
            {
                "artifact_id": artifact_id,
                "status": "RESOLVED_BY_SHA256",
                "selected": selected,
                "byte_identical_duplicates": valid[1:],
                "rejected_hash_conflicts": invalid,
                "selection_rule": "highest provenance score, then lexicographic path",
            }
        )

    report = {
        "report_schema_version": "1.0",
        "task_id": "CP0-05B",
        "project_root": str(project_root),
        "scan_completed_at_utc": utc_now(),
        "candidate_inventory_count": len(inventory),
        "candidate_inventory": inventory,
        "artifact_results": artifact_results,
        "missing_artifacts": missing,
        "hash_conflicts": hash_conflicts,
        "resolved_count": len(resolved),
        "expected_count": len(entries),
        "status": "PASS" if len(resolved) == len(entries) else "BLOCKED",
    }
    if missing:
        report["hard_stop"] = "BLOCKED_REQUIRED_INPUT_NOT_FOUND"
    elif hash_conflicts and len(resolved) != len(entries):
        report["hard_stop"] = "BLOCKED_INPUT_HASH_CONFLICT"
    return resolved, report


def find_environment_receipts(project_root: Path) -> list[dict[str, Any]]:
    receipts: list[dict[str, Any]] = []
    for current, files in bounded_walk(
        project_root, {".git", "__pycache__", "node_modules"}
    ):
        for filename in files:
            if filename.lower() != "environment_receipt.json":
                continue
            path = current / filename
            try:
                if path.stat().st_size > 2_000_000:
                    continue
                data = load_json(path)
            except Exception:
                continue
            if isinstance(data, dict) and data.get("python_executable"):
                receipts.append({"path": str(path), "data": data})
    return receipts


def probe_python(path: Path) -> dict[str, Any]:
    code = """
import hashlib, json, platform, subprocess, sys
r = {
    "python_executable": sys.executable,
    "python_version": platform.python_version(),
    "implementation": platform.python_implementation(),
    "architecture": platform.machine(),
    "gil_status": sys._is_gil_enabled() if hasattr(sys, "_is_gil_enabled") else "UNAVAILABLE",
}
try:
    import pyarrow as pa
    r["pyarrow_version"] = pa.__version__
    r["arrow_cpp_version"] = pa.cpp_version
except Exception as e:
    r["pyarrow_version"] = None
    r["arrow_cpp_version"] = None
    r["pyarrow_error"] = type(e).__name__ + ": " + str(e)
try:
    p = subprocess.run(
        [sys.executable, "-m", "pip", "freeze", "--all"],
        check=True, capture_output=True, text=True, timeout=60
    )
    t = p.stdout
    r["package_inventory_sha256"] = hashlib.sha256(t.encode("utf-8")).hexdigest()
except Exception as e:
    r["package_inventory_sha256"] = None
    r["package_inventory_error"] = type(e).__name__ + ": " + str(e)
print(json.dumps(r, sort_keys=True))
"""
    result = subprocess.run(
        [str(path), "-c", code], capture_output=True, text=True, timeout=120
    )
    if result.returncode != 0:
        return {
            "path": str(path),
            "probe_status": "FAIL",
            "returncode": result.returncode,
            "stderr": result.stderr[-4000:],
        }
    try:
        data = json.loads(result.stdout.strip().splitlines()[-1])
    except Exception as exc:
        return {
            "path": str(path),
            "probe_status": "FAIL",
            "error": f"Invalid probe JSON: {exc}",
            "stdout": result.stdout[-4000:],
        }
    data["path"] = str(path)
    data["probe_status"] = "PASS"
    return data


def runtime_matches(probe: dict[str, Any], requirements: dict[str, Any]) -> bool:
    if probe.get("probe_status") != "PASS":
        return False
    if probe.get("implementation") != requirements["implementation"]:
        return False
    if probe.get("python_version") != requirements["python_version"]:
        return False
    if probe.get("architecture") not in requirements["architecture_allowed"]:
        return False
    if requirements.get("standard_gil_required") and probe.get("gil_status") is not True:
        return False
    if probe.get("pyarrow_version") != requirements["pyarrow_version"]:
        return False
    if probe.get("arrow_cpp_version") != requirements["arrow_cpp_version"]:
        return False
    return True


def discover_runtime(
    project_root: Path, requirements: dict[str, Any]
) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    receipts = find_environment_receipts(project_root)
    receipt_paths = {
        normalize_path_text(item["data"].get("python_executable", "")): item
        for item in receipts
    }

    candidates: list[Path] = []
    for current, files in bounded_walk(
        project_root, {".git", "__pycache__", "node_modules"}
    ):
        for filename in files:
            if filename.lower() == "python.exe":
                candidates.append(current / filename)
    unique = {normalize_path_text(p): p for p in candidates}
    probes = [probe_python(unique[key]) for key in sorted(unique)]
    valid = [p for p in probes if runtime_matches(p, requirements)]

    for probe in valid:
        score = 0
        normalized = normalize_path_text(probe["path"])
        if normalized in receipt_paths:
            score += 1000
            probe["matching_environment_receipt"] = receipt_paths[normalized]["path"]
        if "cp0-04b_local_execution" in normalized:
            score += 500
        if "\\.venv\\" in normalized or "\\venv\\" in normalized:
            score += 100
        probe["selection_score"] = score

    valid.sort(key=lambda x: (-int(x["selection_score"]), x["path"].lower()))
    selected = valid[0] if valid else None
    ambiguous = False
    if len(valid) > 1:
        top_score = valid[0]["selection_score"]
        top = [p for p in valid if p["selection_score"] == top_score]
        inventories = {p.get("package_inventory_sha256") for p in top}
        if len(top) > 1 and len(inventories) > 1 and top_score < 1000:
            ambiguous = True
            selected = None

    report = {
        "report_schema_version": "1.0",
        "task_id": "CP0-05B",
        "project_root": str(project_root),
        "requirements": requirements,
        "environment_receipts": receipts,
        "python_candidate_count": len(probes),
        "probes": probes,
        "valid_candidate_count": len(valid),
        "selected": selected,
        "status": "PASS" if selected else "BLOCKED",
    }
    if ambiguous:
        report["hard_stop"] = "BLOCKED_AMBIGUOUS_RUNTIME_ENVIRONMENT"
    elif not selected:
        report["hard_stop"] = "BLOCKED_RUNTIME_ENVIRONMENT_NOT_FOUND"
    return selected, report


def next_revision(parent: Path, prefix: str) -> tuple[str, Path]:
    parent.mkdir(parents=True, exist_ok=True)
    used = set()
    for child in parent.iterdir():
        if not child.is_dir():
            continue
        name = child.name.lower()
        if name.startswith(prefix.lower()):
            suffix = name[len(prefix) :]
            if suffix.isdigit():
                used.add(int(suffix))
    value = 1
    while value in used:
        value += 1
    name = f"{prefix}{value:03d}"
    return name, parent / name


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--project-root", required=True, type=Path)
    parser.add_argument("--package-root", required=True, type=Path)
    args = parser.parse_args()

    project_root = args.project_root.expanduser().resolve()
    package_root = args.package_root.expanduser().resolve()
    policy = load_json(package_root / "config" / "discovery_policy.json")
    registry = load_json(package_root / "config" / "input_artifact_registry.json")

    control_parent = project_root / Path(policy["control_root_relative"])
    discovery_name, discovery_root = next_revision(control_parent, "discovery_r")
    discovery_root.mkdir(parents=True, exist_ok=False)

    status = {
        "task_id": "CP0-05B-DISCOVERY",
        "started_at_utc": utc_now(),
        "completed_at_utc": None,
        "status": "BLOCKED",
        "hard_stops": [],
        "bootstrap_python": sys.executable,
        "bootstrap_python_version": platform.python_version(),
        "project_root": str(project_root),
        "package_root": str(package_root),
    }

    try:
        if normalize_path_text(project_root) != normalize_path_text(policy["project_root"]):
            raise RuntimeError("BLOCKED_DISCOVERY_REPORT_INTEGRITY_FAILURE")

        resolved_inputs, path_report = discover_artifacts(
            project_root, package_root, registry, policy
        )
        path_report_path = discovery_root / "path_resolution_report.json"
        write_json(path_report_path, path_report)
        write_sidecar(path_report_path)
        if path_report["status"] != "PASS":
            raise RuntimeError(
                path_report.get("hard_stop", "BLOCKED_REQUIRED_INPUT_NOT_FOUND")
            )

        runtime, runtime_report = discover_runtime(
            project_root, policy["runtime_requirements"]
        )
        runtime_report_path = discovery_root / "runtime_resolution_report.json"
        write_json(runtime_report_path, runtime_report)
        write_sidecar(runtime_report_path)
        if runtime_report["status"] != "PASS" or runtime is None:
            raise RuntimeError(
                runtime_report.get(
                    "hard_stop", "BLOCKED_RUNTIME_ENVIRONMENT_NOT_FOUND"
                )
            )

        output_parent = project_root / Path(policy["output_parent_relative"])
        output_revision, output_root = next_revision(output_parent, "r")
        # output_root itself remains absent until materialization.

        config = {
            "config_schema_version": "2.0",
            "generated_by": "discover_cp0_05b_inputs.py",
            "generated_at_utc": utc_now(),
            "project_root": str(project_root),
            "package_root": str(package_root),
            "output_root": str(output_root),
            "output_revision": output_revision,
            "inputs": resolved_inputs,
            "runtime": {
                "python_executable": runtime["python_executable"],
                "required_python": policy["runtime_requirements"]["python_version"],
                "required_pyarrow": policy["runtime_requirements"]["pyarrow_version"],
                "required_arrow_cpp": policy["runtime_requirements"][
                    "arrow_cpp_version"
                ],
                "required_architecture": runtime["architecture"],
                "required_package_inventory_sha256": runtime.get(
                    "package_inventory_sha256"
                ),
                "network_dependent_actions_allowed": False,
            },
            "discovery": {
                "discovery_revision": discovery_name,
                "path_resolution_report": str(path_report_path),
                "path_resolution_report_sha256": sha256_file(path_report_path),
                "runtime_resolution_report": str(runtime_report_path),
                "runtime_resolution_report_sha256": sha256_file(runtime_report_path),
            },
            "execution": {
                "create_return_zip": True,
                "replay_verification": True,
                "overwrite_existing_output": False,
            },
        }
        config_path = discovery_root / "cp0_05b.local.json"
        write_json(config_path, config)
        write_sidecar(config_path)

        latest = control_parent / "LATEST_CONFIG.txt"
        latest.write_text(str(config_path) + "\n", encoding="utf-8", newline="\n")

        status.update(
            {
                "status": "DISCOVERY_VERIFIED_PENDING_PREFLIGHT",
                "completed_at_utc": utc_now(),
                "config_path": str(config_path),
                "config_sha256": sha256_file(config_path),
                "selected_runtime": runtime["python_executable"],
                "output_root_reserved_not_created": str(output_root),
            }
        )
        write_json(discovery_root / "discovery_status.json", status)
        write_sidecar(discovery_root / "discovery_status.json")
        print(json.dumps(status, ensure_ascii=False, indent=2))
        return 0

    except Exception as exc:
        code = str(exc)
        if code not in HARD_STOPS:
            code = "BLOCKED_DISCOVERY_REPORT_INTEGRITY_FAILURE"
            status["exception"] = {
                "type": type(exc).__name__,
                "message": str(exc),
                "traceback": traceback.format_exc(),
            }
        status["hard_stops"].append(code)
        status["completed_at_utc"] = utc_now()
        write_json(discovery_root / "discovery_status.json", status)
        write_sidecar(discovery_root / "discovery_status.json")
        print(json.dumps(status, ensure_ascii=False, indent=2), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
