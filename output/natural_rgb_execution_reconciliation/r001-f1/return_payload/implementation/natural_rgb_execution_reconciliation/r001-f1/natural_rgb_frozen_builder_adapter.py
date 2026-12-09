"""Hash-verified access to the single-request frozen builder, never its mixed route."""
from __future__ import annotations

import ast
import copy
import hashlib
import json
from pathlib import Path
from types import ModuleType

BUILDER_PATH = Path(r"D:\WKU_CIS\Advanced Artificial Intelligence\implementation\cp0_20\full_preflight\r001\generator_payload_builder.py")
BUILDER_SHA256 = "966c9a46158cc3d9aa03d4e38cf56be57825912ef9fb6fe361cb2ad7b999b3ec"
CANON = Path(r"D:\WKU_CIS\Advanced Artificial Intelligence\implementation\cp0_20\canonical_artifact_materialization\r001\canonical_artifacts")
PROMPT_SHA256 = "cc95ea29f34a131720fe150da78e9349c049cbb7262568d33585b2ce6d72ce4b"
SCHEMA_SHA256 = "e705d26f68056fb6a4c011374de958f53e156ee2350d4bc46bb0af050898964f"
SEMANTIC_PATH = Path(r"D:\WKU_CIS\Advanced Artificial Intelligence\incoming\CP0-20\full_preflight\r001\cp0_20_frozen_semantic_registry_v1.json")
SEMANTIC_SHA256 = "0ee974223560debe69a1a6af5bb8f648534a6276622edc5baf2f5d428c22474f"
_builder_module = None


def _verified_bytes(path: Path, expected: str) -> bytes:
    content = path.read_bytes()
    if hashlib.sha256(content).hexdigest() != expected:
        raise ValueError("frozen source hash mismatch: " + path.name)
    return content


def load_frozen_builder():
    global _builder_module
    source = _verified_bytes(BUILDER_PATH, BUILDER_SHA256)
    if _builder_module is None:
        tree = ast.parse(source, filename=str(BUILDER_PATH))
        for node in tree.body:
            if isinstance(node, ast.Import):
                if any(alias.name not in {"json"} for alias in node.names):
                    raise ValueError("unapproved builder dependency")
            elif isinstance(node, ast.ImportFrom):
                if node.module not in {"__future__", "typing"}:
                    raise ValueError("unapproved builder dependency")
            elif isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                continue
            elif not isinstance(node, (ast.Assign, ast.FunctionDef)):
                raise ValueError("unapproved builder top-level execution")
        module = ModuleType("_natural_rgb_verified_frozen_generator")
        module.__file__ = str(BUILDER_PATH)
        # Execute exactly the bytes inspected and hashed, avoiding loader re-read races.
        exec(compile(source, str(BUILDER_PATH), "exec"), module.__dict__)
        _builder_module = module
    return _builder_module


def load_frozen_artifacts() -> dict:
    return {
        "prompt": json.loads(_verified_bytes(CANON / "cp0_13_generator_prompt_v1.json", PROMPT_SHA256)),
        "schema": json.loads(_verified_bytes(CANON / "cp0_13_generator_output_schema_v1.json", SCHEMA_SHA256)),
        "prompt_sha256": PROMPT_SHA256, "schema_sha256": SCHEMA_SHA256,
    }


def load_frozen_semantics() -> dict:
    semantic = json.loads(_verified_bytes(SEMANTIC_PATH, SEMANTIC_SHA256))
    return {"generator": semantic["generator"], "generator_decoding": semantic["generator_decoding"]}


def build_natural_payload(*, run_id: str, seed: int, prompt: dict, schema: dict, question: str, evidence: dict) -> dict:
    if (run_id, seed) not in (("run_1", 101), ("run_2", 202), ("run_3", 303)):
        raise ValueError("only Natural RGB run slots are accepted")
    if list(evidence) != ["E1", "E2", "E3", "E4", "E5"]:
        raise ValueError("exact E1-E5 evidence required")
    accepted = load_frozen_artifacts()
    if prompt != accepted["prompt"] or schema != accepted["schema"]:
        raise ValueError("frozen prompt/schema mismatch")
    return load_frozen_builder()._payload(
        name=run_id, seed=seed, prompt_hash=PROMPT_SHA256,
        schema=copy.deepcopy(schema["structured_output"]), evidence=dict(evidence),
        prompt_artifact=copy.deepcopy(prompt), question=question,
    )
