"""Exact M7 service-start accounting replay for Supplement 14.

The observer records test selection, queue entry, service admission, completion,
and adjudication. It does not change test order, RNG calls, or service times.
Outputs are written only below reports/accounting_reconciliation/phase2/.
"""
from __future__ import annotations

import datetime as dt
import json
import multiprocessing as mp
import os
import time
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import t

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "accounting_reconciliation" / "phase2"
CHECKPOINTS = OUT / "issue14_exact_checkpoints"
YEARS = list(range(2027, 2034))
POLICIES = ("P0", "P4")
REPS = 30
SEED = 42
DAYS = 365
WARMUP = 30
FEES = {"quick": 3.0, "bms": 18.2, "full": 26.1}
_FACTORY = None


def _init_worker(oof_path: str, datasets: list[str]):
    global _FACTORY
    from battery_triage.m3_inflow.inflow import PackFactory
    _FACTORY = PackFactory(pd.read_parquet(oof_path), datasets)


class ExactAuditCenter:
    """Factory wrapper is defined in _run_one after importing the M7 base."""


def _run_one(job):
    global _FACTORY
    from battery_triage.m3_inflow.inflow import regional_daily_rate
    from battery_triage.m4_voi.voi import Posterior, decide_now, voi, realized_value, best_feasible
    from battery_triage.m7_simulation.sim import CHEM, Center, SimConfig, summarize_run

    year, policy, rep, lam = job
    cfg = SimConfig(policy=policy, year=year, lambda_full=float(lam))

    class CenterWithEvents(Center):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.events = []
            self.pack_inputs = {}
            self.pack_arrival = {}
            self.test_events = {}

        def log_event(self, i, test_type, phase):
            pack = self.pack_inputs.get(i, {})
            self.events.append(dict(year=year, policy=policy, rep=rep, seed=SEED, pack_id=int(i),
                test_type=test_type, phase=phase, time_hours=float(self.env.now),
                time_day=float(self.env.now/24.0), arrival_time_hours=float(self.pack_arrival.get(i, self.env.now)),
                post_warmup=bool(self.pack_arrival.get(i, self.env.now) >= WARMUP*24.0),
                dataset=str(pack.get("dataset", "")), has_bms=bool(pack.get("has_bms", False))))

        def arrivals(self):
            rate = self.cfg.rate_per_day or regional_daily_rate(self.cfg.year, self.cfg.region_share)
            i = 0
            while True:
                yield self.env.timeout(self.rng_arr.exponential(24.0 / rate))
                pack = self.f.draw(self.rng_pack)
                self.pack_inputs[i] = pack
                self.pack_arrival[i] = float(self.env.now)
                self.test_events[i] = {"quick": 0, "bms": 0, "full": 0}
                self.arr_times.append(self.env.now)
                svc_rng = np.random.default_rng([self.seed, self.rep, 3, i])
                self.env.process(self.pack_flow(i, pack, svc_rng))
                i += 1

        def _test_service(self, i, test_type, resource, mean_hours, rng):
            self.log_event(i, test_type, "selected")
            self.log_event(i, test_type, "queue_entry")
            with resource.request() as req:
                yield req
                self.log_event(i, test_type, "service_start")
                yield self.env.timeout(self._svc(mean_hours, rng))
                self.test_events[i][test_type] += 1
                self.log_event(i, test_type, "completion")

        def full_test_for(self, i, rng):
            yield from self._test_service(i, "full", self.chamber, self.cfg.t_full / self.cfg.oee, rng)

        def bms_test_for(self, i, rng):
            yield from self._test_service(i, "bms", self.bms, self.cfg.t_bms, rng)

        def quick_test_for(self, i, rng):
            yield from self._test_service(i, "quick", self.quick, self.cfg.t_quick, rng)

        def pack_flow(self, i, p, rng):
            cfg, eco = self.cfg, self.eco
            chem = CHEM[p["dataset"]]
            t_arr = self.env.now
            self._occ_change(+1)
            cost, used = 0.0, []
            pol = cfg.policy
            if pol == "UB":
                v = eco.route_values(chem); g = int(eco.grade(np.array([p["soh"]]))[0])
                route = int(np.argmax(np.where(np.arange(3) <= g, v, -np.inf)))
            elif pol == "P0_2023":
                yield from self.full_test_for(i, rng); cost += eco.c_full; used.append("full")
                route = self._label_exact(chem, p["soh"])
            elif pol in ("P0", "P0_2025"):
                if p["has_bms"]:
                    yield from self.bms_test_for(i, rng); cost += eco.c_bms; used.append("bms")
                    route = self._label_point(chem, p["bms"])
                elif pol == "P0_2025":
                    return
                else:
                    yield from self.full_test_for(i, rng); cost += eco.c_full; used.append("full")
                    route = self._label_exact(chem, p["soh"])
            else:
                yield from self.quick_test_for(i, rng); cost += eco.c_quick; used.append("quick")
                post = Posterior(p["q"], rng, K=cfg.K)
                if pol == "P1":
                    if p["has_bms"]:
                        yield from self.bms_test_for(i, rng); cost += eco.c_bms; used.append("bms")
                        route = self._label_point(chem, p["bms"])
                    else:
                        route = self._label_point(chem, float(np.median(post.s)))
                elif pol == "P2":
                    if p["has_bms"]:
                        yield from self.bms_test_for(i, rng); cost += eco.c_bms; used.append("bms")
                        post.update_bms(p["bms"], eco.sigma_bms)
                    s = post.resample(rng); lo, hi = np.quantile(s, [0.05, 0.95])
                    if any(lo < th < hi for th in (eco.theta_ru, eco.theta_rm)):
                        yield from self.full_test_for(i, rng); cost += eco.c_full; used.append("full")
                        route = self._label_exact(chem, p["soh"])
                    else:
                        route = self._label_point(chem, float(np.median(s)))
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
                        if p["has_bms"] and not bms_done:
                            opts["bms"] = g["bms"] - eco.c_bms
                        a = max(opts, key=opts.get)
                        if opts[a] <= 0:
                            route, _ = decide_now(eco, chem, post, cfg.beta); break
                        if a == "bms":
                            yield from self.bms_test_for(i, rng); cost += eco.c_bms; used.append("bms")
                            post.update_bms(p["bms"], eco.sigma_bms); bms_done = True; continue
                        yield from self.full_test_for(i, rng); cost += eco.c_full; used.append("full")
                        route = self._label_exact(chem, p["soh"]); break
                else:
                    raise ValueError(pol)
            self.log_event(i, "", "adjudication")
            self._finish(i, p, chem, route, cost, used, t_arr)

    center = CenterWithEvents(cfg, _FACTORY, seed=SEED, rep=rep).run()
    summary = summarize_run(center)
    end_h = cfg.days * 24.0
    warm_h = cfg.warmup * 24.0
    all_records = {int(r["i"]): r for r in center.records}
    postwarm_ids = {i for i, ta in enumerate(center.arr_times) if ta >= warm_h}
    unfinished = postwarm_ids - set(all_records)
    events = pd.DataFrame(center.events)
    if len(events):
        events = events[events.post_warmup].copy()
    completed_fees = {i: 0.0 for i in postwarm_ids}
    started_fees = {i: 0.0 for i in postwarm_ids}
    started_counts = {k: 0 for k in FEES}
    completed_counts = {k: 0 for k in FEES}
    incomplete_counts = {k: 0 for k in FEES}
    completion_pairs = set()
    start_rows = []
    for row in events.itertuples(index=False):
        if row.phase == "service_start":
            started_fees[row.pack_id] += FEES[row.test_type]
            started_counts[row.test_type] += 1
            start_rows.append((int(row.pack_id), row.test_type))
        elif row.phase == "completion":
            completed_fees[row.pack_id] += FEES[row.test_type]
            completed_counts[row.test_type] += 1
            completion_pairs.add((int(row.pack_id), row.test_type))
    incomplete_started_pairs = [pair for pair in start_rows if pair not in completion_pairs]
    for _, test_type in incomplete_started_pairs:
        incomplete_counts[test_type] += 1
    unfinished_completed = sum(completed_fees[i] for i in unfinished)
    unfinished_started_unfinished = sum(max(0.0, started_fees[i] - completed_fees[i]) for i in unfinished)
    extra_total = unfinished_completed + unfinished_started_unfinished
    day_count = cfg.days - cfg.warmup
    cost = dict(year=year, policy=policy, rep=rep, seed=SEED, days=day_count,
        official_net_per_day=float(summary["net_per_day"]), completed_test_cost_on_unfinished=unfinished_completed,
        actually_started_uncompleted_test_cost=unfinished_started_unfinished,
        exact_additional_inspection_cost=extra_total, corrected_net_per_day=float(summary["net_per_day"]-extra_total/day_count),
        unfinished_postwarm_packs=len(unfinished), postwarm_arrivals=len(postwarm_ids),
        selected_tests=int((events.phase=="selected").sum()), queued_tests=int((events.phase=="queue_entry").sum()),
        service_starts=int((events.phase=="service_start").sum()), service_completions=int((events.phase=="completion").sum()),
        adjudications=int((events.phase=="adjudication").sum()),
        quick_started=started_counts["quick"], bms_started=started_counts["bms"], full_started=started_counts["full"],
        quick_completed=completed_counts["quick"], bms_completed=completed_counts["bms"], full_completed=completed_counts["full"],
        quick_incomplete=incomplete_counts["quick"], bms_incomplete=incomplete_counts["bms"], full_incomplete=incomplete_counts["full"],
        event_fee_reconciliation_error=extra_total - unfinished_started_unfinished - unfinished_completed)
    return cost, events


