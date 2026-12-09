#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--project-root", required=True, type=Path)
    parser.add_argument("--base-package-root", required=True, type=Path)
    parser.add_argument("--patch-root", required=True, type=Path)
    parser.add_argument("--require-r003", action="store_true")
    args = parser.parse_args()

    project_root = args.project_root.resolve()
    base_root = args.base_package_root.resolve()
    patch_root = args.patch_root.resolve()

    required = load_json(patch_root / "config" / "base_r2_required_hashes.json")
    problems = []

    for rel, expected in required["critical_files"].items():
        path = base_root / rel
        if not path.is_file():
            problems.append({"path": rel, "reason": "MISSING"})
            continue
        actual_hash = sha256_file(path)
        actual_bytes = path.stat().st_size
        if actual_hash != expected["sha256"] or actual_bytes != expected["bytes"]:
            problems.append(
                {
                    "path": rel,
                    "reason": "HASH_OR_SIZE_MISMATCH",
                    "expected": expected,
                    "actual": {"sha256": actual_hash, "bytes": actual_bytes},
                }
            )

    output_parent = project_root / "execution" / "cp0_05b"
    preservation = {
        "r001_exists": (output_parent / "r001").is_dir(),
        "r002_exists": (output_parent / "r002").is_dir(),
        "r003_exists": (output_parent / "r003").exists(),
    }
    if not preservation["r001_exists"] or not preservation["r002_exists"]:
        problems.append({"reason": "R001_OR_R002_NOT_PRESERVED"})

    latest_config_path = None
    latest_pointer = output_parent / "control" / "LATEST_CONFIG.txt"
    if args.require_r003:
        if not latest_pointer.is_file():
            problems.append({"reason": "LATEST_CONFIG_MISSING"})
        else:
            latest_config_path = Path(
                latest_pointer.read_text(encoding="utf-8").strip()
            )
            if not latest_config_path.is_file():
                problems.append({"reason": "LATEST_CONFIG_TARGET_MISSING"})
            else:
                config = load_json(latest_config_path)
                if config.get("output_revision") != "r003":
                    problems.append(
                        {
                            "reason": "OUTPUT_REVISION_NOT_R003",
                            "observed": config.get("output_revision"),
                        }
                    )
                output_root = Path(config.get("output_root", ""))
                if output_root.exists():
                    problems.append({"reason": "R003_OUTPUT_ALREADY_EXISTS"})
                if output_root.name.lower() != "r003":
                    problems.append({"reason": "R003_PATH_NAME_MISMATCH"})

    report = {
        "status": "PASS" if not problems else "BLOCKED",
        "project_root": str(project_root),
        "base_package_root": str(base_root),
        "patch_root": str(patch_root),
        "base_critical_file_count": len(required["critical_files"]),
        "preservation": preservation,
        "latest_config_path": str(latest_config_path) if latest_config_path else None,
        "problems": problems,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if not problems else 2


if __name__ == "__main__":
    raise SystemExit(main())
