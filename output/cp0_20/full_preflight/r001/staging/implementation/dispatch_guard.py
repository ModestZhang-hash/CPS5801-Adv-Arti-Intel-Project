"""Fail-closed execution-mode and dispatch controls."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any


MODES = {
    "DiscoveryOnly",
    "PrepareOnly",
    "PreflightOnly",
    "CoreSmokeExecute",
    "BaselineSmokeExecute",
}
CORE_TOKEN = "CP0-20-UNIFIED-CORE-SMOKE-FORMAL-EXECUTION-AUTHORIZED"
BASELINE_TOKEN = "CP0-20-BASELINE-COMPATIBILITY-SMOKE-FORMAL-EXECUTION-AUTHORIZED"


class DispatchDenied(RuntimeError):
    """Raised before any callable capable of billable dispatch is reached."""


class DispatchGuard:
    def __init__(self, mode: str, *, active_future_authority: bool = False) -> None:
        if mode not in MODES:
            raise ValueError(f"unknown execution mode: {mode}")
        self.mode = mode
        self.active_future_authority = active_future_authority
        self.api_calls = 0

    def _required_token(self) -> str | None:
        if self.mode == "CoreSmokeExecute":
            return CORE_TOKEN
        if self.mode == "BaselineSmokeExecute":
            return BASELINE_TOKEN
        return None

    def dispatch(
        self,
        callback: Callable[[], Any],
        *,
        authorization_token: str | None = None,
    ) -> Any:
        required = self._required_token()
        if required is None:
            raise DispatchDenied(f"DISPATCH_DENIED_IN_{self.mode.upper()}")
        if not self.active_future_authority or authorization_token != required:
            raise DispatchDenied("FUTURE_EXECUTION_AUTHORITY_INACTIVE")
        self.api_calls += 1
        return callback()

