"""Issue 10 paired accounting decomposition and finite-storage rerun.

Runs only in the isolated issue10-analysis snapshot. Existing exp7/issue06/11
artifacts are read-only; all new outputs are written under reports/issue10/.
"""
from __future__ import annotations

import datetime as dt
import json
import multiprocessing as mp
import time
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "issue10"
POOL_PATH = ROOT / "data" / "derived" / "twin_pools" / "net_base.npz"
YEARS = list(range(2027, 2034))
DAYS = (dt.date(2034, 1, 1) - dt.date(2027, 1, 1)).days
SEED = 71
REPS = 30
STORAGE = {"KECO_SH": 1253, "KECO_HS": 1253, "KECO_JE": 1253,
           "KECO_DS": 1252, "POHANG": 3000}
_POOL = None
_INPUTS = None


def interval(values):
    x = np.asarray(values, dtype=float)
    m = float(x.mean())
    h = float(stats.t.ppf(.975, len(x)-1) * stats.sem(x)) if len(x) > 1 else float("nan")
    return m, m-h, m+h


def inputs():
    from battery_triage.m10_network import network as net
    centers = pd.read_csv(ROOT / "reports" / "exp5_centers.csv")
    plan = pd.read_csv(ROOT / "reports" / "exp5_plan.csv").set_index(["case", "year"])
    equipment, assignment, lam, costs = {}, {}, {}, {}
    for year in YEARS:
        rows = centers[(centers.case == "base") & (centers.year == year)].set_index("center")
        equipment[year] = {cid: (int(r.pack_ch), int(r.racks), int(r.workers)) for cid, r in rows.iterrows()}
        lam[year] = {cid: (float(r.lam_F), float(r.lam_M)) for cid, r in rows.iterrows()}
        a = np.zeros((len(net.SIDO), len(rows)))
        for j, (_, row) in enumerate(rows.iterrows()):
            for sido in str(row.sido).split(", "):
                if sido in net.SIDO:
                    a[net.SIDO.index(sido), j] = 1
        assignment[year] = a
        costs[year] = float(plan.loc[("base", year), "equip_total"])
    return equipment, assignment, lam, costs


