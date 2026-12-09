from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path


PARENT_WORKER = Path(
    r"D:\WKU_CIS\Advanced Artificial Intelligence\implementation\cp0_20\full_preflight\r001\a003_worker.py"
)
AUTHORIZED_REPAIR_IDS = {
    "5a70ee075542994082a3e3e9": "hqan",
    "5a70ee6f5542994082a3e3ec": "hqan",
    "5a70eed05542994082a3e3ee": "hqan",
}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--stable-id", required=True, choices=sorted(AUTHORIZED_REPAIR_IDS))
    parser.add_argument("--query", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()

    spec = importlib.util.spec_from_file_location("immutable_parent_a003_worker", PARENT_WORKER)
    if spec is None or spec.loader is None:
        raise RuntimeError("PARENT_A003_WORKER_IMPORT_FAILED")
    worker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(worker)
    worker.RESERVED_DATASETS.update(AUTHORIZED_REPAIR_IDS)
    result = worker.execute({"stable_id": args.stable_id, "query": args.query})
    result["repair_authority"] = {
        "reservation_ledger": "SMOKE_DEVELOPMENT_EXCLUSION_LEDGER_CONTINUATION.jsonl",
        "reserved_before_content_inspection": True,
        "network_calls": 0,
        "api_dispatches": 0,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
