"""Small calculation helpers for paired 2x2 policy experiments."""

from __future__ import annotations

from collections.abc import Mapping


def interaction(values: Mapping[str, float]) -> float:
    """Return the P4-by-R2 difference-in-differences for one replication."""
    return values["P4_R2"] - values["P4_R1"] - values["P0_R2"] + values["P0_R1"]


def shapley_contributions(values: Mapping[str, float]) -> tuple[float, float]:
    """Return averaged P4 and R2 contributions for one complete 2x2 result."""
    phi_p = 0.5 * ((values["P4_R1"] - values["P0_R1"])
                   + (values["P4_R2"] - values["P0_R2"]))
    phi_r = 0.5 * ((values["P0_R2"] - values["P0_R1"])
                   + (values["P4_R2"] - values["P4_R1"]))
    return phi_p, phi_r


def p0_r2_wait_score(*, has_bms: bool, tier1: bool, wait_days: float, hold_day: float) -> float:
    """R2's negative waiting score when P0 would need a pack test; BMS is immediate."""
    if has_bms and tier1:
        return 0.0
    return -hold_day * wait_days
