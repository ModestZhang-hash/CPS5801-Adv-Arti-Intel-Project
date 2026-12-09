import hashlib
import platform
import shutil
import sys
import zipfile
import zlib
from pathlib import Path, PurePosixPath

from implementation.canonical_io import canonical_json_bytes, sha256_file, write_new_bytes


EXCLUDED_PARTS = frozenset({"builds", "out"})
EXCLUDED_NAMES = frozenset({"DETERMINISTIC_ZIP_BUILD_REPORT.json", "DETERMINISTIC_ZIP_BUILD_REPORT.json.sha256"})


def validate_entry_names(names) -> None:
    seen = set()
    for name in names:
        if not isinstance(name, str) or not name or "\\" in name or name.startswith("/") or ":" in name:
            raise ValueError(f"UNSAFE_ZIP_ENTRY:{name}")
        parts = PurePosixPath(name).parts
        if any(part in {"", ".", ".."} for part in parts):
            raise ValueError(f"UNSAFE_ZIP_ENTRY:{name}")
        if name in seen:
            raise ValueError(f"DUPLICATE_ZIP_ENTRY:{name}")
        seen.add(name)


def build_staging_manifest(staging_root: Path) -> dict:
    root = staging_root.resolve(strict=True)
    files = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        resolved = path.resolve()
        if root not in resolved.parents:
            raise ValueError(f"STAGING_PATH_ESCAPE:{resolved}")
        relative = resolved.relative_to(root).as_posix()
        parts = PurePosixPath(relative).parts
        if any(part in EXCLUDED_PARTS for part in parts) or path.name in EXCLUDED_NAMES:
            continue
        files.append({"byte_count": resolved.stat().st_size, "path": relative, "sha256": sha256_file(resolved)})
    files.sort(key=lambda item: item["path"])
    validate_entry_names([item["path"] for item in files])
    return {"file_count": len(files), "files": files, "schema": "cp0_20_r002_package_manifest_v1"}


def build_zip(staging_root: Path, destination: Path, root_name: str) -> str:
    validate_entry_names([root_name])
    if "/" in root_name:
        raise ValueError("ROOT_NAME_MUST_BE_SINGLE_COMPONENT")
    root = staging_root.resolve(strict=True)
    manifest = build_staging_manifest(root)
    entry_names = [f"{root_name}/{item['path']}" for item in manifest["files"]]
    validate_entry_names(entry_names)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(destination, mode="x", compression=zipfile.ZIP_DEFLATED, compresslevel=9, strict_timestamps=True) as archive:
        for item, entry_name in zip(manifest["files"], entry_names, strict=True):
            info = zipfile.ZipInfo(entry_name, date_time=(2000, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            info.flag_bits |= 0x800
            archive.writestr(info, (root / item["path"]).read_bytes(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    return sha256_file(destination)


def validate_zip(zip_path: Path, manifest: dict) -> list[str]:
    errors = []
    with zipfile.ZipFile(zip_path, mode="r") as archive:
        infos = archive.infolist()
        names = [info.filename for info in infos]
        try:
            validate_entry_names(names)
        except ValueError as error:
            errors.append(str(error))
        if names != sorted(names):
            errors.append("ENTRY_ORDER_NOT_ORDINAL")
        roots = {name.split("/", 1)[0] for name in names}
        if len(roots) != 1:
            errors.append("ROOT_COMPONENT_COUNT_INVALID")
            return errors
        root_name = next(iter(roots))
        expected = {f"{root_name}/{item['path']}": item for item in manifest["files"]}
        if set(names) != set(expected):
            errors.append("MANIFEST_ENTRY_SET_MISMATCH")
        for info in infos:
            if info.date_time != (2000, 1, 1, 0, 0, 0):
                errors.append(f"TIMESTAMP_MISMATCH:{info.filename}")
            if info.filename not in expected:
                continue
            data = archive.read(info.filename)
            item = expected[info.filename]
            if len(data) != item["byte_count"]:
                errors.append(f"SIZE_MISMATCH:{info.filename}")
            if hashlib.sha256(data).hexdigest() != item["sha256"]:
                errors.append(f"HASH_MISMATCH:{info.filename}")
    return errors


def build_three_and_prove(staging_root: Path, builds_dir: Path, final_zip: Path, root_name: str, proof_path: Path | None = None) -> dict:
    builds_dir.mkdir(parents=True, exist_ok=False)
    hashes = []
    build_paths = []
    for number in range(1, 4):
        build_path = builds_dir / f"build_{number}.zip"
        hashes.append(build_zip(staging_root, build_path, root_name))
        build_paths.append(str(build_path))
    if len(set(hashes)) != 1:
        raise RuntimeError("DETERMINISTIC_ZIP_HASH_MISMATCH")
    final_zip.parent.mkdir(parents=True, exist_ok=True)
    with (builds_dir / "build_3.zip").open("rb") as source, final_zip.open("xb") as destination:
        shutil.copyfileobj(source, destination)
    final_hash = sha256_file(final_zip)
    if final_hash != hashes[2]:
        raise RuntimeError("FINAL_ZIP_COPY_HASH_MISMATCH")
    manifest = build_staging_manifest(staging_root)
    errors = validate_zip(final_zip, manifest)
    if errors:
        raise RuntimeError("FINAL_ZIP_VALIDATION_FAILED:" + ";".join(errors))
    proof = {
        "build_paths": build_paths,
        "build_sha256": hashes,
        "byte_identical": True,
        "compression": "ZIP_DEFLATED level 9",
        "final_path": str(final_zip),
        "final_sha256": final_hash,
        "fixed_timestamp": "2000-01-01T00:00:00",
        "python": platform.python_version(),
        "schema": "cp0_20_r002_deterministic_zip_build_report_v1",
        "zlib": zlib.ZLIB_VERSION,
    }
    proof_path = proof_path or final_zip.parent / "DETERMINISTIC_ZIP_BUILD_REPORT.json"
    proof_bytes = canonical_json_bytes(proof)
    write_new_bytes(proof_path, proof_bytes, final_zip.parent)
    write_new_bytes(Path(str(proof_path) + ".sha256"), (hashlib.sha256(proof_bytes).hexdigest() + "  " + proof_path.name + "\n").encode("utf-8"), final_zip.parent)
    write_new_bytes(Path(str(final_zip) + ".sha256"), (final_hash + "  " + final_zip.name + "\n").encode("utf-8"), final_zip.parent)
    return proof

