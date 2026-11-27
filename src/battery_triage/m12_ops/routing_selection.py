"""Statistics for paired M12 routing-policy selection experiments."""

from __future__ import annotations

import numpy as np
from scipy.stats import t


def factorial_effects(values: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
    """Return paired R2−R0, skip_full, and interaction effects by replication."""
    required = {"R0_OFF", "R2_OFF", "R0_ON", "R2_ON"}
    if set(values) != required:
        raise ValueError(f"values must contain exactly {sorted(required)}")
    arrays = {key: np.asarray(value, dtype=float) for key, value in values.items()}
    sizes = {array.shape for array in arrays.values()}
    if len(sizes) != 1 or any(array.ndim != 1 or len(array) == 0 for array in arrays.values()):
        raise ValueError("all factorial arms must be non-empty, equally sized 1-D arrays")
    return {
        "routing_off": arrays["R2_OFF"] - arrays["R0_OFF"],
        "routing_on": arrays["R2_ON"] - arrays["R0_ON"],
        "skip_r0": arrays["R0_ON"] - arrays["R0_OFF"],
        "skip_r2": arrays["R2_ON"] - arrays["R2_OFF"],
        "interaction": ((arrays["R2_ON"] - arrays["R0_ON"])
                        - (arrays["R2_OFF"] - arrays["R0_OFF"])),
    }


def summarize_paired(differences: np.ndarray, confidence: float = 0.95) -> dict:
    """Summarize paired differences with a two-sided Student-t confidence interval."""
    x = np.asarray(differences, dtype=float)
    if x.ndim != 1 or not len(x) or not np.isfinite(x).all():
        raise ValueError("differences must be a non-empty finite 1-D array")
    if not 0 < confidence < 1:
        raise ValueError("confidence must be between 0 and 1")
    mean = float(x.mean())
    se = float(x.std(ddof=1) / np.sqrt(len(x))) if len(x) > 1 else 0.0
    margin = float(t.ppf((1 + confidence) / 2, len(x) - 1) * se) if len(x) > 1 else 0.0
    return {
        "n": int(len(x)),
        "mean": mean,
        "ci_low": mean - margin,
        "ci_high": mean + margin,
        "wins": int(np.count_nonzero(x > 0)),
        "win_rate": float(np.count_nonzero(x > 0) / len(x)),
    }


def classify_policy(delta_mean: float, ci_low: float, ci_high: float) -> str:
    """Classify R2−R0 using the paired 95% CI sign rule."""
    if ci_low > ci_high:
        raise ValueError("ci_low must not exceed ci_high")
    if ci_low > 0:
        return "R2"
    if ci_high < 0:
        return "R0"
    return "uncertain"


def select_by_forecast(paired_r2_minus_r0: np.ndarray, confidence: float = 0.95) -> dict:
    """Select only when the paired forecast CI excludes zero; otherwise defer."""
    summary = summarize_paired(paired_r2_minus_r0, confidence=confidence)
    return {**summary, "policy": classify_policy(summary["mean"], summary["ci_low"],
                                                 summary["ci_high"])}
