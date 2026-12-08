from collections import Counter


VALID_CLASSIFICATIONS = {
    ("UPSTREAM", "VERIFIED_PRESENT"): "TECHNICALLY_MATERIALIZED",
    ("UPSTREAM", "VERIFIED_MISSING"): "TECHNICALLY_REQUIRED_MISSING",
    ("CP0_20_R002", "NOT_YET_CREATED"): "IMPLEMENTATION_CREATED",
    ("CP0_20_R002", "CREATED_AND_VERIFIED"): "IMPLEMENTATION_CREATED",
    ("NOT_APPLICABLE", "NOT_APPLICABLE"): "NOT_APPLICABLE",
}


def derive_classification(lifecycle_owner: str, materialization_status: str) -> str | None:
    if (lifecycle_owner, materialization_status) == ("UPSTREAM", "AMBIGUOUS"):
        return None
    try:
        return VALID_CLASSIFICATIONS[(lifecycle_owner, materialization_status)]
    except KeyError as error:
        raise ValueError(f"INVALID_STATE_COMBINATION:{lifecycle_owner}:{materialization_status}") from error


def rollup_dependency(record: dict) -> dict:
    requirements = record["artifact_requirements"]
    ambiguous = [item["artifact_role"] for item in requirements if item["lifecycle_owner"] == "UPSTREAM" and item["materialization_status"] == "AMBIGUOUS"]
    missing = [item["artifact_role"] for item in requirements if item["lifecycle_owner"] == "UPSTREAM" and item["materialization_status"] == "VERIFIED_MISSING"]
    if ambiguous:
        status = "TECHNICAL_DEPENDENCY_AMBIGUOUS"
        blockers = ambiguous
    elif missing:
        status = "TECHNICAL_DEPENDENCIES_MISSING"
        blockers = missing
    elif all(item["lifecycle_owner"] == "NOT_APPLICABLE" for item in requirements):
        status = "RESOLVED_EXACT_FROM_GOVERNANCE"
        blockers = []
    else:
        status = "TECHNICALLY_READY"
        blockers = []
    return {"blocking_roles": blockers, "status": status}


def count_registry_units(registry: dict) -> dict:
    dependencies = registry["dependencies"]
    counts = Counter(
        requirement.get("derived_classification")
        for dependency in dependencies
        for requirement in dependency["artifact_requirements"]
    )
    counts.pop(None, None)
    return {
        "governance_cp0_count": len({dependency["dependency_id"] for dependency in dependencies}),
        "artifact_role_count": sum(len(dependency["artifact_requirements"]) for dependency in dependencies),
        "technical_classification_counts": dict(sorted(counts.items())),
    }

