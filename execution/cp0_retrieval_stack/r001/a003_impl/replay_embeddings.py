from __future__ import annotations

import argparse
import json
import os
import sqlite3
from pathlib import Path

import numpy as np
import torch
from transformers import AutoModel, AutoTokenizer

from embed_pipeline import BATCH_SIZE, OUTPUT_DIMENSION, configure_determinism, embed_text_batch
from validation_tools import select_sha256_sample


SAMPLE_COUNTS = {"rgbn": 512, "hqan": 1024, "rgbc": 394}


def write_new_json(path: Path, payload: object) -> None:
    if path.exists():
        raise RuntimeError(f"APPEND_ONLY_OUTPUT_COLLISION:{path}")
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")


def load_selected_records(root: Path, space: str, sample_count: int):
    database = root / "work" / f"{space}_passages.sqlite3"
    connection = sqlite3.connect(database)
    try:
        passage_ids = [
            str(row[0])
            for row in connection.execute("SELECT passage_id FROM passages ORDER BY passage_id COLLATE BINARY")
        ]
        selected_ids = select_sha256_sample(passage_ids, sample_count)
        row_indices = {passage_id: row_index for row_index, passage_id in enumerate(passage_ids)}
        selected_rows = {row_indices[passage_id] for passage_id in selected_ids}
        required_batch_starts = sorted({(row_index // BATCH_SIZE) * BATCH_SIZE for row_index in selected_rows})
        needed_rows = {
            row_index
            for batch_start in required_batch_starts
            for row_index in range(batch_start, min(batch_start + BATCH_SIZE, len(passage_ids)))
        }
        batches: dict[int, list[tuple[str, str]]] = {batch_start: [] for batch_start in required_batch_starts}
        for row_index, (passage_id, text) in enumerate(
            connection.execute(
                "SELECT passage_id,embedding_input_text FROM passages ORDER BY passage_id COLLATE BINARY"
            )
        ):
            if row_index in needed_rows:
                batches[(row_index // BATCH_SIZE) * BATCH_SIZE].append((str(passage_id), str(text)))
    finally:
        connection.close()
    selected_set = set(selected_ids)
    row_map_path = root / "embeddings" / space / "passage_row_map.jsonl"
    with row_map_path.open("r", encoding="utf-8") as stream:
        for expected_row, line in enumerate(stream):
            record = json.loads(line)
            if int(record["row_index"]) != expected_row:
                raise RuntimeError(f"noncontiguous row map:{space}:{expected_row}")
            passage_id = str(record["passage_id"])
            if passage_id != passage_ids[expected_row]:
                raise RuntimeError(f"row-map/database alignment failure:{space}:{expected_row}")
    if any(not batch or len(batch) > BATCH_SIZE for batch in batches.values()):
        raise RuntimeError(f"formal batch reconstruction failure:{space}")
    return selected_ids, selected_set, row_indices, batches, len(passage_ids)


def replay_space(root: Path, space: str, model: object, tokenizer: object) -> dict[str, object]:
    sample_count = SAMPLE_COUNTS[space]
    selected_ids, selected_set, row_indices, batches, corpus_count = load_selected_records(root, space, sample_count)
    matrix = np.memmap(
        root / "embeddings" / space / "embeddings.f32le",
        dtype="<f4",
        mode="r",
        shape=(corpus_count, OUTPUT_DIMENSION),
    )
    mismatch_count = 0
    max_absolute_difference = 0.0
    replay_sha = __import__("hashlib").sha256()
    stored_sha = __import__("hashlib").sha256()
    replayed_bytes: dict[str, bytes] = {}
    for batch_start in sorted(batches):
        batch = batches[batch_start]
        vectors = embed_text_batch(model, tokenizer, [text for _, text in batch], max_tokens=192)
        for offset, (passage_id, _) in enumerate(batch):
            if passage_id not in selected_set:
                continue
            replay = np.asarray(vectors[offset], dtype="<f4")
            stored = np.asarray(matrix[row_indices[passage_id]], dtype="<f4")
            replay_bytes = replay.tobytes(order="C")
            stored_bytes = stored.tobytes(order="C")
            replayed_bytes[passage_id] = replay_bytes
            if replay_bytes != stored_bytes:
                mismatch_count += 1
                difference = float(np.max(np.abs(replay.astype(np.float64) - stored.astype(np.float64))))
                max_absolute_difference = max(max_absolute_difference, difference)
    if len(replayed_bytes) != sample_count:
        raise RuntimeError(f"replay sample cardinality failure:{space}:{len(replayed_bytes)}")
    for passage_id in selected_ids:
        replay_sha.update(replayed_bytes[passage_id])
        stored_sha.update(np.asarray(matrix[row_indices[passage_id]], dtype="<f4").tobytes(order="C"))
    status = "PASS" if mismatch_count == 0 and replay_sha.hexdigest() == stored_sha.hexdigest() else "FAIL"
    return {
        "artifact_space": space,
        "corpus_row_count": corpus_count,
        "sample_count": sample_count,
        "sample_selection": "ascending SHA256(passage_id UTF-8), passage_id ascending secondary",
        "formal_batch_context_preserved": True,
        "replayed_formal_batch_count": len(batches),
        "replayed_context_row_count": sum(len(batch) for batch in batches.values()),
        "selected_passage_ids": selected_ids,
        "exact_float32_byte_equality": mismatch_count == 0,
        "mismatch_count": mismatch_count,
        "max_absolute_difference": max_absolute_difference,
        "recomputed_sample_bytes_sha256": replay_sha.hexdigest(),
        "stored_sample_bytes_sha256": stored_sha.hexdigest(),
        "status": status,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--model-dir", type=Path, required=True)
    args = parser.parse_args()
    for name in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE", "PIP_NO_INDEX", "PYTHONDONTWRITEBYTECODE"):
        if os.environ.get(name) != "1":
            raise SystemExit(f"FORMAL_OFFLINE_ENVIRONMENT_MISSING:{name}")
    deterministic = configure_determinism()
    tokenizer = AutoTokenizer.from_pretrained(args.model_dir, local_files_only=True)
    model = AutoModel.from_pretrained(args.model_dir, local_files_only=True, attn_implementation="eager")
    model.eval()
    model = model.to(device="cuda:0", dtype=torch.float32)
    results = []
    for space in ("rgbn", "hqan", "rgbc"):
        result = replay_space(args.root, space, model, tokenizer)
        results.append(result)
        print(json.dumps({"phase": "fresh_process_replay", "space": space, "status": result["status"]}), flush=True)
    payload = {
        "schema": "cp0-08-11-r001-a003-embedding-replay-report-v1",
        "fresh_python_process": True,
        "process_id": os.getpid(),
        "model_execution_dtype": "float32",
        "stored_dtype": "float32 little-endian",
        "deterministic_flags": deterministic,
        "spaces": results,
        "total_sample_count": sum(int(item["sample_count"]) for item in results),
        "status": "PASS" if all(item["status"] == "PASS" for item in results) else "FAIL",
    }
    write_new_json(args.root / "validation" / "EMBEDDING_REPLAY_REPORT.json", payload)
    print(json.dumps({"status": payload["status"], "total_sample_count": payload["total_sample_count"]}), flush=True)
    return 0 if payload["status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
