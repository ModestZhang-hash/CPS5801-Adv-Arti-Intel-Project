"""Deterministically archive and independently read back the r001-f1 payload."""
from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path, PurePosixPath
import sys
import zipfile

ROOT = Path(r"D:\WKU_CIS\Advanced Artificial Intelligence")
E = ROOT / "execution/natural_rgb_execution_reconciliation/r001-f1"
O = ROOT / "output/natural_rgb_execution_reconciliation/r001-f1"
P = O / "return_payload"
FINAL = O / "Natural_Only_RGB_Targeted_Remediation_r001-f1_Return_To_Chat.zip"
REPEAT = O / "Natural_Only_RGB_Targeted_Remediation_r001-f1_Reproducibility_Check.zip"
SIDECAR = Path(str(FINAL) + ".sha256")
REPORT = O / "RETURN_PACKAGE_VERIFICATION.json"
HELPER = ROOT / "implementation/cp0_20/full_preflight/r001/package_return.py"


def digest(path: Path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def read(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def verify_targeted():
    binding = read(E / "TARGETED_SOURCE_BINDING.json")
    differences = []
    for record in binding["files"]:
        path = Path(record["path"])
        if not path.is_file() or path.stat().st_size != record["byte_count"] or digest(path) != record["sha256"]:
            differences.append(str(path))
    return {"status":"PASS" if not differences else "BLOCKED_FROZEN_IDENTITY_MISMATCH","record_count":binding["file_count"],"difference_count":len(differences),"differences":differences}


if __name__ == "__main__":
    for path in (FINAL, REPEAT, SIDECAR, REPORT):
        if path.exists():
            raise SystemExit("APPEND_ONLY_COLLISION: " + str(path))
    targeted_before = verify_targeted()
    if targeted_before["status"] != "PASS":
        raise SystemExit("BLOCKED_FROZEN_IDENTITY_MISMATCH")
    execution = read(P / "EXECUTION_STATUS.json")
    if execution["status"] != "PASS_IMPLEMENTATION_READY_FOR_CHAT_REVIEW" or not execution["implementation_ready"]:
        raise SystemExit("INVALID_TERMINAL_STATUS")
    if execution["parent_status_preserved"] != "BLOCKED_UNRESOLVED_DEVIATION" or execution["future_cluster_status"] != "NOT_RUN_NOT_AUTHORIZED":
        raise SystemExit("LINEAGE_OR_VERDICT_MISMATCH")
    for count in ("api_call_count","network_call_count","provider_call_count","question_selection_count","empirical_question_cluster_count"):
        if execution[count] != 0:
            raise SystemExit("NONZERO_EXECUTION_COUNT")
    required = {"README_START_HERE.md","LINEAGE.json","EXECUTION_STATUS.json","REMEDIATION_REPORT.md","TARGETED_SOURCE_BINDING.json","TARGETED_PROTECTED_COMPARISON.json","PILOT_MATERIALITY_REGISTER.json","DEVIATION_DISPOSITION.json","CP018_SCHEMA_VALIDATION.json","FROZEN_BUILDER_BINDING.json","REQUEST_INTEGRITY_VALIDATION.json","TEST_RESULTS.json","TEST_RESULTS.txt","ZERO_API_CALL_PROOF.json","DRY_RUN_RECEIPT.json","FUTURE_CLUSTER_VERDICT.json","CHANGED_FILES.json","POWERSHELL_COMMAND_LOG.md","SHA256SUMS.txt","PARENT_TO_DERIVED.diff"}
    payload = {path.relative_to(P).as_posix():path for path in P.rglob("*") if path.is_file()}
    if not required <= payload.keys():
        raise SystemExit("MISSING_REQUIRED_PAYLOAD_FILES")
    manifest = {}
    for line in (P / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines():
        checksum, name = line.split("  ", 1)
        if name in manifest:
            raise SystemExit("DUPLICATE_MANIFEST_ENTRY")
        manifest[name] = checksum
        if name not in payload or digest(payload[name]) != checksum:
            raise SystemExit("PAYLOAD_MANIFEST_MISMATCH: " + name)
    if set(payload) != set(manifest) | {"SHA256SUMS.txt"}:
        raise SystemExit("PAYLOAD_MANIFEST_MEMBERSHIP_MISMATCH")
    source = ROOT / "implementation/natural_rgb_execution_reconciliation/r001-f1"
    for path in source.rglob("*"):
        if path.is_file():
            copy = P / path.relative_to(ROOT)
            if not copy.is_file() or digest(copy) != digest(path):
                raise SystemExit("IMPLEMENTATION_COPY_MISMATCH")
    binding = read(E / "TARGETED_SOURCE_BINDING.json")
    helper_record = next(record for record in binding["files"] if Path(record["path"]) == HELPER)
    if digest(HELPER) != helper_record["sha256"]:
        raise SystemExit("PACKAGER_BINDING_MISMATCH")
    spec = importlib.util.spec_from_file_location("accepted_r001_deterministic_packager", HELPER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.build_deterministic_zip(P, FINAL)
    module.build_deterministic_zip(P, REPEAT)
    final_hash = digest(FINAL)
    if digest(REPEAT) != final_hash:
        raise SystemExit("NONDETERMINISTIC_ARCHIVE")
    entries = []
    with zipfile.ZipFile(FINAL) as archive:
        if archive.testzip() is not None:
            raise SystemExit("ARCHIVE_CRC_FAILURE")
        infos = archive.infolist()
        if len(infos) != len(payload) or len({info.filename for info in infos}) != len(infos):
            raise SystemExit("ARCHIVE_ENTRY_COUNT_OR_DUPLICATE_FAILURE")
        for info in infos:
            name = info.filename
            parts = PurePosixPath(name)
            if parts.is_absolute() or ".." in parts.parts or "\\" in name or ":" in parts.parts[0]:
                raise SystemExit("UNSAFE_ARCHIVE_NAME")
            if name not in payload or info.date_time != (1980,1,1,0,0,0) or info.create_system != 3 or info.external_attr >> 16 != 0o100644:
                raise SystemExit("ARCHIVE_METADATA_OR_MEMBERSHIP_FAILURE")
            content = archive.read(name)
            checksum = hashlib.sha256(content).hexdigest()
            if checksum != digest(payload[name]):
                raise SystemExit("ARCHIVE_READBACK_MISMATCH")
            entries.append({"path":name,"byte_count":len(content),"sha256":checksum})
    targeted_after = verify_targeted()
    if targeted_after["status"] != "PASS":
        raise SystemExit("BLOCKED_FROZEN_IDENTITY_MISMATCH")
    with SIDECAR.open("x", encoding="ascii", newline="\n") as handle:
        handle.write(final_hash + "  " + FINAL.name + "\n")
    report = {"status":"VERIFIED","terminal_status":execution["status"],"parent_status_preserved":execution["parent_status_preserved"],"zip_path":str(FINAL),"zip_size":FINAL.stat().st_size,"zip_sha256":final_hash,"entry_count":len(entries),"deterministic_repeat_path":str(REPEAT),"deterministic_repeat_identical":True,"payload_manifest_verified":True,"entry_readback_verified":True,"complete_derived_implementation_verified":True,"packager_path":str(HELPER),"packager_sha256":helper_record["sha256"],"targeted_protected_before":targeted_before,"targeted_protected_after":targeted_after,"api_call_count":0,"network_call_count":0,"provider_call_count":0,"question_selection_count":0,"empirical_question_cluster_count":0,"entries":entries}
    with REPORT.open("x", encoding="utf-8", newline="\n") as handle:
        json.dump(report, handle, indent=2)
        handle.write("\n")
    if SIDECAR.read_text(encoding="ascii").split()[0] != digest(FINAL):
        raise SystemExit("SIDECAR_READBACK_MISMATCH")
    print(json.dumps({"package_status":"VERIFIED","terminal_status":execution["status"],"entries":len(entries),"deterministic":True,"targeted_protected":"PASS","zip_sha256":final_hash}))
