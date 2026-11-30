"""M9 network twin (Phase 2, decision #48): five evaluation centers fed by 17 provinces, 2027-2033.

What happens to a pack
  1. retires in a province (national demand x province share, decision #41); packs whose history says recycle
     (accident, flood, damage) go straight to a recycler and never reach a center (DIRECT_RECYCLE, decision #43)
  2. tier-1 evaluation before removal (2027 law): BMS reading if the maker shares the data (share by year,
     bms_share_path), else the pulse quick test (M2). Cost c_bms or c_quick
  3. trucked to a center the evening of a weekday; routing R0 (C1 assignment) | R1 nearest | R2 transport +
     congestion price; travel time = road km / speed. Transport cost per pack-km (F81, F82)
  4. at the center: storage limit (full -> outside evaluator at c_out); then the policy chooses
       now  : label with tier-1 information
       F    : pack test on a pack channel, one test per work window, result at the next window
       M    : disassembly on a bench in a day window, module test on a rack in the next window, result one later
     Work windows: KECO staff 09:00 / 17:00 on weekdays (decision #39); Pohang automated line 09:00 / 21:00 daily.
     Tests can fail (p_fail): the unit is repaired (mttr) and the test rerun (KECO tests and racks; the Pohang
     channel count already includes losses, decision #50)
  5. leaves at the next monthly sale (cutoff on the 1st + lead time)
Policies: UB (truth known, best of pack and module sale) | P0R (full test for all, practice until 2023) |
P0 (2027 rule: BMS reading if possible, else full test) | P4F (VOI rule, pack test only) | P4 (VOI rule with
module path and the C1 shadow price) | MILP (C2 rolling-horizon plan at every window = external plan input)
Equipment by year comes from outside (current network or a C1 design). Equipment occupancy is kept as a
reservation calendar per window, the SimPy clock drives arrivals, transport, windows and sales.
"""
from __future__ import annotations

import datetime as dt
import math
from collections import deque
from dataclasses import dataclass, field

import numpy as np
import simpy

from battery_triage.m10_network import network as net

C_FULL, C_MOD, C_BMS, C_QUICK = 26.1, 48.9, 18.2, 3.0


def rack_cycles_per_window(module_test_h: float) -> float:
    """Expected rack turns in an 8-hour test window (matches C1 capacity scaling)."""
    return 8.0 / module_test_h if module_test_h < 8.0 else 1.0


def horizon_window_count(window_times: np.ndarray, k: int, t_now: float, horizon_days: int,
                         calendar_days: bool = False) -> int:
    """Count planned starts from k, optionally ending at a calendar-day boundary."""
    if not calendar_days:
        return 2 * horizon_days
    end = t_now + 24.0 * horizon_days
    return max(1, int(np.searchsorted(window_times, end, side="left") - k))


@dataclass
class NetConfig:
    policy: str = "P4"
    routing: str = "R1"
    start: str = "2027-01-01"
    days: int = 2556
    case: str = "base"
    bms_case: str = "mid"
    direct: float = net.DIRECT_RECYCLE
    transport_case: str = "base"
    transport_mult: float = 1.0
    detour: float = net.DETOUR
    volume: float = 1.0
    rate_periods: list | None = None          # V&V: [(day, national packs per day reaching centers)]
    centers: list | None = None               # subset of center ids, default all five
    equip: dict = field(default_factory=dict)  # {year: {center: (F, R, B)}}; earlier years carry forward
    assign: dict = field(default_factory=dict)  # {year: (S, J) array} for R0
    lam: dict = field(default_factory=dict)    # {year: {center: (lam_F, lam_M)}} USD per test slot (C1 duals)
    p_fail: float = 0.05
    mttr_h: float = 24.0
    hold_day: float = 5.5
    c_out: float = 450.0
    sale: bool = True
    sale_lead_days: float = 28.0
    storage: dict | None = None               # None = unlimited (network runs report the storage needed, #50)
    init_uneval: dict = field(default_factory=dict)
    init_labelled: dict = field(default_factory=dict)
    init_transit: dict = field(default_factory=dict)  # {center: [{remaining_hours, sido, pool_idx, transport}]}
    init_inprog: dict = field(default_factory=dict)  # {center: [{remaining_hours, pool_idx, sido, how}]}
    speed_kmh: float = 60.0
    module_test_h: float = 8.0
    tier1: bool = True
    horizon_days: int = 7
    milp_time: float = 10.0
    milp_max_wait: int = 600
    milp_calendar_horizon: bool = False       # opt-in correction; default retains original C2
    milp_objective: str = "base"              # base | sale | future
    cost_mult: float = 1.0                    # scales C_FULL and C_MOD (DOE)
    route_lam: dict | None = None              # optional R2-only prices; None reuses lam
    # operational twin hooks (M12, decision #53); every default leaves earlier runs unchanged
    shocks: list | None = None                 # [(day0, day1, province indices or None, inflow multiplier)]
    outages: list | None = None                # [(center id, day0, day1, share of F/R/B capacity lost)]
    rate_sido: list | None = None              # packs per calendar day by province (forecast twin input)
    init_queue: dict = field(default_factory=dict)  # {center: {"F": [pool idx], "M": [pool idx]}} waiting tests
    init_sale: dict = field(default_factory=dict)   # {center: [hours until the pack leaves at a sale]}
    init_cap: dict = field(default_factory=dict)    # {center: {"capF": array, ...}} residual capacity by window
    closed: dict = field(default_factory=dict)      # {center: day until which routing sends nothing there}
    skip_full: bool = False                    # reactive rule: routing skips centers whose yard is full
    sale_days: tuple = (1,)                    # bid cutoffs by day of month (F55: once a month, on the 1st)
    routing_variant: str = "legacy"  # legacy R0 fallback or assignment-preserving R0


