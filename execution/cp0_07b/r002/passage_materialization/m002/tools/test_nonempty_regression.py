from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from cp0_07b.materializer import materialize_hotpotqa_synthetic
from cp0_07b.resources import load_frozen_tokenizer
from cp0_07b_m002.binding import POLICY_ID, materialize_hotpotqa_compatible


def canonical(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--core", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    fixture = next(item for item in json.loads((args.core / "tests/fixtures/synthetic_documents.json").read_text(encoding="utf-8"))["documents"] if item["source_kind"] == "hotpotqa")
    tokenizer = load_frozen_tokenizer(args.core)
    accepted = materialize_hotpotqa_synthetic(fixture["title"], fixture["sentences"], fixture["document_id"], fixture["document_lineage_sha256"], POLICY_ID, tokenizer)
    payload = {"payload_schema": "hotpotqa_article_v1", "sentences": fixture["sentences"], "title": fixture["title"]}
    payload_hash = hashlib.sha256(canonical(payload)).hexdigest()
    document = {
        "artifact_space": "hqan", "body_normalized": None,
        "body_text_sha256": hashlib.sha256(canonical({"payload_schema": "hotpotqa_sentence_array_v1", "sentences": fixture["sentences"]})).hexdigest(),
        "document_id": "doc-hqan-" + payload_hash, "document_payload_schema": "hotpotqa_article_v1",
        "document_payload_sha256": payload_hash, "sentences_normalized": fixture["sentences"],
        "title_normalized": fixture["title"], "title_presence": "present_nonempty",
        "title_text_sha256": hashlib.sha256(fixture["title"].encode("utf-8")).hexdigest(),
    }
    compatible = materialize_hotpotqa_compatible(document, fixture["document_lineage_sha256"], tokenizer)
    semantic_fields = {
        "body_source_spans", "crossed_paragraph_boundary", "embedding_input_text", "embedding_token_count",
        "oversized_sentence_split", "passage_ordinal", "passage_payload_sha256", "payload",
        "rebalanced_from_initial_packing", "short_tail_action", "short_tail_retained",
    }
    accepted_rows = [{key: passage[key] for key in semantic_fields} for passage in accepted["passages"]]
    compatible_rows = [{key: passage[key] for key in semantic_fields} for passage in compatible["passages"]]
    if accepted_rows != compatible_rows:
        raise RuntimeError("BLOCKED_M002_COMPATIBILITY_REGRESSION")
    result = {
        "accepted_c001_passage_count": len(accepted_rows),
        "compatibility_passage_count": len(compatible_rows),
        "fixture_id": fixture["fixture_id"],
        "nonempty_hotpotqa_semantic_equivalence": "PASS",
        "schema": "cp0-07b-r002-m002-nonempty-regression-v1",
        "status": "PASS",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
