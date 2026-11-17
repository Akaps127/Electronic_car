"""Reproduce Issue 14 accounting detail without changing the M7 implementation."""
from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

from battery_triage.m3_inflow.inflow import PackFactory
from battery_triage.m4_voi.voi import Posterior, decide_now, voi, realized_value, best_feasible
from battery_triage.m7_simulation.sim import CHEM, Center, SimConfig, summarize_run

OUT = ROOT / "reports" / "issue14_p4_profit_decomposition"
YEARS = range(2027, 2034)
TEST_FEES = {"quick": 3.0, "bms": 18.2, "full": 26.1}
_FACTORY = None


def _init_worker(oof_path: str, datasets: list[str]):
    global _FACTORY
    _FACTORY = PackFactory(pd.read_parquet(oof_path), datasets)


def _run_job(job):
    year, policy, rep, lam = job
    return run_one(_FACTORY, year, policy, rep, lam)


class AuditCenter(Center):
    """M7-equivalent center that records completed inspection events separately."""
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.test_events: dict[int, dict[str, int]] = {}
        self.pack_inputs: dict[int, dict] = {}

    def arrivals(self):
        from battery_triage.m3_inflow.inflow import regional_daily_rate
        rate = self.cfg.rate_per_day or regional_daily_rate(self.cfg.year, self.cfg.region_share)
        i = 0
        while True:
            yield self.env.timeout(self.rng_arr.exponential(24.0 / rate))
            pack = self.f.draw(self.rng_pack)
            self.pack_inputs[i] = pack
            self.arr_times.append(self.env.now)
            svc_rng = np.random.default_rng([self.seed, self.rep, 3, i])
            self.env.process(self.pack_flow(i, pack, svc_rng))
            i += 1

    def pack_flow(self, i, p, rng):
        cfg, eco = self.cfg, self.eco
        chem = CHEM[p["dataset"]]
        t_arr = self.env.now
        self._occ_change(+1)
        cost, used = 0.0, []
        ev = self.test_events.setdefault(i, {"quick": 0, "bms": 0, "full": 0,
                                             "quick_started": 0, "bms_started": 0, "full_started": 0})
        pol = cfg.policy
        if pol == "UB":
            v = eco.route_values(chem); g = int(eco.grade(np.array([p["soh"]]))[0])
            route = int(np.argmax(np.where(np.arange(3) <= g, v, -np.inf)))
        elif pol == "P0_2023":
            ev["full_started"] += 1; yield from self.full_test(rng); ev["full"] += 1; cost += eco.c_full; used.append("full")
            route = self._label_exact(chem, p["soh"])
        elif pol in ("P0", "P0_2025"):
            if p["has_bms"]:
                ev["bms_started"] += 1; yield from self.bms_test(rng); ev["bms"] += 1; cost += eco.c_bms; used.append("bms")
                route = self._label_point(chem, p["bms"])
            elif pol == "P0_2025":
                return
            else:
                ev["full_started"] += 1; yield from self.full_test(rng); ev["full"] += 1; cost += eco.c_full; used.append("full")
                route = self._label_exact(chem, p["soh"])
        else:
            ev["quick_started"] += 1
            with self.quick.request() as req:
                yield req
                yield self.env.timeout(self._svc(cfg.t_quick, rng))
            ev["quick"] += 1; cost += eco.c_quick; used.append("quick")
            post = Posterior(p["q"], rng, K=cfg.K)
            if pol == "P1":
                if p["has_bms"]:
                    ev["bms_started"] += 1; yield from self.bms_test(rng); ev["bms"] += 1; cost += eco.c_bms; used.append("bms")
                    route = self._label_point(chem, p["bms"])
                else: route = self._label_point(chem, float(np.median(post.s)))
            elif pol == "P2":
                if p["has_bms"]:
                    ev["bms_started"] += 1; yield from self.bms_test(rng); ev["bms"] += 1; cost += eco.c_bms; used.append("bms")
                    post.update_bms(p["bms"], eco.sigma_bms)
                s = post.resample(rng); lo, hi = np.quantile(s, [0.05, 0.95])
                if any(lo < th < hi for th in (eco.theta_ru, eco.theta_rm)):
                    ev["full_started"] += 1; yield from self.full_test(rng); ev["full"] += 1; cost += eco.c_full; used.append("full")
                    route = self._label_exact(chem, p["soh"])
                else: route = self._label_point(chem, float(np.median(s)))
            elif pol in ("P3", "P4"):
                lam = cfg.lambda_full if pol == "P4" else 0.0
                bms_done = False
                while True:
                    g = voi(eco, chem, post, rng, beta=cfg.beta); extra = 0.0
                    if pol == "P4":
                        t_eff = cfg.t_full / cfg.oee
                        wait_h = (len(self.chamber.queue) + max(0, self.chamber.count - cfg.chambers + 1)) * t_eff / cfg.chambers
                        extra = lam * t_eff + cfg.hold_cost_day * (wait_h + t_eff) / 24.0
                    opts = {"full": g["full"] - eco.c_full - extra}
                    if p["has_bms"] and not bms_done: opts["bms"] = g["bms"] - eco.c_bms
                    a = max(opts, key=opts.get)
                    if opts[a] <= 0:
                        route, _ = decide_now(eco, chem, post, cfg.beta); break
                    if a == "bms":
                        ev["bms_started"] += 1; yield from self.bms_test(rng); ev["bms"] += 1; cost += eco.c_bms; used.append("bms")
                        post.update_bms(p["bms"], eco.sigma_bms); bms_done = True; continue
                    ev["full_started"] += 1; yield from self.full_test(rng); ev["full"] += 1; cost += eco.c_full; used.append("full")
                    route = self._label_exact(chem, p["soh"]); break
            else: raise ValueError(pol)
        self._finish(i, p, chem, route, cost, used, t_arr)

    def _finish(self, i, p, chem, route, cost, used, t_arr):
        eco = self.eco; s = p["soh"]
        g = int(eco.grade(np.array([s]))[0]); v = eco.route_values(chem)
        val = realized_value(eco, chem, route, s)
        best = float(best_feasible(v, np.array([g]))[0] * eco.kwh * s)
        storage = self.cfg.hold_cost_day * (self.env.now - t_arr) / 24.0
        gross = float(eco.kwh * s * v[route])
        ev = self.test_events[i]
        self._occ_change(-1)
        self.records.append(dict(i=i, t_arr=t_arr, t_out=self.env.now, dataset=p["dataset"], soh=s, route=route,
            true_grade=g, over=route > g, under=(val < best - 1e-9) and not route > g,
            value=val, gross_route_value=gross, misgrade_adjustment=val-gross, cost=cost+storage,
            storage_cost=storage, net=val-cost-storage, best=best, kwh=eco.kwh*s,
            n_quick=ev["quick"], n_full=ev["full"], n_bms=ev["bms"],
            quick_cost=ev["quick"]*eco.c_quick, bms_cost=ev["bms"]*eco.c_bms,
            full_cost=ev["full"]*eco.c_full))


