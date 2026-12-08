from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--m001", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    status_path = args.m001 / "control/FINAL_TECHNICAL_STATUS.json"
    status = json.loads(status_path.read_text(encoding="utf-8"))
    checks = {
        "authoritative_run_a_absent": not (args.m001 / "authoritative/run_a").exists(),
        "formal_start_receipt_absent": not (args.m001 / "control/FORMAL_REAL_PASSAGE_MATERIALIZATION_STARTED.json").exists(),
        "historical_status_preserved": status["terminal_technical_status"] == "BLOCKED_CANONICAL_DOCUMENT_SCHEMA_MISMATCH",
        "passage_artifact_zip_absent": not (args.m001 / "out/CP0-07B_r002_Real_Passage_Artifacts_m001.zip").exists(),
        "real_passage_creation_false": status["non_action_assertions"]["real_passage_creation"] is False,
        "real_passage_id_creation_false": status["non_action_assertions"]["real_passage_id_creation"] is False,
    }
    result = {
        "checks": checks,
        "m001_final_status_sha256": sha256(status_path),
        "m001_root": str(args.m001),
        "schema": "cp0-07b-r002-m002-m001-preservation-v1",
        "status": "PASS" if all(checks.values()) else "FAIL",
    }
    if result["status"] != "PASS":
        raise RuntimeError("m001 historical state mismatch")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
