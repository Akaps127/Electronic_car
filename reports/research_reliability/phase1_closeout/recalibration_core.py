from __future__ import annotations

import math

import numpy as np
import pandas as pd


def conformal_qhat(scores, coverage: float = 0.90) -> float:
    """Finite-sample split-conformal order statistic; infinity if rank exceeds n."""
    values = np.asarray(scores, dtype=float)
    if values.ndim != 1 or values.size == 0:
        raise ValueError("scores must be a non-empty one-dimensional array")
    if not 0 < coverage < 1:
        raise ValueError("coverage must be between 0 and 1")
    rank = math.ceil((values.size + 1) * coverage)
    if rank > values.size:
        return float("inf")
    return float(np.partition(values, rank - 1)[rank - 1])


def choose_soc_calibration(scores, low_soc, min_groups_per_band: int = 10, coverage: float = 0.90):
    """Use Mondrian qhats only if each SOC band has enough independent groups."""
    values = np.asarray(scores, dtype=float)
    bands = np.asarray(low_soc, dtype=bool)
    if values.ndim != 1 or bands.shape != values.shape or values.size == 0:
        raise ValueError("scores and SOC-band flags must be non-empty one-dimensional arrays of equal length")
    low_n, high_n = int(bands.sum()), int((~bands).sum())
    if low_n >= min_groups_per_band and high_n >= min_groups_per_band:
        return {
            True: conformal_qhat(values[bands], coverage),
            False: conformal_qhat(values[~bands], coverage),
        }, "mondrian"
    pooled = conformal_qhat(values, coverage)
    return {True: pooled, False: pooled}, "pooled_fallback"


def apply_cqr(raw_quantiles, low_soc, qhats):
    """Sort quantiles, widen only q05/q95 by SOC band, and restore monotonicity."""
    raw = np.asarray(raw_quantiles, dtype=float)
    bands = np.asarray(low_soc, dtype=bool)
    if raw.ndim != 2 or raw.shape[1] != 5 or raw.shape[0] != bands.size:
        raise ValueError("raw_quantiles must have shape (n, 5) matching SOC-band flags")
    calibrated = np.sort(raw, axis=1)
    qhat = np.where(bands, qhats[True], qhats[False])
    calibrated[:, 0] -= qhat
    calibrated[:, -1] += qhat
    calibrated[:, 1] = np.minimum(calibrated[:, 1], calibrated[:, 2])
    calibrated[:, 3] = np.maximum(calibrated[:, 3], calibrated[:, 2])
    calibrated[:, 0] = np.minimum(calibrated[:, 0], calibrated[:, 1])
    calibrated[:, 4] = np.maximum(calibrated[:, 4], calibrated[:, 3])
    return calibrated


def assert_disjoint_group_sets(*group_sets):
    seen = set()
    for groups in group_sets:
        current = set(groups)
        if seen & current:
            raise AssertionError("group overlap across proper/calibration/test split")
        seen |= current


def select_one_per_group(frame: pd.DataFrame, seed: int) -> pd.DataFrame:
    """Select one SOC record per physical battery/cell group, not per repeated row."""
    if "group_id" not in frame:
        raise KeyError("group_id is required for physical-group selection")
    return frame.groupby("group_id", group_keys=False).sample(1, random_state=seed).reset_index(drop=True)


def available_calibration_sizes(group_count: int, sizes=(10, 20, 40, 60), min_test_groups: int = 10):
    """Return requested calibration sizes that leave the predeclared test holdout."""
    test_count = max(min_test_groups, math.ceil(group_count * 0.25))
    calibration_pool = group_count - test_count
    return [int(n) for n in sizes if int(n) <= calibration_pool]


def prediction_metrics(y, q05, q50, q95, boundary=(0.82, 0.88), threshold=0.85):
    y = np.asarray(y, dtype=float)
    lo, mid, hi = (np.asarray(v, dtype=float) for v in (q05, q50, q95))
    if y.ndim != 1 or not (y.shape == lo.shape == mid.shape == hi.shape) or y.size == 0:
        raise ValueError("y and quantiles must be non-empty one-dimensional arrays of equal length")
    covered = (lo <= y) & (y <= hi)
    straddle = (lo < threshold) & (hi > threshold)
    in_boundary = (y >= boundary[0]) & (y <= boundary[1])
    false_high = (mid >= threshold) & (y < threshold)
    false_low = (mid < threshold) & (y >= threshold)
    bn = int(in_boundary.sum())
    return {
        "n_test_groups": int(y.size),
        "mae_q50": float(np.mean(np.abs(mid - y))),
        "coverage90": float(np.mean(covered)),
        "mean_width": float(np.mean(hi - lo)),
        "boundary_n": bn,
        "boundary_straddle085": float(straddle[in_boundary].mean()) if bn else float("nan"),
        "boundary_miss_rate": float((~covered[in_boundary]).mean()) if bn else float("nan"),
        "boundary_over_share": float((false_high & in_boundary).sum() / bn) if bn else float("nan"),
        "boundary_under_share": float((false_low & in_boundary).sum() / bn) if bn else float("nan"),
        "boundary_over_given_low": float((false_high & in_boundary).sum() / ((in_boundary & (y < threshold)).sum()))
        if ((in_boundary & (y < threshold)).sum()) else float("nan"),
        "boundary_under_given_high": float((false_low & in_boundary).sum() / ((in_boundary & (y >= threshold)).sum()))
        if ((in_boundary & (y >= threshold)).sum()) else float("nan"),
    }
