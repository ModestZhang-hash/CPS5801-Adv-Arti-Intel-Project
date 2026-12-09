import argparse
import json
from pathlib import Path

from implementation.canonical_io import sha256_file
from implementation.cp0_20_artifact_catalog import artifact_catalog
from implementation.cp0_20_dependency_classifier import rollup_dependency
from implementation.cp0_20_dependency_resolver import resolve_all
from implementation.cp0_20_governance_bridge import build_governing_register
from implementation.cp0_20_preflight_guard import GuardPolicy, assert_base_mode_allowed
from implementation.cp0_20_reports import (
    build_gap_actions,
    build_hard_stop_status,
    build_implementation_created_plan,
    build_status,
    render_reconciliation_report,
)
from implementation.schema_validation import validate_instance


def _verify_identity(path_value: str, declared_hash: str, label: str) -> dict:
    path = Path(path_value).resolve(strict=True)
    actual_hash = sha256_file(path)
    if actual_hash != declared_hash:
        raise ValueError(f"{label}_HASH_MISMATCH:{actual_hash}")
    return {"path": str(path), "sha256": actual_hash}


def _schema(revision_root: Path, name: str) -> dict:
    return json.loads((revision_root / "schemas" / name).read_text(encoding="utf-8", errors="strict"))


def run_governance_dependency_preflight(config: dict) -> dict:
    assert_base_mode_allowed(GuardPolicy(
        token=config["authorization_token"],
        allow_optional_full_preflight_preparation=config["allow_optional_full_preflight_preparation"],
    ))
    revision_root = Path(config["revision_root"]).resolve(strict=True)
    project_root = Path(config["project_root"]).resolve(strict=True)
    authority_identity = _verify_identity(config["authority_path"], config["authority_sha256"], "AUTHORITY")
    design_identity = _verify_identity(config["design_path"], config["design_sha256"], "DESIGN")
    governing_register = build_governing_register(authority_identity, design_identity)
    governance = {item["dependency_id"]: item for item in governing_register["decisions"]}
    resolved = resolve_all(project_root, artifact_catalog(), governance)

    dependencies = []
    artifact_schema = _schema(revision_root, "cp0_20_artifact_requirement_v2.schema.json")
    dependency_schema = _schema(revision_root, "cp0_20_dependency_record_v2.schema.json")
    for number in range(4, 20):
        dependency_id = f"CP0-{number:02d}"
        requirements = []
        for source in resolved["artifact_requirements"]:
            if source["dependency_id"] != dependency_id:
                continue
            item = dict(source)
            item.pop("dependency_id")
            errors = validate_instance(item, artifact_schema)
            if errors:
                raise ValueError("ARTIFACT_SCHEMA_VALIDATION_FAILED:" + ";".join(errors))
            requirements.append(item)
        rollup = rollup_dependency({"dependency_id": dependency_id, "artifact_requirements": requirements})
        rollup["governance_status"] = governance[dependency_id]["governance_status"]
        readiness = {
            "TECHNICAL_DEPENDENCY_AMBIGUOUS": "BLOCKED_AMBIGUOUS_TECHNICAL_DEPENDENCY",
            "TECHNICAL_DEPENDENCIES_MISSING": "BLOCKED_TRUE_TECHNICAL_DEPENDENCY",
            "RESOLVED_EXACT_FROM_GOVERNANCE": "RESOLVED_EXACT_FROM_GOVERNANCE",
            "TECHNICALLY_READY": "TECHNICALLY_READY",
        }[rollup["status"]]
        rollup["technical_readiness"] = readiness
        dependency = {
            "artifact_requirements": requirements,
            "dependency_id": dependency_id,
            "governance": {
                "authority": governance[dependency_id]["source_sha256"],
                "frozen_semantics": governance[dependency_id]["semantics"],
                "status": governance[dependency_id]["governance_status"],
            },
            "rollup": rollup,
        }
        errors = validate_instance(dependency, dependency_schema)
        if errors:
            raise ValueError("DEPENDENCY_SCHEMA_VALIDATION_FAILED:" + ";".join(errors))
        dependencies.append(dependency)
    registry = {"dependencies": dependencies, "schema": "cp0_20_resolved_dependency_registry_v2"}
    registry_errors = validate_instance(registry, _schema(revision_root, "cp0_20_resolved_dependency_registry_v2.schema.json"))
    if registry_errors:
        raise ValueError("REGISTRY_SCHEMA_VALIDATION_FAILED:" + ";".join(registry_errors))

    milestones = {
        "dependency_reclassification": "PASS",
        "formal_authority_validation": "PASS",
        "governance_reconciliation": "PASS",
        "schema_validation": "PASS",
        "zero_dispatch_guard": "PASS",
    }
    status = build_status(registry, [], milestones)
    status_errors = validate_instance(status, _schema(revision_root, "cp0_20_r002_status.schema.json"))
    if status_errors:
        raise ValueError("STATUS_SCHEMA_VALIDATION_FAILED:" + ";".join(status_errors))
    execution_counts = {
        "api_model_calls": 0,
        "confirmatory_access": False,
        "core_smoke_executed": False,
        "full_preflight_runs": 0,
        "named_negative_executed": 0,
        "named_negative_registered": 8,
        "network_calls": 0,
        "pilot_24_question_executed": False,
        "seed_5801_executed": False,
        "smoke_executed": 0,
        "smoke_registered": 37,
    }
    bounded_events = []
    if status["terminal_status"] == "BLOCKED_TRUE_TECHNICAL_DEPENDENCIES_MISSING":
        bounded_events.append({"code": status["terminal_status"], "evidence": {"gap_count": len(build_gap_actions(registry))}, "severity": "DOWNSTREAM_BLOCKING"})
    elif status["terminal_status"] == "BLOCKED_TECHNICAL_DEPENDENCY_AMBIGUOUS":
        bounded_events.append({"code": status["terminal_status"], "evidence": {"gap_count": len(build_gap_actions(registry))}, "severity": "RECONCILIATION_FATAL"})
    return {
        "execution_counts": execution_counts,
        "gap_actions": build_gap_actions(registry),
        "governing_register": governing_register,
        "hard_stop_status": build_hard_stop_status(bounded_events),
        "implementation_created_plan": build_implementation_created_plan(registry),
        "reconciliation_report": render_reconciliation_report(registry),
        "registry": registry,
        "resolver_search_count": resolved["search_count"],
        "status": status,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", required=True, choices=["GovernanceDependencyPreflight"])
    parser.add_argument("--project-root", required=True)
    parser.add_argument("--revision-root", required=True)
    parser.add_argument("--authorization-token", required=True)
    parser.add_argument("--authority-path", required=True)
    parser.add_argument("--authority-sha256", required=True)
    parser.add_argument("--design-path", required=True)
    parser.add_argument("--design-sha256", required=True)
    args = parser.parse_args()
    result = run_governance_dependency_preflight({
        "allow_optional_full_preflight_preparation": False,
        "authority_path": args.authority_path,
        "authority_sha256": args.authority_sha256,
        "authorization_token": args.authorization_token,
        "design_path": args.design_path,
        "design_sha256": args.design_sha256,
        "project_root": args.project_root,
        "revision_root": args.revision_root,
    })
    print(json.dumps(result, ensure_ascii=False, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
