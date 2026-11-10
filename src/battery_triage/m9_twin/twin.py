"""M9 digital twin of the Seoul-metro public collection center (experiment 4, decision #39).

Adds to the M7 simulator the things a real center has (each value is in data/params/parameters.csv):
  - staff shifts: tests are loaded and unloaded only on weekdays inside shift hours; a test runs unattended
    and the chamber stays occupied until staff unload it (this replaces the OEE factor: capacity emerges)
  - truck deliveries: packs arrive in batches on weekdays during day hours
  - monthly sale: a labelled pack leaves only after the next monthly auction (cutoff on the 1st + lead time)
  - storage limit: when the yard is full an arriving pack is sent to an outside evaluator at a fee
  - chamber breakdowns: a test fails with probability p_fail; the chamber is repaired (mttr) and the test rerun
  - chamber schedule by year (investment), multi-year horizon with yearly inflow, initial stock from data
  - new car model: the first n_cold packs of a newly introduced model use uncalibrated predictions
simple=True switches all of this off (Poisson arrivals, OEE, label = leave): used to check equivalence with M7.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field

import numpy as np
import simpy

POLICIES = ("UB", "P0", "P0_2023", "P0_2025", "P1", "P2", "P3", "P4")


@dataclass
class TwinConfig:
    policy: str = "P4"
    start: str = "2027-01-01"
    days: int = 2556                         # 2027-01-01 .. 2033-12-31
    rate_periods: list = field(default_factory=list)   # [(start_day, packs per calendar day)], ascending
    chambers: dict = field(default_factory=lambda: {0: 2})   # {start_day: chambers in use}
    shifts: int = 1                          # 1: 09-18, 2: 06-22 (weekdays)
    deliver_hours: tuple = (9.0, 18.0)
    batch_mean: float = 4.0                  # packs per truck (>= 1)
    storage: int = 1097
    sale: bool = True
    sale_lead_days: float = 28.0
    p_fail: float = 0.05
    mttr_h: float = 24.0
    t_full: float = 8.0
    t_bms: float = 1.0
    t_quick: float = 1 / 6
    n_bms: int = 1
    n_quick: int = 1
    hold_day: float = 5.5
    c_out: float = 450.0                     # outside evaluation fee per refused pack (F17/F63)
    lam_table: dict = field(default_factory=dict)   # {(rate_key, k): USD per chamber-hour}, see shadow_lookup
    simple: bool = False
    oee: float = 0.667                       # only when simple=True
    init_uneval: int = 0
    init_labelled: int = 0
    new_model: str | None = None             # dataset name of the newly introduced model
    cold: str = "rule"                       # rule | naive | oracle
    n_cold: int = 40


def shift_window(shifts: int) -> tuple[float, float]:
    return (9.0, 18.0) if shifts == 1 else (6.0, 22.0)


def tests_per_week(cfg: TwinConfig) -> float:
    """Deterministic chamber cycles per week under the shift rule (no failures): sets t_eff for P4."""
    if cfg.simple:
        return 168.0 / (cfg.t_full / cfg.oee)
    tw = Twin.__new__(Twin)
    tw.cfg, tw.start_wd, tw.open = cfg, 0, shift_window(cfg.shifts)
    t, n = 0.0, 0
    t = tw.next_on(t)
    while t < 168.0 * 4:
        t = tw.next_on(tw.next_on(t) + cfg.t_full)
        n += 1
    return n / 4.0


class Twin:
    def __init__(self, cfg: TwinConfig, pool: dict, seed: int, rep: int, lodo: dict | None = None):
        self.cfg, self.P, self.L = cfg, pool, lodo
        self.N = len(pool["soh"])
        self.env = simpy.Environment()
        d0 = dt.date.fromisoformat(cfg.start)
        self.d0, self.start_wd = d0, d0.weekday()
        self.open = shift_window(cfg.shifts)
        kmax = max(cfg.chambers.values())
        self.chamber = simpy.Resource(self.env, kmax)
        self.k_now = cfg.chambers[min(cfg.chambers)]
        self.quick = simpy.Resource(self.env, cfg.n_quick)
        self.bms = simpy.Resource(self.env, cfg.n_bms)
        self.rng_arr = np.random.default_rng([seed, rep, 1])
        self.rng_pack = np.random.default_rng([seed, rep, 2])
        self.seed, self.rep = seed, rep
        self.t_eff = 168.0 / tests_per_week(cfg)
        self.c = pool["eco"]
        self.occ = 0
        self.occ_area = 0.0
        self.last_t = 0.0
        self.unlabelled = 0
        self.i = 0
        self.cold_seen: dict[str, int] = {}
        # per-pack logs (econ packs only): arrival, label, leave, value, test cost, flags
        self.rec = []          # (i, t_arr, t_label, route, grade, value, cost, n_full, n_bms, over, under, idx)
        self.leave = {}        # i -> t_leave
        self.arr_t = {}        # i -> t_arr
        self.refused = []      # (t, value_best)
        self.daily = []        # (day, occ, unlabelled)

    # ---------------- calendar
    def next_on(self, t: float) -> float:
        """Earliest time >= t when staff are on duty (weekday, inside shift)."""
        if self.cfg.simple:
            return t
        a, b = self.open
        while True:
            day = int(t // 24)
            h = t - 24 * day
            wd = (self.start_wd + day) % 7
            if wd < 5:
                if h < a:
                    return 24 * day + a
                if h <= b:                                # staff present until the shift ends
                    return t
            t = 24 * (day + 1)

    def year_of(self, t: float) -> int:
        return (self.d0 + dt.timedelta(days=int(t // 24))).year

    def rate_at(self, t: float) -> float:
        day = t / 24.0
        r = self.cfg.rate_periods[0][1]
        for d, v in self.cfg.rate_periods:
            if day >= d:
                r = v
        return r

    def ship_time(self, t: float) -> float:
        if self.cfg.simple or not self.cfg.sale:
            return t
        d = self.d0 + dt.timedelta(days=int(t // 24))
        nxt = dt.date(d.year + (d.month == 12), d.month % 12 + 1, 1)
        return ((nxt - self.d0).days + self.cfg.sale_lead_days) * 24.0

    # ---------------- bookkeeping
    def _occ(self, d):
        now = self.env.now
        self.occ_area += self.occ * (now - self.last_t)
        self.last_t = now
        self.occ += d

    # ---------------- processes
    def chamber_schedule(self):
        """Blockers hold chambers that are not yet bought; released on their start day."""
        cfg = self.cfg
        kmax = self.chamber.capacity
        k0 = cfg.chambers[min(cfg.chambers)]
        steps = sorted(cfg.chambers.items())
        for j in range(kmax - k0):
            target_k = k0 + j + 1
            day = next(d for d, k in steps if k >= target_k)
            self.env.process(self._blocker(day * 24.0))
        for d, k in steps:
            self.env.process(self._set_k(d * 24.0, k))
        yield self.env.timeout(0)

    def _blocker(self, release_t):
        with self.chamber.request() as req:
            yield req
            yield self.env.timeout(max(0.0, release_t - self.env.now))

    def _set_k(self, t, k):
        yield self.env.timeout(t)
        self.k_now = k

    def monitor(self):
        while True:
            self.daily.append((int(self.env.now // 24), self.occ, self.unlabelled))
            yield self.env.timeout(24.0)

    def arrivals(self):
        cfg = self.cfg
        for _ in range(cfg.init_labelled):                  # already graded, waiting for the first sale
            self.env.process(self.labelled_only())
        for _ in range(cfg.init_uneval):                    # unevaluated stock at the start
            self._new_pack(initial=True)
        if cfg.simple:
            while True:
                yield self.env.timeout(self.rng_arr.exponential(24.0 / self.rate_at(self.env.now)))
                self._new_pack()
        a, b = cfg.deliver_hours
        day = 0
        while day < cfg.days:
            wd = (self.start_wd + day) % 7
            if wd < 5:
                lam_day = self.rate_at(day * 24.0) * 7 / 5            # weekly volume over 5 workdays
                trucks = self.rng_arr.poisson(lam_day / cfg.batch_mean)
                times = np.sort(self.rng_arr.uniform(a, b, trucks))
                for th in times:
                    t = day * 24.0 + th
                    if t > self.env.now:
                        yield self.env.timeout(t - self.env.now)
                    size = 1 + self.rng_arr.poisson(cfg.batch_mean - 1)
                    for _ in range(size):
                        self._new_pack()
            day += 1
            yield self.env.timeout(max(0.0, day * 24.0 - self.env.now))

    def labelled_only(self):
        self._occ(+1)
        yield self.env.timeout(self.ship_time(0.0))
        self._occ(-1)

    def _new_pack(self, initial=False):
        i = self.i
        self.i += 1
        idx = int(self.rng_pack.integers(self.N))
        u = float(self.rng_pack.random())                   # used for new-model substitution (CRN)
        if not initial and self.occ >= self.cfg.storage:    # yard full -> outside evaluator
            self.refused.append((self.env.now, float(self.P["v_best"][idx]), idx))
            return
        self.arr_t[i] = self.env.now                        # occupy the slot now (D-11: batch members arrive together)
        self._occ(+1)
        self.unlabelled += 1
        self.env.process(self.flow(i, idx, u))

    # ---------------- tests
    def full_test(self, rng):
        cfg = self.cfg
        with self.chamber.request() as req:
            yield req
            while True:
                yield self.env.timeout(self.next_on(self.env.now) - self.env.now)       # staff loads
                yield self.env.timeout(cfg.t_full / cfg.oee if cfg.simple else cfg.t_full)
                if not cfg.simple and rng.random() < cfg.p_fail:
                    yield self.env.timeout(cfg.mttr_h)                                   # repair, rerun
                    continue
                break
            yield self.env.timeout(self.next_on(self.env.now) - self.env.now)           # staff unloads

    def staffed(self, res, hours):
        with res.request() as req:
            yield req
            yield self.env.timeout(self.next_on(self.env.now) - self.env.now)
            yield self.env.timeout(hours)

    def congestion(self) -> float:
        cfg, k = self.cfg, self.k_now
        wait_h = (len(self.chamber.queue) + max(0, self.chamber.count - self.chamber.capacity + 1)) * self.t_eff / k
        lam = shadow_lookup(cfg.lam_table, self.rate_at(self.env.now), k)
        return lam * self.t_eff + cfg.hold_day * (wait_h + self.t_eff) / 24.0

    # ---------------- pack flow
    def flow(self, i, idx, u):
        cfg, c = self.cfg, self.c
        P = self.P
        t_arr = self.arr_t[i]
        rng = np.random.default_rng([self.seed, self.rep, 3, i])
        forced = False
        is_new = bool(cfg.new_model) and P["ds"][idx] == cfg.new_model
        if cfg.new_model and P["ds"][idx] == cfg.new_model and cfg.policy in ("P1", "P2", "P3", "P4"):
            seen = self.cold_seen.get(cfg.new_model, 0)
            self.cold_seen[cfg.new_model] = seen + 1
            use_lodo = cfg.cold == "naive" or (cfg.cold == "rule" and seen < cfg.n_cold)
            if use_lodo and self.L is not None:
                P = self.L                                    # uncalibrated predictions of the same model
                idx = int(u * len(P["soh"]))
                forced = cfg.cold == "rule"
        cost, nf, nb = 0.0, 0, 0
        pol = cfg.policy
        if pol == "UB":
            route = int(P["route_exact"][idx])
        elif pol in ("P0", "P0_2023", "P0_2025"):
            if P["has_bms"][idx] and pol != "P0_2023":
                yield from self.staffed(self.bms, cfg.t_bms); cost += c["c_bms"]; nb += 1
                route = int(P["route_bmspt"][idx])
            elif pol == "P0_2025":
                return                                        # no guideline: waits unevaluated (F12, F13)
            else:
                yield from self.full_test(rng); cost += c["c_full"]; nf += 1
                route = int(P["route_exact"][idx])
        else:
            yield from self.staffed(self.quick, cfg.t_quick); cost += c["c_quick"]
            if forced:
                yield from self.full_test(rng); cost += c["c_full"]; nf += 1
                route = int(P["route_exact"][idx])
            elif pol == "P1":
                if P["has_bms"][idx]:
                    yield from self.staffed(self.bms, cfg.t_bms); cost += c["c_bms"]; nb += 1
                route = int(P["route_p1"][idx])
            elif pol == "P2":
                if P["has_bms"][idx]:
                    yield from self.staffed(self.bms, cfg.t_bms); cost += c["c_bms"]; nb += 1
                if P["p2_full"][idx]:
                    yield from self.full_test(rng); cost += c["c_full"]; nf += 1
                    route = int(P["route_exact"][idx])
                else:
                    route = int(P["p2_route"][idx])
            elif pol in ("P3", "P4"):
                gf, gb, rnow, bdone = float(P["g_full0"][idx]), float(P["g_bms0"][idx]), int(P["route0"][idx]), False
                while True:
                    extra = self.congestion() if pol == "P4" else 0.0
                    opts = {"full": gf - c["c_full"] - extra}
                    if P["has_bms"][idx] and not bdone:
                        opts["bms"] = gb - c["c_bms"]
                    a = max(opts, key=opts.get)
                    if opts[a] <= 0:
                        route = rnow
                        break
                    if a == "bms":
                        yield from self.staffed(self.bms, cfg.t_bms); cost += c["c_bms"]; nb += 1
                        gf, rnow, bdone = float(P["g_full1"][idx]), int(P["route1"][idx]), True
                        continue
                    yield from self.full_test(rng); cost += c["c_full"]; nf += 1
                    route = int(P["route_exact"][idx])
                    break
            else:
                raise ValueError(pol)
        t_lab = self.env.now
        self.unlabelled -= 1
        g = int(P["grade"][idx])
        val = float(P[f"v{route}"][idx])
        self.rec.append((i, t_arr, t_lab, route, g, val, cost, nf, nb, route > g,
                         (val < P["v_best"][idx] - 1e-9) and route <= g, float(P["v_best"][idx]), is_new))
        t_out = self.ship_time(t_lab)
        yield self.env.timeout(max(0.0, t_out - self.env.now))
        self._occ(-1)
        self.leave[i] = self.env.now

    def run(self):
        self.env.process(self.chamber_schedule())
        self.env.process(self.monitor())
        self.env.process(self.arrivals())
        self.env.run(until=self.cfg.days * 24.0)
        self._occ(0)
        return self


def shadow_lookup(table: dict, rate: float, k: int) -> float:
    """Chamber-hour shadow price (M6 LP dual) by inflow rate and chambers; linear in rate between table rows."""
    if not table:
        return 0.0
    rates = sorted({r for r, kk in table if kk == k}) or sorted({r for r, _ in table})
    kk = k if any(kk == k for _, kk in table) else max(kk for _, kk in table)
    if rate <= rates[0]:
        return table[(rates[0], kk)]
    if rate >= rates[-1]:
        return table[(rates[-1], kk)]
    j = int(np.searchsorted(rates, rate))
    r0, r1 = rates[j - 1], rates[j]
    w = (rate - r0) / (r1 - r0)
    return (1 - w) * table[(r0, kk)] + w * table[(r1, kk)]


def summarize(tw: Twin) -> tuple[dict, list[dict]]:
    """Whole-horizon KPIs and per-calendar-year KPIs (terminating simulation from the observed start state)."""
    cfg = tw.cfg
    T = cfg.days * 24.0
    R = np.array([r[:9] + (float(r[9]), float(r[10]), r[11]) for r in tw.rec], float) if tw.rec else np.zeros((0, 12))
    ids = R[:, 0].astype(int) if len(R) else np.array([], int)
    arr_all = np.array([tw.arr_t[i] for i in sorted(tw.arr_t)])
    id_all = np.array(sorted(tw.arr_t))
    t_end = np.array([tw.leave.get(i, T) for i in id_all])
    lab = {int(r[0]): r[2] for r in R} if len(R) else {}
    t_lab = np.array([lab.get(i, T) for i in id_all])
    hold = cfg.hold_day * (t_end - arr_all) / 24.0
    ref = np.array(tw.refused) if tw.refused else np.zeros((0, 3))
    years = list(range(tw.d0.year, tw.year_of(T - 1.0) + 1))
    ybound = {y: (max(0.0, (dt.date(y, 1, 1) - tw.d0).days * 24.0), min(T, (dt.date(y + 1, 1, 1) - tw.d0).days * 24.0))
              for y in years}
    rows = []
    for y, (a, b) in ybound.items():
        mR = (R[:, 2] >= a) & (R[:, 2] < b) if len(R) else np.array([], bool)
        overlap = np.clip(np.minimum(t_end, b) - np.maximum(arr_all, a), 0, None)
        hold_y = cfg.hold_day * overlap.sum() / 24.0
        mref = (ref[:, 0] >= a) & (ref[:, 0] < b) if len(ref) else np.array([], bool)
        out_y = (ref[mref, 1].sum() - cfg.c_out * mref.sum()) if len(ref) else 0.0
        val_y = R[mR, 5].sum() - R[mR, 6].sum() if len(R) else 0.0
        ma = (arr_all >= a) & (arr_all < b)
        dd = [x for x in tw.daily if a <= x[0] * 24.0 < b]
        days_y = (b - a) / 24.0
        rows.append(dict(year=y, arrivals=int(ma.sum() + mref.sum()), labelled=int(mR.sum()), refused=int(mref.sum()),
                         net_per_day=float((val_y + out_y - hold_y) / days_y),
                         full_per_day=float(R[mR, 7].sum() / days_y) if len(R) else 0.0,
                         over_rate=float(R[mR, 9].mean()) if mR.sum() else float("nan"),
                         days_to_label=float(((np.minimum(t_lab, T) - arr_all)[ma] / 24.0).mean()) if ma.sum() else float("nan"),
                         storage_mean=float(np.mean([x[1] for x in dd])) if dd else float("nan"),
                         storage_max=int(max(x[1] for x in dd)) if dd else 0,
                         unlabelled_end=int(dd[-1][2]) if dd else 0))
    val = (R[:, 5].sum() - R[:, 6].sum()) if len(R) else 0.0
    out = (ref[:, 1].sum() - cfg.c_out * len(ref)) if len(ref) else 0.0
    L_area = tw.occ_area / T
    tot = dict(policy=cfg.policy, rep=tw.rep, net_per_day=float((val + out - hold.sum()) / cfg.days),
               labelled=len(R), arrivals=int(len(arr_all) + len(ref)), refused=len(ref),
               unlabelled_end=int(tw.unlabelled), over_rate=float(R[:, 9].mean()) if len(R) else float("nan"),
               under_rate=float(R[:, 10].mean()) if len(R) else float("nan"),
               full_share=float(R[:, 7].mean()) if len(R) else 0.0, bms_share=float(R[:, 8].mean()) if len(R) else 0.0,
               days_to_label=float(((t_lab - arr_all) / 24.0).mean()) if len(arr_all) else float("nan"),
               days_in_center=float(((t_end - arr_all) / 24.0).mean()) if len(arr_all) else float("nan"),
               storage_mean=float(np.mean([x[1] for x in tw.daily])), storage_max=int(max(x[1] for x in tw.daily)),
               little_L=L_area,
               little_lamW=float((len(arr_all) + cfg.init_labelled) / T * (((t_end - arr_all).sum() + cfg.init_labelled * tw.ship_time(0.0)) / max(1, len(arr_all) + cfg.init_labelled))),
               t_eff=tw.t_eff)
    return tot, rows


def new_model_stats(tw: Twin, first_days: int = 365) -> dict:
    """Packs of the newly introduced model that arrived in the first `first_days`: misgrade rate and net per pack."""
    r = [x for x in tw.rec if x[12] and x[1] < first_days * 24.0]
    if not r:
        return dict(new_n=0, new_over=float("nan"), new_net_per_pack=float("nan"), new_full_share=float("nan"))
    return dict(new_n=len(r), new_over=float(np.mean([x[9] for x in r])),
                new_net_per_pack=float(np.mean([x[5] - x[6] for x in r])), new_full_share=float(np.mean([x[7] > 0 for x in r])))


def m7_window_net(tw: Twin, warmup_days: int = 30) -> float:
    """Net per day computed exactly like M7 summarize_run (packs arriving after warm-up; unfinished packs pay holding)."""
    cfg = tw.cfg
    w0, T = warmup_days * 24.0, cfg.days * 24.0
    net = sum(r[5] - r[6] - cfg.hold_day * (r[2] - r[1]) / 24.0 for r in tw.rec if r[1] >= w0)
    done = {r[0] for r in tw.rec}
    unfin = sum(cfg.hold_day * (T - t) / 24.0 for i, t in tw.arr_t.items() if t >= w0 and i not in done)
    return (net - unfin) / (cfg.days - warmup_days)
