import re

from implementation.canonical_io import assert_utf8_lf
from implementation.cp0_20_dependency_classifier import count_registry_units


TERMINAL_PRECEDENCE = (
    "BLOCKED_PROTECTED_UPSTREAM_MUTATION",
    "BLOCKED_UNAUTHORIZED_ACTION",
    "BLOCKED_GOVERNANCE_TECHNICAL_CONTRADICTION_REQUIRES_CHAT_REVIEW",
    "BLOCKED_TECHNICAL_DEPENDENCY_AMBIGUOUS",
    "BLOCKED_TRUE_TECHNICAL_DEPENDENCIES_MISSING",
    "R002_DEPENDENCY_RECONCILIATION_PASS",
)


def _event_code(event) -> str:
    return event.get("code") if isinstance(event, dict) else event.code


def terminal_status(registry: dict, hard_stops, milestones: dict) -> str:
    del milestones
    event_codes = {_event_code(event) for event in hard_stops}
    for code in TERMINAL_PRECEDENCE[:3]:
        if code in event_codes:
            return code
    requirements = [item for dependency in registry.get("dependencies", ()) for item in dependency.get("artifact_requirements", ())]
    if any(item.get("materialization_status") == "AMBIGUOUS" for item in requirements):
        return "BLOCKED_TECHNICAL_DEPENDENCY_AMBIGUOUS"
    if any(item.get("materialization_status") == "VERIFIED_MISSING" and item.get("lifecycle_owner") == "UPSTREAM" for item in requirements):
        return "BLOCKED_TRUE_TECHNICAL_DEPENDENCIES_MISSING"
    return "R002_DEPENDENCY_RECONCILIATION_PASS"


def build_status(registry: dict, hard_stops, milestones: dict) -> dict:
    return {
        "counts": count_registry_units(registry),
        "milestones": dict(sorted(milestones.items())),
        "terminal_status": terminal_status(registry, hard_stops, milestones),
    }


def build_hard_stop_status(events) -> dict:
    serialized = []
    for event in events:
        if isinstance(event, dict):
            serialized.append(dict(event))
        else:
            serialized.append({"code": event.code, "evidence": event.evidence, "severity": event.severity})
    return {"events": serialized, "hard_stop_count": len(serialized), "schema": "cp0_20_r002_hard_stop_status_v1"}


def build_gap_actions(registry: dict) -> list[dict]:
    actions = []
    for dependency in registry["dependencies"]:
        for item in dependency["artifact_requirements"]:
            if item["lifecycle_owner"] != "UPSTREAM" or item["materialization_status"] not in {"VERIFIED_MISSING", "AMBIGUOUS"}:
                continue
            searched = [evidence.get("project_relative_path", "") for evidence in item.get("artifact_evidence", ()) + item.get("historical_evidence", ())]
            actions.append({
                "artifact_role": item["artifact_role"],
                "bounded_next_task": f"Provide one accepted hash/manifest-bound {item['artifact_role']} artifact without modifying historical evidence.",
                "dependency_id": dependency["dependency_id"],
                "downstream_blockers": list(item.get("blocking_effects", ())),
                "forbidden_shortcuts": ["download substitute", "invent bytes", "select by mtime", "reinterpret governance as materialization"],
                "requirement": item["artifact_role"].replace("_", " "),
                "searched_evidence": sorted(value for value in searched if value),
            })
    return sorted(actions, key=lambda item: (item["artifact_role"], item["dependency_id"]))


def render_reconciliation_report(registry: dict) -> str:
    lines = [
        "# CP0-20 r002 Governance and Technical Reconciliation",
        "",
        "| CP0 ID | Governance status | Artifact role | Lifecycle owner | Materialization | Derived classification | Selected artifact(s) | Historical qualification | Current blocker | Downstream consequence |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for dependency in registry["dependencies"]:
        governance_status = dependency["governance"]["status"]
        for item in dependency["artifact_requirements"]:
            selected = "; ".join(item["selected_local_artifacts"]) or "none"
            qualifications = "; ".join(item["preserved_qualifications"]) or "none"
            blocker = item["blocking_reason"] or "none"
            effects = "; ".join(item["blocking_effects"]) or "none"
            classification = item["derived_classification"] if item["derived_classification"] is not None else "null"
            lines.append(f"| {dependency['dependency_id']} | {governance_status} | {item['artifact_role']} | {item['lifecycle_owner']} | {item['materialization_status']} | {classification} | {selected} | {qualifications} | {blocker} | {effects} |")
    return "\n".join(lines) + "\n"


def build_implementation_created_plan(registry: dict) -> dict:
    roles = []
    for dependency in registry["dependencies"]:
        for item in dependency["artifact_requirements"]:
            if item["lifecycle_owner"] == "CP0_20_R002":
                roles.append({"artifact_role": item["artifact_role"], "dependency_id": dependency["dependency_id"], "state": item["materialization_status"]})
    return {"roles": roles, "schema": "cp0_20_r002_implementation_created_artifact_plan_v1"}


def assert_evidence_hygiene(data: bytes) -> None:
    assert_utf8_lf(data)
    text = data.decode("utf-8", errors="strict")
    if re.search(r"\$\(|\$[A-Za-z_]", text):
        raise ValueError("UNEXPANDED_TEMPLATE_EXPRESSION")
    if re.search(r"\b(?:TODO|TBD)\b", text, flags=re.IGNORECASE):
        raise ValueError("UNFINISHED_MARKER")
    if any(marker in text for marker in ("鈥", "Ã", "Â", "�")):
        raise ValueError("MOJIBAKE_DETECTED")

