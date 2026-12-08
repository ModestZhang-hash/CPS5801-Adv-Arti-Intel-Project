"""Closed execution guard: this materialization may never dispatch externally."""


class ProhibitedOperation(RuntimeError):
    pass


class ExecutionGuard:
    PROHIBITED = frozenset({
        "network", "openai", "model", "seed_5801", "confirmatory",
        "full_preflight", "core_smoke", "pilot",
    })

    def __init__(self) -> None:
        self.api_calls = 0
        self.network_calls = 0

    def attempt(self, operation: str) -> None:
        if operation in self.PROHIBITED:
            raise ProhibitedOperation(f"operation prohibited by execution contract: {operation}")
        raise ProhibitedOperation(f"operation not allowlisted: {operation}")

    def evidence(self) -> dict[str, object]:
        return {
            "pass": self.api_calls == 0 and self.network_calls == 0,
            "api_calls": self.api_calls,
            "network_calls": self.network_calls,
            "prohibited_paths": sorted(self.PROHIBITED),
            "all_external_execution_disabled": True,
        }
