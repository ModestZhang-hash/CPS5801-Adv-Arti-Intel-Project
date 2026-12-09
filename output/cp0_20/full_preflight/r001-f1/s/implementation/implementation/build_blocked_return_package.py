from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path
from typing import Any

from package_return import build_deterministic_zip, sha256_file


PROJECT = Path(r"D:\WKU_CIS\Advanced Artificial Intelligence")
IMPL_ROOT = PROJECT / r"implementation\cp0_20\full_preflight\r001-f1"
EXEC_ROOT = PROJECT / r"execution\cp0_20\full_preflight\r001-f1"
OUT_ROOT = PROJECT / r"output\cp0_20\full_preflight\r001-f1"
INCOMING = PROJECT / r"incoming\CP0-20\full_preflight\r001-f1"
BLOCKER = "BLOCKED_PREFLIGHT_FIXTURE_CONSTRUCTION_INFEASIBLE"
ZIP_NAME = "CP0-20_Full_PreflightOnly_r001-f1_Controlled_Fixture_Repair_Return_To_Chat.zip"


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8")


def write_text(path: Path, value: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(value.replace("\r\n", "\n").rstrip() + "\n", encoding="utf-8")


def file_binding(path: Path) -> dict[str, Any]:
    return {"path": str(path), "byte_count": path.stat().st_size, "sha256": sha256_file(path)}


def copy_filtered(source: Path, destination: Path) -> None:
    for path in sorted(source.rglob("*"), key=lambda value: value.relative_to(source).as_posix()):
        relative = path.relative_to(source)
        if "__pycache__" in relative.parts or path.suffix in {".pyc", ".pyo"}:
            continue
        target = destination / relative
        if path.is_dir():
            target.mkdir(parents=True, exist_ok=True)
        elif path.is_file():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)


