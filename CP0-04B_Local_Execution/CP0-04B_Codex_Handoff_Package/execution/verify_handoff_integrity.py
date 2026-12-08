#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import sys


def sha256_file(path: pathlib.Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--package-root", type=pathlib.Path, default=pathlib.Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    root = args.package_root.resolve()
    manifest_path = root / "PACKAGE_MANIFEST.json"
    if not manifest_path.exists():
        print(f"Missing package manifest: {manifest_path}", file=sys.stderr)
        return 2
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    failures = []
    checked = 0
    for item in manifest.get("files", []):
        rel = item["path"]
        path = root / rel
        if not path.is_file():
            failures.append({"path": rel, "error": "MISSING"})
            continue
        actual_size = path.stat().st_size
        actual_hash = sha256_file(path)
        checked += 1
        if actual_size != item["byte_size"]:
            failures.append({"path": rel, "error": "SIZE_MISMATCH", "expected": item["byte_size"], "actual": actual_size})
        if actual_hash != item["sha256"]:
            failures.append({"path": rel, "error": "HASH_MISMATCH", "expected": item["sha256"], "actual": actual_hash})
    status = "PASS" if not failures else "FAIL"
    result = {"status": status, "checked_files": checked, "failures": failures}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if status == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
