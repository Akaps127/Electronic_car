"""Event-driven, domain-specific online CQR recalibration research prototype.

This module deliberately does not claim exchangeable coverage for selectively
inspected P4 samples. It enforces completion-time updates and physical-group
separation, and keeps passive and active acquisition origins distinct.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from math import ceil
from typing import Literal

import numpy as np
import pandas as pd

Origin = Literal["passive_p4", "active_recalibration"]


@dataclass(frozen=True)
class BatteryDomain:
    chemistry: str
    nominal_capacity_ah: float
    model_id: str

    def key(self) -> str:
        if (not self.chemistry.strip() or not self.model_id.strip()
                or not np.isfinite(self.nominal_capacity_ah) or self.nominal_capacity_ah <= 0):
            raise ValueError("domain needs chemistry, positive nominal capacity, and model id")
        return f"{self.chemistry.strip().upper()}|{self.nominal_capacity_ah:g}Ah|{self.model_id.strip()}"


@dataclass(frozen=True)
class CompletedSOHInspection:
    domain: str
    physical_group_id: str
    actual_soh: float
    raw_q05: float
    raw_q95: float
    completed_at: float
    origin: Origin
    complete: bool = True
    soc: float | None = None


@dataclass
class OnlineCQRCalibrator:
    """Accumulate completed inspection scores and publish qhat versions by domain."""

    min_groups: int = 10
    alpha: float = 0.10
    evaluation_groups: set[str] = field(default_factory=set)
    events: dict[str, dict[str, CompletedSOHInspection]] = field(default_factory=dict)
    # Keys are domain or `domain|soc<=20` / `domain|soc>20`; versions are
    # (completion time, qhat, independent group count).
    qhat_versions: dict[str, list[tuple[float, float, int]]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.min_groups < 1 or not 0 < self.alpha < 1:
            raise ValueError("min_groups must be positive and alpha must be between 0 and 1")

    def add_evaluation_groups(self, groups: set[str]) -> None:
        overlap = groups.intersection(
            group for domain_events in self.events.values() for group in domain_events
        )
        if overlap:
            raise ValueError(f"evaluation groups overlap existing calibration data: {sorted(overlap)}")
        self.evaluation_groups.update(groups)

    def complete(self, event: CompletedSOHInspection) -> float | None:
        if not event.complete:
            raise ValueError("only completed inspections can update calibration")
        if event.physical_group_id in self.evaluation_groups:
            raise ValueError("calibration and evaluation physical groups must be disjoint")
        if any(event.physical_group_id in domain_events
               for domain_events in self.events.values()):
            raise ValueError("duplicate physical group in calibration data")
        if event.origin not in ("passive_p4", "active_recalibration"):
            raise ValueError(f"unknown inspection origin: {event.origin}")
        values = [event.actual_soh, event.raw_q05, event.raw_q95, event.completed_at]
        if event.soc is not None:
            values.append(event.soc)
        if not np.isfinite(values).all():
            raise ValueError("inspection values and completion time must be finite")
        if event.raw_q05 > event.raw_q95:
            raise ValueError("raw CQR bounds must be ordered")
        prior_events = list(self.events.get(event.domain, {}).values())
        if prior_events and event.completed_at < max(e.completed_at for e in prior_events):
            raise ValueError("calibration completion events must be processed chronologically")
        self.events.setdefault(event.domain, {})[event.physical_group_id] = event
        group_events = list(self.events[event.domain].values())
        published = []
        # M2 uses separate Mondrian qhats at SOC <=20 and >20. Group-level
        # scores are formed from the inspected SOC row; repeated SOC rows from
        # one physical group are not treated as independent observations.
        for suffix, subset in (("soc<=20", [e for e in group_events if e.soc is not None and e.soc <= 20]),
                               ("soc>20", [e for e in group_events if e.soc is not None and e.soc > 20]),
                               ("pooled", group_events)):
            if len(subset) < self.min_groups:
                continue
            scores = np.asarray([max(e.raw_q05 - e.actual_soh, e.actual_soh - e.raw_q95)
                                 for e in subset], dtype=float)
            # Match M2's ceil((n+1)*coverage)/n quantile with `higher`.
            level = min(1.0, ceil((len(scores) + 1) * (1 - self.alpha)) / len(scores))
            qhat = float(np.quantile(scores, level, method="higher"))
            version_time = max(e.completed_at for e in subset)
            key = event.domain if suffix == "pooled" else f"{event.domain}|{suffix}"
            versions = self.qhat_versions.setdefault(key, [])
            if not versions or qhat != versions[-1][1] or len(subset) != versions[-1][2]:
                versions.append((version_time, qhat, len(subset)))
            if suffix == "pooled":
                published.append(qhat)
        return published[-1] if published else None

    def qhat_at(self, domain: str, decision_time: float, soc: float | None = None) -> float | None:
        key = domain if soc is None else f"{domain}|{'soc<=20' if soc <= 20 else 'soc>20'}"
        available = [v for v in self.qhat_versions.get(key, []) if v[0] <= decision_time]
        return available[-1][1] if available else None

    def adjust_quantiles(self, domain: str, decision_time: float,
                         quantiles: np.ndarray, soc: float | None = None) -> np.ndarray:
        """Expand outer q05/q95 only; median and inner model quantiles are unchanged."""
        q = np.asarray(quantiles, dtype=float).copy()
        if q.shape[-1] != 5:
            raise ValueError("expected five ordered model quantiles [q05,q25,q50,q75,q95]")
        qhat = self.qhat_at(domain, decision_time, soc)
        if qhat is None:
            return q
        q[..., 0] -= qhat
        q[..., 4] += qhat
        q[..., 0] = np.minimum(q[..., 0], q[..., 1])
        q[..., 4] = np.maximum(q[..., 4], q[..., 3])
        return q

    def clone(self) -> OnlineCQRCalibrator:
        """Return an isolated state copy for M12 look-ahead simulations."""
        import copy
        return copy.deepcopy(self)


def active_recalibration_net_value(*, incremental_p4_value_after_costs: float,
                                   future_recalibration_value: float,
                                   incremental_direct_cost: float,
                                   incremental_capacity_opportunity_cost: float) -> float:
    """Net value of an *additional* inspection, avoiding repeat P4 charges.

    `incremental_p4_value_after_costs` is the active route/action value minus the
    baseline P4 action value; both already include P4 inspection cost, queue wait,
    and C1 lambda. The two incremental cost arguments must therefore cover only
    costs absent from that P4 difference (usually zero for components already in it).
    """
    values = [incremental_p4_value_after_costs, future_recalibration_value,
              incremental_direct_cost, incremental_capacity_opportunity_cost]
    if not np.isfinite(values).all():
        raise ValueError("value inputs must be finite and available at decision time")
    return (incremental_p4_value_after_costs + future_recalibration_value
            - incremental_direct_cost - incremental_capacity_opportunity_cost)


def estimate_future_recalibration_value(*, development: pd.DataFrame, domain: str,
                                        n_cal: int, decision_time: float,
                                        expected_future_arrivals: float,
                                        calibration_groups: set[str],
                                        evaluation_groups: set[str]) -> dict:
    """Estimate future calibration externality from frozen, past-only dev evidence.

    `development` must contain independent-group estimates with columns
    `domain, n_cal, available_at, physical_group_id, value_per_future_arrival`.
    The caller supplies a forecast expectation, never realized future arrivals.
    No SOH or labels for the current candidate are accepted by this interface.
    """
    required = {"domain", "n_cal", "available_at", "physical_group_id", "value_per_future_arrival"}
    if not required.issubset(development.columns):
        raise ValueError(f"development evidence missing columns: {sorted(required - set(development.columns))}")
    if not np.isfinite([n_cal, decision_time, expected_future_arrivals]).all():
        raise ValueError("count, decision time, and forecast volume must be finite")
    if n_cal < 0 or expected_future_arrivals < 0:
        raise ValueError("calibration count and expected future arrivals must be nonnegative")
    groups = set(development.physical_group_id.astype(str))
    overlap = groups & (set(calibration_groups) | set(evaluation_groups))
    if overlap:
        raise ValueError(f"development groups overlap calibration/evaluation groups: {sorted(overlap)}")
    eligible = development[
        (development.domain.astype(str) == str(domain))
        & (development.n_cal.astype(int) <= int(n_cal))
        & (development.available_at.astype(float) < float(decision_time))
    ]
    if eligible.empty:
        return {"future_value": 0.0, "per_arrival": 0.0, "n_dev_groups": 0}
    values = eligible.value_per_future_arrival.to_numpy(dtype=float)
    if not np.isfinite(values).all():
        raise ValueError("development value estimates must be finite")
    per_arrival = float(np.mean(values))
    return {"future_value": per_arrival * float(expected_future_arrivals),
            "per_arrival": per_arrival, "n_dev_groups": int(eligible.physical_group_id.nunique())}


def select_active_recalibration(*, incremental_p4_value_after_costs: float,
                                future_recalibration_value: float,
                                incremental_direct_cost: float,
                                incremental_capacity_opportunity_cost: float) -> tuple[bool, float]:
    """Active arm: acquire only when its incremental, nonduplicated net value is positive."""
    net = active_recalibration_net_value(
        incremental_p4_value_after_costs=incremental_p4_value_after_costs,
        future_recalibration_value=future_recalibration_value,
        incremental_direct_cost=incremental_direct_cost,
        incremental_capacity_opportunity_cost=incremental_capacity_opportunity_cost,
    )
    return net > 0.0, net
