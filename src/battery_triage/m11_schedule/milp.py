"""M11: daily scheduling of an evaluation center as a rolling-horizon MILP (decision #46), and the P4 rule
on the same time grid so the two can be compared (gate G5).

Time grid (decision #46, same staff rule as the twin, decision #39): two start windows per weekday,
day (09:00) and evening (17:00); nothing starts on weekends. A test that starts in a window is unloaded at the
next window, so its result is known then.
For every waiting pack i choose one of
  now    : label at once with the tier-1 information (expected value u_i)
  F at k : full pack test starting in window k (pack channel), result at window k+1
  M at k : disassemble in day window k (bench), test all modules in window k+1 (module rack), result at k+2
Objective: expected value - direct cost - holding cost until the result. Capacity per window per resource.
Re-planned at every window with the packs that have arrived; only the current window is carried out.
Classification: order acceptance and scheduling + flexible job shop with optional tests (Einspieler 2020).
"""
from __future__ import annotations

import time
from dataclasses import dataclass

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import lil_matrix

DAY_H, EVE_H = 9.0, 17.0


@dataclass
class Center:
    pack_ch: int = 2           # pack channels (chambers)
    racks: int = 1             # module racks (one pack's modules at a time)
    bench: int = 6             # packs one worker can open in a day window (480 min / 75.3 min)


@dataclass
class Costs:
    c_full: float = 26.1       # decision #22
    c_mod: float = 48.9        # disassembly 75.3 min x 18.16 USD/h + module test 26.1 (decision #49)
    c_quick: float = 3.0
    hold_day: float = 5.5      # decision #37


def windows(n_days: int, start_wd: int = 0) -> np.ndarray:
    """Start hours of the work windows from day 0; weekdays only. Returns array of (hour, is_day)."""
    out = []
    for d in range(n_days):
        if (start_wd + d) % 7 < 5:
            out += [(24 * d + DAY_H, 1), (24 * d + EVE_H, 0)]
    return np.array(out, dtype=float)


@dataclass
class Plan:
    now: np.ndarray            # packs labelled now (indices into the queue)
    full: dict                 # pack -> window index
    mod: dict
    obj: float
    sec: float