class Center:
    def __init__(self, tw: "NetTwin", j: int, cid: str, mode: str, storage: int):
        self.tw, self.j, self.id, self.mode, self.storage = tw, j, cid, mode, storage
        days = tw.cfg.days + 40
        W = []
        for d in range(days):
            wd = (tw.start_wd + d) % 7
            if mode == "auto":
                W += [(24 * d + 9.0, 1 if wd < 5 else 0), (24 * d + 21.0, 0)]
            elif wd < 5:
                W += [(24 * d + 9.0, 1), (24 * d + 17.0, 0)]
        self.W = np.array(W)
        self.Wt = self.W[:, 0]
        nW = len(W)
        self.capF, self.capR, self.capB = np.zeros(nW), np.zeros(nW), np.zeros(nW)
        self.offF, self.offR = np.zeros(nW), np.zeros(nW)
        rack_mult = rack_cycles_per_window(tw.cfg.module_test_h)
        for k in range(nW):
            F, R, B = tw.equip_at(self.W[k, 0], cid)
            self.capF[k] = self.offF[k] = F
            self.capR[k] = self.offR[k] = R * rack_mult
            self.capB[k] = B * net.BENCH_PACKS_PER_DAY if self.W[k, 1] == 1 else 0
        for cid_o, d0, d1, frac in (tw.cfg.outages or []):
            if cid_o == cid:
                m = (self.Wt >= 24.0 * d0) & (self.Wt < 24.0 * d1)
                for a in (self.capF, self.capR, self.capB, self.offF, self.offR):
                    a[m] = np.floor(a[m] * (1.0 - frac))
        for key, arr in tw.cfg.init_cap.get(cid, {}).items():
            n = min(len(arr), nW)
            getattr(self, key)[:n] = arr[:n]
        self.p_fail = 0.0 if mode == "auto" else tw.cfg.p_fail
        self.qF: deque = deque()
        self.qM: deque = deque()
        self.wait: list = []                       # MILP: undecided packs
        self.occ = 0
        self.transit = 0
        self.k = 0                                 # next window index
        self.usedF = np.zeros(nW)
        self.usedR = np.zeros(nW)
        self.arr_log: deque = deque()             # arrival times in the last 7 days (MILP inflow, D-14)

    def kidx(self, t: float) -> int:
        return int(np.searchsorted(self.Wt, t - 1e-9))

    # expected result time if a pack joins a FIFO queue now
    def finish(self, path: str, t: float) -> float:
        k = max(self.kidx(t), self.k)
        if k >= len(self.W) - 3:
            return math.inf
        if path == "F":
            per = self.capF[k] if self.capF[k] > 0 else self.offF[k]
            if per <= 0:
                return math.inf
            n = math.ceil((len(self.qF) + 1) / per)
            kk = min(k + n, len(self.W) - 2)
            return self.Wt[kk]
        per = min(self.offR[k], net.BENCH_PACKS_PER_DAY * self.tw.equip_at(self.Wt[k], self.id)[2])
        if per <= 0:
            return math.inf
        n = math.ceil((len(self.qM) + 1) / per)
        days = n * (7 / 5)
        return self.Wt[k] + 24.0 * days + 16.0

    def rate_per_day(self, path: str, t: float) -> float:
        F, R, B = self.tw.equip_at(t, self.id)
        if path == "F":
            return F * (2.0 if self.mode == "auto" else 2.0 * 5 / 7)
        return min(R * rack_cycles_per_window(self.tw.cfg.module_test_h),
                   B * net.BENCH_PACKS_PER_DAY) * 5 / 7

    def reserve(self, cap: np.ndarray, used: np.ndarray, k: int, rng) -> int:
        """Use one unit in window k; with p_fail it breaks, is repaired and the test is rerun.
        Returns the window index whose start is the result time."""
        cap[k] -= 1
        used[k] += 1
        if rng.random() >= self.p_fail:
            return k + 1
        k2 = self.kidx(self.Wt[min(k + 1, len(self.W) - 1)] + self.tw.cfg.mttr_h)
        for kk in range(k + 1, min(k2 + 1, len(self.W))):
            cap[kk] -= 1
            used[kk] += 1
        return min(k2 + 1, len(self.W) - 1)


