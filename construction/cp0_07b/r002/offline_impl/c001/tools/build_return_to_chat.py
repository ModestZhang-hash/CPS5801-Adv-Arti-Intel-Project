from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import zipfile
from pathlib import Path


STATUS = "CP0-07B_R002_OFFLINE_IMPLEMENTATION_PACKAGE_CONSTRUCTED_PENDING_CHAT_REVIEW"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def write_new(path: Path, data: bytes) -> None:
    if path.exists():
        raise FileExistsError(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def json_bytes(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False).encode("utf-8") + b"\n"


def copy_new(source: Path, destination: Path) -> None:
    if destination.exists():
        raise FileExistsError(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, destination)


def deterministic_zip(root: Path, output: Path) -> None:
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    files = sorted((path for path in root.rglob("*") if path.is_file()), key=lambda path: path.relative_to(root).as_posix())
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path in files:
            info = zipfile.ZipInfo(f"{root.name}/{path.relative_to(root).as_posix()}", (1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            with path.open("rb") as stream, archive.open(info, "w", force_zip64=True) as target:
                shutil.copyfileobj(stream, target, 1024 * 1024)
    with zipfile.ZipFile(output, "r") as archive:
        if archive.testzip() is not None:
            raise RuntimeError("Return-to-Chat ZIP CRC failure")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--c001", type=Path, required=True)
    parser.add_argument("--package-root", type=Path, required=True)
    parser.add_argument("--implementation-zip", type=Path, required=True)
    parser.add_argument("--return-root", type=Path, required=True)
    parser.add_argument("--return-zip", type=Path, required=True)
    args = parser.parse_args()
    if args.return_root.exists() or args.return_zip.exists():
        raise FileExistsError("Return-to-Chat output collision")
    args.return_root.mkdir(parents=True)
    implementation = json.loads((args.package_root / "IMPLEMENTATION_MANIFEST.json").read_text(encoding="utf-8"))
    deterministic = json.loads((args.c001 / "evidence/DETERMINISTIC_ZIP_EVIDENCE.json").read_text(encoding="utf-8"))
    final_status = {
        "acceptance_authorized": False, "construction_attempt": "c001", "downstream_authorized": False,
        "implementation_package_byte_count": args.implementation_zip.stat().st_size,
        "implementation_package_filename": args.implementation_zip.name, "implementation_package_sha256": sha256(args.implementation_zip),
        "no_real_passage_materialization": True, "no_real_passage_ids": True,
        "schema": "cp0-07b-r002-c001-final-technical-status-v1", "status": STATUS,
        "synthetic_test_result": "41/41 PASS in each of two fresh processes", "deterministic_build_result": "PASS",
        "chunker_implementation_id": implementation["chunker_implementation_id"], "chunking_policy_id": implementation["chunking_policy_id"],
        "sentence_segmenter_id": implementation["sentence_segmenter_id"],
    }
    write_new(args.return_root / "FINAL_TECHNICAL_STATUS.json", json_bytes(final_status))
    write_new(args.return_root / "README_START_HERE.md", (
        "# CP0-07B r002 c001 Return-to-Chat\n\n"
        f"Terminal technical status: `{STATUS}`.\n\n"
        "This compact review package contains evidence, source, and tests. The separate implementation ZIP and both external SHA-256 sidecars are delivery artifacts. Governing-Chat review remains mandatory; no acceptance, freeze, real passage materialization, or downstream operation is authorized.\n"
    ).encode("utf-8"))
    report = f"""# Technical execution report

The single append-only c001 attempt resolved the accepted a006 bundle by SHA-256, installed its 30-wheel closure offline into an isolated CPython 3.13.14 standard-GIL environment, verified the exact tokenizer snapshot and NLTK 3.9.4 English Punkt resources, and bound to the three accepted CP0-06 Layer-2 identities without opening a real canonical-document stream.

The frozen CP0-07A implementation passed 41 synthetic/negative tests in each of two fresh processes. All four authoritative synthetic outputs were byte-identical. The frozen implementation tree contains {deterministic['member_count']} files. Two deterministic implementation ZIP builds were byte-identical with SHA-256 `{deterministic['official_zip_sha256']}`.

Prohibited-operation audit: network=false; non-a006 acquisition=false; protected mutation=false; real corpus through materializer=false; real passage=false; real passage ID=false; embedding/model execution=false; index=false; retrieval=false; question selection=false; generator=false; evaluator=false; pilot output=false.

Warnings: NLTK 3.9.4 security qualification is retained for governing-Chat review. PyTorch is absent by design in this tokenizer-only, no-model runtime.
"""
    write_new(args.return_root / "TECHNICAL_EXECUTION_REPORT.md", report.encode("utf-8"))

    control_names = ["AUTHORIZATION_RECEIPT.json", "FROZEN_CONTRACT_RESOLUTION_V2.json", "PRE_PROTECTED_STATE_INVENTORY.json", "POST_PROTECTED_STATE_INVENTORY.json", "CONSTRUCTION_CHANGE_LOG.jsonl"]
    for name in control_names:
        copy_new(args.c001 / "control" / name, args.return_root / "control" / name)
    for source in sorted((args.c001 / "evidence").glob("*"), key=lambda path: path.name):
        if source.is_file():
            copy_new(source, args.return_root / "evidence" / source.name)
    for directory in ("src", "tests"):
        shutil.copytree(args.package_root / directory, args.return_root / "implementation" / directory, copy_function=shutil.copyfile)
    for name in ("IMPLEMENTATION_MANIFEST.json", "FINAL_CONSTRUCTION_VALIDATION.json"):
        copy_new(args.package_root / name, args.return_root / "implementation" / name)
    for name in ("SENTENCE_SEGMENTER_MANIFEST.json", "CHUNKER_IMPLEMENTATION_MANIFEST.json", "CHUNKING_POLICY_MANIFEST.json"):
        copy_new(args.package_root / "config" / name, args.return_root / "implementation/config" / name)

    files = sorted((path for path in args.return_root.rglob("*") if path.is_file()), key=lambda path: path.relative_to(args.return_root).as_posix())
    rows = [{"byte_count": path.stat().st_size, "relative_path": path.relative_to(args.return_root).as_posix(), "sha256": sha256(path)} for path in files]
    write_new(args.return_root / "RETURN_PACKAGE_MANIFEST.json", json_bytes({"entry_count": len(rows), "files": rows, "schema": "cp0-07b-r002-c001-return-package-manifest-v1"}))
    deterministic_zip(args.return_root, args.return_zip)
    return_hash = sha256(args.return_zip)
    sidecar = args.return_zip.with_name(args.return_zip.name + ".sha256")
    write_new(sidecar, f"{return_hash}  {args.return_zip.name}\n".encode("utf-8"))
    write_new(args.c001 / "FINAL_TECHNICAL_STATUS.json", json_bytes(final_status))
    delivery = {
        "implementation_package": str(args.implementation_zip), "implementation_package_byte_count": args.implementation_zip.stat().st_size,
        "implementation_package_sha256": sha256(args.implementation_zip), "implementation_sidecar": str(args.implementation_zip) + ".sha256",
        "return_to_chat_package": str(args.return_zip), "return_to_chat_package_byte_count": args.return_zip.stat().st_size,
        "return_to_chat_package_sha256": return_hash, "return_to_chat_sidecar": str(sidecar),
        "schema": "cp0-07b-r002-c001-return-delivery-v1", "status": STATUS,
    }
    write_new(args.c001 / "RETURN_TO_CHAT_DELIVERY.json", json_bytes(delivery))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
