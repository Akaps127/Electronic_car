"""M3: yearly inflow scenarios + virtual pack generator.

Spec: docs/01_module_spec.md M3. Decisions: #3 (public stream), #4 (virtual pack), #12 (Poisson),
#15 (BMS availability / error), #25 (chemistry streams).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

# Public obligated-return batteries, national (F51 actual 2025, F52 KECO forecast 2030-2033)
PUBLIC_KNOWN = {2025: 1508, 2030: 9658, 2031: 13645, 2032: 15708, 2033: 15929}
# All-EV national retirements (F30): scenario only
ALLEV_KNOWN = {"low": {2025: 8321, 2030: 107500}, "high": {2025: 8321, 2030: 170000}}


def _interp(known: dict[int, float], year: int, how: str = "loglinear") -> float:
    if year in known:
        return float(known[year])
    ys = sorted(known)
    lo = max(y for y in ys if y < year)
    hi = min(y for y in ys if y > year)
    t = (year - lo) / (hi - lo)
    a, b = known[lo], known[hi]
    return float(a * (b / a) ** t) if how == "loglinear" else float(a + (b - a) * t)


def national_inflow(year: int, stream: str = "public", how: str = "loglinear", case: str = "low") -> float:
    known = PUBLIC_KNOWN if stream == "public" else ALLEV_KNOWN[case]
    if year > max(known):
        raise ValueError(f"no data beyond {max(known)} for stream={stream}")
    return _interp(known, year, how)


def regional_daily_rate(year: int, share: float = 0.3648, stream: str = "public", **kw) -> float:
    return national_inflow(year, stream, **kw) * share / 365.0


@dataclass
class PackParams:
    n_modules: int = 24
    sigma_mod: float = 0.023
    soh_cap: float = 1.05
    p_bms: float = 0.414
    sigma_bms: float = 0.025
    kwh: float = 64.0
    soh_method: str = "min"


def aggregate_module_soh(modules: np.ndarray, method: str = "min") -> float:
    """Aggregate module SOH into pack SOH using a documented structural scenario."""
    values = np.asarray(modules, dtype=float)
    if values.ndim != 1 or not len(values):
        raise ValueError("modules must be a non-empty one-dimensional array")
    if method == "min":
        return float(np.min(values))
    if method == "p10":
        return float(np.quantile(values, 0.10))
    if method == "mean":
        return float(np.mean(values))
    raise ValueError("soh_method must be one of: min, p10, mean")


class PackFactory:
    """Draws packs from M2 out-of-fold predictions (one real battery = one pack's mean SOH + quick test).

    oof: rows (battery x SOC) with SOH, q05..q95. measurement SOC follows `soc_mode` (decision #9).
    """

    def __init__(self, oof: pd.DataFrame, datasets: list[str], params: PackParams | None = None,
                 soc_mode: str = "random_one"):
        self.p = params or PackParams()
        pool = oof[oof.dataset.isin(datasets)]
        if soc_mode == "fixed_50":
            pool = pool[pool.SOC == 50]
        elif soc_mode == "low_soc":
            pool = pool[pool.SOC <= 20]
        self.pool = pool.reset_index(drop=True)
        self.batteries = self.pool.battery_id.unique()
        self._rows = {b: g.index.to_numpy() for b, g in self.pool.groupby("battery_id")}

    def draw(self, rng: np.random.Generator) -> dict:
        b = self.batteries[rng.integers(len(self.batteries))]
        r = self.pool.loc[rng.choice(self._rows[b])]           # one measurement SOC for this pack
        mu = float(r.SOH)
        mods = np.clip(mu + rng.normal(0, self.p.sigma_mod, self.p.n_modules), 0.0, self.p.soh_cap)
        s_pack = aggregate_module_soh(mods, self.p.soh_method)
        has_bms = bool(rng.random() < self.p.p_bms)
        return dict(battery_id=b, dataset=r.dataset, soc=int(r.SOC), mu=mu, soh=s_pack, modules=mods,
                    q=np.array([r.q05, r.q25, r.q50, r.q75, r.q95]), has_bms=has_bms,
                    bms=float(s_pack + rng.normal(0, self.p.sigma_bms)), kwh=self.p.kwh)
