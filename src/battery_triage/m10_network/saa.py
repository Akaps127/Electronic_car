"""C1: yearly network design as a two-stage stochastic MILP solved by sample average approximation (decision #45).

First stage (here and now, integer):
  add[j, k]  equipment added at center j, k in {F pack channel, R module rack, B disassembly worker}
  a[s, j]    province s sends its packs to center j (binary, one center per province)
Second stage (scenario w x month t x center j x pack class c, continuous):
  xF, xM     packs given a pack test / disassembly + module test
  b          packs carried to the next month (storage, pays holding)
  the rest of the month's arrivals are labelled with tier-1 information (gain 0 relative to "now")
Objective (min): equipment cost per year + expected transport - expected net gain of precision tests + holding.
Duals of the capacity rows with the design fixed = value of one more test slot at center j (USD per test),
read by P4 as the congestion price (C3) -> lambda[j, F], lambda[j, M] (= rack + bench dual).
"""
from __future__ import annotations

import time
from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.optimize import Bounds, LinearConstraint, linprog, milp
from scipy.sparse import coo_matrix

from battery_triage.m10_network import network as net

K3 = ("F", "R", "B")
HOLD_MONTH = 5.5 * 365 / 12          # decision #37 holding cost per pack-month
DEMAND_SIGMA = 0.10                  # year-level demand uncertainty inside a scenario case (assumption, decision #50)


def carry_forward_equipment(previous: np.ndarray, additions: np.ndarray) -> np.ndarray:
    """Keep prior-year equipment and add this year's integer investment."""
    previous, additions = np.asarray(previous, float), np.asarray(additions, float)
    if previous.shape != additions.shape:
        raise ValueError("previous equipment and additions must have the same shape")
    return previous + additions


def equipment_additions(previous: np.ndarray, current: np.ndarray) -> np.ndarray:
    """Recover new purchases from consecutive-year equipment totals."""
    previous, current = np.asarray(previous, float), np.asarray(current, float)
    if previous.shape != current.shape:
        raise ValueError("previous equipment and current totals must have the same shape")
    additions = current - previous
    if np.any(additions < -1e-9):
        raise ValueError("equipment totals cannot decrease in the C1 carry-forward model")
    return np.maximum(additions, 0.0)


def annualized_equipment_cost(current: np.ndarray, initial: np.ndarray, unit_cost: np.ndarray) -> float:
    """Annual charge for all added units, excluding equipment already installed initially."""
    current, initial = np.asarray(current, float), np.asarray(initial, float)
    unit_cost = np.asarray(unit_cost, float)
    if current.shape != initial.shape or current.ndim != 2 or current.shape[1] != len(unit_cost):
        raise ValueError("equipment arrays must be center x equipment, matching unit_cost")
    added = equipment_additions(initial, current)
    return float((added * unit_cost[None, :]).sum())


@dataclass
class Classes:
    """Pack classes for the LP: share among packs with / without BMS, mean net gains of the two test paths."""
    share_bms: np.ndarray
    share_nobms: np.ndarray
    nF: np.ndarray
    nM: np.ndarray

    def mix(self, p_bms: float) -> np.ndarray:
        return p_bms * self.share_bms + (1 - p_bms) * self.share_nobms


def pack_classes(pool: dict, c_full: float = 26.1, c_mod: float = 48.9) -> Classes:
    """Up to 8 classes: BMS yes/no x preferred path F/M x gain above/below the median. Packs whose best
    net gain is <= 0 are labelled now and need no class."""
    nF_all = pool["g_full1"] - c_full
    nM_all = pool["g_mod"] - c_mod
    sh_b, sh_n, nF, nM = [], [], [], []
    for flag in (True, False):
        m = pool["has_bms"].astype(bool) == flag
        f, mm = nF_all[m], nM_all[m]
        best = np.maximum(f, mm)
        for pref in ("F", "M"):
            sel = (best > 0) & ((mm > f) if pref == "M" else (mm <= f))
            if sel.sum() == 0:
                continue
            med = np.median(best[sel])
            for part in (best[sel] >= med, best[sel] < med):
                idx = np.flatnonzero(sel)[part]
                if len(idx) == 0:
                    continue
                share = len(idx) / m.sum()
                sh_b.append(share if flag else 0.0)
                sh_n.append(0.0 if flag else share)
                nF.append(f[idx].mean()); nM.append(mm[idx].mean())
    return Classes(np.array(sh_b), np.array(sh_n), np.array(nF), np.array(nM))


