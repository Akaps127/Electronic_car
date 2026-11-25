"""Shared statistics and scenario helpers for study 3."""
from __future__ import annotations

import copy
import math

import numpy as np
from scipy.stats import t


def classify_ci(low: float, high: float) -> str:
    """Classify investment advantage using the whole paired 95% interval."""
    if low > 0:
        return "C1 우세"
    if high < 0:
        return "기존 설비 우세"
    return "불확정"


def paired_delta(current, investment, value: str = "net", rep: str = "rep") -> dict:
    """Summarize investment-minus-current using matched replication IDs."""
    a = current[[rep, value]].rename(columns={value: "current"})
    b = investment[[rep, value]].rename(columns={value: "investment"})
    if a[rep].duplicated().any() or b[rep].duplicated().any():
        raise ValueError("replication IDs must be unique within each arm")
    joined = a.merge(b, on=rep, how="outer", validate="one_to_one", indicator=True)
    if not joined["_merge"].eq("both").all():
        raise ValueError("current and investment must have the same replication IDs")
    delta = (joined["investment"] - joined["current"]).to_numpy(dtype=float)
    if not np.isfinite(delta).all():
        raise ValueError("paired net values must be finite")
    n = len(delta)
    if n < 2:
        raise ValueError("at least two paired replications are required")
    mean = float(delta.mean())
    half = float(t.ppf(0.975, n - 1) * delta.std(ddof=1) / math.sqrt(n))
    return {"n": n, "mean": mean, "ci95_low": mean - half, "ci95_high": mean + half,
            "wins": int(np.count_nonzero(delta > 0)), "losses": int(np.count_nonzero(delta < 0)),
            "ties": int(np.count_nonzero(delta == 0)), "classification": classify_ci(mean - half, mean + half)}


def scale_instance_demand(instance, multiplier: float):
    """Return a copied C1 instance with scenario demand multiplied uniformly."""
    multiplier = float(multiplier)
    if not math.isfinite(multiplier) or multiplier <= 0:
        raise ValueError("demand multiplier must be finite positive")
    scaled = copy.copy(instance)
    scaled.D = np.asarray(instance.D, dtype=float).copy() * multiplier
    return scaled


def select_mode_rows(frame, mode: str):
    """Select rows by the explicit mode column (DataFrame.mode is a method)."""
    if "mode" not in frame.columns:
        raise ValueError("results must contain a mode column")
    return frame.loc[frame["mode"].eq(mode)].copy()


def standardize_reused_price_rows(frame):
    """Map the 15-C rack-price field to the study-3 schema without losing values."""
    if "rack_cost_mult" not in frame.columns:
        raise ValueError("reused 15-C rows must contain rack_cost_mult")
    result = frame.copy()
    price = result["rack_cost_mult"].astype(float)
    if "rack_price_mult" in result.columns:
        result["rack_price_mult"] = result["rack_price_mult"].fillna(price)
    else:
        result["rack_price_mult"] = price
    return result
