from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from pathlib import Path


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical_bytes(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def write_new(path: Path, data: bytes) -> None:
    if path.exists():
        raise FileExistsError(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def inventory(root: Path) -> list[dict[str, object]]:
    files = sorted((path for path in root.rglob("*") if path.is_file()), key=lambda path: path.relative_to(root).as_posix())
    return [{"byte_count": path.stat().st_size, "relative_path": path.relative_to(root).as_posix(), "sha256": sha256(path)} for path in files]


def role(relative: str) -> str:
    first = relative.split("/", 1)[0]
    return {"src": "implementation-source", "tests": "synthetic-tests", "resources": "frozen-resource", "wheelhouse": "accepted-wheel", "schemas": "machine-schema", "docs": "documentation", "config": "frozen-configuration", "receipts": "validation-receipt", "locks": "dependency-lock", "scripts": "offline-entrypoint"}.get(first, "package-control")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--staging", type=Path, required=True)
    parser.add_argument("--final", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    args = parser.parse_args()
    if args.final.exists():
        raise FileExistsError(f"final package collision: {args.final}")

    excluded = {"PACKAGE_MANIFEST.json", "PACKAGE_MANIFEST.json.sha256", "SHA256SUMS.txt", "SHA256SUMS.txt.sha256"}
    payload_rows = [row for row in inventory(args.staging) if row["relative_path"] not in excluded]
    manifest = {"entry_count": len(payload_rows), "files": [{**row, "logical_role": role(str(row["relative_path"]))} for row in payload_rows], "schema": "cp0-07b-r002-c001-package-manifest-v1"}
    manifest_bytes = json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False).encode("utf-8") + b"\n"
    write_new(args.staging / "PACKAGE_MANIFEST.json", manifest_bytes)
    manifest_hash = hashlib.sha256(manifest_bytes).hexdigest()
    write_new(args.staging / "PACKAGE_MANIFEST.json.sha256", f"{manifest_hash}  PACKAGE_MANIFEST.json\n".encode("utf-8"))
    sum_rows = [row for row in inventory(args.staging) if row["relative_path"] not in {"SHA256SUMS.txt", "SHA256SUMS.txt.sha256"}]
    sums = "".join(f'{row["sha256"]}  {row["relative_path"]}\n' for row in sum_rows).encode("utf-8")
    write_new(args.staging / "SHA256SUMS.txt", sums)
    sums_hash = hashlib.sha256(sums).hexdigest()
    write_new(args.staging / "SHA256SUMS.txt.sha256", f"{sums_hash}  SHA256SUMS.txt\n".encode("utf-8"))

    staging_inventory = inventory(args.staging)
    tree_hash = hashlib.sha256(canonical_bytes(staging_inventory)).hexdigest()
    args.final.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(args.staging, args.final, copy_function=shutil.copyfile)
    final_inventory = inventory(args.final)
    if staging_inventory != final_inventory:
        raise RuntimeError("staging/final tree identity mismatch")
    evidence = {
        "file_count": len(final_inventory), "files": final_inventory, "implementation_tree_inventory_sha256": tree_hash,
        "package_manifest_sha256": manifest_hash, "schema": "cp0-07b-r002-c001-implementation-tree-freeze-v1",
        "sha256sums_sha256": sums_hash, "staging_final_byte_identity": "PASS", "status": "FROZEN_FOR_DETERMINISTIC_PACKAGING",
    }
    write_new(args.evidence, json.dumps(evidence, ensure_ascii=False, indent=2, sort_keys=True).encode("utf-8") + b"\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