@dataclass
class Instance:
    year: int
    D: np.ndarray            # (N, 12, S) packs arriving at the network per scenario, month, province
    pi: np.ndarray           # (C,) class shares
    cls: Classes
    tr: np.ndarray           # (S, J) USD per pack
    cap: np.ndarray          # (J, 3) tests per unit per month
    base: np.ndarray         # (J, 3) equipment already there
    ub_add: np.ndarray       # (J, 3)
    storage: np.ndarray      # (J,)
    cost: np.ndarray         # (3,) USD per unit-year
    centers: list
    sido: list


def make_instance(year: int, cls: Classes, N: int, seed: int, case: str = "base", bms_case: str = "mid",
                  direct: float = net.DIRECT_RECYCLE, transport_case: str = "base", base: np.ndarray | None = None,
                  rack_cost_mult: float = 1.0, module_test_h: float = 8.0, keco_other_F: int = 0,
                  worker_cost_mult: float = 1.0) -> Instance:
    rng = np.random.default_rng([seed, year, 77])
    ct = net.center_table(keco_other_F)
    lam_s = net.sido_demand(year, case).to_numpy() * (1 - direct) / 12.0
    mult = np.exp(DEMAND_SIGMA * rng.standard_normal(N) - DEMAND_SIGMA ** 2 / 2)
    D = rng.poisson(lam_s[None, None, :] * mult[:, None, None], size=(N, 12, len(lam_s))).astype(float)
    cap = np.array([[net.monthly_capacity(m)[k] for k in K3] for m in ct["mode"]])
    cap[:, 1] *= 8.0 / module_test_h if module_test_h < 8.0 else 1.0     # shorter module test: rack also turns
    b0 = ct[["F0", "R0", "B0"]].to_numpy(float) if base is None else np.asarray(base, float)
    ub = np.tile([200.0, 600.0, 120.0], (len(ct), 1))                    # loose: never binding in exp5 (checked)
    cost = np.array([net.CHAMBER_USD_YEAR, net.RACK_USD_YEAR * rack_cost_mult,
                     net.WORKER_USD_YEAR * worker_cost_mult])
    return Instance(year, D, cls.mix(net.bms_share_path(year, bms_case)), cls,
                    net.transport_usd(transport_case).to_numpy(), cap, b0, ub, ct["storage"].to_numpy(float), cost,
                    list(ct.index), list(net.SIDO))


@dataclass
class Design:
    add: np.ndarray          # (J, 3)
    a: np.ndarray            # (S, J) 0/1
    obj: float               # expected net value per year (USD), higher is better
    parts: dict
    lam: np.ndarray | None   # (J, 2) USD per test slot: F, M
    sec: float
    gap: float


