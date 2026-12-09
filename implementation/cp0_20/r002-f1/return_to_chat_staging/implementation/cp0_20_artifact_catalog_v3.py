CARDINALITIES = {"SINGLE_ARTIFACT", "COMPOSITE_SET", "DATASET_SCOPED_SET"}
REPRESENTATIONS = {"FILE_BYTES", "MANIFEST_BOUND_BUNDLE", "SEMANTIC_RECORD", "LOGICAL_INDEX"}
DISPOSITIONS = {"REQUIRED_UPSTREAM", "IMPLEMENTATION_CREATED", "NOT_APPLICABLE"}


ROLE_GROUPS = {
    "CP0-04": ["raw_rgb", "raw_hotpotqa", "raw_manifests", "hotpotqa_processed_eligibility"],
    "CP0-05": ["layer1_rgb_natural", "layer1_hotpotqa_natural", "layer1_rgb_controlled"],
    "CP0-06": ["layer2_rgb_natural", "layer2_hotpotqa_natural", "layer2_rgb_controlled"],
    "CP0-07": ["passages_rgb_natural", "passages_hotpotqa_natural", "passages_rgb_controlled", "passage_manifests"],
    "CP0-08": ["embedding_model_binding", "corpus_embeddings"],
    "CP0-09": ["vector_index"],
    "CP0-10": ["retriever_configuration"],
    "CP0-11": ["retrieval_temperature", "tie_breaking_contract"],
    "CP0-12": ["controlled_evidence_policy", "cp0_20_controlled_fixtures"],
    "CP0-13": ["generator_prompt", "generator_output_schema"],
    "CP0-14": ["generator_api_contract"],
    "CP0-15": ["three_run_policy"],
    "CP0-16": [
        "answer_equivalence_prompt", "answer_equivalence_schema",
        "evidence_support_prompt", "evidence_support_schema",
        "contradiction_prompt", "contradiction_schema",
    ],
    "CP0-17": ["human_fallback_policy", "fallback_routing_validator"],
    "CP0-18": ["logging_schema", "logging_storage_contract", "runtime_log_records"],
    "CP0-19": ["frozen_price_table", "budget_ledger_contract", "initial_budget_ledger"],
}

COMPOSITE = {
    "raw_rgb", "raw_hotpotqa", "hotpotqa_processed_eligibility",
    "layer1_rgb_natural", "layer1_hotpotqa_natural", "layer1_rgb_controlled",
    "layer2_rgb_natural", "layer2_hotpotqa_natural", "layer2_rgb_controlled",
    "passages_rgb_natural", "passages_hotpotqa_natural", "passages_rgb_controlled",
}
DATASET_SCOPED = {"raw_manifests", "passage_manifests", "corpus_embeddings", "vector_index"}
SEMANTIC = {"retrieval_temperature", "tie_breaking_contract"}
LOGICAL_INDEX = {"vector_index"}
IMPLEMENTATION_CREATED = {
    "cp0_20_controlled_fixtures", "fallback_routing_validator", "runtime_log_records", "initial_budget_ledger"
}
NOT_APPLICABLE = {
    "controlled_evidence_policy", "generator_api_contract", "three_run_policy", "human_fallback_policy"
}


def _requirement(dependency_id, role):
    if role in COMPOSITE:
        cardinality = "COMPOSITE_SET"
    elif role in DATASET_SCOPED:
        cardinality = "DATASET_SCOPED_SET"
    else:
        cardinality = "SINGLE_ARTIFACT"
    if role in SEMANTIC:
        representation = "SEMANTIC_RECORD"
    elif role in LOGICAL_INDEX:
        representation = "LOGICAL_INDEX"
    elif role in COMPOSITE or role in {"corpus_embeddings"}:
        representation = "MANIFEST_BOUND_BUNDLE"
    else:
        representation = "FILE_BYTES"
    if role in IMPLEMENTATION_CREATED:
        disposition = "IMPLEMENTATION_CREATED"
        owner = "CP0_20_R002_F1"
    elif role in NOT_APPLICABLE:
        disposition = "NOT_APPLICABLE"
        owner = "NOT_APPLICABLE"
    else:
        disposition = "REQUIRED_UPSTREAM"
        owner = "UPSTREAM"
    return {
        "dependency_id": dependency_id,
        "artifact_role": role,
        "lifecycle_owner": owner,
        "cardinality": cardinality,
        "representation": representation,
        "requirement_disposition": disposition,
        "materialization_status": (
            "NOT_YET_CREATED" if disposition == "IMPLEMENTATION_CREATED"
            else "NOT_APPLICABLE" if disposition == "NOT_APPLICABLE"
            else "VERIFIED_MISSING"
        ),
        "resolution_form": "NO_VALID_RESOLUTION",
        "locator_strategy": "ROLE_SPECIFIC_MANIFEST_FIRST",
        "authority_anchors": [],
        "required_members": [],
        "optional_members": [],
        "dataset_scope": [],
        "duplicate_policy": "CONTENT_AND_LINEAGE_EQUIVALENCE",
        "accepted_lineage_rule": "ACCEPTED_CHILD_SUPERSEDES_PARENT",
        "evidence_minimum": [],
        "canonical_selected_solution": None,
        "equivalent_aliases": [],
        "historical_superseded_artifacts": [],
        "equivalence_basis": None,
        "searched_evidence": [],
        "downstream_blockers": [],
        "blocking_for_full_preflight": disposition == "REQUIRED_UPSTREAM",
    }


def build_catalog():
    return [
        _requirement(dependency_id, role)
        for dependency_id, roles in ROLE_GROUPS.items()
        for role in roles
    ]


def validate_requirement(record):
    if record.get("cardinality") not in CARDINALITIES:
        raise ValueError("invalid cardinality")
    if record.get("representation") not in REPRESENTATIONS:
        raise ValueError("invalid representation")
    if record.get("requirement_disposition") not in DISPOSITIONS:
        raise ValueError("invalid requirement_disposition")
    if record["representation"] == "LOGICAL_INDEX" and record["cardinality"] != "DATASET_SCOPED_SET":
        raise ValueError("logical index must be dataset-scoped")
    return True
