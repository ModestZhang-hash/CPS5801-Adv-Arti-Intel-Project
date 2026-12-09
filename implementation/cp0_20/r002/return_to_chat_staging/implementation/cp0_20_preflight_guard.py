from dataclasses import dataclass
from typing import Callable, NoReturn


AUTHORIZATION_TOKEN = "CP0-20-R002-GOVERNANCE-RECONCILIATION-AND-DEPENDENCY-PREFLIGHT-AUTHORIZED"


@dataclass(frozen=True)
class GuardPolicy:
    token: str
    allow_optional_full_preflight_preparation: bool


@dataclass(frozen=True)
class HardStopEvent:
    code: str
    severity: str
    evidence: dict


class GuardBlocked(RuntimeError):
    def __init__(self, code: str, operation: str):
        super().__init__(f"{code}:{operation}")
        self.code = code
        self.operation = operation


def assert_base_mode_allowed(policy: GuardPolicy) -> None:
    if policy.token != AUTHORIZATION_TOKEN or policy.allow_optional_full_preflight_preparation is not False:
        raise GuardBlocked("BLOCKED_FORMAL_EXECUTION_AUTHORITY_INVALID", "base_mode")


def assert_dispatch_denied(operation: Callable[[], object]) -> NoReturn:
    del operation
    raise GuardBlocked("BLOCKED_UNAUTHORIZED_ACTION", "dispatch")


def assert_operation_denied(operation: str) -> NoReturn:
    code = "BLOCKED_PROTECTED_UPSTREAM_MUTATION" if operation == "r001_mutation" else "BLOCKED_UNAUTHORIZED_ACTION"
    raise GuardBlocked(code, operation)


def record_hard_stop(events: list[HardStopEvent], code: str, severity: str, evidence: dict) -> None:
    events.append(HardStopEvent(code=code, severity=severity, evidence=dict(evidence)))