def _build(inst: Instance, fix: tuple | None = None):
    """Sparse model. fix = (add, a) turns the first stage into constants (LP for evaluation / duals)."""
    N, T, S = inst.D.shape
    J, C = len(inst.centers), len(inst.pi)
    nF, nM = inst.cls.nF, inst.cls.nM
    n1 = 0 if fix else J * 3 + S * J
    nx = N * T * J * C * 3
    nv = n1 + nx

    def xi(w, t, j, c, v):
        return n1 + (((w * T + t) * J + j) * C + c) * 3 + v

    obj = np.zeros(nv)
    const = 0.0
    if fix:
        add, a = fix
        const += annualized_equipment_cost(add, np.zeros_like(add), inst.cost)
        const += float((a * inst.D.sum(axis=1).mean(axis=0)[:, None] * inst.tr).sum())
    else:
        obj[:J * 3] = np.tile(inst.cost, J)
        ED = inst.D.sum(axis=1).mean(axis=0)                                  # expected packs per year per province
        obj[J * 3:n1] = (ED[:, None] * inst.tr).ravel()
    w_, t_, j_, c_ = np.meshgrid(np.arange(N), np.arange(T), np.arange(J), np.arange(C), indexing="ij")
    w_, t_, j_, c_ = w_.ravel(), t_.ravel(), j_.ravel(), c_.ravel()
    iF, iM, iB = xi(w_, t_, j_, c_, 0), xi(w_, t_, j_, c_, 1), xi(w_, t_, j_, c_, 2)
    obj[iF] = -nF[c_] / N
    obj[iM] = -nM[c_] / N
    obj[iB] = HOLD_MONTH / N
    rows, cols, vals, lo, hi = [], [], [], [], []
    r = 0
    if not fix:                                                             # one center per province
        for s in range(S):
            rows += [r] * J; cols += [J * 3 + s * J + j for j in range(J)]; vals += [1.0] * J
            lo.append(1.0); hi.append(1.0); r += 1
    # flow rows (w, t, j, c): xF + xM + b_t - b_{t-1} - arrivals <= 0
    nflow = len(w_)
    rr = r + np.arange(nflow)
    rows += list(np.repeat(rr, 3)); cols += list(np.stack([iF, iM, iB], 1).ravel()); vals += [1.0, 1.0, 1.0] * nflow
    prev = t_ > 0
    rows += list(rr[prev]); cols += list(xi(w_[prev], t_[prev] - 1, j_[prev], c_[prev], 2)); vals += [-1.0] * int(prev.sum())
    arr = inst.D[w_, t_, :] * inst.pi[c_][:, None]                          # (nflow, S)
    if fix:
        rhs = (arr * fix[1][:, j_].T).sum(axis=1)
        lo += [-np.inf] * nflow; hi += list(rhs)
    else:
        rows += list(np.repeat(rr, S)); cols += list((J * 3 + np.arange(S)[None, :] * J + j_[:, None]).ravel())
        vals += list(-arr.ravel())
        lo += [-np.inf] * nflow; hi += [0.0] * nflow
    r += nflow
    # capacity rows (w, t, j, k) and storage
    cap_rows = {}
    for kk, (k, v) in enumerate((("F", 0), ("R", 1), ("B", 1))):
        for w in range(N):
            for t in range(T):
                for j in range(J):
                    cs = [xi(w, t, j, c, v) for c in range(C)]
                    rows += [r] * C; cols += cs; vals += [1.0] * C
                    base_cap = inst.cap[j, kk] * inst.base[j, kk]
                    if fix:
                        lo.append(-np.inf); hi.append(base_cap + inst.cap[j, kk] * fix[0][j, kk])
                    else:
                        rows.append(r); cols.append(j * 3 + kk); vals.append(-inst.cap[j, kk])
                        lo.append(-np.inf); hi.append(base_cap)
                    cap_rows[(w, t, j, k)] = r; r += 1
    for w in range(N):
        for t in range(T):
            for j in range(J):
                rows += [r] * C; cols += [xi(w, t, j, c, 2) for c in range(C)]; vals += [1.0] * C
                lo.append(-np.inf); hi.append(inst.storage[j]); r += 1
    A = coo_matrix((vals, (rows, cols)), shape=(r, nv)).tocsr()
    return obj, const, A, np.array(lo), np.array(hi), n1, cap_rows


