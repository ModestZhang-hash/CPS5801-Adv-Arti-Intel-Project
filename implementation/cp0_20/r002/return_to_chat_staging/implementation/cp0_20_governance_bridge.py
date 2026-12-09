import json


EXPECTED_AUTHORITY_SHA256 = "c9879caac6742acf004a7a48858d9587777b90ac615c802cd202ac9d5f6441dc"
EXPECTED_DESIGN_SHA256 = "c7fd61c31abf74e0eb4561d76c0235c8cc6374118b4e20e0303642d87f07d66d"


SEMANTICS = {
    "CP0-04": {"decision": "raw RGB and HotpotQA sources, manifests, hashes, and processed eligibility are frozen upstream requirements"},
    "CP0-05": {"decision": "RGB Natural, HotpotQA Natural, and RGB controlled Layer-1 snapshots are frozen; no rematerialization"},
    "CP0-06": {"accepted_lineage": ["Revision 3/A2", "r003", "r003-f1"], "decision": "accepted Layer-2 corpora are frozen; no rematerialization"},
    "CP0-07": {"decision": "passage policy and deterministic materialization are frozen; no rechunking"},
    "CP0-08": {"decision": "exact model, revision, tokenizer binding, and 768-dimensional corpus embeddings are required"},
    "CP0-09": {"decision": "accepted vector-index bytes, identity, cardinality, and embedding binding are required"},
    "CP0-10": {"decision": "operational retriever configuration bound to the accepted index is required"},
    "CP0-11": {"candidate_pool_m": 20, "decision": "seeded softmax utility sampling without replacement; larger utility is better", "package_size_k": 5, "retrieval_temperature": "must come from accepted evidence", "tie_breaking": "must come from accepted evidence"},
    "CP0-12": {"decision": "controlled-evidence policy is resolved; CP0-20 controlled fixtures are implementation-created"},
    "CP0-13": {"decision": "canonical generator prompt and output Schema bytes with exact hashes are required"},
    "CP0-14": {"api": "POST /v1/chat/completions", "application_response_cache": "prohibited", "conversation_state": "prohibited", "max_completion_tokens": 200, "model": "gpt-4.1-mini-2025-04-14", "n": 1, "provider": "OpenAI", "runtime": "CPython 3.13.14 / Windows x64 / project-local .venv", "sdk": "openai==2.48.0", "store": False, "stream": False, "temperature": 0.2, "tools": "prohibited", "top_p": 1.0},
    "CP0-15": {"confirmation_seeds": [1101, 1202, 1303], "development_seeds": [101, 202, 303], "execution": "three homogeneous, separate, stateless, non-communicating agents"},
    "CP0-16": {"decision": "three canonical evaluator prompt and Schema pairs with hashes are required", "evaluator_model": "gpt-4.1-2025-04-14", "max_completion_tokens": 128, "roles": ["answer_equivalence", "evidence_support", "contradiction"], "temperature": 0, "top_p": 1},
    "CP0-17": {"decision": "human fallback policy is resolved; local routing validators are implementation-created; formal annotation is prohibited"},
    "CP0-18": {"decision": "canonical logging Schema, definitions, record types, serialization, and storage contract are required; runtime logs are implementation-created"},
    "CP0-19": {"decision": "frozen price table and exact budget-ledger contract are required; initial empty ledger is implementation-created"},
}


def _verified_identity(identity: dict, expected_hash: str, label: str) -> dict:
    if identity.get("sha256") != expected_hash or not identity.get("path"):
        raise ValueError(f"UNVERIFIED_{label}_IDENTITY")
    return {"path": identity["path"], "sha256": identity["sha256"]}


def build_governing_register(authority_identity: dict, design_identity: dict) -> dict:
    authority = _verified_identity(authority_identity, EXPECTED_AUTHORITY_SHA256, "AUTHORITY")
    design = _verified_identity(design_identity, EXPECTED_DESIGN_SHA256, "DESIGN")
    decisions = []
    for number in range(4, 20):
        dependency_id = f"CP0-{number:02d}"
        qualifications = []
        if dependency_id == "CP0-06":
            qualifications = [
                "FROZEN_WITH_PRESERVED_HISTORICAL_EXECUTION_QUALIFICATIONS",
                "DO_NOT_SILENTLY_ERASE_BLOCKED_OR_FINALIZATION_QUALIFICATIONS",
            ]
        decisions.append({
            "dependency_id": dependency_id,
            "governance_status": "GOVERNANCE_RESOLVED",
            "historical_approval_file_required": False,
            "preserved_qualifications": qualifications,
            "semantics": SEMANTICS[dependency_id],
            "source_sha256": [authority["sha256"], design["sha256"]],
        })
    return {"authority_identity": authority, "decisions": decisions, "design_identity": design, "schema": "cp0_20_r002_governing_decision_register_v1"}


def render_governing_markdown(register: dict) -> str:
    lines = [
        "# CP0-04 through CP0-19 Governing Decision Register",
        "",
        "| Dependency | Governance | Frozen semantics | Qualifications |",
        "|---|---|---|---|",
    ]
    for item in register["decisions"]:
        semantics = json.dumps(item["semantics"], ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        qualifications = "; ".join(item["preserved_qualifications"]) or "none"
        lines.append(f"| {item['dependency_id']} | {item['governance_status']} | `{semantics}` | {qualifications} |")
    return "\n".join(lines) + "\n"