def _task(job):
    year, policy, rep, lam = job
    cp = CHECKPOINTS / f"{year}_{policy}_{rep:02d}"
    cost_path, event_path = cp.with_suffix(".json"), cp.with_suffix(".events.csv")
    if cost_path.exists() and event_path.exists():
        return json.loads(cost_path.read_text(encoding="utf-8")), None
    start = time.time()
    cost, events = _run_one(job)
    cost["wall_seconds"] = time.time() - start
    tmp = event_path.with_suffix(event_path.suffix + ".tmp")
    events.to_csv(tmp, index=False)
    os.replace(tmp, event_path)
    cost_path.write_text(json.dumps(cost), encoding="utf-8")
    return cost, str(event_path)


def main():
    OUT.mkdir(parents=True, exist_ok=True); CHECKPOINTS.mkdir(parents=True, exist_ok=True)
    lambdas = pd.read_csv(ROOT / "reports" / "exp3_capacity_by_year.csv").set_index("year").shadow_k2
    oof_path = str(ROOT / "data" / "derived" / "m2_oof_predictions.parquet")
    datasets = ["LMO_10Ah", "NMC_21Ah", "LFP_35Ah", "LMO_25Ah", "LMO_26Ah"]
    jobs = [(year, policy, rep, float(lambdas.loc[year])) for year in YEARS for policy in POLICIES for rep in range(REPS)]
    start = time.time()
    with mp.Pool(4, initializer=_init_worker, initargs=(oof_path, datasets)) as pool:
        results = []
        for n, result in enumerate(pool.imap_unordered(_task, jobs), 1):
            results.append(result[0])
            if n % 10 == 0 or n == len(jobs):
                print(f"Issue 14 exact replay: {n}/{len(jobs)} in {time.time()-start:.1f}s", flush=True)
    df = pd.DataFrame(results).sort_values(["year", "policy", "rep"])
    df.to_csv(OUT / "issue14_exact_incomplete_inspection_cost.csv", index=False)
    event_files = sorted(CHECKPOINTS.glob("*.events.csv"))
    combined = OUT / "issue14_service_events.csv"
    first = True
    for p in event_files:
        for chunk in pd.read_csv(p, chunksize=250000):
            chunk.to_csv(combined, mode="w" if first else "a", header=first, index=False)
            first = False
    paired=[]
    for year,g in df.groupby("year"):
        p=g.pivot(index="rep",columns="policy",values="corrected_net_per_day")
        delta=p.P4-p.P0; h=t.ppf(.975,len(delta)-1)*delta.std(ddof=1)/np.sqrt(len(delta))
        paired.append(dict(year=year,reps=len(delta),seed=SEED,mean_P4_minus_P0=delta.mean(),ci95_low=delta.mean()-h,
                           ci95_high=delta.mean()+h,wins=int((delta>0).sum()),
                           exact_pending_cost_P0_mean=g[g.policy=='P0'].exact_additional_inspection_cost.mean(),
                           exact_pending_cost_P4_mean=g[g.policy=='P4'].exact_additional_inspection_cost.mean()))
    pd.DataFrame(paired).to_csv(OUT / "issue14_exact_paired_summary.csv", index=False)
    manifest=dict(years=YEARS,policies=POLICIES,reps=REPS,seed=SEED,days=365,warmup_days=WARMUP,
        fees_usd=FEES,source="M7 Center observer replay; same arrival/pack/service streams; no model source edits",
        service_start_definition="resource request granted; time is recorded immediately after yield req",
        output_rows=len(df),event_rows=sum(sum(1 for _ in open(p,encoding='utf-8'))-1 for p in event_files),
        runtime_seconds=time.time()-start,outputs=["issue14_exact_incomplete_inspection_cost.csv","issue14_service_events.csv","issue14_exact_paired_summary.csv"])
    (OUT / "issue14_exact_manifest.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")


if __name__ == "__main__":
    main()
