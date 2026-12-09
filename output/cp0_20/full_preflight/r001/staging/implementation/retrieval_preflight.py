"""Pure deterministic retrieval ordering/sampling plus a003 subprocess boundary."""

from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
from typing import Any


def exact_top_m_records(records: list[dict[str, Any]], m: int) -> list[dict[str, Any]]:
    if m <= 0 or len(records) < m:
        raise ValueError("invalid M for corpus")
    if any(not math.isfinite(float(item["cosine_similarity"])) for item in records):
        raise ValueError("nonfinite utility")
    return sorted(records, key=lambda item: (-float(item["cosine_similarity"]), str(item["passage_id"])))[:m]


def _uniform(seed: int, draw_index: int) -> float:
    payload = f"natural_retrieval_sampling_v1|{seed}|{draw_index}".encode()
    return int.from_bytes(hashlib.sha256(payload).digest()[:8], "big") / 2**64


def deterministic_sample(
    candidates: list[dict[str, Any]], *, seed: int, k: int, temperature: float
) -> list[dict[str, Any]]:
    if k < 0 or k > len(candidates):
        raise ValueError("invalid k")
    if not math.isfinite(temperature) or temperature <= 0:
        raise ValueError("temperature must be positive and finite")
    remaining = [dict(item) for item in candidates]
    ids = [str(item["passage_id"]) for item in remaining]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate passage_id")
    selected = []
    for draw_index in range(k):
        utilities = [float(item["cosine_similarity"]) for item in remaining]
        maximum = max(utilities)
        weights = [math.exp((value - maximum) / temperature) for value in utilities]
        target = _uniform(seed, draw_index) * math.fsum(weights)
        cumulative = 0.0
        chosen = len(remaining) - 1
        for index, weight in enumerate(weights):
            cumulative += weight
            if target < cumulative:
                chosen = index
                break
        selected.append(remaining.pop(chosen))
    return selected


def run_a003_probe(python_path: str | Path, script_path: str | Path, request: dict[str, Any]) -> dict[str, Any]:
    environment = {
        key: value
        for key, value in os.environ.items()
        if not any(token in key.upper() for token in ("API_KEY", "AUTHORIZATION", "COOKIE", "TOKEN"))
    }
    environment.update(
        {
            "HF_HUB_OFFLINE": "1",
            "TRANSFORMERS_OFFLINE": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
            "CUBLAS_WORKSPACE_CONFIG": ":4096:8",
        }
    )
    completed = subprocess.run(
        [str(python_path), "-I", "-B", str(script_path)],
        input=json.dumps(request, sort_keys=True),
        text=True,
        capture_output=True,
        check=False,
        env=environment,
    )
    if completed.returncode != 0:
        raise RuntimeError(f"a003 probe failed: {completed.stderr.strip()}")
    return json.loads(completed.stdout)

