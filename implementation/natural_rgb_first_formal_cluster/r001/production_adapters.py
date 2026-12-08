"""Hash-verified source, frozen-payload, parse, and credential-name adapters."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
from pathlib import Path
from typing import Any


class AdapterError(ValueError):
    pass


PROJECT = Path(r"D:\WKU_CIS\Advanced Artificial Intelligence")
RAW_RGB = PROJECT / "CP0-04B_Local_Execution" / "CP0-04B_Codex_Handoff_Package" / "execution" / "raw" / "rgb"
CANON = PROJECT / "implementation" / "cp0_20" / "canonical_artifact_materialization" / "r001" / "canonical_artifacts"
FROZEN_ADAPTER = PROJECT / "implementation" / "natural_rgb_execution_reconciliation" / "r001-f1" / "natural_rgb_frozen_builder_adapter.py"
FROZEN_ADAPTER_SHA256 = "41da86bda0c3cfca314b94a3aed6bcf8a41191cf43e0dfb75ad4b6757b2d4d55"
PROMPT_HASHES = {
    "answer_equivalence": "23316f690ac438d5fcd5fc2e660094cdbcbe496af24777fe422558dc5c4e6644",
    "evidence_support": "dcc2fd395ea42f0b508def97e77815fe7603b75f7499182dc98a7a27ac52b7cf",
}
SCHEMA_HASHES = {
    "answer_equivalence": "ea77fd6cdb7c5a1fd79598f226e30026ea68ca677d919b8954385d1e9ba4c42f",
    "evidence_support": "e3f27f6de15e5c0185780252001b0b0181f101c303acd2901b3212e73a347ea1",
}
RAW_HASHES = {
    "en_fact.json": "92f4b2330ee407f74fbd923197028ef5140cfbc1f4b4092efec2d4d10ae6c9e5",
    "en_int.json": "ab824393a15bb3e0a6b2c9037c8b50f2865874fc7984091ffdec1961f9b37bdf",
    "en_refine.json": "1be6ec4b85364b5590c7683ed4df8d47535ae21bc021bbcd3f44a71579f64bcb",
}
_frozen_module: Any = None


def _verified_bytes(path: Path, expected: str) -> bytes:
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise AdapterError(f"frozen source hash mismatch: {path.name}")
    return data


def load_real_rgb_questions() -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for filename, prefix in (("en_fact.json", "en_fact"), ("en_int.json", "en_int"), ("en_refine.json", "en_refine")):
        raw = _verified_bytes(RAW_RGB / filename, RAW_HASHES[filename])
        for index, line in enumerate(raw.decode("utf-8-sig").splitlines()):
            if not line.strip():
                continue
            source = json.loads(line)
            source_id = source.get("id")
            if source_id is None:
                source_id = index
            records.append(
                {
                    "question_id": f"rgb:{prefix}:{source_id}",
                    "source_file": filename,
                    "source_record_index": index,
                    "source_record_id": source_id,
                    "question": source.get("query"),
                    "reference": source.get("answer"),
                    "dataset": "RGB",
                    "language": "en",
                    "artifact_space": "rgbn",
                    "synthetic": False,
                    "controlled_only": False,
                    "quarantined": False,
                    "malformed": not isinstance(source.get("query"), str),
                    "evidence_misidentified": False,
                    "source_record_sha256": hashlib.sha256(line.encode("utf-8")).hexdigest(),
                }
            )
    return records


def _load_frozen_adapter() -> Any:
    global _frozen_module
    _verified_bytes(FROZEN_ADAPTER, FROZEN_ADAPTER_SHA256)
    if _frozen_module is None:
        spec = importlib.util.spec_from_file_location("_natural_rgb_r001_f1_frozen_adapter", FROZEN_ADAPTER)
        if spec is None or spec.loader is None:
            raise AdapterError("cannot load accepted frozen adapter")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _frozen_module = module
    return _frozen_module


def build_generator_body(run_id: str, seed: int, question: str, evidence: dict[str, str]) -> dict[str, Any]:
    adapter = _load_frozen_adapter()
    artifacts = adapter.load_frozen_artifacts()
    result = adapter.build_natural_payload(
        run_id=run_id,
        seed=seed,
        prompt=artifacts["prompt"],
        schema=artifacts["schema"],
        question=question,
        evidence=evidence,
    )
    return result["request_body"]


def build_evaluator_body(role: str, **fields: Any) -> dict[str, Any]:
    if role not in {"answer_equivalence", "evidence_support"}:
        raise AdapterError("inactive evaluator role")
    prompt_name = f"cp0_16_{role}_prompt_v1.json"
    schema_name = f"cp0_16_{role}_schema_v1.json"
    prompt = json.loads(_verified_bytes(CANON / prompt_name, PROMPT_HASHES[role]))
    schema = json.loads(_verified_bytes(CANON / schema_name, SCHEMA_HASHES[role]))
    allowed = prompt["allowed_input_fields"]
    if set(fields) != set(allowed):
        raise AdapterError(f"{role} input firewall mismatch")
    user_content = prompt["user_template"].format(**fields)
    return {
        "model": "gpt-4.1-2025-04-14",
        "messages": [
            {"role": "system", "content": prompt["system_prompt"]},
            {"role": "user", "content": user_content},
        ],
        "temperature": 0,
        "top_p": 1,
        "max_completion_tokens": 128,
        "n": 1,
        "response_format": schema["structured_output"],
    }


def _choice_content(raw: dict[str, Any]) -> str:
    choices = raw.get("choices")
    if not isinstance(choices, list) or len(choices) != 1:
        raise AdapterError("exactly one provider choice required")
    message = choices[0].get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, str):
        raise AdapterError("provider content missing")
    return content


def parse_generator_response(raw: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise AdapterError("raw response object required")
    try:
        parsed = json.loads(_choice_content(raw))
    except (json.JSONDecodeError, TypeError) as exc:
        raise AdapterError("generator response format failure") from exc
    required = {"final_answer", "cited_evidence_ids", "brief_support_statement", "insufficient_evidence"}
    if not isinstance(parsed, dict) or set(parsed) != required:
        raise AdapterError("generator schema mismatch")
    if not isinstance(parsed["final_answer"], str) or not isinstance(parsed["cited_evidence_ids"], list) or not isinstance(parsed["brief_support_statement"], str) or not isinstance(parsed["insufficient_evidence"], bool):
        raise AdapterError("generator type mismatch")
    citations = parsed["cited_evidence_ids"]
    if len(citations) != len(set(citations)) or any(item not in {"E1", "E2", "E3", "E4", "E5"} for item in citations):
        raise AdapterError("generator citation mismatch")
    if parsed["insufficient_evidence"]:
        if parsed["final_answer"] != "" or citations:
            raise AdapterError("insufficient-evidence semantic mismatch")
    elif not parsed["final_answer"].strip():
        raise AdapterError("substantive answer required")
    return {"raw_response": raw, "parsed_output": parsed}


def credential_available() -> bool:
    """Check only whether the accepted SDK environment variable name exists."""
    return "OPENAI_API_KEY" in os.environ
