from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Mapping, Sequence

import numpy as np


def canonical_json_bytes(payload: object) -> bytes:
    return json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def canonical_sha256(payload: object) -> str:
    return hashlib.sha256(canonical_json_bytes(payload)).hexdigest()


def make_row_record(
    row_index: int,
    passage_id: str,
    passage_payload_sha256: str,
    document_id: str,
) -> dict[str, object]:
    if row_index < 0:
        raise ValueError("row_index must be nonnegative")
    return {
        "row_index": row_index,
        "passage_id": passage_id,
        "passage_payload_sha256": passage_payload_sha256,
        "document_id": document_id,
    }


def exact_top_m(
    matrix: np.ndarray,
    query: np.ndarray,
    row_map: Sequence[Mapping[str, object]],
    m: int,
) -> list[dict[str, object]]:
    if matrix.ndim != 2 or query.ndim != 1 or matrix.shape[1] != query.shape[0]:
        raise ValueError("matrix/query shape mismatch")
    if matrix.shape[0] != len(row_map):
        raise ValueError("matrix/row-map length mismatch")
    if m <= 0 or matrix.shape[0] < m:
        raise ValueError("invalid M for corpus")
    scores = np.asarray(matrix @ query, dtype=np.float32)
    if not np.isfinite(scores).all():
        raise ValueError("nonfinite cosine score")
    if m == scores.size:
        candidate_indices = np.arange(scores.size)
    else:
        threshold = np.partition(scores, scores.size - m)[scores.size - m]
        candidate_indices = np.flatnonzero(scores >= threshold)
    ordered = sorted(
        (int(index) for index in candidate_indices),
        key=lambda index: (-float(scores[index]), str(row_map[index]["passage_id"])),
    )[:m]
    return [
        {
            "row_index": index,
            "passage_id": str(row_map[index]["passage_id"]),
            "cosine_similarity": float(scores[index]),
        }
        for index in ordered
    ]


def deterministic_uniform(seed: int, draw_index: int) -> float:
    canonical = f"natural_retrieval_sampling_v1|{seed}|{draw_index}".encode("utf-8")
    value = int.from_bytes(hashlib.sha256(canonical).digest()[:8], "big", signed=False)
    return value / 2**64


def sample_without_replacement(
    candidates: Sequence[Mapping[str, object]],
    *,
    seed: int,
    k: int,
    temperature: float,
) -> list[dict[str, object]]:
    if k < 0 or k > len(candidates):
        raise ValueError("invalid k")
    if not math.isfinite(temperature) or temperature <= 0:
        raise ValueError("temperature must be positive and finite")
    remaining = [dict(item) for item in candidates]
    passage_ids = [str(item["passage_id"]) for item in remaining]
    if len(passage_ids) != len(set(passage_ids)):
        raise ValueError("duplicate passage_id in candidates")
    selected: list[dict[str, object]] = []
    for draw_index in range(k):
        utilities = [float(item["cosine_similarity"]) for item in remaining]
        if not all(math.isfinite(value) for value in utilities):
            raise ValueError("nonfinite candidate utility")
        maximum = max(utilities)
        weights = [math.exp((value - maximum) / temperature) for value in utilities]
        total = math.fsum(weights)
        target = deterministic_uniform(seed, draw_index) * total
        cumulative = 0.0
        chosen_index = len(remaining) - 1
        for index, weight in enumerate(weights):
            cumulative += weight
            if target < cumulative:
                chosen_index = index
                break
        selected.append(remaining.pop(chosen_index))
    return selected

