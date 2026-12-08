"""Exact-Decimal CP0-19 cost and admission controls."""

from __future__ import annotations

from decimal import Decimal
from typing import Mapping


MILLION = Decimal("1000000")


class BudgetDenied(RuntimeError):
    pass


def settled_cost(
    input_tokens: int,
    cached_input_tokens: int,
    output_tokens: int,
    rates: Mapping[str, str],
) -> Decimal:
    if not 0 <= cached_input_tokens <= input_tokens or output_tokens < 0:
        raise ValueError("invalid token counts")
    uncached = input_tokens - cached_input_tokens
    return (
        Decimal(uncached) / MILLION * Decimal(rates["input"])
        + Decimal(cached_input_tokens) / MILLION * Decimal(rates["cached"])
        + Decimal(output_tokens) / MILLION * Decimal(rates["output"])
    )


class BudgetGuard:
    def __init__(self, *, hard_ceiling: str, settled: str = "0", reserved: str = "0") -> None:
        self.hard_ceiling = Decimal(hard_ceiling)
        self.settled = Decimal(settled)
        self.reserved = Decimal(reserved)
        self.dispatch_count = 0

    def admit(self, proposed: str | Decimal) -> dict[str, str]:
        proposed_value = Decimal(proposed)
        exposure = self.settled + self.reserved + proposed_value
        if proposed_value < 0 or exposure > self.hard_ceiling:
            raise BudgetDenied("HARD_BUDGET_ADMISSION_DENIED")
        return {
            "decision": "ADMIT_DRY_RUN_ONLY",
            "proposed_upper_bound_usd": format(proposed_value, "f"),
            "post_admission_exposure_usd": format(exposure, "f"),
        }

