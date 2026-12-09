from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import stat
import zipfile
from pathlib import Path, PurePosixPath


EXPECTED_BUNDLE_SHA256 = "904e2fc28d4d05207cf7fd7788a0074bdb3b8d6bfc7f54d99c2b8b5cbfbc0a54"
EXPECTED_BUNDLE_BYTES = 42922888
EXPECTED_TOP = "CP0-07B_r002_External_Acquisition_Bundle_20260804_a001"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def safe_member(info: zipfile.ZipInfo) -> bool:
    name = info.filename
    pure = PurePosixPath(name)
    mode = info.external_attr >> 16
    return (
        bool(name)
        and not name.startswith(("/", "\\"))
        and not (len(name) >= 2 and name[1] == ":")
        and ".." not in pure.parts
        and not stat.S_ISLNK(mode)
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--destination", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    args = parser.parse_args()
    if args.destination.exists() or args.evidence.exists():
        raise FileExistsError("append-only extraction/evidence collision")
    actual_bytes = args.bundle.stat().st_size
    actual_sha = sha256(args.bundle)
    if actual_bytes != EXPECTED_BUNDLE_BYTES or actual_sha != EXPECTED_BUNDLE_SHA256:
        raise RuntimeError("BLOCKED_ACCEPTED_A006_BUNDLE_NOT_FOUND")

    with zipfile.ZipFile(args.bundle, "r") as archive:
        infos = archive.infolist()
        names = [info.filename for info in infos]
        if len(names) != len(set(names)) or not all(safe_member(info) for info in infos):
            raise RuntimeError("unsafe or duplicate a006 ZIP member")
        tops = {PurePosixPath(name).parts[0] for name in names}
        if tops != {EXPECTED_TOP}:
            raise RuntimeError(f"unexpected a006 top-level roots: {sorted(tops)}")
        if archive.testzip() is not None:
            raise RuntimeError("a006 ZIP CRC failure")
        wheel_names = sorted(name for name in names if "/wheelhouse/" in name and name.endswith(".whl"))
        sdist_names = sorted(name for name in names if name.endswith((".tar.gz", ".tar.bz2", ".zip")) and "/pypi_metadata/" not in name and not name.endswith("punkt_tab.zip"))
        if len(wheel_names) != 30 or sdist_names:
            raise RuntimeError("wheel/sdist count mismatch")
        args.destination.parent.mkdir(parents=True, exist_ok=True)
        archive.extractall(args.destination)

    extracted_root = args.destination / EXPECTED_TOP
    manifest = json.loads((extracted_root / "ACQUISITION_MANIFEST.json").read_text(encoding="utf-8"))
    mismatches = []
    for item in manifest["file_inventory"]:
        path = extracted_root / item["relative_path"]
        if not path.is_file() or path.stat().st_size != item["byte_count"] or sha256(path) != item["sha256"]:
            mismatches.append(item["relative_path"])
    validation = json.loads((extracted_root / "FINAL_ACQUISITION_VALIDATION.json").read_text(encoding="utf-8"))
    if mismatches or validation.get("overall") != "PASS":
        raise RuntimeError(f"a006 manifest validation failure: {mismatches}")

    result = {
        "accepted_bundle_byte_count": actual_bytes,
        "accepted_bundle_sha256": actual_sha,
        "dependency_closure_status": "PASS",
        "extracted_root": str(extracted_root),
        "legacy_internal_label_preserved": True,
        "manifest_entry_count": len(manifest["file_inventory"]),
        "manifest_reconciliation": "PASS",
        "schema": "cp0-07b-r002-c001-a006-input-resolution-v1",
        "sdist_count": 0,
        "status": "PASS",
        "wheel_count": len(wheel_names),
        "zip_crc_validation": "PASS",
    }
    args.evidence.parent.mkdir(parents=True, exist_ok=True)
    args.evidence.write_text(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
