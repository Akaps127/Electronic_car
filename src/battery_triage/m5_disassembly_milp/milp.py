"""M5: daily disassembly-level choice as a multiple-choice knapsack MILP (HiGHS via scipy).

Spec: docs/01_module_spec.md M5. Decisions: #13 (cell level), #21 (automation), #26 (info timing), #35 (separate stage).
For each graded pack i choose one level l in {P: keep pack, M: modules, C: cells} to maximize expected value
minus disassembly cost, subject to daily labour minutes. Module/cell SOH is revealed only after disassembly,
so the choice uses expected values from the pack's posterior (no future information).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.optimize import milp, LinearConstraint, Bounds

from battery_triage.m4_voi.voi import Economics, best_feasible

LEVELS = ("P", "M", "C")


@dataclass
class Labour:
    workers: int = 1
    hours_per_day: float = 8.0
    t_pm: float = 75.3          # min, pack -> modules (Lander 2023, computed)
    t_mc: float = 392.6         # min, modules -> cells (Lander 2023)
    wage_usd_h: float = 18.16   # 25,830 KRW / 1,422 (decision #8)
    automation: bool = False    # pack->module cost -43.75% (F44, decision #21)
    module_test_usd: float = 3.0   # 10-min module quick test labour after disassembly (F20, decision #22)

    @property
    def minutes(self):
        return self.workers * self.hours_per_day * 60.0

    def cost(self, level: str, n_modules: int) -> float:
        pm = self.t_pm / 60 * self.wage_usd_h * (1 - 0.4375 * self.automation)
        if level == "P":
            return 0.0
        if level == "M":
            return pm + n_modules * self.module_test_usd
        return pm + self.t_mc / 60 * self.wage_usd_h + n_modules * self.module_test_usd

    module_test_min: float = 10.0  # operator minutes per module quick test (F20: 10 min per pack/module)

    def time(self, level: str, n_modules: int = 24) -> float:
        tm = self.t_pm * (1 - 0.4375 * self.automation)     # automation shortens manual pack->module minutes
        test = n_modules * self.module_test_min              # operator attends each module test
        return {"P": 0.0, "M": tm + test, "C": tm + test + self.t_mc}[level]


def unit_value(eco: Economics, chem: str, soh: np.ndarray, kwh: np.ndarray) -> np.ndarray:
    """Value of units (modules/cells) sold at their best feasible route given true SOH."""
    v = eco.route_values(chem)
    g = eco.grade(soh)
    return kwh * soh * best_feasible(v, g)


def expected_level_values(eco, chem, pack_route_value, mu_samples, n_modules, sigma_mod, sigma_cell,
                          rng, n_cells_per_module=4):
    """Expected value of each level from posterior samples of the pack mean SOH (pre-disassembly)."""
    K = len(mu_samples)
    mods = mu_samples[:, None] + rng.normal(0, sigma_mod, (K, n_modules))
    kwh_m = eco.kwh / n_modules
    vm = unit_value(eco, chem, np.clip(mods, 0, 1.05), np.full_like(mods, kwh_m)).sum(1).mean()
    cells = mods[:, :, None] + rng.normal(0, sigma_cell, (K, n_modules, n_cells_per_module))
    vc = unit_value(eco, chem, np.clip(cells, 0, 1.05),
                    np.full_like(cells, kwh_m / n_cells_per_module)).sum((1, 2)).mean()
    return {"P": pack_route_value, "M": float(vm), "C": float(vc)}


def solve_day(w: np.ndarray, t: np.ndarray, minutes: float):
    """Multiple-choice knapsack. w, t: (n_packs, 3). Returns chosen level index per pack and objective."""
    n = w.shape[0]
    if n == 0:
        return np.array([], int), 0.0
    c = -w.ravel()
    A_one = np.zeros((n, 3 * n))
    for i in range(n):
        A_one[i, 3 * i:3 * i + 3] = 1
    cons = [LinearConstraint(A_one, 1, 1), LinearConstraint(t.ravel()[None, :], 0, minutes)]
    res = milp(c, constraints=cons, integrality=np.ones(3 * n), bounds=Bounds(0, 1))
    if not res.success:
        raise RuntimeError(res.message)
    z = res.x.reshape(n, 3).round().astype(int)
    return z.argmax(1), float(-res.fun)