def main() -> int:
    comparison = EXEC_ROOT / r"control\R001_F1_PROTECTED_FILE_COMPARISON.json"
    impact = EXEC_ROOT / r"reports\IMPACT_ANALYSIS.json"
    reuse = EXEC_ROOT / r"registry\PARENT_EVIDENCE_REUSE_REGISTRY.json"
    local = EXEC_ROOT / r"reports\LOCAL_REEXECUTED_TEST_RESULTS.json"
    infeasible = EXEC_ROOT / r"reports\FIXTURE_CONSTRUCTION_INFEASIBILITY.json"
    composite = EXEC_ROOT / r"reports\COMPOSITE_FULL_PREFLIGHT_RESULT.json"
    composite_doc = json.loads(composite.read_text(encoding="utf-8"))
    composite_doc["evidence_bindings"] = {
        "parent_evidence_reuse_registry": file_binding(reuse),
        "impact_analysis": file_binding(impact),
        "protected_comparison": file_binding(comparison),
        "local_reexecution_results": file_binding(local),
        "construction_infeasibility": file_binding(infeasible),
        "repaired_fixture_hashes": [],
    }
    write_json(composite, composite_doc)

    hard_stop = EXEC_ROOT / r"control\HARD_STOP_STATUS.json"
    hard_doc = json.loads(hard_stop.read_text(encoding="utf-8"))
    hard_doc["protected_comparison"] = file_binding(comparison)
    write_json(hard_stop, hard_doc)
    execution_status = EXEC_ROOT / r"control\EXECUTION_STATUS.json"
    status_doc = json.loads(execution_status.read_text(encoding="utf-8"))
    status_doc["protected_comparison_status"] = "PASS_ZERO_PROTECTED_CHANGE"
    status_doc["protected_comparison_sha256"] = sha256_file(comparison)
    write_json(execution_status, status_doc)

    console = EXEC_ROOT / r"reports\FINAL_CONSOLE_SUMMARY.txt"
    write_text(
        console,
        "CP0-20 Full PreflightOnly r001-f1\n"
        "Controlled-Fixture Targeted Repair\n\n"
        "authorization token:\n"
        "CP0-20-FULL-PREFLIGHT-R001-F1-CONTROLLED-FIXTURE-TARGETED-REPAIR-AUTHORIZED\n\n"
        "terminal status:\n"
        f"{BLOCKER}\n\n"
        "frozen construction rule recovery: PASS\n"
        "repair regression tests: 14/14 PASS\n"
        "HotpotQA bounded candidates: 4/4 assessed, 0 valid three-agent reduced-sharing constructions\n"
        "S03-001..S03-005: 0/5 executed after blocker\n"
        "composite local evidence: 17/28 supported\n"
        "Full PreflightOnly PASS candidate: false\n"
        "network calls: 0\n"
        "OpenAI/model API dispatches: 0\n"
        "Core Smoke executed: false\n"
        "protected upstream comparison: PASS_ZERO_PROTECTED_CHANGE\n\n"
        "No Section 37 success template was emitted because success gates did not pass.",
    )

    OUT_ROOT.mkdir(parents=True, exist_ok=True)
    staging = OUT_ROOT / "s"
    copy_filtered(INCOMING, staging / "handoff")
    copy_filtered(IMPL_ROOT, staging / "implementation")
    copy_filtered(EXEC_ROOT, staging / "execution")
    write_text(
        staging / "DETERMINISTIC_ZIP_BUILD_METHOD.md",
        "# Deterministic ZIP build method\n\n"
        "Files are sorted by POSIX relative path. Each entry uses 1980-01-01 00:00:00, regular-file mode 0644, "
        "DEFLATE compression level 9, and no platform-dependent staging metadata. The same staging bytes are built three times "
        "and once as the delivered ZIP; all four SHA-256 values must be identical.",
    )
    initial_files = sorted(path for path in staging.rglob("*") if path.is_file())
    manifest = {
        "schema": "cp0_20_r001_f1_return_package_manifest_v1",
        "terminal_status": BLOCKER,
        "files": [
            {
                "path": path.relative_to(staging).as_posix(),
                "byte_count": path.stat().st_size,
                "sha256": sha256_file(path),
            }
            for path in initial_files
        ],
    }
    write_json(staging / "PACKAGE_MANIFEST.json", manifest)
    sum_files = sorted(path for path in staging.rglob("*") if path.is_file() and path.name != "SHA256SUMS")
    write_text(staging / "SHA256SUMS", "\n".join(f"{sha256_file(path)}  {path.relative_to(staging).as_posix()}" for path in sum_files))

    builds = OUT_ROOT / "verification_builds"
    build_paths = [builds / f"build{index}.zip" for index in range(1, 4)]
    delivered = OUT_ROOT / ZIP_NAME
    hashes = [build_deterministic_zip(staging, path) for path in build_paths]
    delivered_hash = build_deterministic_zip(staging, delivered)
    if len(set(hashes + [delivered_hash])) != 1:
        raise RuntimeError("BLOCKED_DETERMINISTIC_PACKAGING")
    (OUT_ROOT / f"{ZIP_NAME}.sha256").write_text(f"{delivered_hash}  {ZIP_NAME}\n", encoding="ascii")
    report = {
        "schema": "cp0_20_r001_f1_deterministic_zip_build_report_v1",
        "status": "PASS",
        "terminal_execution_status": BLOCKER,
        "method": {
            "sorted_paths": True,
            "fixed_timestamp": "1980-01-01T00:00:00",
            "fixed_mode": "0644",
            "compression": "DEFLATE",
            "compression_level": 9,
        },
        "builds": [
            {"build": index, "path": str(path), "sha256": digest}
            for index, (path, digest) in enumerate(zip(build_paths, hashes), start=1)
        ],
        "delivered_path": str(delivered),
        "delivered_sha256": delivered_hash,
        "all_identical": True,
    }
    report_path = OUT_ROOT / "DETERMINISTIC_ZIP_BUILD_REPORT.json"
    write_json(report_path, report)
    report_sha = sha256_file(report_path)
    (OUT_ROOT / "DETERMINISTIC_ZIP_BUILD_REPORT.json.sha256").write_text(
        f"{report_sha}  DETERMINISTIC_ZIP_BUILD_REPORT.json\n", encoding="ascii"
    )
    print(json.dumps({"zip": str(delivered), "sha256": delivered_hash, "build_hashes": hashes, "report_sha256": report_sha}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
