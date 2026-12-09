from __future__ import annotations

import argparse
import hashlib
import json
import zipfile
from pathlib import Path


EXPECTED_STATUS = "CP0-07B_R002_OFFLINE_IMPLEMENTATION_PACKAGE_CONSTRUCTED_PENDING_CHAT_REVIEW"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical_bytes(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def inventory(root: Path) -> list[dict[str, object]]:
    paths = sorted((path for path in root.rglob("*") if path.is_file()), key=lambda path: path.relative_to(root).as_posix())
    return [{"byte_count": path.stat().st_size, "relative_path": path.relative_to(root).as_posix(), "sha256": sha256(path)} for path in paths]


def parse_sidecar(path: Path) -> tuple[str, str]:
    line = path.read_text(encoding="utf-8").rstrip("\n")
    digest, filename = line.split("  ", 1)
    return digest, filename


def validate_zip(path: Path, source_root: Path) -> tuple[int, str]:
    with zipfile.ZipFile(path, "r") as archive:
        if archive.testzip() is not None:
            raise RuntimeError(f"CRC failure: {path}")
        infos = archive.infolist()
        names = [info.filename for info in infos]
        expected_names = [f"{source_root.name}/{row['relative_path']}" for row in inventory(source_root)]
        if names != expected_names:
            raise RuntimeError(f"ZIP member closure mismatch: {path}")
        for info, row in zip(infos, inventory(source_root), strict=True):
            if info.file_size != row["byte_count"] or hashlib.sha256(archive.read(info)).hexdigest() != row["sha256"]:
                raise RuntimeError(f"ZIP member byte mismatch: {info.filename}")
        return len(infos), sha256(path)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--c001", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    package_root = args.c001 / "package/CP0-07B_r002_Offline_Implementation_Package_c001"
    implementation_zip = args.c001 / "out/CP0-07B_r002_Offline_Implementation_Package_c001.zip"
    return_root = args.c001 / "return_to_chat/CP0-07B_r002_c001_Return_To_Chat"
    return_zip = args.c001 / "out/CP0-07B_r002_c001_Return_To_Chat.zip"

    frozen = json.loads((args.c001 / "evidence/IMPLEMENTATION_TREE_INVENTORY.json").read_text(encoding="utf-8"))
    current_inventory = inventory(package_root)
    current_tree_hash = hashlib.sha256(canonical_bytes(current_inventory)).hexdigest()
    if current_inventory != frozen["files"] or current_tree_hash != frozen["implementation_tree_inventory_sha256"]:
        raise RuntimeError("frozen implementation tree changed")
    implementation_members, implementation_hash = validate_zip(implementation_zip, package_root)
    side_hash, side_name = parse_sidecar(implementation_zip.with_name(implementation_zip.name + ".sha256"))
    if (side_hash, side_name) != (implementation_hash, implementation_zip.name):
        raise RuntimeError("implementation sidecar mismatch")
    build_1 = args.c001 / "builds/implementation_zip/build_1.zip"
    build_2 = args.c001 / "builds/implementation_zip/build_2.zip"
    if build_1.read_bytes() != build_2.read_bytes() or build_1.read_bytes() != implementation_zip.read_bytes():
        raise RuntimeError("two-build or official ZIP byte mismatch")

    manifest = json.loads((package_root / "PACKAGE_MANIFEST.json").read_text(encoding="utf-8"))
    for row in manifest["files"]:
        path = package_root / row["relative_path"]
        if path.stat().st_size != row["byte_count"] or sha256(path) != row["sha256"]:
            raise RuntimeError("package manifest mismatch")
    for line in (package_root / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines():
        digest, relative = line.split("  ", 1)
        if sha256(package_root / relative) != digest:
            raise RuntimeError("SHA256SUMS mismatch")

    return_members, return_hash = validate_zip(return_zip, return_root)
    return_side_hash, return_side_name = parse_sidecar(return_zip.with_name(return_zip.name + ".sha256"))
    if (return_side_hash, return_side_name) != (return_hash, return_zip.name):
        raise RuntimeError("Return-to-Chat sidecar mismatch")
    return_manifest = json.loads((return_root / "RETURN_PACKAGE_MANIFEST.json").read_text(encoding="utf-8"))
    for row in return_manifest["files"]:
        path = return_root / row["relative_path"]
        if path.stat().st_size != row["byte_count"] or sha256(path) != row["sha256"]:
            raise RuntimeError("Return-to-Chat manifest mismatch")

    status = json.loads((args.c001 / "FINAL_TECHNICAL_STATUS.json").read_text(encoding="utf-8"))
    if status["status"] != EXPECTED_STATUS:
        raise RuntimeError("terminal status mismatch")
    scope = json.loads((args.c001 / "evidence/SCOPE_AND_NON_ACTION_REPORT.json").read_text(encoding="utf-8"))
    if scope["status"] != "PASS" or any(scope["prohibited_operations"].values()):
        raise RuntimeError("scope/non-action assertion failure")
    preservation = json.loads((args.c001 / "evidence/PROTECTED_STATE_COMPARISON.json").read_text(encoding="utf-8"))
    if preservation["status"] != "PASS":
        raise RuntimeError("protected-state preservation failure")
    result = {
        "checks": {"frozen_tree_unchanged": True, "implementation_sidecar": True, "implementation_zip_closure": True, "package_manifest": True, "protected_state_preserved": True, "return_manifest": True, "return_sidecar": True, "return_zip_closure": True, "scope_non_action": True, "sha256sums": True, "terminal_status": True, "two_implementation_builds_byte_identical": True},
        "implementation_member_count": implementation_members, "implementation_zip_sha256": implementation_hash,
        "return_member_count": return_members, "return_zip_sha256": return_hash,
        "schema": "cp0-07b-r002-c001-final-independent-verification-v1", "status": "PASS",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(result, ensure_ascii=False, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
