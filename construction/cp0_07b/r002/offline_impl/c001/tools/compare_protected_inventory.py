from __future__ import annotations

import argparse
import json
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pre", type=Path, required=True)
    parser.add_argument("--post", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    pre = json.loads(args.pre.read_text(encoding="utf-8"))
    post = json.loads(args.post.read_text(encoding="utf-8"))
    equal = pre["sections"] == post["sections"]
    result = {
        "protected_state_byte_identity": equal,
        "protected_upstream_file_modified": not equal,
        "schema": "cp0-07b-r002-c001-protected-state-comparison-v1",
        "status": "PASS" if equal else "FAIL",
    }
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    return 0 if equal else 2


if __name__ == "__main__":
    raise SystemExit(main())
