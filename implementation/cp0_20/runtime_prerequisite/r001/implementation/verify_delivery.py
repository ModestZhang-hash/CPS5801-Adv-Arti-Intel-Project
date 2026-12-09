"""Independent read-only verification of the delivered runtime and evidence package."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path

from base_runtime_probe import probe_interpreter
from common import sha256_file
from phase_seal import verify_seal
from runtime_manifest import build_content_manifest
from runtime_validator import probe_sdk


PROJECT = Path(r"D:\WKU_CIS\Advanced Artificial Intelligence")
IMPL = PROJECT / "implementation/cp0_20/runtime_prerequisite/r001"
EXEC = PROJECT / "execution/cp0_20/runtime_prerequisite/r001"
OUTPUT = PROJECT / "output/cp0_20/runtime_prerequisite/r001"
RUNTIME = PROJECT / "runtime/cp0_20/openai_2_48_0_py31314_win_amd64_r001"
ZIP_NAME = "CP0-20_Runtime_Prerequisite_r001_Return_To_Chat.zip"


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def verify_sidecars(roots: list[Path]) -> tuple[int, list[str]]:
    count = 0
    errors = []
    for root in roots:
        for sidecar in root.rglob("*.sha256"):
            target = sidecar.with_name(sidecar.name[:-7])
            if not target.is_file():
                errors.append(f"missing target for {sidecar}")
                continue
            expected = sidecar.read_text(encoding="utf-8").split()[0].lower()
            actual = sha256_file(target)
            count += 1
            if expected != actual:
                errors.append(f"sidecar mismatch: {sidecar}")
    return count, errors


def main() -> int:
    errors = []
    expected_output = {
        ZIP_NAME, f"{ZIP_NAME}.sha256", "DETERMINISTIC_ZIP_BUILD_REPORT.json",
        "DETERMINISTIC_ZIP_BUILD_REPORT.json.sha256",
    }
    actual_output = {path.name for path in OUTPUT.iterdir() if path.is_file()}
    if actual_output != expected_output:
        errors.append(f"unexpected output set: {sorted(actual_output)}")

    sidecar_count, sidecar_errors = verify_sidecars([IMPL, EXEC, OUTPUT])
    errors.extend(sidecar_errors)
    delivered = OUTPUT / ZIP_NAME
    delivered_hash = sha256_file(delivered)
    build_report = read_json(OUTPUT / "DETERMINISTIC_ZIP_BUILD_REPORT.json")
    build_hashes = [sha256_file(EXEC / f"package_builds/build{index}.zip") for index in range(1, 4)]
    reported = [build_report[f"build{index}_sha256"] for index in range(1, 4)]
    if len(set(build_hashes + reported + [build_report["delivered_zip_sha256"], delivered_hash])) != 1:
        errors.append("deterministic build hash mismatch")

    with zipfile.ZipFile(delivered) as archive:
        corrupt = archive.testzip()
        if corrupt:
            errors.append(f"ZIP CRC failure: {corrupt}")
        names = archive.namelist()
        if len(names) != len(set(names)):
            errors.append("duplicate ZIP member")
        required = {
            "source_contract/CP0-20_Runtime_Prerequisite_r001_Two_Phase_Codex_Execution_Contract_20260812.txt",
            "implementation/run_phase_a.py", "implementation/run_phase_b.py",
            "control/PRE_PROTECTED_FILE_INVENTORY.json", "control/POST_PROTECTED_FILE_INVENTORY.json",
            "control/PROTECTED_FILE_COMPARISON.json", "control/EXECUTION_STATUS.json",
            "phase_a/wheelhouse/openai-2.48.0-py3-none-any.whl",
            "phase_a/registry/WHEELHOUSE_MANIFEST.json", "phase_a/requirements.lock.txt",
            "phase_a/control/PHASE_A_NETWORK_RECEIPT.json", "phase_a/control/PHASE_A_SEAL.json",
            "runtime_evidence/RUNTIME_IDENTITY.json", "runtime_evidence/RUNTIME_CONTENT_MANIFEST.json",
            "runtime_evidence/PHASE_B_NETWORK_GUARD_PROOF.json", "reports/RUNTIME_PREREQUISITE_RESULT.json",
            "package/PACKAGE_CONTENT_MANIFEST.json", "package/SHA256SUMS.txt", "package/DETERMINISTIC_BUILD_METHOD.txt",
        }
        missing = sorted(required - set(names))
        if missing:
            errors.append(f"missing ZIP members: {missing}")
        if any("resolver_env/" in name or "repro_env/" in name for name in names):
            errors.append("temporary environment included in ZIP")
        sum_lines = archive.read("package/SHA256SUMS.txt").decode("utf-8").splitlines()
        sum_count = 0
        for line in sum_lines:
            expected, member = line.split("  ", 1)
            actual = hashlib.sha256(archive.read(member)).hexdigest()
            sum_count += 1
            if expected != actual:
                errors.append(f"internal SHA256SUMS mismatch: {member}")

    seal_path = EXEC / "phase_a/control/PHASE_A_SEAL.json"
    seal_check = verify_seal(read_json(seal_path), EXEC)
    if not seal_check["pass"]:
        errors.append(f"Phase A seal mismatch: {seal_check['mismatches']}")
    protected = read_json(EXEC / "control/PROTECTED_FILE_COMPARISON.json")
    if not protected["pass"] or protected["protected_upstream_mutation"]:
        errors.append("protected inventory comparison failed")
    result = read_json(EXEC / "reports/RUNTIME_PREREQUISITE_RESULT.json")
    if result["terminal_status"] != "RUNTIME_PREREQUISITE_COMPLETION_PASS_CANDIDATE":
        errors.append("terminal status mismatch")
    for field in ("full_preflight_executed", "core_smoke_executed", "baseline_smoke_executed", "selection_seed_5801_executed", "confirmatory_reserve_accessed", "primary_pilot_executed"):
        if result[field]:
            errors.append(f"prohibited action recorded true: {field}")
    if (EXEC / "phase_b/repro_env").exists():
        errors.append("disposable reproducibility venv still exists")

    base = probe_interpreter(Path(r"D:\Python\Python31314\python.exe"))
    if not base["exact_gate_pass"]:
        errors.append("base interpreter exact gate failed during delivery verification")
    guard_log = EXEC / "phase_b/DELIVERY_VERIFICATION_NETWORK_ATTEMPT_LOG.jsonl"
    if guard_log.exists():
        errors.append("delivery verification guard log collision")
    env = os.environ.copy()
    for name in list(env):
        upper = name.upper()
        if upper in {"HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY", "PIP_INDEX_URL", "PIP_EXTRA_INDEX_URL", "PIP_TRUSTED_HOST", "PIP_CONFIG_FILE"} or "OPENAI" in upper or "API_KEY" in upper or "AUTHORIZATION" in upper or upper.endswith("_TOKEN"):
            env.pop(name, None)
    env.update({
        "PIP_NO_INDEX": "1", "PIP_DISABLE_PIP_VERSION_CHECK": "1", "PYTHONNOUSERSITE": "1",
        "PYTHONPATH": str(IMPL / "implementation/network_guard"),
        "CP020_NETWORK_GUARD_LOG": str(guard_log),
    })
    runtime_python = RUNTIME / "Scripts/python.exe"
    check = subprocess.run([str(runtime_python), "-m", "pip", "--isolated", "--disable-pip-version-check", "check"], capture_output=True, text=True, env=env, check=False)
    if check.returncode or "No broken requirements found" not in check.stdout:
        errors.append(f"fresh pip check failed: {check.stdout} {check.stderr}")
    sdk = probe_sdk(runtime_python, env)
    if not sdk.get("pass") or sdk.get("openai_version") != "2.48.0" or sdk.get("api_calls") != 0:
        errors.append(f"fresh SDK probe failed: {sdk}")
    if guard_log.exists():
        errors.append("network attempt recorded during delivery verification")
    content = read_json(EXEC / "runtime_evidence/RUNTIME_CONTENT_MANIFEST.json")
    current_content = build_content_manifest(RUNTIME)
    if content["aggregate_identity_sha256"] != current_content["aggregate_identity_sha256"]:
        errors.append("runtime content identity changed after freeze")

    summary = {
        "pass": not errors, "errors": errors, "output_file_count": len(actual_output),
        "sidecars_verified": sidecar_count, "zip_crc": "PASS" if not errors or corrupt is None else "CHECK_ERRORS",
        "zip_member_count": len(names), "internal_sha256s_verified": sum_count,
        "delivered_zip_sha256": delivered_hash, "deterministic_three_builds": len(set(build_hashes)) == 1,
        "phase_a_seal": seal_check["pass"], "protected_files_verified": protected["post_file_count"],
        "fresh_pip_check": check.returncode == 0, "fresh_sdk_probe": sdk.get("pass"),
        "phase_b_network_attempts": 0 if not guard_log.exists() else 1,
        "runtime_content_identity_unchanged": content["aggregate_identity_sha256"] == current_content["aggregate_identity_sha256"],
        "prohibited_actions": 0,
    }
    print(json.dumps(summary, sort_keys=True))
    return 0 if summary["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
