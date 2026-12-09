from types import MappingProxyType


ROLE_NAMES = {
    "CP0-04": ("raw_rgb", "raw_hotpotqa", "raw_manifests", "hotpotqa_processed_eligibility"),
    "CP0-05": ("layer1_rgb_natural", "layer1_hotpotqa_natural", "layer1_rgb_controlled"),
    "CP0-06": ("layer2_rgb_natural", "layer2_hotpotqa_natural", "layer2_rgb_controlled"),
    "CP0-07": ("passages_rgb_natural", "passages_hotpotqa_natural", "passages_rgb_controlled", "passage_manifests"),
    "CP0-08": ("embedding_model_binding", "corpus_embeddings"),
    "CP0-09": ("vector_index",),
    "CP0-10": ("retriever_configuration",),
    "CP0-11": ("retrieval_temperature", "tie_breaking_contract"),
    "CP0-12": ("controlled_evidence_policy", "cp0_20_controlled_fixtures"),
    "CP0-13": ("generator_prompt", "generator_output_schema"),
    "CP0-14": ("generator_api_contract",),
    "CP0-15": ("three_run_policy",),
    "CP0-16": ("answer_equivalence_prompt", "answer_equivalence_schema", "evidence_support_prompt", "evidence_support_schema", "contradiction_prompt", "contradiction_schema"),
    "CP0-17": ("human_fallback_policy", "fallback_routing_validator"),
    "CP0-18": ("logging_schema", "logging_storage_contract", "runtime_log_records"),
    "CP0-19": ("frozen_price_table", "budget_ledger_contract", "initial_budget_ledger"),
}

NOT_APPLICABLE_ROLES = frozenset({
    ("CP0-12", "controlled_evidence_policy"),
    ("CP0-14", "generator_api_contract"),
    ("CP0-15", "three_run_policy"),
    ("CP0-17", "human_fallback_policy"),
})
R002_ROLES = frozenset({
    ("CP0-12", "cp0_20_controlled_fixtures"),
    ("CP0-17", "fallback_routing_validator"),
    ("CP0-18", "runtime_log_records"),
    ("CP0-19", "initial_budget_ledger"),
})

SEARCH_ROOTS = {
    "CP0-04": ("CP0-04B_Local_Execution",),
    "CP0-05": ("execution/cp0_05b",),
    "CP0-06": ("execution/cp0_06b", "construction_staging"),
    "CP0-07": ("execution/cp0_07b/r002/passage_materialization/m002",),
    "CP0-08": ("execution/cp0_retrieval_stack/r001",),
    "CP0-09": ("execution/cp0_retrieval_stack/r001",),
    "CP0-10": ("execution/cp0_retrieval_stack/r001",),
    "CP0-11": ("execution/cp0_retrieval_stack/r001",),
}


def _owner(cp0_id: str, role: str) -> str:
    key = (cp0_id, role)
    if key in NOT_APPLICABLE_ROLES:
        return "NOT_APPLICABLE"
    if key in R002_ROLES:
        return "CP0_20_R002"
    return "UPSTREAM"


_CATALOG = tuple(
    MappingProxyType({
        "artifact_role": role,
        "dependency_id": cp0_id,
        "downstream_blockers": ["CP0-20 full PreflightOnly"] if _owner(cp0_id, role) == "UPSTREAM" else [],
        "filename_terms": tuple(role.split("_")),
        "lifecycle_owner": _owner(cp0_id, role),
        "requirement": role.replace("_", " "),
        "search_roots": SEARCH_ROOTS.get(cp0_id, (".",)),
    })
    for cp0_id, roles in ROLE_NAMES.items()
    for role in roles
)


def artifact_catalog() -> tuple[dict, ...]:
    return _CATALOG


def roles_for(cp0_id: str) -> tuple[dict, ...]:
    return tuple(item for item in _CATALOG if item["dependency_id"] == cp0_id)
