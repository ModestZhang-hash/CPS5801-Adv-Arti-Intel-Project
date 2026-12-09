"""RGBN-only deterministic package materialization and live retrieval worker."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import sys
from pathlib import Path
from typing import Any

from cluster_core import INDEX_IDENTITY, RETRIEVAL_CONFIGURATION_ID, canonical_sha256, validate_evidence_package


class RetrievalBlocked(RuntimeError):
    pass


A003 = Path(r"D:\A811\r001\a003")
PROJECT = Path(r"D:\WKU_CIS\Advanced Artificial Intelligence")
RETRIEVAL_STACK = A003 / "retriever" / "retrieval_stack.py"
RETRIEVAL_STACK_SHA256 = "b551764a4d07a9dafb9b3993687269c724139b4a09c5df205ef228e1fd46418b"
RUN_SEEDS = (("run_1", 101), ("run_2", 202), ("run_3", 303))
_stack: Any = None


def _load_stack() -> Any:
    global _stack
    data = RETRIEVAL_STACK.read_bytes()
    if hashlib.sha256(data).hexdigest() != RETRIEVAL_STACK_SHA256:
        raise RetrievalBlocked("retrieval stack hash mismatch")
    if _stack is None:
        spec = importlib.util.spec_from_file_location("_accepted_rgbn_retrieval_stack", RETRIEVAL_STACK)
        if spec is None or spec.loader is None:
            raise RetrievalBlocked("retrieval stack unavailable")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _stack = module
    return _stack


def packages_from_top_m(question_id: str, top_m: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(question_id, str) or not question_id or not isinstance(top_m, list) or len(top_m) != 20:
        raise RetrievalBlocked("candidate shortage")
    passage_ids = [item.get("passage_id") for item in top_m if isinstance(item, dict)]
    if len(passage_ids) != 20 or any(not isinstance(item, str) or not item for item in passage_ids) or len(set(passage_ids)) != 20:
        raise RetrievalBlocked("invalid candidate identities")
    for rank, item in enumerate(top_m, 1):
        required = ("passage_id", "document_id", "source_id", "text", "cosine_similarity", "passage_payload_sha256")
        if any(item.get(field) is None or item.get(field) == "" for field in required):
            raise RetrievalBlocked("unknown passage lineage")
        if item.get("retrieval_rank") != rank:
            raise RetrievalBlocked("top-M rank mismatch")
    stack = _load_stack()
    packages = []
    for run_id, seed in RUN_SEEDS:
        selected = stack.sample_without_replacement(top_m, seed=seed, k=5, temperature=0.1)
        package_identity = {
            "question_id": question_id,
            "run_id": run_id,
            "retrieval_seed": seed,
            "selected_passage_ids": [item["passage_id"] for item in selected],
            "retrieval_configuration_id": RETRIEVAL_CONFIGURATION_ID,
            "index_identity_sha256": INDEX_IDENTITY,
        }
        package_id = "pkg-rgbn-" + canonical_sha256(package_identity)
        passages = [
            {
                "passage_id": item["passage_id"],
                "document_id": item["document_id"],
                "source_id": item["source_id"],
                "text": item["text"],
                "retrieval_rank": item["retrieval_rank"],
                "passage_payload_sha256": item["passage_payload_sha256"],
            }
            for item in selected
        ]
        package = {
            "package_id": package_id,
            "package_record_id": "eprec-" + canonical_sha256({**package_identity, "package_id": package_id}),
            "question_id": question_id,
            "run_id": run_id,
            "retrieval_seed": seed,
            "condition_id": "N",
            "artifact_space": "rgbn",
            "retrieval_configuration_id": RETRIEVAL_CONFIGURATION_ID,
            "index_identity_sha256": INDEX_IDENTITY,
            "candidate_passage_ids": passage_ids,
            "candidate_count": 20,
            "passages": passages,
        }
        validate_evidence_package(package)
        packages.append(package)
    if len({item["package_id"] for item in packages}) != 3 or len({item["package_record_id"] for item in packages}) != 3:
        raise RetrievalBlocked("distinct package identities required")
    return packages


def live_retrieve(question_id: str, question: str) -> dict[str, Any]:
    """Run the accepted local model/index for one arbitrary locked RGB question."""
    if not isinstance(question, str) or not question.strip():
        raise RetrievalBlocked("question required")
    os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG", ":4096:8")
    import numpy as np
    import torch
    from transformers import AutoModel, AutoTokenizer

    retriever_root = A003 / "retriever"
    if str(retriever_root) not in sys.path:
        sys.path.insert(0, str(retriever_root))
    from embed_pipeline import configure_determinism, embed_text_batch

    manifest = json.loads((A003 / "embeddings" / "rgbn" / "embedding_manifest.json").read_text(encoding="utf-8"))
    index = json.loads((A003 / "index" / "rgbn" / "index_manifest.json").read_text(encoding="utf-8"))
    if index.get("index_identity_sha256") != INDEX_IDENTITY:
        raise RetrievalBlocked("RGBN index identity mismatch")
    row_map = [json.loads(line) for line in (A003 / "embeddings" / "rgbn" / "passage_row_map.jsonl").read_text(encoding="utf-8").splitlines() if line]
    passages_path = PROJECT / "execution" / "cp0_07b" / "r002" / "passage_materialization" / "m002" / "authoritative" / "run_a" / "rgbn" / "passages.jsonl"
    passage_map = {item["passage_id"]: item for item in (json.loads(line) for line in passages_path.read_text(encoding="utf-8").splitlines() if line)}
    lineage_path = PROJECT / "execution" / "cp0_06b" / "r003" / "run_a" / "rgbn" / "document_lineage_ledger.jsonl"
    source_map = {item["document_id"]: item["canonical_parent_source_id"] for item in (json.loads(line) for line in lineage_path.read_text(encoding="utf-8").splitlines() if line)}
    configure_determinism()
    model_root = A003 / "model" / "frozen_model"
    tokenizer = AutoTokenizer.from_pretrained(model_root, local_files_only=True)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model = AutoModel.from_pretrained(model_root, local_files_only=True, attn_implementation="eager").to(device).eval()
    first = embed_text_batch(model, tokenizer, [question], max_tokens=512)[0]
    second = embed_text_batch(model, tokenizer, [question], max_tokens=512)[0]
    if not np.array_equal(first, second):
        raise RetrievalBlocked("query embedding replay mismatch")
    matrix = np.memmap(A003 / "embeddings" / "rgbn" / "embeddings.f32le", mode="r", dtype="<f4", shape=(manifest["row_count"], manifest["dimension"]))
    stack = _load_stack()
    top = stack.exact_top_m(matrix, first, row_map, 20)
    enriched = []
    for rank, item in enumerate(top, 1):
        passage = passage_map.get(item["passage_id"])
        if passage is None or passage["document_id"] not in source_map:
            raise RetrievalBlocked("unknown passage or source lineage")
        enriched.append({**item, "retrieval_rank": rank, "document_id": passage["document_id"], "source_id": source_map[passage["document_id"]], "text": passage["payload"]["body"], "passage_payload_sha256": passage["passage_payload_sha256"]})
    packages = packages_from_top_m(question_id, enriched)
    return {"question_id": question_id, "query_embedding_sha256": hashlib.sha256(first.astype("<f4", copy=False).tobytes()).hexdigest(), "device": device, "top_m": enriched, "packages": packages, "network_attempt_count": 0, "provider_attempt_count": 0}
