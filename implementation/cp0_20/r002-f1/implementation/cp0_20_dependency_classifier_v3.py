def compute_status(requirements, repair_gates_pass):
    if not repair_gates_pass:
        return {
            "repair_status": "BLOCKED",
            "reconciliation_status": "BLOCKED",
            "readiness_status": "BLOCKED_REPAIR_FAILURE",
            "terminal_status": "R002_F1_RESOLVER_REPAIR_BLOCKED",
        }
    blocking = [
        item for item in requirements
        if item.get("blocking_for_full_preflight", False)
        and item.get("materialization_status") in {
            "VERIFIED_MISSING", "AMBIGUOUS", "MATERIALIZATION_PENDING"
        }
    ]
    if not blocking:
        return {
            "repair_status": "PASS",
            "reconciliation_status": "PASS",
            "readiness_status": "READY",
            "terminal_status": "R002_F1_RESOLVER_REPAIR_PASS_RECONCILIATION_PASS",
        }
    kinds = {item["materialization_status"] for item in blocking}
    if len(kinds) > 1:
        readiness = "BLOCKED_MULTIPLE_GAP_TYPES"
    elif "VERIFIED_MISSING" in kinds:
        readiness = "BLOCKED_TRUE_MISSING"
    elif "MATERIALIZATION_PENDING" in kinds:
        readiness = "BLOCKED_MATERIALIZATION_PENDING"
    else:
        readiness = "BLOCKED_GENUINE_AMBIGUITY"
    return {
        "repair_status": "PASS",
        "reconciliation_status": "PASS_WITH_GAPS",
        "readiness_status": readiness,
        "terminal_status": "R002_F1_RESOLVER_REPAIR_PASS_RECONCILIATION_PASS_WITH_GAPS",
    }