def run_one(factory, year, policy, rep, lam):
    cfg = SimConfig(policy=policy, year=year, lambda_full=lam)
    c = AuditCenter(cfg, factory, seed=42, rep=rep).run()
    summary = summarize_run(c)
    w0, end, days = cfg.warmup*24.0, cfg.days*24.0, cfg.days-cfg.warmup
    records = pd.DataFrame(c.records)
    cohort = records[records.t_arr >= w0].copy()
    completed = cohort
    done_ids = set(records.i.astype(int))
    postwarm_ids = {int(i) for i, t in enumerate(c.arr_times) if t >= w0}
    unfinished_ids = postwarm_ids - done_ids
    unfinished_rows = []
    for i in unfinished_ids:
        t = float(c.arr_times[i]); ev = c.test_events.get(i, {"quick":0,"bms":0,"full":0,
            "quick_started":0,"bms_started":0,"full_started":0})
        p = c.pack_inputs[i]; chem = CHEM[p["dataset"]]
        recycle_value = float(c.eco.kwh * p["soh"] * c.eco.route_values(chem)[0])
        unfinished_rows.append({"i":i, "t_arr":t, "quick_count":ev["quick"], "bms_count":ev["bms"],
          "full_count":ev["full"], "completed_test_cost":ev["quick"]*3+ev["bms"]*18.2+ev["full"]*26.1,
          "quick_started_not_completed":ev["quick_started"]-ev["quick"],
          "bms_started_not_completed":ev["bms_started"]-ev["bms"],
          "full_started_not_completed":ev["full_started"]-ev["full"],
          "unfinished_storage_cost":cfg.hold_cost_day*(end-t)/24.0,
          "conservative_recycle_value":recycle_value})
    uf = pd.DataFrame(unfinished_rows)
    hold_unfin = float(uf.unfinished_storage_cost.sum()) if len(uf) else 0.0
    n = len(completed)
    testing = {k: float(completed[f"{k}_cost"].sum()) for k in ("quick", "bms", "full")}
    value = float(completed.value.sum())
    storage = float(completed.storage_cost.sum())
    rebuilt = (value-sum(testing.values())-storage-hold_unfin)/days
    if abs(rebuilt-summary["net_per_day"]) > 1e-8:
        raise AssertionError(f"Accounting mismatch {year}/{policy}/{rep}: {rebuilt-summary['net_per_day']}")
    return {"year":year,"policy":policy,"rep":rep,"lambda_full":lam,"n_completed_arrival_cohort":n,
      "n_unfinished_arrival_cohort":len(unfinished_ids),"daily_net_official":summary["net_per_day"],
      "realized_value":value,"gross_route_value":float(completed.gross_route_value.sum()),
      "misgrade_adjustment":float(completed.misgrade_adjustment.sum()),"quick_cost":testing["quick"],
      "bms_cost":testing["bms"],"full_cost":testing["full"],"inspection_cost":sum(testing.values()),
      "completed_storage_cost":storage,"unfinished_storage_cost":hold_unfin,
      "unfinished_conservative_recycle_value":float(uf.conservative_recycle_value.sum()) if len(uf) else 0.0,
      "unfinished_completed_inspection_cost":float(uf.completed_test_cost.sum()) if len(uf) else 0.0,
      "unfinished_quick_count":int(uf.quick_count.sum()) if len(uf) else 0,
      "unfinished_bms_count":int(uf.bms_count.sum()) if len(uf) else 0,
      "unfinished_full_count":int(uf.full_count.sum()) if len(uf) else 0,
      "unfinished_test_started_uncompleted_cost_upper":float((uf.quick_started_not_completed*3+uf.bms_started_not_completed*18.2+uf.full_started_not_completed*26.1).sum()) if len(uf) else 0.0,
      "reconstructed_daily_net":rebuilt,"reconciliation_error":rebuilt-summary["net_per_day"],
      "throughput_arrival_cohort_per_day":n/(days),"throughput_exit_cohort_per_day":summary["throughput"],
      "unfinished_share":summary["unfinished_share"],"wait_mean_days":summary["wait_mean_days"],
      "full_ratio":summary["full_ratio"],"bms_ratio":summary["bms_ratio"],
      "quick_count":int(completed.n_quick.sum()),"bms_count":int(completed.n_bms.sum()),
      "full_count":int(completed.n_full.sum()),"over_rate":summary["over_rate"],"under_rate":summary["under_rate"],
      "best_feasible_value":float(completed.best.sum()),"regret_total":float((completed.best-completed.value).sum()),
      "chamber_wait_h":summary["chamber_wait_h"],"mean_value_per_completed_pack":float(completed.value.mean()) if n else np.nan,
      "mean_regret_per_pack":float((completed.best-completed.value).mean()) if n else np.nan}


