"""Use the accepted deterministic ZIP helper and independently read back all bytes."""
from __future__ import annotations

import calendar
import hashlib
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import sys
import time
import zipfile

ROOT = Path(r"D:\WKU_CIS\Advanced Artificial Intelligence")
E = ROOT / "execution/natural_rgb_execution_reconciliation/r001"
O = ROOT / "output/natural_rgb_execution_reconciliation/r001"
P = O / "return_payload"
ARCHIVE = O / "Natural_Only_RGB_Execution_Reconciliation_r001_Return_To_Chat.zip"
REPEAT = O / "Natural_Only_RGB_Execution_Reconciliation_r001_Reproducibility_Check.zip"
RECEIPT = O / "RETURN_PACKAGE_VERIFICATION.json"
sys.dont_write_bytecode = True


def digest(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def check_originals():
    comparison = read(E / "CORRECTED_PROTECTED_FILE_COMPARISON.json")
    assert comparison["status"] == "PASS", "ACTUAL_PROTECTED_DRIFT"
    for path, expected in comparison["original_evidence_sha256"].items():
        assert digest(Path(path)) == expected, "ORIGINAL_EVIDENCE_DRIFT: " + path
        assert Path(path + ".sha256").read_text().split()[0] == expected, "ORIGINAL_SIDECAR_MISMATCH"


def final_metadata_guard():
    pre = read(E / "PRE_PROTECTED_FILE_INVENTORY.json")
    expected = {item["path"].casefold(): item for item in pre["files"]}
    bad = []
    for item in pre["files"]:
        path = Path(item["path"])
        if not path.is_file():
            bad.append({"path": str(path), "reason": "missing"})
            continue
        seconds, fraction = item["modified_utc"].removesuffix("Z").split(".")
        expected_ns = calendar.timegm(time.strptime(seconds, "%Y-%m-%dT%H:%M:%S")) * 1_000_000_000 + int(fraction.ljust(9, "0"))
        stat = path.stat()
        if stat.st_size != item["byte_count"] or stat.st_mtime_ns != expected_ns:
            bad.append({"path": str(path), "reason": "size_or_timestamp_changed_since_full_hash_gate"})
    authorized = [Path(path) for path in pre["authorized_new_roots"]]
    observed = set()
    for root in pre["protected_roots"]:
        for directory, dirs, names in os.walk(root["path"]):
            dirs[:] = [name for name in dirs if not any((Path(directory) / name) == excluded for excluded in authorized)]
            for name in names:
                observed.add(str(Path(directory) / name).casefold())
    for added in sorted(observed - expected.keys()):
        bad.append({"path": added, "reason": "added_protected_file"})
    return {"status": "PASS" if not bad else "BLOCKED_FROZEN_IDENTITY_MISMATCH", "baseline_file_count": len(expected), "observed_file_count": len(observed), "difference_count": len(bad), "differences": bad, "scope": "Final size/timestamp/membership check after full SHA-256 revalidation; not a replacement for that full hash pass."}


if __name__ == "__main__":
    sidecar = Path(str(ARCHIVE) + ".sha256")
    for path in (ARCHIVE, REPEAT, sidecar, RECEIPT):
        assert not path.exists(), "APPEND_ONLY_COLLISION: " + str(path)
    check_originals()
    execution = read(P / "EXECUTION_STATUS.json")
    assert execution["status"] == "BLOCKED_UNRESOLVED_DEVIATION"
    assert execution["implementation_ready"] is False
    assert execution["future_cluster_status"] == "NOT_RUN_NOT_AUTHORIZED"
    for field in ("api_call_count", "network_call_count", "question_selection_count", "empirical_question_cluster_count"):
        assert execution[field] == 0
    assert read(P / "FUTURE_CLUSTER_VERDICT.json")["status"] == "NOT_RUN_NOT_AUTHORIZED"
    for source, target in (
        ("PRE_PROTECTED_FILE_INVENTORY.json", "PRE_PROTECTED_FILE_INVENTORY.json"),
        ("POST_PROTECTED_FILE_INVENTORY.json", "ORIGINAL_POST_PROTECTED_FILE_INVENTORY.json"),
        ("PROTECTED_FILE_COMPARISON.json", "ORIGINAL_FAILED_PROTECTED_FILE_COMPARISON.json"),
        ("RESUME_POST_PROTECTED_FILE_INVENTORY.json", "POST_PROTECTED_FILE_INVENTORY.json"),
        ("CORRECTED_PROTECTED_FILE_COMPARISON.json", "PROTECTED_FILE_COMPARISON.json"),
    ):
        assert digest(E / source) == digest(P / target), "EVIDENCE_COPY_MISMATCH"
    manifest = {}
    for line in (P / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines():
        checksum, name = line.split("  ", 1)
        assert name not in manifest, "DUPLICATE_MANIFEST_NAME"
        manifest[name] = checksum
        assert digest(P / name) == checksum, "PAYLOAD_HASH_MISMATCH: " + name
    payload = {file.relative_to(P).as_posix(): file for file in P.rglob("*") if file.is_file()}
    assert set(payload) == set(manifest) | {"SHA256SUMS.txt"}
    required = {"README_START_HERE.md", "EXECUTION_STATUS.json", "IMPLEMENTATION_REPORT.md", "SOURCE_BINDING.json", "PRE_PROTECTED_FILE_INVENTORY.json", "POST_PROTECTED_FILE_INVENTORY.json", "PROTECTED_FILE_COMPARISON.json", "CHANGED_FILES.json", "GATE_ROUTING_MATRIX.json", "TEST_RESULTS.json", "TEST_RESULTS.txt", "ZERO_API_CALL_PROOF.json", "DRY_RUN_RECEIPT.json", "DEVIATIONS.json", "POWERSHELL_COMMAND_LOG.md", "SHA256SUMS.txt", "NEW_R001_IMPLEMENTATION.diff"}
    assert required <= payload.keys(), "MISSING_REQUIRED_PAYLOAD"
    implementation = ROOT / "implementation/natural_rgb_execution_reconciliation/r001"
    for source in implementation.rglob("*"):
        if source.is_file():
            copy = P / source.relative_to(ROOT)
            assert copy.is_file() and digest(copy) == digest(source), "IMPLEMENTATION_COPY_MISMATCH"
    helper = ROOT / "implementation/cp0_20/full_preflight/r001/package_return.py"
    spec = importlib.util.spec_from_file_location("accepted_deterministic_packager", helper)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.build_deterministic_zip(P, ARCHIVE)
    module.build_deterministic_zip(P, REPEAT)
    zip_sha = digest(ARCHIVE)
    assert digest(REPEAT) == zip_sha, "NONDETERMINISTIC_ZIP"
    verified = []
    with zipfile.ZipFile(ARCHIVE) as archive:
        assert archive.testzip() is None, "ZIP_CRC_FAILURE"
        names = archive.namelist()
        assert len(names) == len(set(names)) and set(names) == set(payload), "ZIP_MEMBERSHIP_FAILURE"
        for info in archive.infolist():
            relative = PurePosixPath(info.filename)
            assert not relative.is_absolute() and ".." not in relative.parts and "\\" not in info.filename
            assert info.date_time == (1980, 1, 1, 0, 0, 0) and info.create_system == 3
            assert info.external_attr >> 16 == 0o100644
            actual = hashlib.sha256(archive.read(info.filename)).hexdigest()
            assert actual == digest(payload[info.filename]), "ZIP_READBACK_FAILURE"
            verified.append({"path": info.filename, "sha256": actual, "byte_count": info.file_size})
    check_originals()
    guard = final_metadata_guard()
    if guard["status"] != "PASS":
        with (E / "FINAL_PROTECTED_DRIFT_REPORT.json").open("x", encoding="utf-8") as handle:
            json.dump(guard, handle, indent=2)
        raise SystemExit("STOP_ACTUAL_DRIFT: archive exists but is not released as verified")
    with sidecar.open("x", encoding="ascii", newline="\n") as handle:
        handle.write(zip_sha + "  " + ARCHIVE.name + "\n")
    report = {"status": "VERIFIED", "implementation_status": "BLOCKED_UNRESOLVED_DEVIATION", "archive": str(ARCHIVE), "sha256": zip_sha, "byte_count": ARCHIVE.stat().st_size, "deterministic_repeat_archive": str(REPEAT), "deterministic_two_builds_identical": True, "accepted_helper": str(helper), "accepted_helper_sha256": digest(helper), "entry_count": len(verified), "payload_manifest_verified": True, "original_evidence_preserved": True, "complete_implementation_copy_verified": True, "final_protected_metadata_guard": guard, "api_call_count": 0, "network_call_count": 0, "question_selection_count": 0, "empirical_question_cluster_count": 0, "entries": verified}
    with RECEIPT.open("x", encoding="utf-8", newline="\n") as handle:
        json.dump(report, handle, indent=2)
        handle.write("\n")
    assert sidecar.read_text().split()[0] == digest(ARCHIVE)
    print(json.dumps({"package_status": report["status"], "implementation_status": report["implementation_status"], "entry_count": len(verified), "deterministic": True, "final_protected_guard": guard["status"], "zip_sha256": zip_sha}))