def plan_milp(u: np.ndarray, gF: np.ndarray, gM: np.ndarray, W: np.ndarray, k0: int, horizon: int,
              cap_F: np.ndarray, cap_B: np.ndarray, cap_R: np.ndarray, cost: Costs, t_now: float,
              time_limit: float = 60.0, hold: bool = True, inflow: float = 0.0,
              ship_time_fn=None, lambda_tail: tuple[float, float] = (0.0, 0.0)) -> Plan:
    """One planning step. u, gF, gM: expected values per waiting pack. Windows k0..k0+horizon-1 are plannable.
    cap_*: free capacity per window index (already net of earlier commitments).
    hold: a pack may also wait beyond the horizon (D-12). Its value = best expected net gain, paid for with
    holding until the horizon ends plus the time the leftover backlog needs at the planned throughput.
    inflow: packs per day still arriving (D-14). New packs that prefer the same path share its throughput, so the
    backlog clears at (capacity - their arrival rate); if that is <= 0 the backlog never clears and holding for
    that path is not offered."""
    n = len(u)
    ks = [k for k in range(k0, min(k0 + horizon, len(W) - 2))]
    nk = len(ks)
    if n == 0:
        return Plan(np.array([], int), {}, {}, 0.0, 0.0)
    ks_m = [k for k in ks if W[k, 1] == 1 and k + 1 in ks]    # module path: day window, rack in the next window
    nm = len(ks_m)
    nv = n * (1 + nk + nm)
    c = np.zeros(nv)
    h = cost.hold_day / 24.0
    # C2-A: charge from this decision point through the same monthly shipment
    # rule as the network twin. The default path preserves the original C2.
    ship_now = ship_time_fn(t_now) if ship_time_fn is not None else t_now
    for i in range(n):
        c[i] = u[i] - h * (ship_now - t_now)
        for j, k in enumerate(ks):
            t_result = W[k + 1, 0]
            t_cost = ship_time_fn(t_result) if ship_time_fn is not None else t_result
            c[n + i * nk + j] = u[i] + gF[i] - cost.c_full - h * (t_cost - t_now)
        for j, k in enumerate(ks_m):
            t_result = W[k + 2, 0]
            t_cost = ship_time_fn(t_result) if ship_time_fn is not None else t_result
            c[n + n * nk + i * nm + j] = u[i] + gM[i] - cost.c_mod - h * (t_cost - t_now)
    if hold:
        # backlog per path: packs that prefer a path beyond its capacity in the horizon wait at its rate (D-12)
        days_h = max((W[ks[-1], 0] - W[ks[0], 0]) / 24.0, 1.0)
        nF, nM = gF - cost.c_full, gM - cost.c_mod
        capFh = sum(cap_F[k] for k in ks)
        capMh = sum(min(cap_B[k], cap_R[k + 1]) for k in ks_m)
        prefM = (nM > nF) & (nM > 0)
        prefF = ~prefM & (nF > 0)
        t_end = W[ks[-1] + 1, 0]
        hv = np.full(n, -np.inf)
        for net, pref, cap, lam in ((nF, prefF, capFh, lambda_tail[0]),
                                    (nM, prefM, capMh, lambda_tail[1])):
            excess = max(0.0, pref.sum() - cap)
            clear = cap / days_h - inflow * pref.mean()
            if excess > 0 and clear <= 1e-9:
                continue                                       # backlog of this path never clears: no hold offer
            back = excess / clear if excess > 0 else 0.0
            # C2-B: lambda is a terminal shadow cost for service beyond the
            # explicit horizon only. Current-window resource competition remains
            # represented solely by the MILP capacity constraints above.
            v = np.where(net > 0, u + net - h * (t_end + 24.0 * back - t_now) - lam, -np.inf)
            hv = np.maximum(hv, v)
    else:
        hv = np.full(n, -np.inf)
    off = np.where(np.isfinite(hv), hv, 0.0)
    for i in range(n):                                         # objective relative to holding
        c[i] -= off[i]
        c[n + i * nk:n + (i + 1) * nk] -= off[i]
        c[n + n * nk + i * nm:n + n * nk + (i + 1) * nm] -= off[i]
    A = lil_matrix((n + 3 * nk, nv))
    lb, ub = [], []
    for i in range(n):                                         # exactly one decision per pack
        A[i, i] = 1
        for j in range(nk):
            A[i, n + i * nk + j] = 1
        for j in range(nm):
            A[i, n + n * nk + i * nm + j] = 1
        lb.append(0 if np.isfinite(hv[i]) else 1); ub.append(1)
    r = n
    for j, k in enumerate(ks):                                 # pack channels
        for i in range(n):
            A[r, n + i * nk + j] = 1
        lb.append(0); ub.append(cap_F[k]); r += 1
    for j, k in enumerate(ks):                                 # bench (day windows) and racks (next window)
        for jm, km in enumerate(ks_m):
            if km == k:
                for i in range(n):
                    A[r, n + n * nk + i * nm + jm] = 1
            if km + 1 == k:
                for i in range(n):
                    A[r + nk, n + n * nk + i * nm + jm] = 1
        lb.append(0); ub.append(cap_B[k] if W[k, 1] == 1 else 0)
        r += 1
    for j, k in enumerate(ks):
        lb.append(0); ub.append(cap_R[k])
    A = A.tocsr()
    t0 = time.perf_counter()
    res = milp(-c, constraints=LinearConstraint(A, lb, ub), integrality=np.ones(nv), bounds=Bounds(0, 1),
               options=dict(time_limit=time_limit))
    sec = time.perf_counter() - t0
    if res.x is None:
        raise RuntimeError(res.message)
    x = res.x.round().astype(int)
    now = np.flatnonzero(x[:n])
    full = {i: ks[j] for i in range(n) for j in range(nk) if x[n + i * nk + j]}
    mod = {i: ks_m[j] for i in range(n) for j in range(nm) if x[n + n * nk + i * nm + j]}
    return Plan(now, full, mod, float(-res.fun + off.sum()), sec)


# ---------------------------------------------------------------- comparison on the window grid (gate G5)
@dataclass
class Instance:
    idx: np.ndarray            # pool indices
    t_arr: np.ndarray          # arrival hours


def make_instance(pool: dict, n: int, days_arr: int, seed: int, start_wd: int = 0) -> Instance:
    """n packs arriving on weekdays 09-18 during the first days_arr days (Monday start)."""
    rng = np.random.default_rng([seed, 51])
    wdays = [d for d in range(days_arr) if (start_wd + d) % 7 < 5]
    d = rng.choice(wdays, size=n)
    t = np.sort(24.0 * d + rng.uniform(9.0, 18.0, n))
    return Instance(rng.integers(len(pool["soh"]), size=n), t)


def realized(pool: dict, i: int, how: str) -> float:
    if how == "now":
        return float(pool[f"v{int(pool['route1'][i])}"][i])
    if how == "F":
        return float(pool["v_best"][i])
    return float(pool["v_mod"][i])


