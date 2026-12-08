from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


CORE_CHUNKER = "chki-a8f0db926f1323cfeace9f0d66afb3ebeff29100ca12fc4b4e6fd0cd9755360e"
POLICY = "chk-8a27143d59d1d3e0c31f5be6a2a1eb9a9ef450062514a8db2bb8d5fcb6467cb0"
COMPATIBILITY = "hotpotqa_empty_sentence_compatibility_v1"


def canonical(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    files = sorted((path for path in args.source_root.rglob("*") if path.is_file()), key=lambda p: p.relative_to(args.source_root).as_posix())
    inventory = [{
        "byte_count": path.stat().st_size,
        "relative_path": path.relative_to(args.source_root).as_posix(),
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    } for path in files]
    inventory_hash = hashlib.sha256(canonical(inventory)).hexdigest()
    identity_payload = {
        "accepted_c001_chunker_implementation_id": CORE_CHUNKER,
        "accepted_chunking_policy_id": POLICY,
        "binding_schema": "cp0_07b_r002_m002_production_binding_v1",
        "entity_type": "production_execution_binding",
        "hotpotqa_empty_sentence_compatibility_policy": COMPATIBILITY,
        "source_code_inventory_sha256": inventory_hash,
        "supported_production_artifact_spaces": ["hqan", "rgbc", "rgbn"],
    }
    identity_hash = hashlib.sha256(canonical(identity_payload)).hexdigest()
    result = {
        "identity_payload": identity_payload,
        "production_binding_implementation_id": "pbi-" + identity_hash,
        "schema": "cp0-07b-r002-m002-production-binding-identity-v1",
        "source_code_inventory": inventory,
        "source_code_inventory_sha256": inventory_hash,
        "status": "PASS",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
