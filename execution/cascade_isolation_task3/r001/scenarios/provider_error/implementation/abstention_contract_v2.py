"""Prospective V2 generator contract; historical V1 artifacts remain immutable."""

from __future__ import annotations

import copy
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[2]
LEGACY_ADAPTER_DIR = PROJECT / "implementation" / "natural_rgb_first_formal_cluster" / "r001"
if str(LEGACY_ADAPTER_DIR) not in sys.path:
    sys.path.insert(0, str(LEGACY_ADAPTER_DIR))
import production_adapters as legacy


AdapterError = legacy.AdapterError
CANON = legacy.CANON
RAW_RGB = legacy.RAW_RGB
RAW_HASHES = legacy.RAW_HASHES
load_real_rgb_questions = legacy.load_real_rgb_questions
build_evaluator_body = legacy.build_evaluator_body

PROTOCOL = HERE / "protocol"
PROMPT_PATH = PROTOCOL / "cp0_13_generator_prompt_v2.json"
SCHEMA_PATH = PROTOCOL / "cp0_13_generator_output_schema_v2.json"
AMENDMENT_PATH = PROTOCOL / "ABSTENTION_CONTRACT_AMENDMENT_V2.json"
V1_PROMPT_PATH = CANON / "cp0_13_generator_prompt_v1.json"
V1_SCHEMA_PATH = CANON / "cp0_13_generator_output_schema_v1.json"

CONTRACT_VERSION = "rifc.evidence_bounded_qa.v2"
AMENDMENT_ID = "rifc_abstention_contract_amendment_v2"
PROMPT_ARTIFACT_ID = "cp0_13_generator_prompt_v2"
SCHEMA_ARTIFACT_ID = "cp0_13_generator_output_schema_v2"
EVIDENCE_HANDLES = {"E1", "E2", "E3", "E4", "E5"}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise AdapterError(f"versioned contract artifact must be an object: {path.name}")
    return value


def _artifacts() -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    amendment = _read_json(AMENDMENT_PATH)
    prompt = _read_json(PROMPT_PATH)
    schema = _read_json(SCHEMA_PATH)
    expected = {
        "amendment_id": AMENDMENT_ID,
        "new_contract_version": CONTRACT_VERSION,
        "prompt_artifact_id": PROMPT_ARTIFACT_ID,
        "schema_artifact_id": SCHEMA_ARTIFACT_ID,
    }
    if any(amendment.get(key) != value for key, value in expected.items()):
        raise AdapterError("abstention amendment identity mismatch")
    if prompt.get("artifact_id") != PROMPT_ARTIFACT_ID or prompt.get("policy_identity") != CONTRACT_VERSION:
        raise AdapterError("generator prompt identity mismatch")
    if schema.get("artifact_id") != SCHEMA_ARTIFACT_ID or schema.get("policy_identity") != CONTRACT_VERSION:
        raise AdapterError("generator schema identity mismatch")
    if _sha256(PROMPT_PATH) != amendment.get("prompt_sha256"):
        raise AdapterError("generator prompt hash mismatch")
    if _sha256(SCHEMA_PATH) != amendment.get("schema_sha256"):
        raise AdapterError("generator schema hash mismatch")
    return amendment, prompt, schema


def contract_binding() -> dict[str, Any]:
    amendment, prompt, schema = _artifacts()
    return {
        "amendment_id": amendment["amendment_id"],
        "amendment_sha256": _sha256(AMENDMENT_PATH),
        "contract_version": amendment["new_contract_version"],
        "effective_mode": amendment["effective_mode"],
        "historical_records_immutable": amendment["historical_records_immutable"],
        "prompt_artifact_id": prompt["artifact_id"],
        "prompt_sha256": amendment["prompt_sha256"],
        "schema_artifact_id": schema["artifact_id"],
        "schema_sha256": amendment["schema_sha256"],
    }


def validate_contract_binding(value: Any) -> dict[str, Any]:
    expected = contract_binding()
    if value != expected:
        raise AdapterError("abstention contract binding mismatch")
    return expected


def write_contract_binding(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(contract_binding(), ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(data)
    return path


def build_generator_body(run_id: str, seed: int, question: str, evidence: dict[str, str]) -> dict[str, Any]:
    if (run_id, seed) not in (("run_1", 101), ("run_2", 202), ("run_3", 303)):
        raise AdapterError("only Natural RGB run slots are accepted")
    if list(evidence) != ["E1", "E2", "E3", "E4", "E5"] or any(not isinstance(value, str) for value in evidence.values()):
        raise AdapterError("exact E1-E5 evidence required")
    amendment, prompt, schema = _artifacts()
    adapter = legacy._load_frozen_adapter()
    result = adapter.load_frozen_builder()._payload(
        name=run_id,
        seed=seed,
        prompt_hash=amendment["prompt_sha256"],
        schema=copy.deepcopy(schema["structured_output"]),
        evidence=dict(evidence),
        prompt_artifact=copy.deepcopy(prompt),
        question=question,
    )
    return result["request_body"]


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
    if (
        not isinstance(parsed["final_answer"], str)
        or not isinstance(parsed["cited_evidence_ids"], list)
        or not isinstance(parsed["brief_support_statement"], str)
        or not isinstance(parsed["insufficient_evidence"], bool)
    ):
        raise AdapterError("generator type mismatch")
    citations = parsed["cited_evidence_ids"]
    if any(not isinstance(item, str) or item not in EVIDENCE_HANDLES for item in citations):
        raise AdapterError("generator citation mismatch")
    if len(citations) != len(set(citations)):
        raise AdapterError("generator citation mismatch")
    if parsed["insufficient_evidence"]:
        if parsed["final_answer"] != "":
            raise AdapterError("insufficient-evidence answer must be empty")
        if not parsed["brief_support_statement"].strip():
            raise AdapterError("insufficient-evidence explanation required")
    elif not parsed["final_answer"].strip():
        raise AdapterError("substantive answer required")
    return {"raw_response": raw, "parsed_output": parsed}
