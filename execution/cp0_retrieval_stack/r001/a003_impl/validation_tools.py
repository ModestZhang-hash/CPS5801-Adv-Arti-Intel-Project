from __future__ import annotations

import hashlib
import math
from collections.abc import Mapping, Sequence

import numpy as np


def select_sha256_sample(passage_ids: Sequence[str], sample_count: int) -> list[str]:
    if sample_count < 0 or sample_count > len(passage_ids):
        raise ValueError("invalid sample count")
    if len(set(passage_ids)) != len(passage_ids):
        raise ValueError("duplicate passage_id")
    return sorted(
        passage_ids,
        key=lambda value: (hashlib.sha256(value.encode("utf-8")).digest(), value),
    )[:sample_count]


def independent_top_m(
    matrix: np.ndarray,
    query: np.ndarray,
    row_map: Sequence[Mapping[str, object]],
    m: int,
    *,
    block_rows: int = 4096,
) -> list[dict[str, object]]:
    if matrix.ndim != 2 or query.ndim != 1 or matrix.shape[1] != query.shape[0]:
        raise ValueError("matrix/query shape mismatch")
    if matrix.shape[0] != len(row_map):
        raise ValueError("matrix/row-map length mismatch")
    if m <= 0 or m > matrix.shape[0] or block_rows <= 0:
        raise ValueError("invalid M or block size")
    scored: list[tuple[float, str, int]] = []
    query_f32 = np.asarray(query, dtype=np.float32)
    for start in range(0, matrix.shape[0], block_rows):
        stop = min(start + block_rows, matrix.shape[0])
        block = np.asarray(matrix[start:stop], dtype=np.float32)
        # An explicit elementwise reduction is independent of the production BLAS matmul.
        scores = np.sum(block * query_f32[None, :], axis=1, dtype=np.float32)
        if not np.isfinite(scores).all():
            raise ValueError("nonfinite cosine score")
        scored.extend(
            (float(scores[offset]), str(row_map[start + offset]["passage_id"]), start + offset)
            for offset in range(stop - start)
        )
    ordered = sorted(scored, key=lambda item: (-item[0], item[1]))[:m]
    return [
        {
            "row_index": row_index,
            "passage_id": passage_id,
            "cosine_similarity": score,
        }
        for score, passage_id, row_index in ordered
    ]


def validate_matrix(
    matrix: np.ndarray,
    *,
    block_rows: int = 8192,
    unit_tolerance: float = 1e-5,
) -> dict[str, object]:
    if matrix.ndim != 2 or block_rows <= 0 or unit_tolerance < 0:
        raise ValueError("invalid matrix validation arguments")
    norm_minimum = math.inf
    norm_maximum = -math.inf
    norm_sum = 0.0
    invalid_rows = 0
    nonfinite_values = 0
    zero_rows = 0
    for start in range(0, matrix.shape[0], block_rows):
        stop = min(start + block_rows, matrix.shape[0])
        block = np.asarray(matrix[start:stop], dtype=np.float32)
        finite_rows = np.isfinite(block).all(axis=1)
        nonfinite_values += int(block.size - np.count_nonzero(np.isfinite(block)))
        safe = np.where(np.isfinite(block), block, np.float32(0.0))
        norms = np.linalg.norm(safe, axis=1)
        zero_rows += int(np.count_nonzero(norms == 0))
        good = finite_rows & (norms > 0) & (np.abs(norms - 1.0) <= unit_tolerance)
        invalid_rows += int(good.size - np.count_nonzero(good))
        norm_minimum = min(norm_minimum, float(norms.min()))
        norm_maximum = max(norm_maximum, float(norms.max()))
        norm_sum += float(norms.astype(np.float64).sum())
    row_count = int(matrix.shape[0])
    return {
        "row_count": row_count,
        "dimension": int(matrix.shape[1]),
        "nonfinite_value_count": nonfinite_values,
        "zero_row_count": zero_rows,
        "invalid_row_count": invalid_rows,
        "unit_norm_tolerance": unit_tolerance,
        "norm_minimum": norm_minimum,
        "norm_mean": norm_sum / row_count if row_count else None,
        "norm_maximum": norm_maximum,
        "status": "PASS" if invalid_rows == 0 else "FAIL",
    }
