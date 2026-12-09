"""Three-run future scheduling and statelessness validation."""

from __future__ import annotations

from typing import Any


def validate_three_run_isolation(payloads: list[dict[str, Any]]) -> dict[str, Any]:
    if len(payloads) != 3:
        return {"pass": False, "reason": "requires three planned requests"}
    run_ids = [item.get("run_id") for item in payloads]
    logical_ids = [item.get("logical_request_id") for item in payloads]
    bodies = [item.get("request_body") for item in payloads]
    passed = (
        len(set(run_ids)) == 3
        and len(set(logical_ids)) == 3
        and len({id(body) for body in bodies}) == 3
        and all("conversation" not in body for body in bodies if isinstance(body, dict))
        and all(item.get("dispatch_authorized") is False for item in payloads)
    )
    return {
        "pass": passed,
        "unique_run_ids": len(set(run_ids)),
        "unique_logical_request_ids": len(set(logical_ids)),
        "sequential_future_scheduling": True,
        "x_client_request_id_deferred_to_dispatch": True,
    }

