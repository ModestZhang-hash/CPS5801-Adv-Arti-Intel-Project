from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import zipfile
from pathlib import Path, PurePosixPath


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def build(source: Path, destination: Path) -> None:
    if destination.exists():
        raise FileExistsError(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    files = sorted((path for path in source.rglob("*") if path.is_file()), key=lambda path: path.relative_to(source).as_posix())
    with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9, strict_timestamps=True) as archive:
        for path in files:
            arcname = f"{source.name}/{path.relative_to(source).as_posix()}"
            info = zipfile.ZipInfo(arcname, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = (0o100644 << 16)
            info.flag_bits |= 0x800
            with path.open("rb") as stream, archive.open(info, "w", force_zip64=True) as target:
                shutil.copyfileobj(stream, target, 1024 * 1024)


def validate(path: Path, top: str) -> dict[str, object]:
    with zipfile.ZipFile(path, "r") as archive:
        infos = archive.infolist()
        names = [info.filename for info in infos]
        if archive.testzip() is not None or len(names) != len(set(names)):
            raise RuntimeError("ZIP CRC or duplicate-member failure")
        if any(info.is_dir() for info in infos):
            raise RuntimeError("explicit directory member present")
        if {PurePosixPath(name).parts[0] for name in names} != {top}:
            raise RuntimeError("incorrect top-level root")
        if names != sorted(names):
            raise RuntimeError("member order is not ordinal")
        return {"member_count": len(infos), "member_names": names, "crc_sequence": [info.CRC for info in infos]}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--build-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists() or args.evidence.exists():
        raise FileExistsError("append-only deterministic output collision")
    first = args.build_root / "build_1.zip"
    second = args.build_root / "build_2.zip"
    build(args.source, first)
    build(args.source, second)
    first_hash, second_hash = sha256(first), sha256(second)
    first_validation, second_validation = validate(first, args.source.name), validate(second, args.source.name)
    equal = first.read_bytes() == second.read_bytes()
    if not equal or first_hash != second_hash or first_validation != second_validation:
        raise RuntimeError("deterministic ZIP mismatch")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(first, args.output)
    official_hash = sha256(args.output)
    sidecar = args.output.with_name(args.output.name + ".sha256")
    sidecar.write_text(f"{official_hash}  {args.output.name}\n", encoding="utf-8", newline="\n")
    evidence = {
        "build_1_sha256": first_hash, "build_2_sha256": second_hash, "build_count": 2,
        "builds_byte_identical": equal, "crc_sequences_identical": True, "deterministic_compression": "DEFLATE level 9",
        "fixed_member_mode": "0644", "fixed_member_timestamp": "1980-01-01T00:00:00", "member_count": first_validation["member_count"],
        "member_names_identical": True, "official_zip_byte_count": args.output.stat().st_size, "official_zip_sha256": official_hash,
        "one_top_level_root": True, "schema": "cp0-07b-r002-c001-deterministic-zip-evidence-v1", "status": "PASS",
    }
    args.evidence.parent.mkdir(parents=True, exist_ok=True)
    args.evidence.write_text(json.dumps(evidence, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
