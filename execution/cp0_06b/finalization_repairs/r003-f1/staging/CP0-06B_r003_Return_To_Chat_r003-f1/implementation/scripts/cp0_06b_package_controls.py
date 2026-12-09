from __future__ import annotations

import argparse
import hashlib
import json
import zipfile
from pathlib import Path
from typing import Any, Iterable


PACKAGE_CONTROL_NAMES = {
    "PACKAGE_MANIFEST.json",
    "PACKAGE_MANIFEST.json.sha256",
    "SHA256SUMS.txt",
    "SHA256SUMS.txt.sha256",
}
IMPLEMENTATION_TOP_LEVEL_FILES = {"CODEX_START_PROMPT.txt", "README_START_HERE.md"}
IMPLEMENTATION_DIRECTORIES = {"config", "docs", "fixtures", "schemas", "scripts", "tests"}


def sha256_file(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(block)
    return hasher.hexdigest()


def canonical_json_bytes(value: Any) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def included_files(root: Path) -> Iterable[Path]:
    for path in sorted(root.rglob("*"), key=lambda item: item.relative_to(root).as_posix()):
        if not path.is_file() or "__pycache__" in path.parts or path.suffix == ".pyc":
            continue
        yield path


def inventory(root: Path, paths: Iterable[Path]) -> list[dict[str, Any]]:
    return [
        {
            "bytes": path.stat().st_size,
            "path": path.relative_to(root).as_posix(),
            "sha256": sha256_file(path),
        }
        for path in paths
    ]


def write_sidecar(path: Path) -> str:
    digest = sha256_file(path)
    sidecar = path.parent / f"{path.name}.sha256"
    sidecar.write_text(f"{digest}  {path.name}\n", encoding="ascii", newline="\n")
    return digest


def read_sidecar(path: Path) -> str:
    parts = path.read_text(encoding="ascii").strip().split()
    if not parts or len(parts[0]) != 64:
        raise ValueError(f"invalid sidecar: {path}")
    return parts[0].lower()


def build_package_controls(root: Path) -> dict[str, Any]:
    root = root.resolve()
    implementation_paths = []
    for path in included_files(root):
        relative = path.relative_to(root)
        if relative.as_posix() == "IMPLEMENTATION_BUNDLE_MANIFEST.json":
            continue
        if relative.as_posix() in IMPLEMENTATION_TOP_LEVEL_FILES or relative.parts[0] in IMPLEMENTATION_DIRECTORIES:
            implementation_paths.append(path)
    implementation = {
        "bundle_schema": "cp0_06b_implementation_bundle_v3_a2",
        "files": inventory(root, implementation_paths),
    }
    implementation_path = root / "IMPLEMENTATION_BUNDLE_MANIFEST.json"
    implementation_path.write_bytes(canonical_json_bytes(implementation))

    substantive_paths = [
        path
        for path in included_files(root)
        if path.name not in PACKAGE_CONTROL_NAMES
    ]
    package_manifest = {
        "package_schema": "cp0_06b_handoff_package_v3_a2",
        "package_status": "IMPLEMENTATION_REMEDIATED_PENDING_CHAT_REVIEW",
        "files": inventory(root, substantive_paths),
    }
    package_manifest_path = root / "PACKAGE_MANIFEST.json"
    package_manifest_path.write_bytes(canonical_json_bytes(package_manifest))
    package_manifest_sha256 = write_sidecar(package_manifest_path)

    sums_paths = [
        path
        for path in included_files(root)
        if path.name not in {"SHA256SUMS.txt", "SHA256SUMS.txt.sha256"}
    ]
    sums = "".join(
        f"{sha256_file(path)}  {path.relative_to(root).as_posix()}\n" for path in sums_paths
    )
    sums_path = root / "SHA256SUMS.txt"
    sums_path.write_text(sums, encoding="ascii", newline="\n")
    sums_sha256 = write_sidecar(sums_path)
    return {
        "implementation_file_count": len(implementation["files"]),
        "package_file_count": len(package_manifest["files"]),
        "package_manifest_sha256": package_manifest_sha256,
        "sha256sums_entry_count": len(sums_paths),
        "sha256sums_sha256": sums_sha256,
    }


def _verify_manifest(root: Path, manifest_name: str) -> tuple[list[str], int]:
    manifest_path = root / manifest_name
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    failures = []
    seen = set()
    for entry in manifest["files"]:
        relative = entry["path"]
        if relative in seen:
            failures.append(f"duplicate:{relative}")
            continue
        seen.add(relative)
        path = root / relative
        if not path.is_file():
            failures.append(f"missing:{relative}")
        elif path.stat().st_size != entry["bytes"]:
            failures.append(f"bytes:{relative}")
        elif sha256_file(path) != entry["sha256"]:
            failures.append(f"sha256:{relative}")
    return failures, len(seen)


def verify_package_controls(root: Path) -> dict[str, Any]:
    root = root.resolve()
    implementation_failures, implementation_count = _verify_manifest(
        root, "IMPLEMENTATION_BUNDLE_MANIFEST.json"
    )
    package_failures, package_count = _verify_manifest(root, "PACKAGE_MANIFEST.json")
    package_sidecar_path = root / "PACKAGE_MANIFEST.json.sha256"
    sums_path = root / "SHA256SUMS.txt"
    sums_sidecar_path = root / "SHA256SUMS.txt.sha256"
    sidecar_failures = []
    if read_sidecar(package_sidecar_path) != sha256_file(root / "PACKAGE_MANIFEST.json"):
        sidecar_failures.append("PACKAGE_MANIFEST.json.sha256")
    if read_sidecar(sums_sidecar_path) != sha256_file(sums_path):
        sidecar_failures.append("SHA256SUMS.txt.sha256")
    sums_failures = []
    sum_count = 0
    for line in sums_path.read_text(encoding="ascii").splitlines():
        expected, relative = line.split("  ", 1)
        path = root / relative
        sum_count += 1
        if not path.is_file():
            sums_failures.append(f"missing:{relative}")
        elif sha256_file(path) != expected:
            sums_failures.append(f"sha256:{relative}")
    failures = implementation_failures + package_failures + sidecar_failures + sums_failures
    return {
        "status": "PASS" if not failures else "FAIL",
        "failures": failures,
        "implementation_manifest_file_count": implementation_count,
        "package_manifest_file_count": package_count,
        "sha256sums_entry_count": sum_count,
    }


def create_deterministic_zip(root: Path, destination: Path, archive_root_name: str) -> str:
    root = root.resolve()
    with zipfile.ZipFile(
        destination, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9
    ) as archive:
        for path in included_files(root):
            relative = path.relative_to(root).as_posix()
            info = zipfile.ZipInfo(f"{archive_root_name}/{relative}", (1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, path.read_bytes())
    return sha256_file(destination)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--package-root", required=True, type=Path)
    parser.add_argument("--zip-path", required=True, type=Path)
    parser.add_argument("--archive-root-name", required=True)
    args = parser.parse_args()
    controls = build_package_controls(args.package_root)
    verification = verify_package_controls(args.package_root)
    if verification["status"] != "PASS":
        raise SystemExit(json.dumps(verification, sort_keys=True))
    zip_sha256 = create_deterministic_zip(
        args.package_root, args.zip_path, args.archive_root_name
    )
    print(
        json.dumps(
            {"controls": controls, "verification": verification, "zip_sha256": zip_sha256},
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
