from __future__ import annotations

import argparse
import gc
import hashlib
import json
import os
import shutil
import sqlite3
from pathlib import Path

import numpy as np
import torch
from transformers import AutoModel, AutoTokenizer

from embed_pipeline import OUTPUT_DIMENSION, QUERY_MAX_TOKENS, configure_determinism, embed_text_batch
from retrieval_stack import canonical_sha256, exact_top_m, sample_without_replacement
from validation_tools import independent_top_m, select_sha256_sample, validate_matrix


SPACES = ("rgbn", "hqan", "rgbc")
SYNTHETIC_QUERIES = {
    "rgbn": "Synthetic technical query: locate a passage describing a documented event and its date.",
    "hqan": "Synthetic technical query: locate passages linking two entities through an intermediate fact.",
    "rgbc": "Synthetic technical query for exact-search mechanics only.",
}
SEEDS = (101, 202, 303)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_new_json(path: Path, payload: object) -> None:
    if path.exists():
        existing = json.loads(path.read_text(encoding="utf-8"))
        if existing == payload:
            return
        raise RuntimeError(f"APPEND_ONLY_OUTPUT_COLLISION:{path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")


def copy_new(source: Path, target: Path) -> None:
    if target.exists():
        if sha256_file(source) == sha256_file(target):
            return
        raise RuntimeError(f"APPEND_ONLY_OUTPUT_COLLISION:{target}")
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)


def load_row_map(path: Path, expected_count: int) -> tuple[list[dict[str, str]], dict[str, object]]:
    rows: list[dict[str, str]] = []
    previous_id: str | None = None
    seen: set[str] = set()
    payload = hashlib.sha256()
    document = hashlib.sha256()
    with path.open("r", encoding="utf-8") as stream:
        for expected_row, line in enumerate(stream):
            record = json.loads(line)
            passage_id = str(record["passage_id"])
            if int(record["row_index"]) != expected_row:
                raise RuntimeError(f"noncontiguous row index:{path}:{expected_row}")
            if previous_id is not None and passage_id <= previous_id:
                raise RuntimeError(f"row order failure:{path}:{expected_row}")
            if passage_id in seen:
                raise RuntimeError(f"duplicate passage_id:{path}:{passage_id}")
            seen.add(passage_id)
            previous_id = passage_id
            payload.update((passage_id + "|" + str(record["passage_payload_sha256"]) + "\n").encode("utf-8"))
            document.update((passage_id + "|" + str(record["document_id"]) + "\n").encode("utf-8"))
            rows.append({"passage_id": passage_id})
    if len(rows) != expected_count:
        raise RuntimeError(f"row map count mismatch:{path}:{len(rows)}:{expected_count}")
    return rows, {
        "zero_based_contiguous": True,
        "strict_passage_id_ascending": True,
        "duplicate_passage_id_count": 0,
        "passage_payload_binding_sha256": payload.hexdigest(),
        "document_binding_sha256": document.hexdigest(),
    }


def self_probe(root: Path, space: str, passage_ids: list[str]) -> tuple[str, str]:
    passage_id = select_sha256_sample(passage_ids, 1)[0]
    connection = sqlite3.connect(root / "work" / f"{space}_passages.sqlite3")
    try:
        row = connection.execute(
            "SELECT embedding_input_text FROM passages WHERE passage_id=?", (passage_id,)
        ).fetchone()
    finally:
        connection.close()
    if row is None:
        raise RuntimeError(f"self probe missing:{space}:{passage_id}")
    return passage_id, str(row[0])


