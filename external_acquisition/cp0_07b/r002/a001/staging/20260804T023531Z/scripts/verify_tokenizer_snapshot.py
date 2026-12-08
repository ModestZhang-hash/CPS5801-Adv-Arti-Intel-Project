from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


EXPECTED = ["config.json", "special_tokens_map.json", "tokenizer.json", "tokenizer_config.json"]


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def canonical_hash(value) -> str:
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tokenizer-dir", required=True)
    parser.add_argument("--http-receipts", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    root = Path(args.tokenizer_dir)
    actual = sorted(p.name for p in root.iterdir() if p.is_file())
    if actual != EXPECTED:
        raise SystemExit(f"BLOCKED_TOKENIZER_FILE_SET_MISMATCH:{actual}")
    inventory = []
    for name in EXPECTED:
        path = root / name
        data = path.read_bytes()
        if not data or data.startswith(b"version https://git-lfs.github.com/spec") or b"<html" in data[:512].lower():
            raise SystemExit(f"BLOCKED_INVALID_TOKENIZER_ARTIFACT:{name}")
        json.loads(data.decode("utf-8"))
        inventory.append({"relative_filename": name, "byte_count": len(data), "sha256": digest(path)})
    receipts = json.loads(Path(args.http_receipts).read_text(encoding="utf-8"))
    if len(receipts) != 4 or any(r.get("status") != "PASS" for r in receipts):
        raise SystemExit("BLOCKED_TOKENIZER_HTTP_RECEIPT_FAILURE")
    output = {
        "schema": "cp0-07b-tokenizer-acquisition-receipt-v1",
        "status": "PASS",
        "repository": "Alibaba-NLP/gte-modernbert-base",
        "revision": "e7f32e3c00f91d699e8c43b53106206bcc72bb22",
        "file_count": 4,
        "total_bytes": sum(r["byte_count"] for r in inventory),
        "inventory": inventory,
        "tokenizer_snapshot_inventory_sha256": canonical_hash(inventory),
        "http_receipts": receipts,
    }
    Path(args.output).write_text(json.dumps(output, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"status": "PASS", "tokenizer_snapshot_inventory_sha256": output["tokenizer_snapshot_inventory_sha256"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
