from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


EXPECTED = {
    "rgbn": {"count": 9589, "manifest": "11cb6074b7d670b6758ce7752cc08210de391fed9c6b00db120f025e793c04d4", "processed_corpus_id": "pc-rgbn-6c31ba050bb9d202b20e87c27b543d7c454e21634f3ea893ac5167b23cdb2079"},
    "hqan": {"count": 482021, "manifest": "35d01547483cfce30465df4a80f04a74159630fa2522f9ade9d427a37c4dc419", "processed_corpus_id": "pc-hqan-1c4ed5f785224068d6b9b66c1f3864a8b6fd10d0af67b76bbcf3068b6d7b8b5e"},
    "rgbc": {"count": 394, "manifest": "4edba28e7b55aa653e8b58a95c36b62390d9971132293137b20d1123c4ae1264", "processed_corpus_id": "pc-rgbc-e10873759a3339f45c9fae89b37786d87d0c9730c712440b4839b2c9f25394ed"},
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def artifact(manifest: dict[str, object], role: str) -> dict[str, object]:
    matches = [item for item in manifest["artifact_registry"]["artifacts"] if item["logical_role"] == role]
    if len(matches) != 1:
        raise RuntimeError(f"missing or duplicate manifest role: {role}")
    return matches[0]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cp06-root", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    args = parser.parse_args()
    if args.evidence.exists():
        raise FileExistsError(args.evidence)
    spaces = []
    for space in ("rgbn", "hqan", "rgbc"):
        copies = []
        for run in ("run_a", "run_b"):
            root = args.cp06_root / run / space
            manifest_path = root / f"processed_manifest__{space}.json"
            manifest_hash = sha256(manifest_path)
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            canonical_entry = artifact(manifest, "canonical_documents")
            lineage_entry = artifact(manifest, "document_lineage_ledger")
            canonical_path = root / canonical_entry["relative_name"]
            lineage_path = root / lineage_entry["relative_name"]
            canonical_hash = sha256(canonical_path)
            lineage_hash = sha256(lineage_path)
            checks = [
                manifest_hash == EXPECTED[space]["manifest"],
                manifest["identity"]["processed_corpus_id"] == EXPECTED[space]["processed_corpus_id"],
                manifest["counts_and_reconciliation"]["canonical_document_count"] == EXPECTED[space]["count"],
                canonical_hash == canonical_entry["file_sha256"], canonical_path.stat().st_size == canonical_entry["byte_count"],
                lineage_hash == lineage_entry["file_sha256"], lineage_path.stat().st_size == lineage_entry["byte_count"],
            ]
            if not all(checks):
                raise RuntimeError("BLOCKED_CP0_06_PARENT_IDENTITY_MISMATCH")
            copies.append({
                "canonical_documents": str(canonical_path), "canonical_documents_byte_count": canonical_path.stat().st_size,
                "canonical_documents_sha256": canonical_hash, "document_lineage_ledger": str(lineage_path),
                "document_lineage_ledger_byte_count": lineage_path.stat().st_size, "document_lineage_ledger_sha256": lineage_hash,
                "processed_manifest": str(manifest_path), "processed_manifest_sha256": manifest_hash, "run": run,
            })
        if any(copies[0][key] != copies[1][key] for key in ("canonical_documents_byte_count", "canonical_documents_sha256", "document_lineage_ledger_byte_count", "document_lineage_ledger_sha256", "processed_manifest_sha256")):
            raise RuntimeError("BLOCKED_CP0_06_PARENT_IDENTITY_MISMATCH")
        spaces.append({
            "alternate": copies[1], "artifact_space": space, "canonical_document_count": EXPECTED[space]["count"],
            "deterministic_selection_rule": "accepted r003 Run A is authoritative physical input; Run B is verified deterministic alternate",
            "processed_corpus_id": EXPECTED[space]["processed_corpus_id"], "selected": copies[0], "status": "PASS",
        })
    result = {"schema": "cp0-07b-r002-m001-cp0-06-input-resolution-v1", "spaces": spaces, "status": "PASS"}
    args.evidence.parent.mkdir(parents=True, exist_ok=True)
    args.evidence.write_text(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