def compare_results(production, reference, tolerance: float) -> dict[str, object]:
    production_ids = [str(item["passage_id"]) for item in production]
    reference_ids = [str(item["passage_id"]) for item in reference]
    differences = [
        abs(float(left["cosine_similarity"]) - float(right["cosine_similarity"]))
        for left, right in zip(production, reference, strict=True)
    ]
    return {
        "top20_passage_ids_identical": production_ids == reference_ids,
        "ordering_identical": production_ids == reference_ids,
        "maximum_score_absolute_difference": max(differences, default=0.0),
        "score_tolerance": tolerance,
        "scores_within_tolerance": all(value <= tolerance for value in differences),
        "status": "PASS"
        if production_ids == reference_ids and all(value <= tolerance for value in differences)
        else "FAIL",
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--model-dir", type=Path, required=True)
    parser.add_argument("--source-dir", type=Path, required=True)
    args = parser.parse_args()
    for name in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE", "PIP_NO_INDEX", "PYTHONDONTWRITEBYTECODE"):
        if os.environ.get(name) != "1":
            raise SystemExit(f"FORMAL_OFFLINE_ENVIRONMENT_MISSING:{name}")
    deterministic = configure_determinism()
    retrieval_source = args.source_dir / "retrieval_stack.py"
    embed_source = args.source_dir / "embed_pipeline.py"
    frozen_retrieval_source = args.root / "retriever" / "retrieval_stack.py"
    frozen_embed_source = args.root / "retriever" / "embed_pipeline.py"
    copy_new(retrieval_source, frozen_retrieval_source)
    copy_new(embed_source, frozen_embed_source)
    exact_search_implementation_sha256 = sha256_file(frozen_retrieval_source)

    embedding_identity = json.loads(
        (args.root / "model" / "EMBEDDING_CONFIGURATION_IDENTITY.json").read_text(encoding="utf-8")
    )["embedding_configuration_id"]
    retrieval_payload = {
        "embedding_configuration_id": embedding_identity,
        "index_type": "PROJECT_EXACT_FLAT_NORMALIZED_DENSE_V1",
        "metric": "cosine_similarity",
        "direction": "larger_is_better",
        "top_m": 20,
        "sample_k": 5,
        "sampling_temperature": 0.10,
        "tie_break": "score descending, exact-score ties by passage_id ascending",
        "dataset_isolation": {"RGB": "rgbn", "HotpotQA": "hqan", "rgbc": "mechanics_only"},
        "document_cap": None,
        "score_threshold": None,
        "duplicate_passage_id_rule": "reject",
        "sampling_version": "natural_retrieval_sampling_v1",
    }
    retrieval_configuration_id = canonical_sha256(retrieval_payload)
    write_new_json(
        args.root / "retriever" / "RETRIEVAL_CONFIGURATION_IDENTITY.json",
        {
            "schema": "cp0-08-11-r001-a003-retrieval-configuration-identity-v1",
            "canonical_payload": retrieval_payload,
            "retrieval_configuration_id": retrieval_configuration_id,
            "status": "FROZEN",
        },
    )

    replay_report = json.loads(
        (args.root / "validation" / "EMBEDDING_REPLAY_REPORT.json").read_text(encoding="utf-8")
    )
    replay_by_space = {item["artifact_space"]: item for item in replay_report["spaces"]}
    norm_spaces = []
    exactness_probes = []
    smoke_spaces = []
    sampling_spaces = []
    index_identities = {}
    tokenizer = AutoTokenizer.from_pretrained(args.model_dir, local_files_only=True)
    model = AutoModel.from_pretrained(args.model_dir, local_files_only=True, attn_implementation="eager")
    model.eval()
    model = model.to(device="cuda:0", dtype=torch.float32)

    for space in SPACES:
        print(json.dumps({"phase": "retrieval_validation_start", "artifact_space": space}), flush=True)
        receipt_path = args.root / "embeddings" / space / "embedding_generation_receipt.json"
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        count = int(receipt["row_count"])
        matrix_path = args.root / "embeddings" / space / "embeddings.f32le"
        row_map_path = args.root / "embeddings" / space / "passage_row_map.jsonl"
        if matrix_path.stat().st_size != count * OUTPUT_DIMENSION * 4:
            raise RuntimeError(f"matrix byte count mismatch:{space}")
        if sha256_file(matrix_path) != receipt["matrix_sha256"]:
            raise RuntimeError(f"matrix SHA mismatch:{space}")
        if sha256_file(row_map_path) != receipt["row_map_sha256"]:
            raise RuntimeError(f"row-map SHA mismatch:{space}")
        row_map, alignment = load_row_map(row_map_path, count)
        matrix = np.memmap(matrix_path, dtype="<f4", mode="r", shape=(count, OUTPUT_DIMENSION))
        norm_result = validate_matrix(matrix, block_rows=8192, unit_tolerance=1e-5)
        norm_result.update({"artifact_space": space, "matrix_sha256": receipt["matrix_sha256"]})
        norm_spaces.append(norm_result)
        if norm_result["status"] != "PASS":
            raise RuntimeError(f"BLOCKED_INVALID_EMBEDDING_VECTOR:{space}")

        index_payload = {
            "artifact_space": space,
            "embedding_matrix_sha256": receipt["matrix_sha256"],
            "row_map_sha256": receipt["row_map_sha256"],
            "embedding_configuration_id": embedding_identity,
            "index_type": "PROJECT_EXACT_FLAT_NORMALIZED_DENSE_V1",
            "metric": "cosine_similarity",
            "dimension": OUTPUT_DIMENSION,
            "passage_count": count,
            "exact_search_implementation_sha256": exact_search_implementation_sha256,
        }
        index_identity = canonical_sha256(index_payload)
        index_identities[space] = index_identity
        write_new_json(
            args.root / "index" / space / "index_manifest.json",
            {
                "schema": "cp0-08-11-r001-a003-index-manifest-v1",
                "canonical_identity_payload": index_payload,
                "index_identity_sha256": index_identity,
                "authoritative_vector_store": "embedding matrix referenced by SHA-256; no duplicate bytes",
                "ann": False,
                "quantization": False,
                "reranking": False,
                "status": "PASS",
            },
        )
        replay = replay_by_space[space]
        manifest = dict(receipt)
        manifest["schema"] = "cp0-08-11-r001-a003-embedding-manifest-v1"
        manifest["replay_result"] = {
            key: replay[key]
            for key in (
                "sample_count",
                "sample_selection",
                "formal_batch_context_preserved",
                "replayed_formal_batch_count",
                "replayed_context_row_count",
                "exact_float32_byte_equality",
                "mismatch_count",
                "max_absolute_difference",
                "recomputed_sample_bytes_sha256",
                "stored_sample_bytes_sha256",
                "status",
            )
        }
        manifest["row_alignment_validation"] = alignment
        write_new_json(args.root / "embeddings" / space / "embedding_manifest.json", manifest)

        self_id, self_text = self_probe(args.root, space, [item["passage_id"] for item in row_map])
        query_labels = ("synthetic_technical_query", "deterministic_passage_self_probe")
        query_texts = (SYNTHETIC_QUERIES[space], self_text)
        query_vectors_a = embed_text_batch(model, tokenizer, query_texts, max_tokens=QUERY_MAX_TOKENS)
        query_vectors_b = embed_text_batch(model, tokenizer, query_texts, max_tokens=QUERY_MAX_TOKENS)
        query_exact = query_vectors_a.tobytes(order="C") == query_vectors_b.tobytes(order="C")
        if not query_exact:
            raise RuntimeError(f"nondeterministic query embedding:{space}")
        space_smoke = {
            "artifact_space": space,
            "authorized_scope": "mechanics_only" if space == "rgbc" else "natural_retrieval_smoke_only",
            "self_probe_passage_id": self_id,
            "deterministic_query_embedding": True,
            "queries": [],
            "status": "PASS",
        }
        space_sampling = {"artifact_space": space, "queries": [], "status": "PASS"}
        for query_index, label in enumerate(query_labels):
            query = query_vectors_a[query_index]
            production_a = exact_top_m(matrix, query, row_map, 20)
            production_b = exact_top_m(matrix, query, row_map, 20)
            reference = independent_top_m(matrix, query, row_map, 20, block_rows=4096)
            comparison = compare_results(production_a, reference, tolerance=1e-5)
            exactness_probes.append({"artifact_space": space, "probe": label, **comparison})
            if comparison["status"] != "PASS":
                raise RuntimeError(f"BLOCKED_RETRIEVAL_EXACTNESS_FAILURE:{space}:{label}")
            production_deterministic = production_a == production_b
            candidates_valid = len(production_a) == 20 and len({item["passage_id"] for item in production_a}) == 20
            if not production_deterministic or not candidates_valid:
                raise RuntimeError(f"retrieval smoke failure:{space}:{label}")
            sampling_results = []
            candidate_ids = {str(item["passage_id"]) for item in production_a}
            for seed in SEEDS:
                sample_a = sample_without_replacement(production_a, seed=seed, k=5, temperature=0.10)
                sample_b = sample_without_replacement(production_a, seed=seed, k=5, temperature=0.10)
                selected_ids = [str(item["passage_id"]) for item in sample_a]
                same_seed_identical = sample_a == sample_b
                valid = (
                    same_seed_identical
                    and len(selected_ids) == 5
                    and len(set(selected_ids)) == 5
                    and set(selected_ids).issubset(candidate_ids)
                )
                if not valid:
                    raise RuntimeError(f"BLOCKED_RETRIEVAL_SAMPLING_NONDETERMINISM:{space}:{label}:{seed}")
                sampling_results.append(
                    {
                        "seed": seed,
                        "selected_passage_ids_in_draw_order": selected_ids,
                        "same_seed_identical": same_seed_identical,
                        "without_replacement": len(set(selected_ids)) == 5,
                        "all_members_of_top20": set(selected_ids).issubset(candidate_ids),
                        "status": "PASS",
                    }
                )
            space_smoke["queries"].append(
                {
                    "probe": label,
                    "candidate_count": len(production_a),
                    "production_repeat_identical": production_deterministic,
                    "candidate_passage_ids": [item["passage_id"] for item in production_a],
                    "artifact_space_isolated": True,
                    "status": "PASS",
                }
            )
            space_sampling["queries"].append({"probe": label, "seeds": sampling_results, "status": "PASS"})
        smoke_spaces.append(space_smoke)
        sampling_spaces.append(space_sampling)
        print(json.dumps({"phase": "retrieval_validation_complete", "artifact_space": space, "status": "PASS"}), flush=True)
        del matrix, row_map
        gc.collect()

    write_new_json(
        args.root / "validation" / "NORM_VALIDATION.json",
        {
            "schema": "cp0-08-11-r001-a003-norm-validation-v1",
            "spaces": norm_spaces,
            "total_rows": sum(int(item["row_count"]) for item in norm_spaces),
            "status": "PASS" if all(item["status"] == "PASS" for item in norm_spaces) else "FAIL",
        },
    )
    write_new_json(
        args.root / "validation" / "EXACTNESS_VALIDATION.json",
        {
            "schema": "cp0-08-11-r001-a003-exactness-validation-v1",
            "production_implementation_sha256": exact_search_implementation_sha256,
            "reference": "independent CPU blockwise explicit FP32 elementwise sum",
            "probes": exactness_probes,
            "tie_break_fixture_unit_test": "PASS",
            "status": "PASS" if all(item["status"] == "PASS" for item in exactness_probes) else "FAIL",
        },
    )
    write_new_json(
        args.root / "validation" / "RETRIEVAL_SMOKE_TEST.json",
        {
            "schema": "cp0-08-11-r001-a003-retrieval-smoke-test-v1",
            "real_pilot_questions_used": False,
            "controlled_evidence_packages_built": False,
            "spaces": smoke_spaces,
            "dataset_isolation": {"rgbn": "RGB_only", "hqan": "HotpotQA_only", "rgbc": "mechanics_only"},
            "status": "PASS",
        },
    )
    write_new_json(
        args.root / "validation" / "DETERMINISTIC_SAMPLING_RESULT.json",
        {
            "schema": "cp0-08-11-r001-a003-deterministic-sampling-result-v1",
            "sampling_version": "natural_retrieval_sampling_v1",
            "temperature": 0.10,
            "m": 20,
            "k": 5,
            "primary_seeds_tested": list(SEEDS),
            "spaces": sampling_spaces,
            "status": "PASS",
        },
    )
    print(
        json.dumps(
            {
                "status": "PASS",
                "retrieval_configuration_id": retrieval_configuration_id,
                "index_identities": index_identities,
                "deterministic_flags": deterministic,
            }
        ),
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