def run_one(job):
    global _POOL, _INPUTS
    from battery_triage.m9_twin.network_twin import NetConfig, NetTwin, summarize, C_BMS, C_QUICK, C_FULL, C_MOD
    from battery_triage.m9_twin.pool import load_pool
    if _POOL is None:
        _POOL = load_pool(str(POOL_PATH))
    if _INPUTS is None:
        _INPUTS = inputs()
    scenario, routing, rep = job
    equipment, assignment, lam, yearly_costs = _INPUTS

    class InstrumentedTwin(NetTwin):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.route_counts = defaultdict(int)
            self.account_sums = defaultdict(lambda: defaultdict(float))
            self.refused_sums = defaultdict(lambda: defaultdict(float))

        def route(self, s, i, t):
            j = super().route(s, i, t)
            self.route_counts[(self.year(t), self.ids[j], self.sido[s])] += 1
            return j

        def arrive(self, c, i, s, trans, initial=False):
            if not initial and c.occ >= c.storage:
                k = (self.year(self.env.now), c.id, self.sido[s])
                self.refused_sums[k]["refused"] += 1
                self.refused_sums[k]["transport_cost"] += float(trans)
            super().arrive(c, i, s, trans, initial)

        def label(self, pid, i, how, value, cost, t_lab, over=False):
            cidx, t_arr, trans, s, pack_i = self.unlab[pid]
            first = (C_BMS if self.P["has_bms"][i] else C_QUICK) if self.cfg.tier1 else 0.0
            assay = float(cost - first)
            super().label(pid, i, how, value, cost, t_lab, over)
            rec = self.rec[-1]
            key = (self.ids[cidx], self.sido[s], self.year(t_arr), self.year(t_lab), how)
            sums = self.account_sums[key]
            sums["packs"] += 1; sums["sale_value"] += float(value)
            sums["first_tier_cost"] += float(first)
            sums["full_test_cost"] += float(assay if how == "F" else 0)
            sums["module_test_cost"] += float(assay if how == "M" else 0)
            sums["total_test_cost"] += float(cost); sums["transport_cost"] += float(trans)
            sums["days_to_label_sum"] += float((t_lab-t_arr)/24)

    cfg = NetConfig(policy="P4", routing=routing, case="base", start="2027-01-01", days=DAYS,
                    equip=equipment, assign=assignment, lam=lam,
                    storage=STORAGE if scenario == "S1_current" else None)
    start = time.time()
    tw = InstrumentedTwin(cfg, _POOL, seed=SEED, rep=rep).run()
    total, yearly = summarize(tw)
    # Exact aggregate accounting terms from summarize(), with terminal inventory
    # shown as a separate value added only for the reported terminal-inclusive net.
    T = cfg.days * 24.0
    terminal = sum(float(tw.P[f"v{int(tw.P['route1'][u[4]])}"][u[4]]) for u in tw.unlab.values())
    outside_n = len(tw.refused)
    account_rows = list(tw.account_sums.values())
    terms = {
        "sale_value": float(sum(r[6] for r in tw.rec)),
        "outside_realized_value": float(sum(r[2] + cfg.c_out for r in tw.refused)),
        "first_tier_cost": float(sum(r["first_tier_cost"] for r in account_rows)),
        "full_test_cost": float(sum(r["full_test_cost"] for r in account_rows)),
        "module_test_cost": float(sum(r["module_test_cost"] for r in account_rows)),
        "outside_cost": float(outside_n * cfg.c_out),
        "holding_cost": 0.0,
        "transport_cost": float(sum(r[8] for r in tw.rec) + sum(u[2] for u in tw.unlab.values()) + sum(r[3] for r in tw.refused)),
        "terminal_inventory_value": float(terminal),
    }
    # Recompute holding using the model's exact year-sliced convention, which
    # covers all accepted, unfinished and refused arrivals without double count.
    h = cfg.hold_day / 24.0
    hold = 0.0
    for rec in tw.rec:
        hold += h * max(0.0, min(rec[4], T) - rec[2])
    for u in tw.unlab.values():
        hold += h * max(0.0, T - u[1])
    # Refused packs never enter storage and incur no holding cost.
    terms["holding_cost"] = float(hold)
    eq_day = float(np.mean([yearly_costs[y] for y in YEARS]) / 365.0)
    rebuilt = (terms["sale_value"] + terms["outside_realized_value"] + terms["terminal_inventory_value"]
        - terms["first_tier_cost"] - terms["full_test_cost"] - terms["module_test_cost"]
        - terms["outside_cost"] - terms["holding_cost"] - terms["transport_cost"] - eq_day * cfg.days)
    actual = total["net_terminal_per_day"] * cfg.days - eq_day * cfg.days
    terms["equip_cost"] = eq_day * cfg.days
    terms["ledger_residual"] = rebuilt - actual
    total.update(scenario=scenario, rep=rep, seed=SEED, equip_per_day=eq_day,
        net_terminal_after_equip=total["net_terminal_per_day"] - eq_day,
        accounting_rebuilt_per_day=rebuilt/cfg.days, accounting_residual_per_day=terms["ledger_residual"]/cfg.days,
        outsourced_cost=outside_n * cfg.c_out,
        outsourced_transport=float(sum(r[3] for r in tw.refused)),
        wall_seconds=time.time()-start)
    term_rows = [{"scenario": scenario, "routing": routing, "rep": rep, "seed": SEED,
                  "term": k, "amount_total": v, "amount_per_day": v/cfg.days} for k,v in terms.items()]
    for row in yearly:
        row.update(scenario=scenario, routing=routing, rep=rep)
    route_rows = [{"year": k[0], "center": k[1], "sido": k[2], "routed": v}
                  for k, v in tw.route_counts.items()]
    logs = []
    for k, v in tw.account_sums.items():
        logs.append(dict(zip(["center", "sido", "year_arrival", "year_label", "how"], k),
            **{n: float(x) for n, x in v.items()},
            days_to_label=float(v["days_to_label_sum"]/v["packs"])))
    rejected = [dict(zip(["year", "center", "sido"], k), **{n: float(x) for n,x in v.items()})
                for k,v in tw.refused_sums.items()]
    route_rows = [dict(scenario=scenario, routing=routing, rep=rep, **r) for r in route_rows]
    logs = [dict(scenario=scenario, routing=routing, rep=rep, **r) for r in logs]
    rejected = [dict(scenario=scenario, routing=routing, rep=rep, **r) for r in rejected]
    # Release per-pack instrumentation before the next simulation is sent to the parent.
    tw.route_counts.clear(); tw.account_sums.clear(); tw.refused_sums.clear()
    return total, term_rows, yearly, route_rows, logs, rejected


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    checkpoint_dir = OUT / "checkpoints"
    checkpoint_dir.mkdir(exist_ok=True)
    outputs = ["replications.csv", "accounting_terms.csv", "yearly.csv", "routed_flows.csv",
               "labelled_center_year.csv", "refused_center_year.csv", "summary.csv", "paired.csv", "run_manifest.json"]
    existing = [p for p in outputs if (OUT/p).exists()]
    if existing:
        raise FileExistsError(f"Refusing to overwrite: {existing}")
    # S1 P4+R2 already exists in the Issue 06 output with identical seed,
    # rep IDs, C1 equipment, assignment, λ, inflow, and storage. Reuse it.
    all_jobs = [("S0_unlimited", rt, rep) for rt in ["R0", "R2"] for rep in range(REPS)]
    all_jobs += [("S1_current", "R0", rep) for rep in range(REPS)]
    jobs = [j for j in all_jobs if not (checkpoint_dir / f"{j[0]}_{j[1]}_{j[2]:02d}.json").exists()]
    start = time.time(); results = []
    if jobs:
        with mp.Pool(6) as pool:
            for i, result in enumerate(pool.imap_unordered(run_one, jobs), 1):
                results.append(result)
                head = result[0]
                checkpoint = checkpoint_dir / f"{head['scenario']}_{head['routing']}_{head['rep']:02d}.json"
                checkpoint.write_text(json.dumps(result, allow_nan=True), encoding="utf-8")
                if i % 2 == 0 or i == len(jobs):
                    print(f"Completed {i}/{len(jobs)} remaining runs; elapsed {time.time()-start:.1f}s", flush=True)
    results = [json.loads((checkpoint_dir / f"{sc}_{rt}_{rep:02d}.json").read_text(encoding="utf-8"))
               for sc, rt, rep in all_jobs]
    totals=[]; terms=[]; yearly=[]; routes=[]; logs=[]; refused=[]
    for result in results:
        a,b,c,d,e,f=result; totals.append(a); terms+=b; yearly+=c; routes+=d; logs+=e; refused+=f
    pd.DataFrame(totals).to_csv(OUT/"replications.csv", index=False)
    pd.DataFrame(terms).to_csv(OUT/"accounting_terms.csv", index=False)
    pd.DataFrame(yearly).to_csv(OUT/"yearly.csv", index=False)
    pd.DataFrame(routes).to_csv(OUT/"routed_flows.csv", index=False)
    pd.DataFrame(logs).to_csv(OUT/"labelled_center_year.csv", index=False)
    pd.DataFrame(refused).to_csv(OUT/"refused_center_year.csv", index=False)
    df=pd.DataFrame(totals)
    paired=[]; summaries=[]
    for scenario,g in df.groupby("scenario"):
        if {"R0", "R2"}.issubset(set(g.routing)):
            p=g.pivot(index="rep",columns="routing",values="net_terminal_after_equip")
            diff=p.R2-p.R0; mean,lo,hi=interval(diff)
            paired.append(dict(scenario=scenario,metric="net_terminal_after_equip",R2_minus_R0=mean,ci95_low=lo,ci95_high=hi,wins=int((diff>0).sum()),paired_reps=len(diff)))
        for metric in ["net_terminal_after_equip","days_to_label","refused","unlabelled_end","accounting_residual_per_day"]:
            q=g.groupby("routing")[metric].agg(["mean","std"]).reset_index()
            for row in q.to_dict("records"):
                summaries.append(dict(scenario=scenario,metric=metric,**row))
    pd.DataFrame(paired).to_csv(OUT/"paired.csv",index=False)
    pd.DataFrame(summaries).to_csv(OUT/"summary.csv",index=False)
    manifest={"seed":SEED,"reps":REPS,"days":DAYS,"cases":["C1+P4+R0","C1+P4+R2"],
        "scenarios":["S0_unlimited","S1_current"],"storage":STORAGE,"workers":6,
        "reused_exact_issue06_arm":"S1_current P4+R2 seed 71 rep 0-29 from reports/issue06_storage/replications.csv and center_yearly.csv",
        "git_head":"60e5779895f5a79d192625cff17a7bbcbffaf659",
        "source_snapshot":"working tree copied to separate issue10-analysis workspace",
        "artifacts_readonly":["reports/exp7_main.csv","reports/exp5_plan.csv","reports/exp5_centers.csv","reports/issue06_storage/*","reports/issue11_r2/*"],
        "runtime_seconds":time.time()-start}
    (OUT/"run_manifest.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")


if __name__ == "__main__":
    main()