def main():
    ap=argparse.ArgumentParser(); ap.add_argument("--years",type=int,nargs="+",default=list(YEARS)); a=ap.parse_args()
    OUT.mkdir(parents=True,exist_ok=True)
    lambdas=pd.read_csv(ROOT/"reports/exp3_capacity_by_year.csv").set_index("year").shadow_k2
    output=OUT/"run_level_accounting.csv"
    existing=pd.read_csv(output) if output.exists() else pd.DataFrame()
    done=set(existing.year.astype(int)) if len(existing) else set()
    pending_years=[year for year in a.years if year not in done]
    df=existing.copy()
    with mp.Pool(4,initializer=_init_worker,initargs=(str(ROOT/"data/derived/m2_oof_predictions.parquet"),
                  ["LMO_10Ah","NMC_21Ah","LFP_35Ah","LMO_25Ah","LMO_26Ah"])) as pool:
        for year in pending_years:
            jobs=[(year,policy,rep,float(lambdas.loc[year])) for rep in range(30) for policy in ("P0","P4")]
            year_df=pd.DataFrame(pool.map(_run_job,jobs,chunksize=1))
            df=pd.concat([df,year_df],ignore_index=True).sort_values(["year","rep","policy"])
            df.to_csv(output,index=False)
            print(f"completed and checkpointed {year}",flush=True)
    (OUT/"metadata").mkdir(exist_ok=True)
    (OUT/"metadata"/"run_manifest.json").write_text(json.dumps({"years":sorted(df.year.astype(int).unique().tolist()),"policies":["P0","P4"],"reps":30,
      "seed":42,"stream":"MIXED5","days":365,"warmup":30,"chambers":2,"oee":0.667,
      "fees_usd":TEST_FEES,"source":"Issue 13 input/config; M7 logic copied to observer subclass without RNG calls",
      "terminal_inventory_sensitivity":"Conservative RC route value by saved pack attributes; excluded from official metric"},indent=2),encoding="utf-8")

if __name__=="__main__": main()