class NetTwin:
    def __init__(self, cfg: NetConfig, pool: dict, seed: int, rep: int):
        self.cfg, self.P, self.seed, self.rep = cfg, pool, seed, rep
        self.env = simpy.Environment()
        self.d0 = dt.date.fromisoformat(cfg.start)
        self.start_wd = self.d0.weekday()
        ct = net.center_table()
        ids = cfg.centers or list(ct.index)
        self.ct = ct.loc[ids]
        self.ids = ids
        tr = net.transport_usd(cfg.transport_case, cfg.detour)[ids] * cfg.transport_mult
        km = net.distance_matrix(cfg.detour)[ids]
        self.tr, self.km = tr.to_numpy(), km.to_numpy()
        self.sido = list(net.SIDO)
        self.nearest = self.tr.argmin(axis=1)
        self.rng = np.random.default_rng([seed, rep, 21])
        self.rng_t = np.random.default_rng([seed, rep, 22])
        self._share = net.sido_share().to_numpy()
        self._rate: dict = {}
        self._eq_cache: dict = {}
        self._lam_cache: dict = {}
        self._ystart = np.array([(dt.date(self.d0.year + k, 1, 1) - self.d0).days * 24.0 for k in range(12)])
        self._ystart[0] = -np.inf
        self.bms_idx = np.flatnonzero(pool["has_bms"].astype(bool))
        self.nob_idx = np.flatnonzero(~pool["has_bms"].astype(bool))
        self._eq_years = sorted(cfg.equip)
        sto = cfg.storage or {}
        self.C = [Center(self, j, cid, self.ct.loc[cid, "mode"], int(sto.get(cid, 10 ** 9)))
                  for j, cid in enumerate(ids)]
        self.rec = []          # (center, sido, t_arr, t_lab, t_leave, how, value, cost, transport, over, year_arr)
        self.refused = []      # (t, center, value_best - c_out - transport, transport)
        self.unlab = {}        # pack id -> (center, t_arr, transport, sido)
        self.n = 0
        self.daily = []        # (day, occ per center ...)
        self.solve_sec = []
        self.direct = 0
        # Recognize operating costs in the year they occur, even if no label is posted.
        self.cost_by_year: dict[int, dict[str, float]] = {}
        # operational twin state (M12): routing closures, observed dispatches, packs in test / awaiting sale
        self.closed = {ids.index(cid): 24.0 * d for cid, d in cfg.closed.items() if cid in ids}
        self.disp = []         # (day, packs dispatched by province)
        self.inprog = {}       # pid -> (center, result time)
        self.leaving = {}      # pid -> (center, leave time)
        self.in_transit = {}   # transit id -> {center, sido, t_arrive, pool_idx, transport}
        self._next_transit_id = 0
        self.initial_sale: list[float] = []  # restored labelled stock; its future holding cost remains in scope

    def record_cost(self, t: float, category: str, amount: float) -> None:
        year = self.year(t)
        costs = self.cost_by_year.setdefault(year, {})
        costs[category] = costs.get(category, 0.0) + float(amount)

    # ---------------- calendar and inputs
    def date(self, t: float) -> dt.date:
        return self.d0 + dt.timedelta(days=int(t // 24))

    def year(self, t: float) -> int:
        k = int(np.searchsorted(self._ystart, t, side="right")) - 1
        return self.d0.year + k

    def equip_at(self, t: float, cid: str) -> tuple:
        y = self.year(t)
        key = (y, cid)
        if key not in self._eq_cache:
            ys = [x for x in self._eq_years if x <= y]
            if ys and cid in self.cfg.equip[ys[-1]]:
                self._eq_cache[key] = tuple(self.cfg.equip[ys[-1]][cid])
            else:
                r = self.ct.loc[cid]
                self._eq_cache[key] = (int(r.F0), int(r.R0), int(r.B0))
        return self._eq_cache[key]

    def lam_at(self, t: float, j: int) -> tuple:
        y = self.year(t)
        key = (y, j)
        if key not in self._lam_cache:
            ys = [x for x in sorted(self.cfg.lam) if x <= y]
            self._lam_cache[key] = tuple(self.cfg.lam[ys[-1]].get(self.ids[j], (0.0, 0.0))) if ys else (0.0, 0.0)
        return self._lam_cache[key]

    def route_lam_at(self, t: float, j: int) -> tuple:
        """Routing price, optionally separated from the P4 inspection decision price."""
        prices = self.cfg.route_lam
        if prices is None:
            return self.lam_at(t, j)
        y = self.year(t)
        ys = [x for x in sorted(prices) if x <= y]
        return tuple(prices[ys[-1]].get(self.ids[j], (0.0, 0.0))) if ys else (0.0, 0.0)

    def ship_time(self, t: float) -> float:
        if not self.cfg.sale:
            return t
        d = self.date(t)
        later = [x for x in sorted(getattr(self.cfg, "sale_days", (1,))) if x > d.day and x != 1]
        if later:                                   # another cutoff later this month (M12 plan option)
            nxt = dt.date(d.year, d.month, later[0])
        else:
            nxt = dt.date(d.year + (d.month == 12), d.month % 12 + 1, 1)
        return ((nxt - self.d0).days + self.cfg.sale_lead_days) * 24.0

    def daily_rate(self, t: float) -> np.ndarray:
        """Packs per calendar day reaching the network, by province (after direct recycling)."""
        cfg = self.cfg
        if cfg.rate_sido is not None:
            return np.asarray(cfg.rate_sido, dtype=float)
        if cfg.rate_periods:
            day = t / 24.0
            r = cfg.rate_periods[0][1]
            for d, v in cfg.rate_periods:
                if day >= d:
                    r = v
            return r * self._share
        y = self.year(t)
        if y not in self._rate:
            self._rate[y] = net.sido_demand(y, cfg.case).to_numpy() * (1 - cfg.direct) * cfg.volume / 365.0
        return self._rate[y]

    # ---------------- packs
    def draw(self, t: float) -> int:
        p = net.bms_share_path(self.year(t), self.cfg.bms_case) if self.cfg.tier1 else 0.0
        src = self.bms_idx if self.rng.random() < p else self.nob_idx
        i = int(src[self.rng.integers(len(src))])
        if self.cfg.tier1:
            category, amount = ("tier1_bms", C_BMS) if self.P["has_bms"][i] else ("tier1_pulse", C_QUICK)
            self.record_cost(t, category, amount)
        return i

    def gains(self, i: int) -> tuple:
        cm = self.cfg.cost_mult
        return (float(self.P["g_full1"][i]) - C_FULL * cm, float(self.P["g_mod"][i]) - C_MOD * cm)

    def blocked(self, t: float) -> set:
        """Centers routing must avoid now: operator closures (M12) and, with skip_full, full yards."""
        out = {j for j, until in self.closed.items() if t < until}
        if self.cfg.skip_full:
            out |= {j for j, c in enumerate(self.C) if c.occ + c.transit >= c.storage}
        return out if len(out) < len(self.C) else set()

    def route(self, s: int, i: int, t: float) -> int:
        cfg = self.cfg
        bl = self.blocked(t) if (getattr(self, "closed", None) or getattr(cfg, "skip_full", False)) else set()
        if cfg.routing == "R0" and cfg.routing_variant == "preserve_assignment":
            y = self.year(t)
            ys = [x for x in sorted(cfg.assign) if x <= y]
            assigned = int(np.argmax(cfg.assign[ys[-1]][s])) if ys else int(self.nearest[s])
            if assigned not in bl:
                return assigned
            available = (j for j in range(len(self.C)) if j not in bl)
            return int(min(available, key=lambda j: self.tr[s, j], default=assigned))
        if cfg.routing == "R1" or (cfg.routing == "R0" and bl):
            if int(self.nearest[s]) not in bl:
                return int(self.nearest[s])
            if cfg.routing == "R0":
                y = self.year(t)
                ys = [x for x in sorted(cfg.assign) if x <= y]
                if ys and int(np.argmax(cfg.assign[ys[-1]][s])) not in bl:
                    return int(np.argmax(cfg.assign[ys[-1]][s]))
            return int(min((j for j in range(len(self.C)) if j not in bl), key=lambda j: self.tr[s, j]))
        if cfg.routing == "R0":
            y = self.year(t)
            ys = [x for x in sorted(cfg.assign) if x <= y]
            if not ys:
                return int(self.nearest[s])
            return int(np.argmax(cfg.assign[ys[-1]][s]))
        h = cfg.hold_day
        nF, nM = self.gains(i)
        best, arg = -math.inf, 0
        for j, c in enumerate(self.C):
            if j in bl:
                continue
            lF, lM = self.route_lam_at(t, j)
            rF, rM = c.rate_per_day("F", t), c.rate_per_day("M", t)
            wF = (len(c.qF) + c.transit) / rF if rF > 0 else math.inf
            wM = (len(c.qM) + c.transit) / rM if rM > 0 else math.inf
            if cfg.policy in ("P4", "P4F", "MILP"):
                opts = [0.0, nF - lF - h * wF]
                if cfg.policy != "P4F":
                    opts.append(nM - lM - h * wM)
                v = max(opts)
            else:
                v = -h * wF
            v -= self.tr[s, j]
            if v > best:
                best, arg = v, j
        return arg

    # ---------------- processes
    def provinces(self):
        cfg = self.cfg
        day = 0
        while day < cfg.days:
            wd = (self.start_wd + day) % 7
            if wd < 5:
                lam = self.daily_rate(day * 24.0) * 7 / 5
                for d0, d1, idx, mult in (cfg.shocks or []):
                    if d0 <= day < d1:
                        lam = lam.copy()
                        if idx is None:
                            lam *= mult
                        else:
                            lam[list(idx)] *= mult
                n = self.rng_t.poisson(lam)
                self.disp.append((day, n.copy()))
                t_dep = day * 24.0 + 18.0
                for s in np.flatnonzero(n):
                    groups: dict = {}
                    for _ in range(int(n[s])):
                        i = self.draw(t_dep)
                        j = self.route(s, i, t_dep)
                        groups.setdefault(j, []).append(i)
                        self.C[j].transit += 1
                    for j, packs in groups.items():
                        self.env.process(self.truck(s, j, packs, t_dep))
            day += 1
            yield self.env.timeout(max(0.0, day * 24.0 - self.env.now))

    def truck(self, s: int, j: int, packs: list, t_dep: float):
        delay = max(0.0, t_dep - self.env.now) + self.km[s, j] / self.cfg.speed_kmh
        t_arrive = self.env.now + delay
        transit_ids = []
        for i in packs:
            transit_id = self._next_transit_id
            self._next_transit_id += 1
            self.in_transit[transit_id] = dict(center=j, sido=s, t_arrive=t_arrive,
                                               pool_idx=int(i), transport=float(self.tr[s, j]))
            transit_ids.append(transit_id)
        yield self.env.timeout(delay)
        c = self.C[j]
        for transit_id, i in zip(transit_ids, packs):
            self.in_transit.pop(transit_id, None)
            c.transit -= 1
            self.arrive(c, i, s, float(self.tr[s, j]))

    def _restored_transit_arrival(self, c: Center, item: dict, transit_id: int):
        yield self.env.timeout(max(0.0, float(item["remaining_hours"])))
        self.in_transit.pop(transit_id, None)
        c.transit -= 1
        # The route and transport spend happened before the snapshot. Restore only the pack's
        # arrival; a zero transport amount keeps the forecast's incremental ledger from charging it twice.
        self.arrive(c, int(item["pool_idx"]), int(item["sido"]), 0.0)

    def _restored_in_progress_result(self, pid: int, item: dict):
        yield self.env.timeout(max(0.0, float(item["remaining_hours"])))
        idx, how = int(item["pool_idx"]), item["how"]
        value = float(self.P["v_best"][idx]) if how == "F" else float(self.P["v_mod"][idx])
        # The service-start fee is sunk in the live run. Restore only its remaining result event.
        self.label(pid, idx, how, value, 0.0, self.env.now)

    def arrive(self, c: Center, i: int, s: int, trans: float, initial: bool = False):
        cfg, P, t = self.cfg, self.P, self.env.now
        if not initial and c.occ >= c.storage:
            self.refused.append((t, c.j, float(P["v_best"][i]) - cfg.c_out, trans))
            return
        c.occ += 1
        c.arr_log.append(t)
        pid = self.n
        self.n += 1
        t1 = 0.0
        if cfg.tier1:
            t1 = C_BMS if P["has_bms"][i] else C_QUICK
        self.unlab[pid] = (c.j, t, trans, s, i)
        pol = cfg.policy
        if pol == "UB":
            v = max(float(P["v_best"][i]), float(P["v_mod"][i]) - C_MOD * cfg.cost_mult)
            self.label(pid, i, "UB", v, t1, t)
        elif pol == "P0R":
            c.qF.append((pid, i, t1))
        elif pol == "P0":
            if P["has_bms"][i] and cfg.tier1:
                r = int(P["route_bmspt"][i])
                self.label(pid, i, "now", float(P[f"v{r}"][i]), t1, t, over=r > int(P["grade"][i]))
            else:
                c.qF.append((pid, i, t1))
        elif pol in ("P4", "P4F"):
            nF, nM = self.gains(i)
            h = cfg.hold_day / 24.0
            lF, lM = self.lam_at(t, c.j)
            opt = {"now": 0.0}
            fF = c.finish("F", t)
            if math.isfinite(fF):
                opt["F"] = nF - lF - h * (fF - t)
            if pol == "P4":
                fM = c.finish("M", t)
                if math.isfinite(fM):
                    opt["M"] = nM - lM - h * (fM - t)
            a = max(opt, key=opt.get)
            if a == "now" or opt[a] <= 0:
                self.label_now(pid, i, t1, t)
            else:
                (c.qF if a == "F" else c.qM).append((pid, i, t1))
        elif pol == "MILP":
            c.wait.append((pid, i, t1))
        else:
            raise ValueError(pol)

    def label_now(self, pid, i, t1, t):
        r = int(self.P["route1"][i])
        self.label(pid, i, "now", float(self.P[f"v{r}"][i]), t1, t, over=r > int(self.P["grade"][i]))

    def label(self, pid, i, how, value, cost, t_lab, over=False):
        j, t_arr, trans, s, _ = self.unlab.pop(pid)
        self.inprog.pop(pid, None)
        t_leave = self.ship_time(t_lab)
        self.rec.append((j, s, t_arr, t_lab, t_leave, how, value, cost, trans, over))
        self.leaving[pid] = (j, t_leave)
        self.env.process(self._leave(j, t_leave, pid))

    def _leave(self, j, t_leave, pid=None):
        yield self.env.timeout(max(0.0, t_leave - self.env.now))
        self.C[j].occ -= 1
        if pid is not None:
            self.leaving.pop(pid, None)

    def result(self, c: Center, k_res: int, pid: int, i: int, cost: float, how: str):
        cm = self.cfg.cost_mult
        inspection_cost = (C_FULL if how == "F" else C_MOD) * cm
        self.record_cost(self.env.now, f"inspection_{how}", inspection_cost)
        t_res = c.Wt[k_res]
        inprog = getattr(self, "inprog", None)    # lightweight test fixtures have no M12 state
        if inprog is not None:
            s = self.unlab[pid][3]
            inprog[pid] = dict(center=getattr(c, "j", -1), t_result=float(t_res),
                               pool_idx=int(i), sido=int(s), how=how)
        yield self.env.timeout(max(0.0, t_res - self.env.now))
        v = float(self.P["v_best"][i]) if how == "F" else float(self.P["v_mod"][i])
        self.label(pid, i, how, v, cost, self.env.now)

    def dispatcher(self, c: Center):
        cfg = self.cfg
        rng = np.random.default_rng([self.seed, self.rep, 23, c.j])
        T = cfg.days * 24.0
        cm = cfg.cost_mult
        for k in range(len(c.W) - 3):
            tk = c.Wt[k]
            if tk >= T:
                break
            yield self.env.timeout(max(0.0, tk - self.env.now))
            c.k = k
            if cfg.policy == "MILP" and c.wait:
                self._plan(c, k, rng)
            while c.qF and c.capF[k] >= 1:
                pid, i, t1 = c.qF.popleft()
                kr = c.reserve(c.capF, c.usedF, k, rng)
                self.env.process(self.result(c, kr, pid, i, t1 + C_FULL * cm, "F"))
            if c.W[k, 1] == 1:
                while c.qM and c.capB[k] >= 1 and c.capR[k + 1] >= 1:
                    pid, i, t1 = c.qM.popleft()
                    c.capB[k] -= 1
                    kr = c.reserve(c.capR, c.usedR, k + 1, rng)
                    self.env.process(self.result(c, kr, pid, i, t1 + C_MOD * cm, "M"))

    def _plan(self, c: Center, k: int, rng):
        from battery_triage.m11_schedule.milp import Costs, plan_milp
        cfg, P = self.cfg, self.P
        cm = cfg.cost_mult
        cand = c.wait
        if len(cand) > cfg.milp_max_wait:                     # keep the most valuable packs in the model;
            score = [max(self.gains(i)) for _, i, _ in cand]   # the rest are labelled now (they rank below
            order = np.argsort(score)[::-1]                    # what the horizon capacity can test)
            for q in order[cfg.milp_max_wait:]:
                pid, i, t1 = c.wait[q]
                self.label_now(pid, i, t1, self.env.now)
            cand = [c.wait[q] for q in order[:cfg.milp_max_wait]]
            c.wait = list(cand)
        ii = np.array([i for _, i, _ in cand])
        u = P["u_now"][ii]
        t = self.env.now
        while c.arr_log and c.arr_log[0] < t - 7 * 24.0:
            c.arr_log.popleft()
        inflow = len(c.arr_log) / max(1.0, min(7.0, t / 24.0))
        horizon = horizon_window_count(c.Wt, k, self.env.now, cfg.horizon_days, cfg.milp_calendar_horizon)
        lam_tail = self.lam_at(t, c.j) if cfg.milp_objective == "future" else (0.0, 0.0)
        ship_time_fn = self.ship_time if cfg.milp_objective == "sale" else None
        if cfg.milp_objective not in ("base", "sale", "future"):
            raise ValueError(f"unknown milp_objective: {cfg.milp_objective}")
        pl = plan_milp(u, P["g_full1"][ii], P["g_mod"][ii], c.W, k, horizon, c.capF, c.capB, c.capR,
                       Costs(c_full=C_FULL * cm, c_mod=C_MOD * cm, hold_day=cfg.hold_day), c.Wt[k],
                       time_limit=cfg.milp_time, inflow=inflow, ship_time_fn=ship_time_fn, lambda_tail=lam_tail)
        self.solve_sec.append(pl.sec)
        now_set = set(pl.now.tolist())
        taken = set()
        for q, (pid, i, t1) in enumerate(cand):
            if q in now_set:
                self.label_now(pid, i, t1, self.env.now); taken.add(pid)
            elif pl.full.get(q) == k and c.capF[k] >= 1:
                kr = c.reserve(c.capF, c.usedF, k, rng)
                self.env.process(self.result(c, kr, pid, i, t1 + C_FULL * cm, "F")); taken.add(pid)
            elif pl.mod.get(q) == k and c.capB[k] >= 1 and c.capR[k + 1] >= 1:
                c.capB[k] -= 1
                kr = c.reserve(c.capR, c.usedR, k + 1, rng)
                self.env.process(self.result(c, kr, pid, i, t1 + C_MOD * cm, "M")); taken.add(pid)
        c.wait = [x for x in c.wait if x[0] not in taken]

    def monitor(self):
        while True:
            self.daily.append((int(self.env.now // 24),) + tuple(c.occ for c in self.C))
            yield self.env.timeout(24.0)

    def start(self):
        """Create the initial stock and processes; the caller advances env (run() or step-wise, M12)."""
        cfg = self.cfg
        for c in self.C:
            for _ in range(int(cfg.init_labelled.get(c.id, 0))):
                c.occ += 1
                t_leave = self.ship_time(0.0)
                self.initial_sale.append(float(t_leave))
                self.env.process(self._leave(c.j, t_leave))
            for _ in range(int(cfg.init_uneval.get(c.id, 0))):
                s = int(np.argmax(np.where(self.nearest == c.j, 1.0, 0.0) * net.sido_share().to_numpy()))
                self.arrive(c, self.draw(0.0), s, 0.0, initial=True)
            for t_leave in cfg.init_sale.get(c.id, []):
                c.occ += 1
                self.initial_sale.append(float(t_leave))
                self.env.process(self._leave(c.j, float(t_leave)))
            for item in cfg.init_transit.get(c.id, []):
                c.transit += 1
                transit_id = self._next_transit_id
                self._next_transit_id += 1
                self.in_transit[transit_id] = dict(
                    center=c.j, sido=int(item["sido"]),
                    t_arrive=self.env.now + max(0.0, float(item["remaining_hours"])),
                    pool_idx=int(item["pool_idx"]), transport=0.0)
                self.env.process(self._restored_transit_arrival(c, item, transit_id))
            for item in cfg.init_inprog.get(c.id, []):
                idx = int(item["pool_idx"])
                sido = int(item["sido"])
                c.occ += 1
                pid = self.n
                self.n += 1
                self.unlab[pid] = (c.j, 0.0, 0.0, sido, idx)
                t_result = self.env.now + max(0.0, float(item["remaining_hours"]))
                self.inprog[pid] = dict(center=c.j, t_result=t_result, pool_idx=idx,
                                        sido=sido, how=item["how"])
                self.env.process(self._restored_in_progress_result(pid, item))
            q = cfg.init_queue.get(c.id, {})
            if q:
                s = int(np.argmax(np.where(self.nearest == c.j, 1.0, 0.0) * self._share))
                for path in ("F", "M"):
                    for i in q.get(path, []):
                        c.occ += 1
                        pid = self.n
                        self.n += 1
                        self.unlab[pid] = (c.j, 0.0, 0.0, s, int(i))
                        (c.qF if path == "F" else c.qM).append((pid, int(i), 0.0))
            self.env.process(self.dispatcher(c))
        self.env.process(self.monitor())
        self.env.process(self.provinces())
        return self

    def run(self):
        self.start()
        self.env.run(until=self.cfg.days * 24.0)
        return self


def summarize(tw: NetTwin) -> tuple[dict, list[dict]]:
    """Whole-horizon and per-year KPIs; test costs are booked when tier-1 or center tests start."""
    cfg = tw.cfg
    T = cfg.days * 24.0
    h = cfg.hold_day / 24.0
    R = tw.rec
    j_ = np.array([r[0] for r in R], int)
    ta = np.array([r[2] for r in R]); tl = np.array([r[3] for r in R]); tv = np.minimum(np.array([r[4] for r in R]), T)
    how = np.array([r[5] for r in R]); val = np.array([r[6] for r in R]); cost = np.array([r[7] for r in R])
    trn = np.array([r[8] for r in R]); over = np.array([r[9] for r in R], bool)
    U = list(tw.unlab.values())
    ua = np.array([u[1] for u in U]); utr = np.array([u[2] for u in U])
    ref = np.array([(r[0], r[2], r[3]) for r in tw.refused]) if tw.refused else np.zeros((0, 3))
    years = list(range(tw.d0.year, tw.year(T - 1.0) + 1))
    rows = []
    for y in years:
        a = max(0.0, (dt.date(y, 1, 1) - tw.d0).days * 24.0)
        b = min(T, (dt.date(y + 1, 1, 1) - tw.d0).days * 24.0)
        days_y = (b - a) / 24.0
        lab = (tl >= a) & (tl < b)
        arr = (ta >= a) & (ta < b)
        uarr = (ua >= a) & (ua < b) if len(ua) else np.array([], bool)
        hold = h * (np.clip(np.minimum(tv, b) - np.maximum(ta, a), 0, None).sum()
                    + (np.clip(b - np.maximum(ua, a), 0, None).sum() if len(ua) else 0.0))
        # Restored labelled stock has already earned its value and incurred its past costs.
        # Charge only the holding cost from the forecast start until each pack leaves.
        initial_sale = np.asarray(getattr(tw, "initial_sale", ()), dtype=float)
        if len(initial_sale):
            hold += h * np.clip(np.minimum(initial_sale, b) - max(0.0, a), 0, None).sum()
        rf = (ref[:, 0] >= a) & (ref[:, 0] < b) if len(ref) else np.array([], bool)
        trans_y = (trn[arr].sum() + (utr[uarr].sum() if len(ua) else 0.0)
                   + (ref[rf, 2].sum() if len(ref) else 0.0))
        if hasattr(tw, "cost_by_year"):
            booked_cost = float(sum(tw.cost_by_year.get(y, {}).values()))
        else:  # compatibility for lightweight legacy fixtures
            booked_cost = float(cost[lab].sum())
        net_y = val[lab].sum() - booked_cost - hold - trans_y + (ref[rf, 1].sum() if len(ref) else 0.0)
        n_arr = int(arr.sum() + (uarr.sum() if len(ua) else 0) + (rf.sum() if len(ref) else 0))
        wl = np.where(tl < T, tl, T)[arr] - ta[arr]
        dd = [x for x in tw.daily if a <= x[0] * 24.0 < b]
        offF = sum(c.offF[(c.Wt >= a) & (c.Wt < b)].sum() for c in tw.C)
        usedF = sum(c.usedF[(c.Wt >= a) & (c.Wt < b)].sum() for c in tw.C)
        offR = sum(c.offR[(c.Wt >= a) & (c.Wt < b) & np.roll(c.W[:, 1] == 1, 1)].sum() for c in tw.C)
        usedR = sum(c.usedR[(c.Wt >= a) & (c.Wt < b)].sum() for c in tw.C)
        rows.append(dict(year=y, arrivals=n_arr, labelled=int(lab.sum()), refused=int(rf.sum()) if len(ref) else 0,
                         net=float(net_y), net_per_day=float(net_y / days_y), net_per_pack=float(net_y / max(1, n_arr)),
                         F_per_day=float((how[lab] == "F").sum() / days_y), M_per_day=float((how[lab] == "M").sum() / days_y),
                         now_share=float((how[lab] == "now").mean()) if lab.sum() else float("nan"),
                         over_rate=float(over[lab & (how != "UB")].mean()) if lab.sum() else float("nan"),
                         days_to_label=float((wl / 24.0).mean()) if arr.sum() else float("nan"),
                         transport_per_pack=float(trans_y / max(1, n_arr)),
                         util_F=float(usedF / offF) if offF else float("nan"),
                         util_R=float(usedR / offR) if offR else float("nan"),
                         storage_mean=float(np.mean([sum(x[1:]) for x in dd])) if dd else float("nan"),
                         storage_max=int(max(sum(x[1:]) for x in dd)) if dd else 0,
                         unlabelled_end=int(sum(1 for u in U if u[1] < b))))
    delays = [r["days_to_label"] for r in rows if math.isfinite(r["days_to_label"])]
    mean_delay = float(np.mean(delays)) if delays else float("nan")
    tot = dict(policy=cfg.policy, routing=cfg.routing, rep=tw.rep,
               net_per_day=float(sum(r["net"] for r in rows) / cfg.days),
               # conservative end value (decision #50): packs still waiting at the end are credited with their
               # label-now value (tier-1 information), so a policy that leaves a backlog is not charged its full value
               terminal_per_day=float(sum(float(tw.P[f"v{int(tw.P['route1'][u[4]])}"][u[4]]) for u in U) / cfg.days),
               arrivals=int(sum(r["arrivals"] for r in rows)), refused=len(tw.refused), unlabelled_end=len(U),
               days_to_label=mean_delay,
               over_rate=float(over[how != "UB"].mean()) if len(R) else float("nan"),
               storage_end=int(sum(c.occ for c in tw.C)),
               solve_max=max(tw.solve_sec) if tw.solve_sec else 0.0,
               solve_mean=float(np.mean(tw.solve_sec)) if tw.solve_sec else 0.0)
    tot["net_terminal_per_day"] = tot["net_per_day"] + tot["terminal_per_day"]
    return tot, rows
