from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import stat
import zipfile
from pathlib import Path, PurePosixPath


EXPECTED_SHA256 = "e94a696253289a6d6c32b0b768876b76982709d1a203da9aa99333e21cbee8c4"
EXPECTED_BYTES = 37429724
EXPECTED_TOP = "CP0-07B_r002_Offline_Implementation_Package_c001"
EXPECTED_IDS = {
    "sentence_segmenter_id": "sbd-402e68ccb3f4f74f8206e26f12ab1ed68e12683f245ceb8a558fd48820ef093d",
    "chunker_implementation_id": "chki-a8f0db926f1323cfeace9f0d66afb3ebeff29100ca12fc4b4e6fd0cd9755360e",
    "chunking_policy_id": "chk-8a27143d59d1d3e0c31f5be6a2a1eb9a9ef450062514a8db2bb8d5fcb6467cb0",
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def safe(info: zipfile.ZipInfo) -> bool:
    pure = PurePosixPath(info.filename)
    mode = info.external_attr >> 16
    return bool(info.filename) and not info.filename.startswith(("/", "\\")) and not (len(info.filename) >= 2 and info.filename[1] == ":") and ".." not in pure.parts and not stat.S_ISLNK(mode)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--zip", type=Path, required=True)
    parser.add_argument("--extract-root", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    args = parser.parse_args()
    if args.extract_root.exists() or args.evidence.exists():
        raise FileExistsError("append-only c001 extraction collision")
    if args.zip.stat().st_size != EXPECTED_BYTES or sha256(args.zip) != EXPECTED_SHA256:
        raise RuntimeError("BLOCKED_C001_IDENTITY_MISMATCH")
    with zipfile.ZipFile(args.zip, "r") as archive:
        infos = archive.infolist()
        names = [info.filename for info in infos]
        if len(names) != len(set(names)) or not all(safe(info) for info in infos) or archive.testzip() is not None:
            raise RuntimeError("BLOCKED_C001_IDENTITY_MISMATCH")
        if names != sorted(names) or {PurePosixPath(name).parts[0] for name in names} != {EXPECTED_TOP}:
            raise RuntimeError("BLOCKED_C001_IDENTITY_MISMATCH")
        args.extract_root.parent.mkdir(parents=True, exist_ok=True)
        archive.extractall(args.extract_root)
    core = args.extract_root / EXPECTED_TOP
    manifest = json.loads((core / "PACKAGE_MANIFEST.json").read_text(encoding="utf-8"))
    for row in manifest["files"]:
        path = core / row["relative_path"]
        if not path.is_file() or path.stat().st_size != row["byte_count"] or sha256(path) != row["sha256"]:
            raise RuntimeError("BLOCKED_C001_IDENTITY_MISMATCH")
    for line in (core / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines():
        digest, relative = line.split("  ", 1)
        if sha256(core / relative) != digest:
            raise RuntimeError("BLOCKED_C001_IDENTITY_MISMATCH")
    implementation = json.loads((core / "IMPLEMENTATION_MANIFEST.json").read_text(encoding="utf-8"))
    if any(implementation[key] != value for key, value in EXPECTED_IDS.items()):
        raise RuntimeError("BLOCKED_C001_IDENTITY_MISMATCH")
    registry = json.loads((core / "RESOURCE_AND_INPUT_REGISTRY.json").read_text(encoding="utf-8"))
    if registry["tokenizer"]["snapshot_inventory_sha256"] != "cf3abb6d95e365c99057ba323409d5cceb544bdf41b083ec33b6b21d96dd2e17":
        raise RuntimeError("BLOCKED_TOKENIZER_IDENTITY_MISMATCH")
    if registry["nltk"]["punkt_english_resource_inventory_sha256"] != "43c58bb8fc5281b26a956517d528ea0b3f4f114b7c58680dc6c47280244f0ffa":
        raise RuntimeError("BLOCKED_PUNKT_RESOURCE_IDENTITY_MISMATCH")
    result = {
        "accepted_zip_byte_count": EXPECTED_BYTES, "accepted_zip_sha256": EXPECTED_SHA256,
        "chunker_implementation_id": implementation["chunker_implementation_id"], "chunking_policy_id": implementation["chunking_policy_id"],
        "extracted_core": str(core), "member_count": len(names), "package_manifest_verification": "PASS",
        "punkt_resource_inventory_sha256": registry["nltk"]["punkt_english_resource_inventory_sha256"],
        "schema": "cp0-07b-r002-m001-c001-verification-v1", "sentence_segmenter_id": implementation["sentence_segmenter_id"],
        "sha256sums_verification": "PASS", "status": "PASS", "tokenizer_snapshot_inventory_sha256": registry["tokenizer"]["snapshot_inventory_sha256"],
        "zip_crc_verification": "PASS",
    }
    args.evidence.parent.mkdir(parents=True, exist_ok=True)
    args.evidence.write_text(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