def solve(inst: Instance, time_limit: float = 900.0, gap: float = 5e-3, duals: bool = True) -> Design:
    J, S = len(inst.centers), len(inst.sido)
    obj, _, A, lo, hi, n1, _ = _build(inst)
    integ = np.zeros(len(obj)); integ[:n1] = 1
    lb = np.zeros(len(obj)); ub = np.full(len(obj), np.inf)
    ub[:J * 3] = inst.ub_add.ravel(); ub[J * 3:n1] = 1
    t0 = time.perf_counter()
    res = milp(obj, constraints=LinearConstraint(A, lo, hi), integrality=integ, bounds=Bounds(lb, ub),
               options=dict(time_limit=time_limit, mip_rel_gap=gap, disp=False))
    sec = time.perf_counter() - t0
    if res.x is None:
        raise RuntimeError(res.message)
    add = res.x[:J * 3].round().reshape(J, 3)
    a = res.x[J * 3:n1].round().reshape(S, J)
    ev = evaluate(inst, add, a, duals=duals)
    g = float(getattr(res, "mip_gap", np.nan) or 0.0)
    return Design(add, a, ev["value"], ev, ev.get("lam"), sec, g)


def evaluate(inst: Instance, add: np.ndarray, a: np.ndarray, duals: bool = True) -> dict:
    """Second-stage LP with the design fixed (out-of-sample evaluation and capacity duals)."""
    obj, const, A, lo, hi, _, cap_rows = _build(inst, fix=(add, a))
    fin = np.isfinite(lo)
    A_ub = A[~fin]; b_ub = hi[~fin]
    res = linprog(obj, A_ub=A_ub, b_ub=b_ub, bounds=(0, None), method="highs")
    if res.status != 0:
        raise RuntimeError(res.message)
    N, T, S = inst.D.shape
    J, C = len(inst.centers), len(inst.pi)
    x = res.x.reshape(N, T, J, C, 3)
    tests = x[..., 0].sum(axis=(1, 3)).mean(0), x[..., 1].sum(axis=(1, 3)).mean(0)
    equip = annualized_equipment_cost(add, np.zeros_like(add), inst.cost)
    transport = const - equip
    gain = -float(obj[obj < 0] @ res.x[obj < 0])
    hold = float(obj[obj > 0] @ res.x[obj > 0])
    arrivals = inst.D.sum(axis=(1, 2)).mean()
    out = dict(value=-(res.fun + const), equip=equip, transport=transport, gain=gain, hold=hold,
               tests_F=tests[0], tests_M=tests[1], arrivals=arrivals,
               per_center=inst.D.sum(axis=1).mean(axis=0) @ a)
    if duals:
        # A_ub rows keep their order among the inequality rows; map the capacity rows through that order
        ineq_index = np.cumsum(~fin) - 1
        m = -res.ineqlin.marginals                                          # >= 0, USD per unit of rhs
        lam = np.zeros((J, 2))
        for j in range(J):
            dF = np.mean([m[ineq_index[cap_rows[(w, t, j, "F")]]] for w in range(N) for t in range(T)])
            dR = np.mean([m[ineq_index[cap_rows[(w, t, j, "R")]]] for w in range(N) for t in range(T)])
            dB = np.mean([m[ineq_index[cap_rows[(w, t, j, "B")]]] for w in range(N) for t in range(T)])
            lam[j] = (dF, dR + dB)
        out["lam"] = lam * N                                                # objective was divided by N
    return out


def nearest_assignment(inst: Instance) -> np.ndarray:
    a = np.zeros_like(inst.tr)
    a[np.arange(len(inst.sido)), inst.tr.argmin(axis=1)] = 1
    return a


def design_table(inst: Instance, d: Design) -> pd.DataFrame:
    tot = inst.base + d.add
    df = pd.DataFrame(tot, index=inst.centers, columns=["pack_ch", "racks", "workers"])
    df["added_F"], df["added_R"], df["added_B"] = d.add[:, 0], d.add[:, 1], d.add[:, 2]
    df["packs_per_year"] = d.parts["per_center"]
    df["tests_F"], df["tests_M"] = d.parts["tests_F"], d.parts["tests_M"]
    if d.lam is not None:
        df["lam_F"], df["lam_M"] = d.lam[:, 0], d.lam[:, 1]
    df["sido"] = [", ".join(s for s, row in zip(inst.sido, d.a) if row[j] > 0.5) for j in range(len(inst.centers))]
    return df
