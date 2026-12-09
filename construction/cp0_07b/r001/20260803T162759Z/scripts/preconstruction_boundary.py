from __future__ import annotations

import hashlib
import importlib.metadata
import importlib.util
import json
import os
import platform
import struct
import sys
import sysconfig
from datetime import datetime, timezone
from pathlib import Path


PROJECT_ROOT = Path(r"D:\WKU_CIS\Advanced Artificial Intelligence")
STAGING_ROOT = PROJECT_ROOT / "construction" / "cp0_07b" / "r001" / "20260803T162759Z"
AUDIT_ROOT = PROJECT_ROOT / "audit" / "cp0_07b" / "r001_package_construction" / "20260803T162759Z"
FINAL_BASE = "CP0-07B_Codex_Handoff_and_Implementation_Package_20260804_r001"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def metadata_inventory(path: Path) -> dict[str, object]:
    digest = hashlib.sha256()
    count = 0
    total_bytes = 0
    if not path.exists():
        return {"exists": False, "file_count": 0, "total_bytes": 0, "metadata_sha256": None}
    for root, directories, filenames in os.walk(path):
        directories.sort()
        filenames.sort()
        root_path = Path(root)
        for filename in filenames:
            candidate = root_path / filename
            stat = candidate.stat()
            relative = candidate.relative_to(path).as_posix()
            line = f"{relative}|{stat.st_size}|{stat.st_mtime_ns}\n".encode("utf-8")
            digest.update(line)
            count += 1
            total_bytes += stat.st_size
    return {
        "exists": True,
        "file_count": count,
        "total_bytes": total_bytes,
        "metadata_sha256": digest.hexdigest(),
    }


def sanitize_path(value: str) -> str:
    profile = str(Path.home())
    return value.replace(profile, "%USERPROFILE%")


def main() -> int:
    if not PROJECT_ROOT.is_dir():
        raise SystemExit("BLOCKED_PROJECT_ROOT_NOT_FOUND")
    outputs = {
        "final_root": PROJECT_ROOT / FINAL_BASE,
        "zip": PROJECT_ROOT / f"{FINAL_BASE}.zip",
        "sidecar": PROJECT_ROOT / f"{FINAL_BASE}.zip.sha256",
        "return_to_chat": PROJECT_ROOT / f"{FINAL_BASE}.RETURN_TO_CHAT.txt",
    }
    collisions = [name for name, path in outputs.items() if path.exists()]
    if collisions:
        raise SystemExit("BLOCKED_R001_OUTPUT_NAMESPACE_COLLISION:" + ",".join(collisions))

    python_executable = Path(sys.executable)
    gil_disabled = bool(sysconfig.get_config_var("Py_GIL_DISABLED") or 0)
    interpreter = {
        "source_executable_path": sanitize_path(str(python_executable)),
        "source_executable_sha256": sha256_file(python_executable),
        "python_version": platform.python_version(),
        "implementation": platform.python_implementation(),
        "architecture": platform.machine(),
        "pointer_size_bits": struct.calcsize("P") * 8,
        "standard_gil": not gil_disabled,
        "gil_disabled": gil_disabled,
        "base_executable": sanitize_path(str(getattr(sys, "_base_executable", sys.executable))),
        "venv_module_available": importlib.util.find_spec("venv") is not None,
        "pip_version": importlib.metadata.version("pip"),
    }
    compliant = (
        interpreter["implementation"] == "CPython"
        and platform.python_version_tuple()[:2] == ("3", "13")
        and interpreter["pointer_size_bits"] == 64
        and interpreter["standard_gil"]
        and interpreter["venv_module_available"]
    )
    if not compliant:
        raise SystemExit("BLOCKED_COMPATIBLE_CPYTHON_313_NOT_FOUND")

    accepted_package_zip = PROJECT_ROOT / "CP0-06B_Codex_Handoff_and_Implementation_Package_20260802_r3_a2.zip"
    accepted_return_zip = (
        PROJECT_ROOT
        / "execution"
        / "cp0_06b"
        / "finalization_repairs"
        / "r003-f1"
        / "CP0-06B_r003_Return_To_Chat_r003-f1.zip"
    )
    record = {
        "schema": "cp0-07b-r001-preconstruction-boundary-v1",
        "captured_utc": utc_now(),
        "project_root_exists": True,
        "final_namespace_new": True,
        "staging_root": str(STAGING_ROOT),
        "audit_root": str(AUDIT_ROOT),
        "interpreter": interpreter,
        "protected_state": {
            "r003": metadata_inventory(PROJECT_ROOT / "execution" / "cp0_06b" / "r003"),
            "r003_f1": metadata_inventory(PROJECT_ROOT / "execution" / "cp0_06b" / "finalization_repairs" / "r003-f1"),
            "r004_exists": (PROJECT_ROOT / "execution" / "cp0_06b" / "r004").exists(),
            "accepted_package_zip": {
                "path": str(accepted_package_zip),
                "exists": accepted_package_zip.is_file(),
                "sha256": sha256_file(accepted_package_zip) if accepted_package_zip.is_file() else None,
                "expected_sha256": "e6c74b9be559c50c11c72ca71788559859fb95fbcd1c5f6e499bc3a40ac7b5ed",
            },
            "accepted_return_zip": {
                "path": str(accepted_return_zip),
                "exists": accepted_return_zip.is_file(),
                "sha256": sha256_file(accepted_return_zip) if accepted_return_zip.is_file() else None,
                "expected_sha256": "8418cc39fdb8257c31e22fd60577292804b8ca95bfc8b9f595d1b46ced39c162",
            },
        },
        "real_corpus_files_opened": False,
        "formal_materialization_authorized": False,
    }
    output = AUDIT_ROOT / "control" / "PRECONSTRUCTION_BOUNDARY.json"
    output.write_text(json.dumps(record, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(record, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
