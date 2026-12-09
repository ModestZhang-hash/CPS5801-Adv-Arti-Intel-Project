from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import time
import zipfile
from pathlib import Path

import numpy as np
import torch
from transformers import AutoModel, AutoTokenizer

from embed_pipeline import BATCH_SIZE, OUTPUT_DIMENSION, configure_determinism, embed_text_batch
from retrieval_stack import canonical_sha256, make_row_record


SPACES = {
    "rgbn": {
        "count": 15424,
        "inventory": "996a64dd760493a3bc2e93fd3421f5435eeec1777d29109787da4f1551b17f9b",
        "lineage": "6b05e4ba51994b175e9cebd5139529df12139ee46a70fd024f8c4f2f4d1853ec",
    },
    "hqan": {
        "count": 544849,
        "inventory": "b44dfb589b904cf5be4893f653c153dbe2484b820bcd42a443d56048f9a72bd1",
        "lineage": "b1b686d30c749936fa564046cfd81ada79fd2f9be9bec0ea1dd661f2dcb91bdb",
    },
    "rgbc": {
        "count": 394,
        "inventory": "82d8516a67147a9ac513d09eb295e002b419cd9bb35007d56445cb2cb3f1cfd6",
        "lineage": "517835bce9b70a550171f6f57a595d7265bf0e21056310e25f3e9b2997d7500b",
    },
}
CHECKPOINT_ROWS = 1024


def sha256_file(path: Path) -> str:
    digest = sha256_state(path)
    return digest.hexdigest()


