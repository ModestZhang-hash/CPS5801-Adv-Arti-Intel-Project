from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .materializer import materialize_hotpotqa_synthetic, materialize_rgb_synthetic
from .resources import load_frozen_tokenizer, load_rgb_segmenter, verify_resources
from .serialization import physical_json_bytes, physical_jsonl_bytes


SYNTHETIC_POLICY_ID = "chk-" + hashlib.sha256(b"cp0-07b-r002-c001-synthetic-policy-v1").hexdigest()


def _write_new(path: Path, data: bytes) -> None:
    if path.exists():
        raise FileExistsError(f"authoritative output collision: {path}")
    path.write_bytes(data)


def run_synthetic_validation(package_root: Path, output_root: Path) -> dict[str, object]:
    if output_root.exists() and any(output_root.iterdir()):
        raise FileExistsError("synthetic output root must be empty")
    output_root.mkdir(parents=True, exist_ok=True)
    verify_resources(package_root)
    tokenizer = load_frozen_tokenizer(package_root)
    segmenter = load_rgb_segmenter(package_root)
    fixtures = json.loads((package_root / "tests/fixtures/synthetic_documents.json").read_text(encoding="utf-8"))["documents"]
    passages = []
    inventory = []
    lineage = []
    structural_count = 0
    for fixture in fixtures:
        if fixture["source_kind"] == "rgb":
            body = fixture.get("body")
            if body is None:
                body = " ".join([fixture["body_repeat_token"]] * fixture["body_repeat_count"]) + "."
            result = materialize_rgb_synthetic(body, fixture["document_id"], fixture["document_lineage_sha256"], SYNTHETIC_POLICY_ID, tokenizer, segmenter)
        elif fixture["source_kind"] == "hotpotqa":
            result = materialize_hotpotqa_synthetic(fixture["title"], fixture["sentences"], fixture["document_id"], fixture["document_lineage_sha256"], SYNTHETIC_POLICY_ID, tokenizer)
        else:
            raise ValueError("unknown synthetic source_kind")
        structural_count += len(result["structural_whitespace"])
        for passage in result["passages"]:
            if passage["embedding_token_count"] > 192:
                raise AssertionError("synthetic passage exceeds hard maximum")
            record = {**passage, "fixture_id": fixture["fixture_id"]}
            passages.append(record)
            inventory.append({
                "document_id": passage["document_id"],
                "embedding_token_count": passage["embedding_token_count"],
                "fixture_id": fixture["fixture_id"],
                "passage_id": passage["passage_id"],
                "passage_ordinal": passage["passage_ordinal"],
                "passage_payload_sha256": passage["passage_payload_sha256"],
            })
            lineage.append({
                "body_source_spans": passage["body_source_spans"],
                "crossed_paragraph_boundary": passage["crossed_paragraph_boundary"],
                "document_id": passage["document_id"],
                "document_lineage_sha256": passage["document_lineage_sha256"],
                "fixture_id": fixture["fixture_id"],
                "oversized_sentence_split": passage["oversized_sentence_split"],
                "passage_id": passage["passage_id"],
                "passage_ordinal": passage["passage_ordinal"],
                "rebalanced_from_initial_packing": passage["rebalanced_from_initial_packing"],
                "short_tail_action": passage["short_tail_action"],
                "short_tail_retained": passage["short_tail_retained"],
            })
    passages.sort(key=lambda row: (row["document_id"], row["passage_ordinal"]))
    inventory.sort(key=lambda row: (row["document_id"], row["passage_ordinal"]))
    lineage.sort(key=lambda row: (row["document_id"], row["passage_ordinal"]))
    manifest = {
        "fixture_count": len(fixtures),
        "hard_maximum_embedding_tokens": 192,
        "overlap_embedding_tokens": 0,
        "overlap_sentences": 0,
        "passage_count": len(passages),
        "schema": "cp0-07b-r002-c001-synthetic-chunking-manifest-v1",
        "status": "PASS",
        "structural_whitespace_record_count": structural_count,
        "synthetic_chunking_policy_id": SYNTHETIC_POLICY_ID,
        "target_embedding_tokens": 160,
    }
    _write_new(output_root / "synthetic_passages.jsonl", physical_jsonl_bytes(passages))
    _write_new(output_root / "synthetic_passage_inventory.jsonl", physical_jsonl_bytes(inventory))
    _write_new(output_root / "synthetic_passage_lineage.jsonl", physical_jsonl_bytes(lineage))
    _write_new(output_root / "synthetic_chunking_manifest.json", physical_json_bytes(manifest))
    return manifest
