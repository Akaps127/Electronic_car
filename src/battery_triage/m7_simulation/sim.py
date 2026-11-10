"""M7: discrete-event simulation of a collection center (SimPy).

Spec: docs/01_module_spec.md M7. Decisions: #5 (OEE), #15/#16 (tests, baselines), #24 (replications), #33 (labelling rule).
Flow per pack: arrive -> storage slot -> pulse quick test -> policy (BMS / full test / decide) -> label route -> exit.
Common random numbers: arrivals and pack attributes come from streams seeded by (seed, replication) only,
so every policy sees the same packs in the same order.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import simpy

from battery_triage.m3_inflow.inflow import PackFactory, regional_daily_rate
from battery_triage.m4_voi.voi import Economics, Posterior, decide_now, voi, realized_value, best_feasible

CHEM = {"LFP_35Ah": "LFP", "LMO_10Ah": "LMO", "LMO_25Ah": "LMO", "LMO_26Ah": "LMO",
        "NMC_21Ah": "NMC", "NMC_2.1Ah": "NMC"}


@dataclass
class SimConfig:
    policy: str = "P0"
    year: int = 2030
    region_share: float = 0.3648
    rate_per_day: float | None = None       # override arrivals (validation / saturation)
    days: int = 365
    warmup: int = 30
    chambers: int = 2
    oee: float = 0.667
    t_full: float = 8.0
    t_bms: float = 1.0
    t_quick: float = 1 / 6
    n_bms: int = 1
    n_quick: int = 1
    storage: int = 1097
    beta: float = 0.05
    lambda_full: float = 0.0                # USD per chamber-hour (P4, from M6)
    hold_cost_day: float = 5.5              # USD per pack-day in the center (decision #37: 704k KRW / 90 days / 1422)
    service: str = "det"                    # det | exp (exp only for queueing validation)
    two_grades: bool = False                # P0-2023 / P0-2025: reuse vs recycle only
    K: int = 600
    eco: Economics = field(default_factory=Economics)


class Center:
    def __init__(self, cfg: SimConfig, factory: PackFactory, seed: int, rep: int):
        self.cfg, self.f = cfg, factory
        self.env = simpy.Environment()
        self.quick = simpy.Resource(self.env, cfg.n_quick)
        self.bms = simpy.Resource(self.env, cfg.n_bms)
        self.chamber = simpy.Resource(self.env, cfg.chambers)
        self.rng_arr = np.random.default_rng([seed, rep, 1])
        self.rng_pack = np.random.default_rng([seed, rep, 2])
        self.seed, self.rep = seed, rep
        self.occ = 0
        self.occ_area = 0.0
        self.last_t = 0.0
        self.overflow = 0
        self.records: list[dict] = []
        self.arr_times: list[float] = []
        self.chamber_queue_wait: list[float] = []
        if cfg.two_grades:
            self.eco = Economics(**{**cfg.eco.__dict__, "theta_rm": 9.9})   # RM never reachable
        else:
            self.eco = cfg.eco

    # ---- bookkeeping
    def _occ_change(self, d):
        now = self.env.now
        self.occ_area += self.occ * (now - self.last_t)
        self.last_t = now
        self.occ += d
        if d > 0 and self.occ > self.cfg.storage:
            self.overflow += 1

    def _svc(self, mean_h, rng):
        return rng.exponential(mean_h) if self.cfg.service == "exp" else mean_h

    # ---- processes
    def arrivals(self):
        rate = self.cfg.rate_per_day or regional_daily_rate(self.cfg.year, self.cfg.region_share)
        i = 0
        while True:
            yield self.env.timeout(self.rng_arr.exponential(24.0 / rate))
            pack = self.f.draw(self.rng_pack)
            self.arr_times.append(self.env.now)
            svc_rng = np.random.default_rng([self.seed, self.rep, 3, i])     # per-pack stream (CRN)
            self.env.process(self.pack_flow(i, pack, svc_rng))
            i += 1

    def full_test(self, rng):
        t0 = self.env.now
        with self.chamber.request() as req:
            yield req
            self.chamber_queue_wait.append(self.env.now - t0)
            yield self.env.timeout(self._svc(self.cfg.t_full / self.cfg.oee, rng))

    def bms_test(self, rng):
        with self.bms.request() as req:
            yield req
            yield self.env.timeout(self._svc(self.cfg.t_bms, rng))

    def pack_flow(self, i, p, rng):
        cfg, eco = self.cfg, self.eco
        chem = CHEM[p["dataset"]]
        t_arr = self.env.now
        self._occ_change(+1)
        cost, used = 0.0, []
        pol = cfg.policy
        if pol == "UB":
            v = eco.route_values(chem)
            g = int(eco.grade(np.array([p["soh"]]))[0])
            route = int(np.argmax(np.where(np.arange(3) <= g, v, -np.inf)))
        elif pol == "P0_2023":
            yield from self.full_test(rng); cost += eco.c_full; used.append("full")
            route = self._label_exact(chem, p["soh"])
        elif pol in ("P0", "P0_2025"):
            if p["has_bms"]:
                yield from self.bms_test(rng); cost += eco.c_bms; used.append("bms")
                route = self._label_point(chem, p["bms"])
            elif pol == "P0_2025":
                return                                   # no guideline: waits unevaluated (F12, F13)
            else:
                yield from self.full_test(rng); cost += eco.c_full; used.append("full")
                route = self._label_exact(chem, p["soh"])
        else:
            with self.quick.request() as req:
                yield req
                yield self.env.timeout(self._svc(cfg.t_quick, rng))
            cost += eco.c_quick; used.append("quick")
            post = Posterior(p["q"], rng, K=cfg.K)
            if pol == "P1":
                if p["has_bms"]:
                    yield from self.bms_test(rng); cost += eco.c_bms; used.append("bms")
                    route = self._label_point(chem, p["bms"])
                else:
                    route = self._label_point(chem, float(np.median(post.s)))
            elif pol == "P2":
                if p["has_bms"]:
                    yield from self.bms_test(rng); cost += eco.c_bms; used.append("bms")
                    post.update_bms(p["bms"], eco.sigma_bms)
                s = post.resample(rng)
                lo, hi = np.quantile(s, [0.05, 0.95])
                if any(lo < th < hi for th in (eco.theta_ru, eco.theta_rm)):
                    yield from self.full_test(rng); cost += eco.c_full; used.append("full")
                    route = self._label_exact(chem, p["soh"])
                else:
                    route = self._label_point(chem, float(np.median(s)))
            elif pol in ("P3", "P4"):
                lam = cfg.lambda_full if pol == "P4" else 0.0
                bms_done = False
                while True:
                    g = voi(eco, chem, post, rng, beta=cfg.beta)
                    extra = 0.0
                    if pol == "P4":   # congestion-aware: shadow price + holding cost of the expected wait
                        t_eff = cfg.t_full / cfg.oee
                        wait_h = (len(self.chamber.queue) + max(0, self.chamber.count - cfg.chambers + 1)) \
                            * t_eff / cfg.chambers
                        extra = lam * t_eff + cfg.hold_cost_day * (wait_h + t_eff) / 24.0
                    opts = {"full": g["full"] - eco.c_full - extra}
                    if p["has_bms"] and not bms_done:
                        opts["bms"] = g["bms"] - eco.c_bms
                    a = max(opts, key=opts.get)
                    if opts[a] <= 0:
                        route, _ = decide_now(eco, chem, post, cfg.beta)
                        break
                    if a == "bms":
                        yield from self.bms_test(rng); cost += eco.c_bms; used.append("bms")
                        post.update_bms(p["bms"], eco.sigma_bms); bms_done = True
                        continue
                    yield from self.full_test(rng); cost += eco.c_full; used.append("full")
                    route = self._label_exact(chem, p["soh"])
                    break
            else:
                raise ValueError(pol)
        self._finish(i, p, chem, route, cost, used, t_arr)

    def _label_exact(self, chem, s):
        v = self.eco.route_values(chem)
        g = int(self.eco.grade(np.array([s]))[0])
        return int(np.argmax(np.where(np.arange(3) <= g, v, -np.inf)))

    def _label_point(self, chem, s_hat):
        return self._label_exact(chem, s_hat)       # treats the estimate as the truth

    def _finish(self, i, p, chem, route, cost, used, t_arr):
        eco = self.eco
        s = p["soh"]
        g = int(eco.grade(np.array([s]))[0])
        v = eco.route_values(chem)
        val = realized_value(eco, chem, route, s)
        best = float(best_feasible(v, np.array([g]))[0] * eco.kwh * s)
        cost += self.cfg.hold_cost_day * (self.env.now - t_arr) / 24.0      # storage while in the center
        self._occ_change(-1)
        self.records.append(dict(i=i, t_arr=t_arr, t_out=self.env.now, dataset=p["dataset"], soh=s, route=route,
                                 true_grade=g, over=route > g, under=(val < best - 1e-9) and not route > g,
                                 value=val, cost=cost, net=val - cost, best=best, kwh=eco.kwh * s,
                                 n_full=used.count("full"), n_bms=used.count("bms")))

    def run(self):
        self.env.process(self.arrivals())
        self.env.run(until=self.cfg.days * 24.0)
        self._occ_change(0)
        return self


def summarize_run(c: Center) -> dict:
    cfg = c.cfg
    w0 = cfg.warmup * 24.0
    days = cfg.days - cfg.warmup
    import pandas as pd
    r = pd.DataFrame(c.records)
    if r.empty:
        return dict(policy=cfg.policy, throughput=0.0)
    out = r[r.t_out >= w0]
    arr = r[r.t_arr >= w0]
    # time in system for ALL post-warmup arrivals; unfinished packs are censored at the end time
    end = cfg.days * 24.0
    t_arr_all = np.array(c.arr_times)
    t_out_all = np.full(len(t_arr_all), end)
    t_out_all[r.i.to_numpy()] = r.t_out.to_numpy()
    m = t_arr_all >= w0
    sys_t = (t_out_all[m] - t_arr_all[m]) / 24.0
    finished = np.zeros(len(t_arr_all), bool); finished[r.i.to_numpy()] = True
    unfin = m & ~finished
    hold_unfin = cfg.hold_cost_day * ((end - t_arr_all[unfin]) / 24.0).sum()
    total_net_per_day = (arr.net.sum() - hold_unfin) / days      # decision #34 primary metric
    return dict(policy=cfg.policy, rep=c.rep, net_per_day=float(total_net_per_day),
                throughput=len(out) / days, arrivals_per_day=float(m.sum() / days),
                unfinished_share=float(1 - len(arr) / max(1, m.sum())),
                wait_mean_days=float(sys_t.mean()), wait_p95_days=float(np.quantile(sys_t, 0.95)),
                occ_mean=c.occ_area / (cfg.days * 24.0), occ_end=c.occ, overflow=c.overflow,
                full_ratio=float(arr.n_full.mean()), bms_ratio=float(arr.n_bms.mean()),
                over_rate=float(arr.over.mean()), under_rate=float(arr.under.mean()),
                net_per_pack=float(arr.net.mean()) if len(arr) else float("nan"),
                net_per_kwh=float(arr.net.sum() / arr.kwh.sum()) if len(arr) else float("nan"),
                value_per_pack=float(arr.value.mean()), cost_per_pack=float(arr.cost.mean()),
                regret_per_pack=float((arr.best - arr.value).mean()), n_done=len(arr),
                chamber_wait_h=float(np.mean(c.chamber_queue_wait)) if c.chamber_queue_wait else 0.0)