def sha256_state(path: Path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest


def build_passage_database(
    zip_path: Path,
    member_suffix: str,
    database_path: Path,
    *,
    expected_count: int,
) -> None:
    if database_path.exists():
        raise RuntimeError(f"APPEND_ONLY_OUTPUT_COLLISION:{database_path}")
    connection = sqlite3.connect(database_path)
    try:
        connection.execute("PRAGMA journal_mode=DELETE")
        connection.execute("PRAGMA synchronous=FULL")
        connection.execute("PRAGMA temp_store=FILE")
        connection.execute(
            "CREATE TABLE passages ("
            "passage_id TEXT PRIMARY KEY COLLATE BINARY,"
            "passage_payload_sha256 TEXT NOT NULL,"
            "document_id TEXT NOT NULL,"
            "embedding_input_text TEXT NOT NULL,"
            "embedding_token_count INTEGER NOT NULL"
            ") WITHOUT ROWID"
        )
        inserted = 0
        pending: list[tuple[str, str, str, str, int]] = []
        with zipfile.ZipFile(zip_path) as archive:
            matches = [name for name in archive.namelist() if name.endswith(member_suffix)]
            if len(matches) != 1:
                raise RuntimeError(f"passage member cardinality {member_suffix}:{matches}")
            with archive.open(matches[0]) as stream:
                for raw in stream:
                    record = json.loads(raw)
                    token_count = int(record["embedding_token_count"])
                    if token_count > 192:
                        raise RuntimeError(f"passage token limit exceeded:{record['passage_id']}:{token_count}")
                    pending.append(
                        (
                            str(record["passage_id"]),
                            str(record["passage_payload_sha256"]),
                            str(record["document_id"]),
                            str(record["embedding_input_text"]),
                            token_count,
                        )
                    )
                    if len(pending) == 5000:
                        connection.executemany("INSERT INTO passages VALUES (?,?,?,?,?)", pending)
                        connection.commit()
                        inserted += len(pending)
                        pending.clear()
                        print(json.dumps({"phase": "passage_db", "inserted": inserted}), flush=True)
        if pending:
            connection.executemany("INSERT INTO passages VALUES (?,?,?,?,?)", pending)
            connection.commit()
            inserted += len(pending)
        observed = int(connection.execute("SELECT COUNT(*) FROM passages").fetchone()[0])
        if observed != expected_count or inserted != expected_count:
            raise RuntimeError(f"passage database count mismatch:{inserted}:{observed}:{expected_count}")
        integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
        if integrity != "ok":
            raise RuntimeError(f"passage database integrity failure:{integrity}")
    finally:
        connection.close()


def iter_database_passages(database_path: Path, after_passage_id: str | None = None):
    connection = sqlite3.connect(database_path)
    try:
        if after_passage_id is None:
            cursor = connection.execute(
                "SELECT passage_id,passage_payload_sha256,document_id,embedding_input_text,embedding_token_count "
                "FROM passages ORDER BY passage_id COLLATE BINARY"
            )
        else:
            cursor = connection.execute(
                "SELECT passage_id,passage_payload_sha256,document_id,embedding_input_text,embedding_token_count "
                "FROM passages WHERE passage_id>? ORDER BY passage_id COLLATE BINARY",
                (after_passage_id,),
            )
        yield from cursor
    finally:
        connection.close()


def make_checkpoint(payload: dict[str, object]) -> dict[str, object]:
    result = dict(payload)
    result["checkpoint_sha256"] = canonical_sha256(payload)
    return result


def load_checkpoints(path: Path) -> list[dict[str, object]]:
    checkpoints = []
    if not path.exists():
        return checkpoints
    for line in path.read_text(encoding="utf-8").splitlines():
        record = json.loads(line)
        claimed = record.pop("checkpoint_sha256")
        if canonical_sha256(record) != claimed:
            raise RuntimeError("checkpoint identity mismatch")
        record["checkpoint_sha256"] = claimed
        checkpoints.append(record)
    return checkpoints


def append_checkpoint(path: Path, payload: dict[str, object]) -> dict[str, object]:
    record = make_checkpoint(payload)
    with path.open("ab") as stream:
        stream.write((json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8"))
        stream.flush()
        os.fsync(stream.fileno())
    return record


def write_new_json(path: Path, payload: object) -> None:
    if path.exists():
        raise RuntimeError(f"APPEND_ONLY_OUTPUT_COLLISION:{path}")
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")


def process_space(
    *,
    root: Path,
    zip_path: Path,
    space: str,
    model: object,
    tokenizer: object,
    embedding_configuration_id: str,
    runtime_receipt_sha256: str,
    model_weight_sha256: str,
) -> dict[str, object]:
    spec = SPACES[space]
    output_dir = root / "embeddings" / space
    output_dir.mkdir(parents=True, exist_ok=True)
    generation_receipt = output_dir / "embedding_generation_receipt.json"
    if generation_receipt.exists():
        result = json.loads(generation_receipt.read_text(encoding="utf-8"))
        if result["status"] != "PASS":
            raise RuntimeError(f"existing generation receipt not PASS:{space}")
        return result
    database_path = root / "work" / f"{space}_passages.sqlite3"
    database_receipt = root / "work" / f"{space}_passages_database_receipt.json"
    if not database_receipt.exists():
        if database_path.exists():
            raise RuntimeError(f"incomplete passage database requires review:{database_path}")
        build_passage_database(zip_path, f"/{space}/passages.jsonl", database_path, expected_count=int(spec["count"]))
        write_new_json(
            database_receipt,
            {
                "schema": "cp0-08-11-r001-a003-passage-database-receipt-v1",
                "artifact_space": space,
                "passage_count": spec["count"],
                "database_byte_count": database_path.stat().st_size,
                "database_sha256": sha256_file(database_path),
                "status": "PASS",
            },
        )
    else:
        database_state = json.loads(database_receipt.read_text(encoding="utf-8"))
        if database_state["database_sha256"] != sha256_file(database_path):
            raise RuntimeError(f"passage database resume identity mismatch:{space}")
    matrix_path = output_dir / "embeddings.f32le"
    row_map_path = output_dir / "passage_row_map.jsonl"
    checkpoint_path = output_dir / "progress_checkpoints.jsonl"
    checkpoints = load_checkpoints(checkpoint_path)
    if checkpoints:
        last = checkpoints[-1]
        if (
            last["artifact_space"] != space
            or last["embedding_configuration_id"] != embedding_configuration_id
            or last["runtime_freeze_receipt_sha256"] != runtime_receipt_sha256
            or last["model_weight_sha256"] != model_weight_sha256
            or last["parent_passage_inventory_sha256"] != spec["inventory"]
        ):
            raise RuntimeError(f"checkpoint binding mismatch:{space}")
        completed = int(last["completed_rows"])
        last_passage_id = str(last["last_passage_id"])
        if matrix_path.stat().st_size != int(last["matrix_byte_count"]):
            raise RuntimeError(f"matrix resume length mismatch:{space}")
        if sha256_file(matrix_path) != last["matrix_prefix_sha256"]:
            raise RuntimeError(f"matrix resume hash mismatch:{space}")
        if sha256_file(row_map_path) != last["row_map_prefix_sha256"]:
            raise RuntimeError(f"row-map resume hash mismatch:{space}")
        norm_min = float(last["norm_min"])
        norm_sum = float(last["norm_sum"])
        norm_max = float(last["norm_max"])
        matrix_hasher = sha256_state(matrix_path)
        row_hasher = sha256_state(row_map_path)
        matrix_stream = matrix_path.open("ab")
        row_stream = row_map_path.open("ab")
    else:
        completed = 0
        last_passage_id = None
        norm_min = float("inf")
        norm_sum = 0.0
        norm_max = 0.0
        matrix_hasher = hashlib.sha256()
        row_hasher = hashlib.sha256()
        matrix_stream = matrix_path.open("xb")
        row_stream = row_map_path.open("xb")
    start = time.monotonic()
    try:
        batch = []
        for record in iter_database_passages(database_path, last_passage_id):
            batch.append(record)
            if len(batch) == BATCH_SIZE:
                completed, last_passage_id, norm_min, norm_sum, norm_max = _write_batch(
                    batch,
                    completed,
                    model,
                    tokenizer,
                    matrix_stream,
                    row_stream,
                    matrix_hasher,
                    row_hasher,
                    norm_min,
                    norm_sum,
                    norm_max,
                )
                batch.clear()
                if completed % CHECKPOINT_ROWS == 0:
                    _checkpoint(
                        checkpoint_path,
                        matrix_stream,
                        row_stream,
                        space,
                        completed,
                        last_passage_id,
                        matrix_hasher,
                        row_hasher,
                        norm_min,
                        norm_sum,
                        norm_max,
                        embedding_configuration_id,
                        runtime_receipt_sha256,
                        model_weight_sha256,
                        str(spec["inventory"]),
                    )
                    elapsed = time.monotonic() - start
                    print(
                        json.dumps(
                            {
                                "phase": "embedding",
                                "artifact_space": space,
                                "completed_rows": completed,
                                "total_rows": spec["count"],
                                "elapsed_seconds": elapsed,
                                "rows_per_second": completed / elapsed if elapsed else None,
                            }
                        ),
                        flush=True,
                    )
        if batch:
            completed, last_passage_id, norm_min, norm_sum, norm_max = _write_batch(
                batch,
                completed,
                model,
                tokenizer,
                matrix_stream,
                row_stream,
                matrix_hasher,
                row_hasher,
                norm_min,
                norm_sum,
                norm_max,
            )
        if not checkpoints or int(load_checkpoints(checkpoint_path)[-1]["completed_rows"]) != completed:
            _checkpoint(
                checkpoint_path,
                matrix_stream,
                row_stream,
                space,
                completed,
                last_passage_id,
                matrix_hasher,
                row_hasher,
                norm_min,
                norm_sum,
                norm_max,
                embedding_configuration_id,
                runtime_receipt_sha256,
                model_weight_sha256,
                str(spec["inventory"]),
            )
    finally:
        matrix_stream.close()
        row_stream.close()
    expected_bytes = int(spec["count"]) * OUTPUT_DIMENSION * 4
    if completed != int(spec["count"]) or matrix_path.stat().st_size != expected_bytes:
        raise RuntimeError(f"embedding final reconciliation failure:{space}:{completed}:{matrix_path.stat().st_size}")
    result = {
        "schema": "cp0-08-11-r001-a003-embedding-generation-receipt-v1",
        "artifact_space": space,
        "parent_passage_inventory_sha256": spec["inventory"],
        "parent_passage_lineage_sha256": spec["lineage"],
        "embedding_configuration_id": embedding_configuration_id,
        "model_weight_sha256": model_weight_sha256,
        "row_count": completed,
        "dimension": OUTPUT_DIMENSION,
        "dtype": "float32",
        "endianness": "little",
        "row_order": "passage_id ascending",
        "row_map_byte_count": row_map_path.stat().st_size,
        "row_map_sha256": row_hasher.hexdigest(),
        "matrix_byte_count": matrix_path.stat().st_size,
        "matrix_sha256": matrix_hasher.hexdigest(),
        "norm_diagnostics": {
            "minimum": norm_min,
            "mean": norm_sum / completed,
            "maximum": norm_max,
        },
        "checkpoint_count": len(load_checkpoints(checkpoint_path)),
        "status": "PASS",
    }
    write_new_json(generation_receipt, result)
    (output_dir / "embeddings.f32le.sha256").write_text(
        f"{result['matrix_sha256']}  embeddings.f32le\n", encoding="utf-8", newline="\n"
    )
    (output_dir / "passage_row_map.jsonl.sha256").write_text(
        f"{result['row_map_sha256']}  passage_row_map.jsonl\n", encoding="utf-8", newline="\n"
    )
    return result


def _write_batch(
    batch,
    completed,
    model,
    tokenizer,
    matrix_stream,
    row_stream,
    matrix_hasher,
    row_hasher,
    norm_min,
    norm_sum,
    norm_max,
):
    texts = [str(record[3]) for record in batch]
    vectors = embed_text_batch(model, tokenizer, texts, max_tokens=192)
    if vectors.shape != (len(batch), OUTPUT_DIMENSION) or vectors.dtype != np.dtype("<f4"):
        raise RuntimeError(f"invalid embedding batch shape/dtype:{vectors.shape}:{vectors.dtype}")
    norms = np.linalg.norm(vectors, axis=1)
    if not np.isfinite(vectors).all() or not np.all(np.abs(norms - 1.0) <= 1e-5):
        raise RuntimeError("BLOCKED_INVALID_EMBEDDING_VECTOR")
    matrix_bytes = vectors.tobytes(order="C")
    matrix_stream.write(matrix_bytes)
    matrix_hasher.update(matrix_bytes)
    for offset, record in enumerate(batch):
        line = (
            json.dumps(
                make_row_record(completed + offset, str(record[0]), str(record[1]), str(record[2])),
                sort_keys=True,
                separators=(",", ":"),
            )
            + "\n"
        ).encode("utf-8")
        row_stream.write(line)
        row_hasher.update(line)
    completed += len(batch)
    return (
        completed,
        str(batch[-1][0]),
        min(norm_min, float(norms.min())),
        norm_sum + float(norms.astype(np.float64).sum()),
        max(norm_max, float(norms.max())),
    )


def _checkpoint(
    checkpoint_path,
    matrix_stream,
    row_stream,
    space,
    completed,
    last_passage_id,
    matrix_hasher,
    row_hasher,
    norm_min,
    norm_sum,
    norm_max,
    embedding_configuration_id,
    runtime_receipt_sha256,
    model_weight_sha256,
    parent_inventory,
):
    matrix_stream.flush()
    row_stream.flush()
    os.fsync(matrix_stream.fileno())
    os.fsync(row_stream.fileno())
    append_checkpoint(
        checkpoint_path,
        {
            "artifact_space": space,
            "completed_rows": completed,
            "last_passage_id": last_passage_id,
            "matrix_byte_count": completed * OUTPUT_DIMENSION * 4,
            "matrix_prefix_sha256": matrix_hasher.copy().hexdigest(),
            "row_map_prefix_sha256": row_hasher.copy().hexdigest(),
            "norm_min": norm_min,
            "norm_sum": norm_sum,
            "norm_max": norm_max,
            "embedding_configuration_id": embedding_configuration_id,
            "runtime_freeze_receipt_sha256": runtime_receipt_sha256,
            "model_weight_sha256": model_weight_sha256,
            "parent_passage_inventory_sha256": parent_inventory,
        },
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--m002-zip", type=Path, required=True)
    parser.add_argument("--model-dir", type=Path, required=True)
    args = parser.parse_args()
    configure_determinism()
    marker = args.root / "runtime" / "FORMAL_EMBEDDING_EXECUTION_STARTED.json"
    runtime_receipt = args.root / "runtime" / "RUNTIME_FREEZE_RECEIPT.json"
    if not marker.exists() or not runtime_receipt.exists():
        raise SystemExit("FORMAL_RUNTIME_FREEZE_MARKERS_MISSING")
    runtime = json.loads(runtime_receipt.read_text(encoding="utf-8"))
    embedding_configuration_id = runtime["embedding_configuration_id"]
    runtime_receipt_sha256 = sha256_file(runtime_receipt)
    model_registry = json.loads((args.root / "model" / "MODEL_WEIGHT_REGISTRY.json").read_text(encoding="utf-8"))
    model_weight_sha256 = next(
        record["sha256"] for record in model_registry["files"] if record["filename"] == "model.safetensors"
    )
    tokenizer = AutoTokenizer.from_pretrained(args.model_dir, local_files_only=True)
    model = AutoModel.from_pretrained(args.model_dir, local_files_only=True, attn_implementation="eager")
    model.eval()
    model = model.to(device="cuda:0", dtype=torch.float32)
    results = []
    for space in ("rgbn", "hqan", "rgbc"):
        results.append(
            process_space(
                root=args.root,
                zip_path=args.m002_zip,
                space=space,
                model=model,
                tokenizer=tokenizer,
                embedding_configuration_id=embedding_configuration_id,
                runtime_receipt_sha256=runtime_receipt_sha256,
                model_weight_sha256=model_weight_sha256,
            )
        )
        print(json.dumps({"phase": "space_complete", "artifact_space": space, "status": "PASS"}), flush=True)
    print(json.dumps({"status": "PASS", "spaces": [item["artifact_space"] for item in results]}), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
