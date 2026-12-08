from __future__ import annotations

import argparse
import hashlib
import json
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path


ROOTS = (
    ("accepted_cp0_05", Path(r"D:\WKU_CIS\Advanced Artificial Intelligence\execution\cp0_05b")),
    ("accepted_cp0_06_and_history", Path(r"D:\WKU_CIS\Advanced Artificial Intelligence\execution\cp0_06b")),
    ("accepted_cp0_07b_c001", Path(r"D:\WKU_CIS\Advanced Artificial Intelligence\construction\cp0_07b\r002\offline_impl\c001")),
    ("historical_m001", Path(r"D:\WKU_CIS\Advanced Artificial Intelligence\execution\cp0_07b\r002\passage_materialization\m001")),
    ("accepted_a006", Path(r"D:\A7B\a006")),
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def hash_record(item: tuple[str, Path, Path]) -> dict[str, object]:
    label, root, path = item
    stat = path.stat()
    return {
        "absolute_path": str(path),
        "byte_count": stat.st_size,
        "protected_root_label": label,
        "relative_path": path.relative_to(root).as_posix(),
        "sha256": sha256(path),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", choices=("PRE", "POST"), required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    work: list[tuple[str, Path, Path]] = []
    roots = []
    for label, root in ROOTS:
        if not root.is_dir():
            raise FileNotFoundError(root)
        files = sorted((path for path in root.rglob("*") if path.is_file()), key=lambda path: path.as_posix())
        work.extend((label, root, path) for path in files)
        roots.append({"absolute_path": str(root), "file_count": len(files), "label": label, "total_bytes": sum(path.stat().st_size for path in files)})
    records = []
    completed_bytes = 0
    next_report = 1024 * 1024 * 1024
    with ThreadPoolExecutor(max_workers=4) as executor:
        futures = [executor.submit(hash_record, item) for item in work]
        for index, future in enumerate(as_completed(futures), 1):
            record = future.result()
            records.append(record)
            completed_bytes += int(record["byte_count"])
            if completed_bytes >= next_report:
                print(f"PROTECTED_INVENTORY_PROGRESS phase={args.phase} files={index}/{len(work)} bytes={completed_bytes}", file=sys.stderr, flush=True)
                next_report += 1024 * 1024 * 1024
    records.sort(key=lambda row: (str(row["protected_root_label"]), str(row["relative_path"])))
    payload = {
        "file_count": len(records), "files": records, "phase": args.phase,
        "protected_roots": roots, "schema": "cp0-07b-r002-m002-protected-inventory-v1",
        "total_bytes": sum(int(record["byte_count"]) for record in records),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    print(f"PROTECTED_INVENTORY_COMPLETE phase={args.phase} files={len(records)} bytes={payload['total_bytes']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
