from __future__ import annotations

import argparse
import importlib.util
import json
import os
import zipfile
from pathlib import Path

import numpy as np
import torch
from transformers import AutoModel, AutoTokenizer

from embed_pipeline import BATCH_SIZE, OUTPUT_DIMENSION, configure_determinism, embed_text_batch


def find_max_length_passage(zip_path: Path) -> dict[str, object]:
    with zipfile.ZipFile(zip_path) as archive:
        for member in sorted(name for name in archive.namelist() if name.endswith("/passages.jsonl")):
            with archive.open(member) as stream:
                for raw in stream:
                    record = json.loads(raw)
                    if record["embedding_token_count"] == 192:
                        return record
    raise RuntimeError("no accepted 192-token passage found")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model-dir", type=Path, required=True)
    parser.add_argument("--m002-zip", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise SystemExit(f"APPEND_ONLY_OUTPUT_COLLISION:{args.output}")
    flags = configure_determinism()
    if importlib.util.find_spec("flash_attn") is not None:
        raise SystemExit("BLOCKED_FLASH_ATTENTION_PRESENT")
    if importlib.util.find_spec("xformers") is not None:
        raise SystemExit("BLOCKED_XFORMERS_PRESENT")
    if not torch.cuda.is_available() or torch.cuda.device_count() != 1:
        raise SystemExit("BLOCKED_CUDA_PYTORCH_RUNTIME_VALIDATION_FAILED")
    tokenizer = AutoTokenizer.from_pretrained(args.model_dir, local_files_only=True)
    model = AutoModel.from_pretrained(
        args.model_dir,
        local_files_only=True,
        attn_implementation="eager",
    )
    model.eval()
    model = model.to(device="cuda:0", dtype=torch.float32)
    floating_dtypes = sorted({str(parameter.dtype) for parameter in model.parameters() if parameter.is_floating_point()})
    if floating_dtypes != ["torch.float32"]:
        raise SystemExit(f"BLOCKED_MODEL_DTYPE_NOT_FP32:{floating_dtypes}")
    probe = find_max_length_passage(args.m002_zip)
    texts = [str(probe["embedding_input_text"])] * BATCH_SIZE
    torch.cuda.reset_peak_memory_stats()
    first = embed_text_batch(model, tokenizer, texts, max_tokens=192)
    second = embed_text_batch(model, tokenizer, texts, max_tokens=192)
    torch.cuda.synchronize()
    if first.shape != (BATCH_SIZE, OUTPUT_DIMENSION):
        raise SystemExit(f"BLOCKED_BATCH_SHAPE:{first.shape}")
    if not np.array_equal(first.view(np.uint8), second.view(np.uint8)):
        raise SystemExit("BLOCKED_NONDETERMINISTIC_EMBEDDING_REPLAY")
    norms = np.linalg.norm(first, axis=1)
    result = {
        "schema": "cp0-08-11-r001-a003-model-preflight-v1",
        "status": "PASS",
        "offline_environment": {
            name: os.environ.get(name)
            for name in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE", "PIP_NO_INDEX", "PYTHONDONTWRITEBYTECODE")
        },
        "attention_implementation": getattr(model.config, "_attn_implementation", "eager"),
        "floating_parameter_dtypes": floating_dtypes,
        "batch_size": BATCH_SIZE,
        "probe_passage_id": probe["passage_id"],
        "probe_declared_token_count": probe["embedding_token_count"],
        "embedding_shape": list(first.shape),
        "embedding_dtype": str(first.dtype),
        "finite": bool(np.isfinite(first).all()),
        "norm_min": float(norms.min()),
        "norm_mean": float(norms.mean()),
        "norm_max": float(norms.max()),
        "fresh_call_exact_byte_replay": True,
        "max_absolute_difference": float(np.max(np.abs(first - second))),
        "peak_allocated_bytes": torch.cuda.max_memory_allocated(),
        "peak_reserved_bytes": torch.cuda.max_memory_reserved(),
        "deterministic_flags": flags,
        "flash_attention_present": False,
        "xformers_present": False,
    }
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

