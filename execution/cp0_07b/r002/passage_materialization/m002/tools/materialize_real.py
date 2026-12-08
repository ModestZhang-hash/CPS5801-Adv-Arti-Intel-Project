from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import sys
from pathlib import Path

from cp0_07b.resources import load_frozen_tokenizer, load_rgb_segmenter
from cp0_07b.serialization import canonical_json_bytes
from cp0_07b_m002.binding import COMPATIBILITY_POLICY, materialize_document, validate_document, validate_lineage
from cp0_07b_m002.pipeline import StreamArrayHash, TokenStats, verify_hqan_source, verify_rgb_source


EXPECTED = {"rgbn": 9589, "hqan": 482021, "rgbc": 394}
PREFERRED_MIN = 64


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def iter_jsonl(path: Path):
    with path.open("rb") as stream:
        for line_number, raw in enumerate(stream, 1):
            if not raw.endswith(b"\n"):
                raise RuntimeError(f"missing LF:{path}:{line_number}")
            yield json.loads(raw)


def write_new_json(path: Path, value: object) -> None:
    if path.exists():
        raise FileExistsError(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")


def write_sidecar(path: Path) -> str:
    digest = sha256(path)
    sidecar = path.parent / (path.name + ".sha256")
    if sidecar.exists():
        raise FileExistsError(sidecar)
    sidecar.write_text(f"{digest}  {path.name}\n", encoding="ascii", newline="\n")
    return digest


def init_db(path: Path) -> sqlite3.Connection:
    if path.exists():
        raise FileExistsError(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    db.execute("pragma journal_mode=DELETE")
    db.execute("pragma synchronous=FULL")
    db.execute("pragma temp_store=FILE")
    db.execute("create table inventory (passage_id text primary key, document_id text not null, passage_ordinal integer not null, passage_payload_sha256 text not null, inventory_json text not null, unique(document_id, passage_ordinal))")
    return db


def inventory_hash(db: sqlite3.Connection) -> str:
    stream = StreamArrayHash()
    for (value,) in db.execute("select inventory_json from inventory order by passage_id"):
        stream.add(json.loads(value))
    return stream.finish()


def diagnostic_template() -> dict[str, int]:
    return {
        "below_preferred_minimum_count": 0,
        "documents_with_multiple_passages": 0,
        "documents_with_one_passage": 0,
        "hard_max_violation_count": 0,
        "oversized_sentence_split_count": 0,
        "paragraph_boundary_crossing_count": 0,
        "rebalanced_passage_count": 0,
        "short_tail_merged_count": 0,
        "short_tail_retained_count": 0,
    }


def empty_template() -> dict[str, int]:
    return {
        "all_sentences_empty_count": 0,
        "documents_containing_empty_sentence": 0,
        "documents_with_consecutive_empty_items": 0,
        "documents_with_leading_empty_item": 0,
        "documents_with_middle_empty_item": 0,
        "documents_with_trailing_empty_item": 0,
        "maximum_empty_items_in_one_document": 0,
        "total_empty_sentence_items": 0,
    }


def update_empty(result: dict[str, int], sentences: list[str]) -> None:
    empties = [index for index, sentence in enumerate(sentences) if sentence == ""]
    result["total_empty_sentence_items"] += len(empties)
    result["maximum_empty_items_in_one_document"] = max(result["maximum_empty_items_in_one_document"], len(empties))
    if not empties:
        return
    result["documents_containing_empty_sentence"] += 1
    result["documents_with_leading_empty_item"] += int(0 in empties)
    result["documents_with_trailing_empty_item"] += int(len(sentences) - 1 in empties)
    result["documents_with_middle_empty_item"] += int(any(0 < index < len(sentences) - 1 for index in empties))
    result["documents_with_consecutive_empty_items"] += int(any(empties[index] + 1 == empties[index + 1] for index in range(len(empties) - 1)))
    result["all_sentences_empty_count"] += int(len(empties) == len(sentences))


def add_passage_diagnostics(result: dict[str, int], passage: dict[str, object]) -> None:
    count = passage["embedding_token_count"]
    if not 1 <= count <= 192:
        result["hard_max_violation_count"] += 1
        raise RuntimeError("BLOCKED_HARD_MAXIMUM_VIOLATION")
    result["below_preferred_minimum_count"] += int(count < PREFERRED_MIN)
    result["oversized_sentence_split_count"] += int(bool(passage["oversized_sentence_split"]))
    result["paragraph_boundary_crossing_count"] += int(bool(passage["crossed_paragraph_boundary"]))
    result["rebalanced_passage_count"] += int(bool(passage["rebalanced_from_initial_packing"]))
    result["short_tail_merged_count"] += int(passage["short_tail_action"] == "merged_backward")
    result["short_tail_retained_count"] += int(bool(passage["short_tail_retained"]))


def process_space(mode: str, entry: dict[str, object], m002: Path, core: Path, tokenizer, segmenter) -> dict[str, object]:
    space = entry["artifact_space"]
    input_copy = entry["selected"] if mode == "run-a" else entry["alternate"]
    output_root = (m002 / "authoritative/run_a" if mode == "run-a" else m002 / "replay/run_b") / space
    if output_root.exists():
        raise FileExistsError(output_root)
    output_root.mkdir(parents=True)
    db = init_db(m002 / "working" / mode / f"{space}.sqlite3")
    stats = TokenStats()
    diagnostics = diagnostic_template()
    empty_diagnostics = empty_template()
    lineage_stream = StreamArrayHash()
    document_count = 0
    passage_count = 0
    prior_document_id = None
    expected_passages = expected_ledger = None
    passage_writer = ledger_writer = None
    passages_path = output_root / "passages.jsonl"
    ledger_path = output_root / "document_passage_ledger.jsonl"
    if mode == "run-a":
        passage_writer = passages_path.open("xb")
        ledger_writer = ledger_path.open("xb")
    else:
        expected_passages = (m002 / "authoritative/run_a" / space / "passages.jsonl").open("rb")
        expected_ledger = (m002 / "authoritative/run_a" / space / "document_passage_ledger.jsonl").open("rb")
    try:
        documents = iter_jsonl(Path(input_copy["canonical_documents"]))
        lineages = iter_jsonl(Path(input_copy["document_lineage_ledger"]))
        for document, lineage in zip(documents, lineages, strict=True):
            validate_document(document, space)
            lineage_hash = validate_lineage(lineage, space, document["document_id"])
            if prior_document_id is not None and document["document_id"] <= prior_document_id:
                raise RuntimeError("canonical document order mismatch")
            prior_document_id = document["document_id"]
            result = materialize_document(document, lineage_hash, tokenizer, segmenter if space != "hqan" else None)
            passages = result["passages"]
            if space == "hqan":
                verify_hqan_source(document["sentences_normalized"], passages)
                update_empty(empty_diagnostics, document["sentences_normalized"])
            else:
                verify_rgb_source(document["body_normalized"], passages, result["structural_whitespace"])
            ordered_ids = []
            ordered_hashes = []
            for ordinal, passage in enumerate(passages):
                if passage["passage_ordinal"] != ordinal:
                    raise RuntimeError("passage ordinal gap")
                stats.add(passage["embedding_token_count"])
                add_passage_diagnostics(diagnostics, passage)
                ordered_ids.append(passage["passage_id"])
                ordered_hashes.append(passage["passage_payload_sha256"])
                inventory = {
                    "document_id": document["document_id"], "passage_id": passage["passage_id"],
                    "passage_ordinal": ordinal, "passage_payload_sha256": passage["passage_payload_sha256"],
                }
                try:
                    db.execute("insert into inventory values (?,?,?,?,?)", (
                        passage["passage_id"], document["document_id"], ordinal,
                        passage["passage_payload_sha256"], canonical_json_bytes(inventory).decode("utf-8"),
                    ))
                except sqlite3.IntegrityError as exc:
                    raise RuntimeError("BLOCKED_PASSAGE_IDENTITY_COLLISION") from exc
                row = canonical_json_bytes(passage) + b"\n"
                if mode == "run-a":
                    passage_writer.write(row)
                elif expected_passages.readline() != row:
                    raise RuntimeError(f"BLOCKED_NONDETERMINISTIC_REAL_PASSAGE_REPLAY:{space}:{document['document_id']}:{ordinal}")
                passage_count += 1
            diagnostics["documents_with_one_passage"] += int(len(passages) == 1)
            diagnostics["documents_with_multiple_passages"] += int(len(passages) > 1)
            ledger = {
                "artifact_space": space,
                "document_id": document["document_id"],
                "document_lineage_sha256": lineage_hash,
                "empty_sentence_count": len(result["empty_sentence_ordinals"]),
                "empty_sentence_ordinals": result["empty_sentence_ordinals"],
                "ordered_passage_ids": ordered_ids,
                "ordered_passage_payload_sha256_values": ordered_hashes,
                "passage_count": len(passages),
                "source_preservation_status": "PASS",
                "structural_whitespace": result["structural_whitespace"],
            }
            ledger_row = canonical_json_bytes(ledger) + b"\n"
            if mode == "run-a":
                ledger_writer.write(ledger_row)
            elif expected_ledger.readline() != ledger_row:
                raise RuntimeError(f"BLOCKED_NONDETERMINISTIC_REAL_PASSAGE_REPLAY_LEDGER:{space}:{document['document_id']}")
            lineage_stream.add({
                "document_id": document["document_id"],
                "document_lineage_sha256": lineage_hash,
                "ordered_passage_ids": ordered_ids,
            })
            document_count += 1
            if document_count % 10000 == 0:
                db.commit()
                print(f"M002_PROGRESS mode={mode} space={space} documents={document_count} passages={passage_count}", file=sys.stderr, flush=True)
        db.commit()
        if document_count != EXPECTED[space]:
            raise RuntimeError(f"BLOCKED_CANONICAL_DOCUMENT_COUNT_MISMATCH:{space}:{document_count}:{EXPECTED[space]}")
        if mode == "replay" and (expected_passages.read(1) or expected_ledger.read(1)):
            raise RuntimeError(f"BLOCKED_NONDETERMINISTIC_REAL_PASSAGE_REPLAY_TRAILING:{space}")
    finally:
        if passage_writer:
            passage_writer.close()
        if ledger_writer:
            ledger_writer.close()
        if expected_passages:
            expected_passages.close()
        if expected_ledger:
            expected_ledger.close()
    summary = {
        "artifact_space": space,
        "canonical_document_count": document_count,
        "collision_count": 0,
        "compatibility_policy": COMPATIBILITY_POLICY if space == "hqan" else None,
        "diagnostics": diagnostics,
        "document_order": "strict_ascending_document_id_from_accepted_physical_primary_key",
        "empty_sentence_diagnostics": empty_diagnostics if space == "hqan" else None,
        "hard_max_validation": "PASS",
        "input_canonical_documents_sha256": input_copy["canonical_documents_sha256"],
        "input_document_lineage_sha256": input_copy["document_lineage_ledger_sha256"],
        "input_run": input_copy["run"],
        "mode": mode,
        "passage_count": passage_count,
        "passage_inventory_sha256": inventory_hash(db),
        "passage_lineage_sha256": lineage_stream.finish(),
        "schema": f"cp0-07b-r002-m002-{mode}-space-summary-v1",
        "source_preservation": "PASS",
        "status": "PASS",
        "token_statistics": stats.result(),
    }
    if mode == "run-a":
        summary["file_registry"] = {
            "document_passage_ledger.jsonl": {"byte_count": ledger_path.stat().st_size, "sha256": write_sidecar(ledger_path)},
            "passages.jsonl": {"byte_count": passages_path.stat().st_size, "sha256": write_sidecar(passages_path)},
        }
        write_new_json(output_root / "RUN_A_SUMMARY.json", summary)
    else:
        run_a = json.loads((m002 / "authoritative/run_a" / space / "RUN_A_SUMMARY.json").read_text(encoding="utf-8"))
        comparable = (
            "canonical_document_count", "collision_count", "diagnostics", "empty_sentence_diagnostics",
            "hard_max_validation", "passage_count", "passage_inventory_sha256", "passage_lineage_sha256",
            "source_preservation", "status", "token_statistics",
        )
        mismatches = [key for key in comparable if summary[key] != run_a[key]]
        if mismatches:
            raise RuntimeError(f"BLOCKED_NONDETERMINISTIC_REAL_PASSAGE_REPLAY_SUMMARY:{space}:{mismatches}")
        summary["exact_record_stream_equality"] = "PASS"
        summary["run_a_comparison_fields"] = list(comparable)
        write_new_json(output_root / "RUN_B_REPLAY_SUMMARY.json", summary)
    db.close()
    return summary


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("run-a", "replay"), required=True)
    parser.add_argument("--m002", type=Path, required=True)
    parser.add_argument("--core", type=Path, required=True)
    parser.add_argument("--resolution", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    resolution = json.loads(args.resolution.read_text(encoding="utf-8"))
    tokenizer = load_frozen_tokenizer(args.core)
    segmenter = load_rgb_segmenter(args.core)
    summaries = []
    for entry in resolution["spaces"]:
        summaries.append(process_space(args.mode, entry, args.m002, args.core, tokenizer, segmenter))
    result = {
        "all_space_status": {summary["artifact_space"]: summary["status"] for summary in summaries},
        "mode": args.mode,
        "passage_count_by_space": {summary["artifact_space"]: summary["passage_count"] for summary in summaries},
        "schema": f"cp0-07b-r002-m002-{args.mode}-complete-summary-v1",
        "spaces": summaries,
        "status": "PASS",
        "total_passage_count": sum(summary["passage_count"] for summary in summaries),
    }
    write_new_json(args.output, result)
    print(json.dumps({"mode": args.mode, "passages": result["total_passage_count"], "status": "PASS"}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
