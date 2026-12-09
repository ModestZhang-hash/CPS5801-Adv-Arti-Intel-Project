from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


PROJECT = Path(r"D:\WKU_CIS\Advanced Artificial Intelligence")
A7B = Path(r"D:\A7B")
ATTACHMENTS = Path(r"C:\Users\WIN\.codex\attachments")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def record(path: Path, root: Path) -> dict[str, object]:
    stat = path.stat()
    return {
        "byte_count": stat.st_size,
        "last_write_ns": stat.st_mtime_ns,
        "relative_path": path.relative_to(root).as_posix(),
        "sha256": sha256(path),
    }


def collect_tree(root: Path, label: str) -> dict[str, object]:
    files = sorted((p for p in root.rglob("*") if p.is_file()), key=lambda p: p.as_posix())
    rows = [record(path, root) for path in files]
    return {
        "exists": root.is_dir(),
        "file_count": len(rows),
        "files": rows,
        "label": label,
        "root": str(root),
        "total_bytes": sum(int(row["byte_count"]) for row in rows),
    }


def collect_files(paths: list[Path], label: str) -> dict[str, object]:
    rows = []
    for path in sorted(paths, key=lambda p: str(p).lower()):
        if not path.is_file():
            raise FileNotFoundError(path)
        stat = path.stat()
        rows.append({
            "byte_count": stat.st_size,
            "last_write_ns": stat.st_mtime_ns,
            "path": str(path),
            "sha256": sha256(path),
        })
    return {"file_count": len(rows), "files": rows, "label": label}


def cp06_binding_paths() -> list[Path]:
    r003 = PROJECT / "execution/cp0_06b/r003"
    repair = PROJECT / "execution/cp0_06b/finalization_repairs/r003-f1"
    paths = [
        r003 / "TECHNICAL_EXECUTION_STATUS.json",
        repair / "CP0-06B_r003_Return_To_Chat_r003-f1.zip",
        repair / "CP0-06B_r003_Return_To_Chat_r003-f1.zip.sha256",
        repair / "control/FINALIZATION_REPAIR_STATUS.json",
        repair / "control/CORRECTED_RETURN_ZIP_VALIDATION.json",
    ]
    for run in ("run_a", "run_b"):
        for space in ("rgbn", "hqan", "rgbc"):
            base = r003 / run / space
            paths.extend([
                base / f"processed_manifest__{space}.json",
                base / f"processed_manifest__{space}.json.sha256",
            ])
    schema_root = repair / "staging/CP0-06B_r003_Return_To_Chat_r003-f1/implementation/schemas"
    paths.extend(sorted(schema_root.glob("*.json")))
    return paths


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", choices=("PRE", "POST"), required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(f"append-only output collision: {args.output}")

    sections = []
    r001 = PROJECT / "construction/cp0_07b/r001"
    if r001.is_dir():
        sections.append(collect_tree(r001, "historical_cp0_07b_r001"))
    for attempt in ("a001", "a002", "a003", "a004", "a005", "a006"):
        root = A7B / attempt
        if root.is_dir():
            sections.append(collect_tree(root, f"historical_cp0_07b_{attempt}"))

    direct = cp06_binding_paths() + [
        ATTACHMENTS / "7660ecd3-1041-4a11-9669-a5a704efdd36/pasted-text.txt",
        ATTACHMENTS / "329ec402-1f26-4bdc-bffc-860b83bc02c9/pasted-text.txt",
    ]
    sections.append(collect_files(direct, "accepted_cp0_06_and_frozen_contract_binding_files"))

    payload = {
        "inventory_scope": "protected upstream CP0-07B history plus exact CP0-06/CP0-07A binding evidence; real corpus content files excluded",
        "phase": args.phase,
        "schema": "cp0-07b-r002-c001-protected-state-inventory-v1",
        "sections": sections,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
