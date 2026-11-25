"""M4: value of information for choosing the next test (decide now / BMS / full charge-discharge).

Spec: docs/01_module_spec.md M4. Decisions: #2 (thresholds), #10 (misgrade penalty), #15 (tests), #18 (values), #22 (costs).
Routes are ordered RC(0) < RU(1) < RM(2). Sending a pack to a route above its true grade is a misgrade:
the buyer re-tests, the pack is resold at its true best route, and the center pays the re-test (penalty).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

ROUTES = ("RC", "RU", "RM")


@dataclass
class Economics:
    theta_ru: float = 0.60
    theta_rm: float = 0.85
    v_rm: float = 27.8                     # USD/kWh
    v_ru: float = 19.4                     # 2 x KECO auction reserve per actual kWh (decision #18, F64, F48)
    v_rc: dict = field(default_factory=lambda: {"NMC": 10.0, "LFP": -10.0, "LMO": -10.0})
    c_full: float = 26.1                   # direct cost: energy (181.9 KRW/kWh) + 1 h labour (decision #22, D-08)
    c_bms: float = 18.2                    # 1 h labour
    c_quick: float = 3.0                   # 10 min labour
    c_retest: float = 450.0                # market price of an outsourced evaluation (F17/F63) -> misgrade penalty
    penalty_mult: float = 1.0
    kwh: float = 64.0
    sigma_bms: float = 0.025

    def route_values(self, chem: str) -> np.ndarray:
        return np.array([self.v_rc[chem], self.v_ru, self.v_rm])

    def grade(self, s):
        s = np.asarray(s)
        return np.where(s >= self.theta_rm, 2, np.where(s >= self.theta_ru, 1, 0))


def best_feasible(v: np.ndarray, g: np.ndarray) -> np.ndarray:
    """Best route value among routes <= true grade g (downgrade allowed)."""
    cm = np.maximum.accumulate(v)          # best of routes 0..k
    return cm[g]


def value_matrix(eco: Economics, chem: str, s: np.ndarray) -> np.ndarray:
    """V[r, k] = realized USD of sending a pack with true SOH s_k to route r."""
    v = eco.route_values(chem)
    e = eco.kwh * np.asarray(s)
    g = eco.grade(s)
    vtrue = best_feasible(v, g)                     # per sample
    V = np.empty((3, len(e)))
    for r in range(3):
        ok = r <= g
        over = e * (v[r] - vtrue) + eco.c_retest    # lost value + buyer re-test (market price)
        V[r] = np.where(ok, e * v[r], e * v[r] - eco.penalty_mult * over)
    return V


def realized_value(eco: Economics, chem: str, route: int, s_true: float) -> float:
    return float(value_matrix(eco, chem, np.array([s_true]))[route, 0])


# ---------- posterior samples of pack SOH ----------
_U = np.array([0.05, 0.25, 0.5, 0.75, 0.95])


def sample_mean_from_quantiles(q: np.ndarray, u: np.ndarray) -> np.ndarray:
    """Inverse-CDF sampling from 5 quantiles, linear in between, linear tails from end segments."""
    x = np.interp(u, _U, q)
    lo_slope = (q[1] - q[0]) / (_U[1] - _U[0])
    hi_slope = (q[4] - q[3]) / (_U[4] - _U[3])
    x = np.where(u < _U[0], q[0] - (_U[0] - u) * lo_slope, x)
    x = np.where(u > _U[4], q[4] + (u - _U[4]) * hi_slope, x)
    return x


class Posterior:
    """Monte Carlo posterior of pack SOH = min over modules of (mean + module deviation)."""

    def __init__(self, q: np.ndarray, rng: np.random.Generator, K: int = 1000,
                 n_modules: int = 24, sigma_mod: float = 0.023,
                 common_u: np.ndarray | None = None,
                 common_module_z: np.ndarray | None = None,
                 soh_method: str = "min"):
        u = rng.random(K) if common_u is None else np.asarray(common_u, float)[:K]
        if u.shape != (K,):
            raise ValueError("common_u must contain at least K values")
        mu = sample_mean_from_quantiles(np.asarray(q, float), u)
        if common_module_z is None:
            module_z = rng.standard_normal((K, n_modules))
        else:
            module_z = np.asarray(common_module_z, float)[:K]
            if module_z.shape != (K, n_modules):
                raise ValueError("common_module_z must have shape (K, n_modules)")
        if soh_method == "min":
            # Preserve the original default calculation order for baseline reproducibility.
            aggregate = mu + (module_z * sigma_mod).min(axis=1)
        elif soh_method in ("p10", "mean"):
            module_soh = np.clip(mu[:, None] + module_z * sigma_mod, 0.0, 1.05)
            if soh_method == "p10":
                aggregate = np.quantile(module_soh, 0.10, axis=1)
            else:
                aggregate = module_soh.mean(axis=1)
        else:
            raise ValueError("soh_method must be one of: min, p10, mean")
        self.s = np.clip(aggregate, 0.0, 1.05)
        self.w = np.full(K, 1.0 / K)

    def update_bms(self, t: float, sigma: float):
        lw = -0.5 * ((t - self.s) / sigma) ** 2
        w = np.exp(lw - lw.max()) * self.w
        self.w = w / w.sum()

    def resample(self, rng, K=None):
        K = K or len(self.s)
        idx = rng.choice(len(self.s), size=K, p=self.w)
        return self.s[idx]


def _allowed(eco: Economics, s: np.ndarray, w: np.ndarray, beta: float) -> np.ndarray:
    """Route r may be labelled only if P(true grade >= r) >= 1 - beta (decision #33).
    w may be (K,) or (M, K) -> returns (3,) or (M, 3) boolean."""
    G = eco.grade(s)
    ind = np.stack([G >= r for r in range(3)])            # (3, K)
    prob = w @ ind.T                                      # (3,) or (M, 3)
    ok = prob >= 1 - beta - 1e-12
    ok[..., 0] = True                                     # recycling is always allowed
    return ok


def decide_now(eco: Economics, chem: str, post: Posterior, beta: float = 0.05) -> tuple[int, float]:
    V = value_matrix(eco, chem, post.s)
    ev = V @ post.w
    ev = np.where(_allowed(eco, post.s, post.w, beta), ev, -np.inf)
    r = int(np.argmax(ev))
    return r, float(ev[r])


def voi(eco: Economics, chem: str, post: Posterior, rng: np.random.Generator, n_outer: int = 200,
        beta: float = 0.05, common_outer_u: np.ndarray | None = None,
        common_outer_z: np.ndarray | None = None) -> dict:
    """Expected value gain of each test before deciding (myopic, one test), under the labelling rule #33."""
    V = value_matrix(eco, chem, post.s)
    _, u0 = decide_now(eco, chem, post, beta)
    # full test: perfect information -> the true best feasible route can always be labelled
    u_full = float(np.max(V, axis=0) @ post.w)
    # BMS: preposterior with Gaussian measurement noise, constrained decision per outcome
    if common_outer_u is None and common_outer_z is None:
        js = rng.choice(len(post.s), size=n_outer, p=post.w)
        noise = rng.normal(0, eco.sigma_bms, n_outer)
    elif common_outer_u is not None and common_outer_z is not None:
        outer_u = np.asarray(common_outer_u, float)[:n_outer]
        outer_z = np.asarray(common_outer_z, float)[:n_outer]
        if outer_u.shape != (n_outer,) or outer_z.shape != (n_outer,):
            raise ValueError("common_outer_u and common_outer_z must each contain n_outer values")
        js = np.searchsorted(np.cumsum(post.w), outer_u, side="right").clip(max=len(post.s) - 1)
        noise = outer_z * eco.sigma_bms
    else:
        raise ValueError("provide both common outer random arrays or neither")
    t = post.s[js] + noise
    lw = -0.5 * ((t[:, None] - post.s[None, :]) / eco.sigma_bms) ** 2
    W = np.exp(lw - lw.max(axis=1, keepdims=True)) * post.w[None, :]
    W /= W.sum(axis=1, keepdims=True)
    EV = W @ V.T                                           # (M, 3)
    EV = np.where(_allowed(eco, post.s, W, beta), EV, -np.inf)
    u_bms = float(np.mean(np.max(EV, axis=1)))
    return {"u0": u0, "full": max(0.0, u_full - u0), "bms": max(0.0, u_bms - u0)}