def run(pool: dict, inst: Instance, center: Center, cost: Costs, policy: str, horizon_days: int = 7,
        n_days: int = 60) -> dict:
    """Window-by-window run. policy: UB | NOW | P4 | P4F (pack test only) | MILP."""
    W = windows(n_days)
    nW = len(W)
    capF = np.full(nW, center.pack_ch, float)
    capB = np.where(W[:, 1] == 1, center.bench, 0).astype(float)
    capR = np.full(nW, center.racks, float)
    u, gF, gM = pool["u_now"], pool["g_full1"], pool["g_mod"]
    h = cost.hold_day / 24.0
    done = {}                                                 # pack -> (label time, how, start window)
    waiting: list[int] = []                                   # positions in inst
    qF: list[int] = []
    qM: list[int] = []
    nxt = 0
    solve_sec = []
    for k in range(nW - 3):
        tk = W[k, 0]
        while nxt < len(inst.t_arr) and inst.t_arr[nxt] <= tk:
            waiting.append(nxt); nxt += 1
        if policy == "UB":
            for p in waiting:
                done[p] = (inst.t_arr[p], "UB", k)
            waiting = []
        elif policy == "NOW":
            for p in waiting:
                done[p] = (tk, "now", k)
            waiting = []
        elif policy in ("P4", "P4F"):
            for p in waiting:                                 # decide on arrival, FIFO queues per path
                i = inst.idx[p]
                # expected result time from current queue lengths (same idea as the twin's congestion term)
                fF = _fifo_finish(W, k, len(qF), capF, step=1)
                fM = _fifo_finish(W, k, len(qM), np.minimum(capB, np.roll(capR, -1)), step=2, day_only=True)
                opt = {"now": 0.0, "F": gF[i] - cost.c_full - h * (fF - tk)}
                if policy == "P4":
                    opt["M"] = gM[i] - cost.c_mod - h * (fM - tk)
                a = max(opt, key=opt.get)
                if a == "now" or opt[a] <= 0:
                    done[p] = (tk, "now", k)
                else:
                    (qF if a == "F" else qM).append(p)
            waiting = []
            for _ in range(int(capF[k])):
                if qF:
                    p = qF.pop(0); done[p] = (W[k + 1, 0], "F", k)
            if W[k, 1] == 1:
                for _ in range(int(min(capB[k], capR[k + 1]))):
                    if qM:
                        p = qM.pop(0); done[p] = (W[k + 2, 0], "M", k); capR[k + 1] -= 1
        elif policy == "MILP":
            if waiting:
                ii = inst.idx[waiting]
                pl = plan_milp(u[ii], gF[ii], gM[ii], W, k, 2 * horizon_days, capF, capB, capR, cost, tk)
                solve_sec.append(pl.sec)
                keep, now_set = [], set(pl.now.tolist())
                for j, p in enumerate(waiting):
                    if j in now_set:
                        done[p] = (tk, "now", k)
                    elif pl.full.get(j) == k:
                        done[p] = (W[k + 1, 0], "F", k); capF[k] -= 1
                    elif pl.mod.get(j) == k:
                        done[p] = (W[k + 2, 0], "M", k); capB[k] -= 1; capR[k + 1] -= 1
                    else:
                        keep.append(p)
                waiting = keep
        if nxt >= len(inst.t_arr) and not waiting and not qF and not qM:
            break
    for p in waiting + qF + qM:                               # horizon ran out: label with tier-1 information
        done[p] = (W[-1, 0], "now", nW - 1)
    rows = []
    for p, (tl, how, k) in done.items():
        i = int(inst.idx[p])
        if how == "UB":
            val, c_dir = max(float(pool["v_best"][i]), float(pool["v_mod"][i]) - cost.c_mod), 0.0
        else:
            val = realized(pool, i, how)
            c_dir = cost.c_quick + (cost.c_full if how == "F" else cost.c_mod if how == "M" else 0.0)
        wait = (tl - inst.t_arr[p]) / 24.0
        over = how == "now" and int(pool["route1"][i]) > int(pool["grade"][i])
        rows.append((p, how, val, c_dir, wait, val - c_dir - cost.hold_day * wait, over))
    a = np.array([r[5] for r in rows])
    hows = [r[1] for r in rows]
    return dict(net=float(a.sum()), net_per_pack=float(a.mean()), wait=float(np.mean([r[4] for r in rows])),
                n_F=hows.count("F"), n_M=hows.count("M"), n_now=hows.count("now"),
                over=float(np.mean([r[6] for r in rows])),
                solve_max=max(solve_sec) if solve_sec else 0.0, solve_mean=float(np.mean(solve_sec)) if solve_sec else 0.0)


def _fifo_finish(W, k, n_ahead, cap, step, day_only=False) -> float:
    """Result time of a pack that joins a FIFO queue with n_ahead packs in front (deterministic capacities)."""
    left = n_ahead + 1
    for kk in range(k, len(W) - step):
        if day_only and W[kk, 1] != 1:
            continue
        left -= cap[kk]
        if left <= 0:
            return W[kk + step, 0]
    return W[-1, 0]
