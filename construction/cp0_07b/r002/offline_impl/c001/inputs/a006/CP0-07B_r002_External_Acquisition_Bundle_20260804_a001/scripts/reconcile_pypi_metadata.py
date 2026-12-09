from __future__ import annotations

import argparse
import json
from pathlib import Path


EXPECTED = {
    "nltk": ("nltk-3.9.4-py3-none-any.whl", "f2fa301c3a12718ce4a0e9305c5675299da5ad9e26068218b69d692fda84828f"),
    "transformers": ("transformers-5.14.1-py3-none-any.whl", "9db974c4079ede2d1a3ea7ca5a240df33f2cc26fc2b36ba64c5f2a4f43b6e725"),
}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--inventory", required=True)
    parser.add_argument("--metadata-dir", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    records = json.loads(Path(args.inventory).read_text(encoding="utf-8"))["records"]
    metadata_dir = Path(args.metadata_dir)
    reconciled = []
    selected = {r["normalized_package_name"]: r for r in records if r["normalized_package_name"] in EXPECTED}
    for package, (filename, digest) in EXPECTED.items():
        record = selected.get(package)
        if not record or record["filename"] != filename or record["sha256"] != digest:
            raise SystemExit(f"BLOCKED_EXPECTED_TOP_LEVEL_WHEEL_IDENTITY_MISMATCH:{package}")
    for record in records:
        metadata_path = metadata_dir / f'{record["normalized_package_name"]}__{record["version"]}.json'
        if not metadata_path.is_file():
            raise SystemExit(f'BLOCKED_WHEEL_OFFICIAL_METADATA_RECONCILIATION_FAILURE:{record["filename"]}:metadata_missing')
        data = json.loads(metadata_path.read_text(encoding="utf-8"))
        matches = [item for item in data.get("urls", []) if item.get("filename") == record["filename"]]
        if len(matches) != 1:
            raise SystemExit(f'BLOCKED_WHEEL_OFFICIAL_METADATA_RECONCILIATION_FAILURE:{record["filename"]}:filename_cardinality')
        item = matches[0]
        checks = {
            "filename_match": item.get("filename") == record["filename"],
            "packagetype_match": item.get("packagetype") == "bdist_wheel",
            "byte_count_match": item.get("size") in (None, record["byte_count"]),
            "sha256_match": item.get("digests", {}).get("sha256") == record["sha256"],
        }
        if not all(checks.values()):
            raise SystemExit(f'BLOCKED_WHEEL_OFFICIAL_METADATA_RECONCILIATION_FAILURE:{record["filename"]}:{checks}')
        reconciled.append({
            "normalized_package_name": record["normalized_package_name"],
            "version": record["version"],
            "filename": record["filename"],
            "local_sha256": record["sha256"],
            "published_sha256": item["digests"]["sha256"],
            "published_size": item.get("size"),
            "source_url": item.get("url"),
            "yanked": bool(item.get("yanked", False)),
            "yanked_reason": item.get("yanked_reason"),
            "checks": checks,
            "status": "PASS",
        })
    output = {"schema": "cp0-07b-pypi-metadata-reconciliation-v1", "status": "PASS", "records": reconciled}
    Path(args.output).write_text(json.dumps(output, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"status": "PASS", "record_count": len(reconciled)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
