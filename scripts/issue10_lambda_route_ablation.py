"""Isolate the R2 routing-price effect while keeping P4's inspection λ fixed."""
from __future__ import annotations
import datetime as dt
import json
import multiprocessing as mp
from pathlib import Path
import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "issue10"
POOL = ROOT / "data" / "derived" / "twin_pools" / "net_base.npz"
YEAR, SEED, REPS = 2033, 811, 30
DAYS = (dt.date(YEAR+1,1,1)-dt.date(YEAR,1,1)).days
_POOL = None
_INPUT = None


def c1_input():
    from battery_triage.m10_network import network as net
    centers = pd.read_csv(ROOT/"reports"/"exp5_centers.csv")
    plan = pd.read_csv(ROOT/"reports"/"exp5_plan.csv").set_index(["case","year"])
    rows = centers[(centers.case=="base")&(centers.year==YEAR)].set_index("center")
    equipment = {YEAR:{cid:(int(r.pack_ch),int(r.racks),int(r.workers)) for cid,r in rows.iterrows()}}
    lam = {YEAR:{cid:(float(r.lam_F),float(r.lam_M)) for cid,r in rows.iterrows()}}
    cost=float(plan.loc[("base",YEAR),"equip_total"])
    return equipment,lam,cost,list(rows.index)


def run(rep):
    global _POOL,_INPUT
    from battery_triage.m9_twin.network_twin import NetConfig,NetTwin,summarize
    from battery_triage.m9_twin.pool import load_pool
    if _POOL is None: _POOL=load_pool(str(POOL))
    if _INPUT is None: _INPUT=c1_input()
    equip,lam,equip_cost,center_ids=_INPUT
    # Remove λ from routing scores only; inspection decisions still receive
    # the unchanged 2033 C1 λ through cfg.lam.
    route_lam={YEAR:{cid:(0.0,0.0) for cid in center_ids}}
    cfg=NetConfig(policy="P4",routing="R2",case="base",start=f"{YEAR}-01-01",days=DAYS,
        equip=equip,lam=lam,route_lam=route_lam)
    tw=NetTwin(cfg,_POOL,seed=SEED,rep=rep).run()
    total,yearly=summarize(tw)
    eqday=equip_cost/365.0
    y=yearly[0]
    total.update(rep=rep,seed=SEED,year=YEAR,variant="R2_route_lambda_zero_P4_lambda_C1",
        net_terminal_after_equip=total["net_terminal_per_day"]-eqday,
        net_after_equip=total["net_per_day"]-eqday,equip_per_day=eqday,
        arrivals=total["arrivals"],days_to_label=total["days_to_label"],
        unlabelled_end=total["unlabelled_end"],refused=total["refused"],
        transport_per_pack=y["transport_per_pack"],util_F=y["util_F"],util_R=y["util_R"])
    centers=[]
    for j,c in enumerate(tw.C):
        rec=[r for r in tw.rec if r[0]==j]
        u=[u for u in tw.unlab.values() if u[0]==j]
        centers.append(dict(rep=rep,year=YEAR,center=c.id,arrivals=len(rec)+len(u),labelled=len(rec),
            full_tests=sum(r[5]=="F" for r in rec),module_tests=sum(r[5]=="M" for r in rec),
            unlabelled_end=len(u),transport=sum(r[8] for r in rec)+sum(x[2] for x in u),
            storage_max=int(max((x[j+1] for x in tw.daily),default=0))))
    return total,centers


def main():
    reps_path=OUT/"lambda_route_zero_replications.csv"
    centers_path=OUT/"lambda_route_zero_centers.csv"
    paired_path=OUT/"lambda_route_zero_paired.csv"
    if any(p.exists() for p in [reps_path,centers_path,paired_path]):
        raise FileExistsError("Refusing to overwrite Issue 10 routing-λ outputs")
    with mp.Pool(4) as pool:
        out=list(pool.imap_unordered(run,range(REPS)))
    added=pd.DataFrame([x[0] for x in out]).sort_values("rep")
    center=pd.DataFrame([c for x in out for c in x[1]]).sort_values(["rep","center"])
    baseline=pd.read_csv(ROOT/"reports"/"issue11_r2"/"stress_replications.csv")
    baseline=baseline[(baseline.family=="C")&(baseline.year==YEAR)&(baseline.share_case=="base")&
        (baseline.routing=="R2")&(baseline.lambda_mode=="year_price")].sort_values("rep")
    metrics=["net_terminal_after_equip","days_to_label","transport_per_pack","unlabelled_end","arrivals"]
    pair=added.merge(baseline[["rep"]+metrics],on="rep",suffixes=("_route_lambda_zero","_both_lambda_c1"))
    rows=[]
    for metric in metrics:
        d=pair[f"{metric}_route_lambda_zero"]-pair[f"{metric}_both_lambda_c1"]
        m=float(d.mean()); h=float(stats.t.ppf(.975,len(d)-1)*stats.sem(d))
        rows.append(dict(metric=metric,comparison="routing lambda 0, inspection lambda C1 minus both C1",
            mean=m,ci95_low=m-h,ci95_high=m+h,zero_route_lambda_higher=int((d>0).sum()),paired_reps=len(d)))
    added.to_csv(reps_path,index=False); center.to_csv(centers_path,index=False)
    pd.DataFrame(rows).to_csv(paired_path,index=False)
    manifest={"year":YEAR,"days":DAYS,"seed":SEED,"reps":REPS,
        "baseline":"reports/issue11_r2/stress_replications.csv family C, year=2033, base, R2, year_price",
        "baseline_lambda":"C1 λ used both by R2 routing and P4 inspection",
        "candidate_lambda":"route_lam=0 in R2 routing only; cfg.lam retains 2033 C1 λ for P4 inspection",
        "equipment":"C1 base plan, 2033 fixed","storage":"unlimited",
        "git_head":"60e5779895f5a79d192625cff17a7bbcbffaf659"}
    (OUT/"lambda_route_zero_manifest.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")


if __name__=="__main__":
    main()
