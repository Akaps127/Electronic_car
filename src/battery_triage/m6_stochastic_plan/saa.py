"""M6: two-stage stochastic capacity plan (sample average approximation) + chamber shadow price.

Spec: docs/01_module_spec.md M6. Decisions: #14 (first stage = equipment), #36 (formulation).
Stage 1: number of chambers k (here-and-now).  Stage 2 (per scenario, weekly buckets): which packs get a
full test, x_i in [0,1] (LP relaxation), to maximize sum_i g_i x_i subject to weekly chamber hours
sum_{i in week} t_full_eff x_i <= k * 168.  g_i = value of a full test minus its cost (M4).
The dual of the weekly capacity constraint = value of one more chamber-hour (USD/h) -> lambda for policy P4.
"""
from __future__ import annotations

import numpy as np
from scipy.optimize import linprog


def second_stage(g: np.ndarray, week: np.ndarray, k: int, t_eff: float, weeks: int = 52):
    """LP for one scenario. Returns (objective, mean dual over weeks [USD per chamber-hour], tested share)."""
    keep = g > 0                                   # packs with non-positive gain are never tested
    g, week = g[keep], week[keep]
    n = len(g)
    if n == 0:
        return 0.0, 0.0, 0.0
    A = np.zeros((weeks, n))
    A[week, np.arange(n)] = t_eff
    res = linprog(-g, A_ub=A, b_ub=np.full(weeks, k * 168.0), bounds=(0, 1), method="highs")
    duals = -res.ineqlin.marginals                 # >= 0
    return float(-res.fun), float(duals.mean()), float(res.x.sum() / max(1, keep.size))


def make_scenarios(gain_pool: np.ndarray, rate_per_day: float, N: int, seed: int = 0, weeks: int = 52):
    """Each scenario: Poisson weekly arrivals; each arrival draws a pack gain from the pool."""
    rng = np.random.default_rng(seed)
    out = []
    for _ in range(N):
        n_w = rng.poisson(rate_per_day * 7, weeks)
        week = np.repeat(np.arange(weeks), n_w)
        g = rng.choice(gain_pool, size=week.size, replace=True)
        out.append((g, week))
    return out


def saa_curve(scen, ks, t_eff):
    """Expected stage-2 value and shadow price for each first-stage k."""
    rows = []
    for k in ks:
        vals, lams, shares = zip(*[second_stage(g, w, k, t_eff) for g, w in scen])
        rows.append(dict(k=k, value=np.mean(vals), value_se=np.std(vals, ddof=1) / np.sqrt(len(vals)),
                         shadow_price=np.mean(lams), tested_share=np.mean(shares)))
    return rows
