from __future__ import annotations

import os
from collections.abc import Sequence

import numpy as np
import torch


BATCH_SIZE = 32
PASSAGE_MAX_TOKENS = 192
QUERY_MAX_TOKENS = 512
OUTPUT_DIMENSION = 768


def configure_determinism() -> dict[str, object]:
    if os.environ.get("CUBLAS_WORKSPACE_CONFIG") not in {":4096:8", ":16:8"}:
        raise RuntimeError("CUBLAS_WORKSPACE_CONFIG must be frozen before CUDA initialization")
    torch.use_deterministic_algorithms(True)
    torch.backends.cudnn.benchmark = False
    torch.backends.cudnn.deterministic = True
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
    return {
        "torch_deterministic_algorithms": torch.are_deterministic_algorithms_enabled(),
        "cudnn_benchmark": torch.backends.cudnn.benchmark,
        "cudnn_deterministic": torch.backends.cudnn.deterministic,
        "matmul_tf32": torch.backends.cuda.matmul.allow_tf32,
        "cudnn_tf32": torch.backends.cudnn.allow_tf32,
        "cublas_workspace_config": os.environ["CUBLAS_WORKSPACE_CONFIG"],
    }


def pool_cls(last_hidden_state: torch.Tensor) -> torch.Tensor:
    if last_hidden_state.ndim != 3 or last_hidden_state.shape[1] < 1:
        raise ValueError("last_hidden_state must have shape [batch,tokens,hidden]")
    return last_hidden_state[:, 0, :]


def _model_device(model: object) -> torch.device:
    device = getattr(model, "device", None)
    if device is not None:
        return torch.device(device)
    return next(model.parameters()).device


def embed_text_batch(
    model: object,
    tokenizer: object,
    texts: Sequence[str],
    *,
    max_tokens: int,
) -> np.ndarray:
    if not texts:
        raise ValueError("empty embedding batch")
    encoded = tokenizer(
        list(texts),
        padding=True,
        truncation=False,
        add_special_tokens=True,
        return_tensors="pt",
    )
    attention_mask = encoded.get("attention_mask")
    if attention_mask is None:
        raise ValueError("tokenizer did not return attention_mask")
    token_counts = attention_mask.sum(dim=1)
    if int(token_counts.max().item()) > max_tokens:
        raise ValueError(f"token limit exceeded: {int(token_counts.max().item())}>{max_tokens}")
    device = _model_device(model)
    encoded = {name: tensor.to(device) for name, tensor in encoded.items()}
    with torch.inference_mode():
        output = model(**encoded)
        vectors = pool_cls(output.last_hidden_state).to(dtype=torch.float32)
        if not torch.isfinite(vectors).all():
            raise ValueError("nonfinite pre-normalization embedding")
        norms = torch.linalg.vector_norm(vectors, ord=2, dim=1, keepdim=True)
        if torch.any(norms == 0):
            raise ValueError("zero embedding vector")
        vectors = vectors / norms
        if not torch.isfinite(vectors).all():
            raise ValueError("nonfinite normalized embedding")
    array = vectors.detach().cpu().contiguous().numpy().astype("<f4", copy=False)
    return array

