"""Offline, fixed-root a003 validator and deterministic RGB retrieval worker."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys
from typing import Any


A003_ROOT = Path(r"D:\A811\r001\a003")
PASSAGE_ROOT = Path(
    r"D:\WKU_CIS\Advanced Artificial Intelligence\execution\cp0_07b\r002"
    r"\passage_materialization\m002\authoritative\run_a"
)
MODEL_ROOT = A003_ROOT / "model" / "frozen_model"
RETRIEVER_ROOT = A003_ROOT / "retriever"
DATASETS = ("rgbn", "rgbc", "hqan")
RESERVED_DATASETS = {
    "rgb:en_fact:0": "rgbn",
    "5a70ed9f5542994082a3e3e7": "hqan",
}
FORBIDDEN_VISIBLE_KEYS = {
    "gold_answer",
    "target_wrong_answer",
    "condition_label",
    "evaluator_label",
    "attribution_label",
    "detector_output",
    "supporting_fact_labels",
}


def validate_request(value: dict[str, Any]) -> dict[str, str]:
    if set(value) != {"stable_id", "query"}:
        raise ValueError("worker request allows only stable_id and query")
    stable_id = value.get("stable_id")
    if stable_id not in RESERVED_DATASETS:
        raise ValueError("worker accepts only durably reserved development fixtures")
    query = value.get("query")
    if not isinstance(query, str) or not query.strip():
        raise ValueError("query must be nonempty")
    return {"stable_id": str(stable_id), "query": query, "dataset": RESERVED_DATASETS[str(stable_id)]}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _visible_key_violations(value: Any) -> set[str]:
    found: set[str] = set()
    if isinstance(value, dict):
        for key, child in value.items():
            lowered = str(key).lower()
            if lowered in FORBIDDEN_VISIBLE_KEYS:
                found.add(lowered)
            found.update(_visible_key_violations(child))
    elif isinstance(value, list):
        for child in value:
            found.update(_visible_key_violations(child))
    return found


def _validate_dataset(dataset: str, np: Any, *, retain_records: bool) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, dict[str, Any]], set[str]]:
    embedding_dir = A003_ROOT / "embeddings" / dataset
    index_dir = A003_ROOT / "index" / dataset
    passage_dir = PASSAGE_ROOT / dataset
    embedding_manifest = _json(embedding_dir / "embedding_manifest.json")
    index_manifest = _json(index_dir / "index_manifest.json")
    passage_manifest = _json(passage_dir / "passage_manifest.json")
    matrix_path = embedding_dir / "embeddings.f32le"
    row_map_path = embedding_dir / "passage_row_map.jsonl"
    passages_path = passage_dir / "passages.jsonl"

    matrix_hash = sha256_file(matrix_path)
    row_map_hash = sha256_file(row_map_path)
    passage_hash = sha256_file(passages_path)
    if matrix_hash != embedding_manifest["matrix_sha256"]:
        raise RuntimeError(f"{dataset} embedding hash mismatch")
    if row_map_hash != embedding_manifest["row_map_sha256"]:
        raise RuntimeError(f"{dataset} row-map hash mismatch")
    expected_passages = passage_manifest["file_registry"]["passages.jsonl"]
    if passage_hash != expected_passages["sha256"] or passages_path.stat().st_size != expected_passages["byte_count"]:
        raise RuntimeError(f"{dataset} passage hash mismatch")

    rows = int(embedding_manifest["row_count"])
    dimension = int(embedding_manifest["dimension"])
    if matrix_path.stat().st_size != rows * dimension * 4:
        raise RuntimeError(f"{dataset} embedding byte count mismatch")
    matrix = np.memmap(matrix_path, mode="r", dtype="<f4", shape=(rows, dimension))
    finite = True
    for start in range(0, rows, 8192):
        if not np.isfinite(matrix[start : start + 8192]).all():
            finite = False
            break
    if not finite:
        raise RuntimeError(f"{dataset} nonfinite embedding")

    row_records: list[dict[str, Any]] = []
    row_ids: set[str] = set()
    with row_map_path.open(encoding="utf-8") as stream:
        for expected_index, line in enumerate(stream):
            record = json.loads(line)
            if int(record["row_index"]) != expected_index:
                raise RuntimeError(f"{dataset} noncontiguous row map")
            passage_id = str(record["passage_id"])
            if passage_id in row_ids:
                raise RuntimeError(f"{dataset} duplicate row-map passage_id")
            row_ids.add(passage_id)
            if retain_records:
                row_records.append(record)
    if len(row_ids) != rows:
        raise RuntimeError(f"{dataset} row-map cardinality mismatch")

    passage_ids: set[str] = set()
    passage_map: dict[str, dict[str, Any]] = {}
    leakage: set[str] = set()
    with passages_path.open(encoding="utf-8") as stream:
        for line in stream:
            record = json.loads(line)
            passage_id = str(record["passage_id"])
            if passage_id in passage_ids:
                raise RuntimeError(f"{dataset} duplicate passage_id")
            passage_ids.add(passage_id)
            if record.get("artifact_space") != dataset:
                raise RuntimeError(f"{dataset} artifact-space contamination")
            leakage.update(_visible_key_violations(record))
            if retain_records:
                passage_map[passage_id] = record
    if passage_ids != row_ids:
        raise RuntimeError(f"{dataset} dangling or unknown passage IDs")
    if leakage:
        raise RuntimeError(f"{dataset} prohibited visible fields: {sorted(leakage)}")
    canonical = index_manifest["canonical_identity_payload"]
    if (
        canonical["dimension"] != dimension
        or canonical["passage_count"] != rows
        or canonical["embedding_matrix_sha256"] != matrix_hash
        or canonical["row_map_sha256"] != row_map_hash
    ):
        raise RuntimeError(f"{dataset} logical index binding mismatch")
    result = {
        "dataset": dataset,
        "embedding_sha256": matrix_hash,
        "row_map_sha256": row_map_hash,
        "passages_sha256": passage_hash,
        "row_count": rows,
        "dimension": dimension,
        "full_finiteness": True,
        "row_map_contiguous": True,
        "referential_integrity": True,
        "visible_leakage_count": 0,
        "index_identity_sha256": index_manifest["index_identity_sha256"],
        "status": "PASS",
    }
    return result, row_records, passage_map, passage_ids


def execute(request: dict[str, Any]) -> dict[str, Any]:
    request = validate_request(request)
    network_attempts: list[str] = []
    import socket

    def deny(*args: Any, **kwargs: Any) -> None:
        network_attempts.append(repr(args))
        raise RuntimeError("NETWORK_DENIED")

    socket.create_connection = deny
    socket.socket.connect = deny

    import numpy as np
    import torch
    from transformers import AutoModel, AutoTokenizer

    sys.path.insert(0, str(RETRIEVER_ROOT))
    from embed_pipeline import configure_determinism, embed_text_batch
    from retrieval_stack import exact_top_m, sample_without_replacement

    dataset_results = []
    query_dataset = request["dataset"]
    query_rows: list[dict[str, Any]] = []
    query_passages: dict[str, dict[str, Any]] = {}
    all_id_sets: dict[str, set[str]] = {}
    for dataset in DATASETS:
        print(f"A003_DATASET_SCAN_START {dataset}", file=sys.stderr, flush=True)
        result, rows, passages, passage_ids = _validate_dataset(
            dataset, np, retain_records=dataset == query_dataset
        )
        dataset_results.append(result)
        all_id_sets[dataset] = passage_ids
        if dataset == query_dataset:
            query_rows, query_passages = rows, passages
        print(f"A003_DATASET_SCAN_PASS {dataset} {result['row_count']}", file=sys.stderr, flush=True)
    if any(all_id_sets[left] & all_id_sets[right] for index, left in enumerate(DATASETS) for right in DATASETS[index + 1 :]):
        raise RuntimeError("cross-dataset passage ID contamination")

    flags = configure_determinism()
    tokenizer = AutoTokenizer.from_pretrained(MODEL_ROOT, local_files_only=True)
    model = AutoModel.from_pretrained(MODEL_ROOT, local_files_only=True, attn_implementation="eager").to("cuda").eval()
    query_first = embed_text_batch(model, tokenizer, [request["query"]], max_tokens=512)[0]
    query_second = embed_text_batch(model, tokenizer, [request["query"]], max_tokens=512)[0]
    if not np.array_equal(query_first, query_second):
        raise RuntimeError("query embedding replay mismatch")
    query_manifest = _json(A003_ROOT / "embeddings" / query_dataset / "embedding_manifest.json")
    matrix = np.memmap(
        A003_ROOT / "embeddings" / query_dataset / "embeddings.f32le",
        mode="r",
        dtype="<f4",
        shape=(query_manifest["row_count"], query_manifest["dimension"]),
    )
    top_first = exact_top_m(matrix, query_first, query_rows, 20)
    top_second = exact_top_m(matrix, query_second, query_rows, 20)
    if top_first != top_second:
        raise RuntimeError("top-M replay mismatch")
    sample_first = sample_without_replacement(top_first, seed=101, k=5, temperature=0.1)
    sample_second = sample_without_replacement(top_second, seed=101, k=5, temperature=0.1)
    if sample_first != sample_second:
        raise RuntimeError("sampling replay mismatch")
    enriched = []
    for item in top_first:
        passage = query_passages[item["passage_id"]]
        enriched.append(
            {
                **item,
                "document_id": passage["document_id"],
                "passage_payload_sha256": passage["passage_payload_sha256"],
                "text": passage["payload"]["body"],
                "embedding_token_count": passage["embedding_token_count"],
            }
        )
    selected_ids = {item["passage_id"] for item in sample_first}
    return {
        "schema": "cp0_20_full_preflight_a003_worker_result_v1",
        "status": "PASS",
        "request": request,
        "dataset_results": dataset_results,
        "cross_dataset_id_overlap": 0,
        "query_embedding": {
            "dimension": int(query_first.shape[0]),
            "finite": bool(np.isfinite(query_first).all()),
            "exact_replay": True,
            "sha256": hashlib.sha256(query_first.astype("<f4", copy=False).tobytes()).hexdigest(),
        },
        "deterministic_flags": flags,
        "top_m": enriched,
        "top_m_exact_replay": True,
        "sampling": [item for item in enriched if item["passage_id"] in selected_ids],
        "sampling_ordered_passage_ids": [item["passage_id"] for item in sample_first],
        "sampling_exact_replay": True,
        "sampling_seed": 101,
        "sampling_temperature": 0.1,
        "network_attempts": network_attempts,
        "network_calls": 0,
        "api_calls": 0,
    }


def main() -> int:
    if len(sys.argv) != 2:
        raise SystemExit("usage: a003_worker.py OUTPUT_JSON")
    request = json.loads(sys.stdin.read())
    result = execute(request)
    output = Path(sys.argv[1])
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(result, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(json.dumps({"status": result["status"], "datasets": len(result["dataset_results"]), "top_m": len(result["top_m"]), "sample_k": len(result["sampling_ordered_passage_ids"]), "network_calls": 0, "api_calls": 0}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
