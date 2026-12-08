"""Resume sealing after the preserved unsealed secret-scan failure."""

from __future__ import annotations

import json

import execute_phase_a_and_blocker as phase


def main() -> None:
    phase.PAYLOAD = phase.OUTPUT / "return_payload_sealed"
    admission = json.loads((phase.EXEC / "BUDGET_ADMISSION.json").read_text(encoding="utf-8"))
    prereqs = json.loads((phase.EXEC / "PROVIDER_PREREQUISITE_CHECK.json").read_text(encoding="utf-8"))
    plans = []
    for path in sorted((phase.EXEC / "request_manifests").glob("*.json")):
        plans.append(json.loads(path.read_text(encoding="utf-8")))
    plans.extend(json.loads((phase.EXEC / "EVALUATOR_LOGICAL_CALL_ENVELOPES.json").read_text(encoding="utf-8"))["records"])
    phase.materialize_return("BLOCKED_PROVIDER_CREDENTIAL_OR_BILLING", admission, prereqs, plans)


if __name__ == "__main__":
    main()
