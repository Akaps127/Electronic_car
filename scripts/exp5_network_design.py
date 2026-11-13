"""Experiment 5: national network design (C1, two-stage stochastic MILP by SAA), 2027-2033.

Stages
  pool   : network pack pool (BMS share 50 %, module columns) -> data/derived/twin_pools/net_base.npz
  nstab  : SAA stability for 2030 base: N = 50 / 100 / 200, each design evaluated out of sample on 300 new scenarios
  plan   : year by year 2027 -> 2033 (equipment never removed), demand low / base / high, N = 100
           also the current network (no additions, nearest center) evaluated on the same scenarios
Run: uv run python scripts/exp5_network_design.py pool nstab plan
"""
from __future__ import annotations

import json
import multiprocessing as mp
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

from battery_triage.m10_network import saa

POOL = Path("data/derived/twin_pools/net_base.npz")
YEARS = list(range(2027, 2034))


def _chunk(seed):
    from battery_triage.m9_twin.pool import build_pool
    oof = pd.read_parquet("data/derived/m2_oof_predictions.parquet")
    return build_pool(oof, n=1000, seed=200 + seed, p_bms=0.5, K=600)


def stage_pool():
    from battery_triage.m9_twin.pool import save_pool
    if POOL.exists():
        print("cached", POOL); return
    t0 = time.time()
    with mp.Pool(8) as p:
        parts = p.map(_chunk, range(8))
    out = {k: np.concatenate([q[k] for q in parts]) for k in parts[0] if k != "eco"}
    out["eco"] = parts[0]["eco"]
    save_pool(out, str(POOL))
    print(f"pool {len(out['soh'])} packs {time.time() - t0:.0f}s")


def classes():
    from battery_triage.m9_twin.pool import load_pool
    return saa.pack_classes(load_pool(str(POOL)))


def stage_nstab():
    cls = classes()
    test = saa.make_instance(2030, cls, N=300, seed=999)
    rows = []
    for N in [50, 100, 200]:
        for rep in range(3):
            inst = saa.make_instance(2030, cls, N=N, seed=rep)
            d = saa.solve(inst, duals=False)
            oos = saa.evaluate(test, d.add, d.a, duals=False)["value"]
            rows.append(dict(N=N, rep=rep, in_sample=d.obj, out_of_sample=oos, sec=d.sec, gap=d.gap,
                             add_F=d.add[:, 0].sum(), add_R=d.add[:, 1].sum(), add_B=d.add[:, 2].sum(),
                             design=json.dumps(d.add.astype(int).tolist())))
            print(rows[-1], flush=True)
    pd.DataFrame(rows).to_csv("reports/exp5_saa_stability.csv", index=False)


PLAN_CASES = {"low": dict(case="low"), "base": dict(case="base"), "high": dict(case="high"),
              "base_other2": dict(case="base", keco_other_F=2)}     # sensitivity: 3 KECO centers keep 2 chambers


def _plan_case(name, N=50):
    """N = 50: the stability stage shows N = 50 / 100 / 200 designs within 0.1 % out of sample."""
    cls = classes()
    kw = PLAN_CASES[name]
    rows, cen = [], []
    for case in [name]:
        base = None
        for y in YEARS:
            inst = saa.make_instance(y, cls, N=N, seed=y, base=base, **kw)
            d = saa.solve(inst, time_limit=600)
            cur = saa.evaluate(inst, np.zeros_like(d.add), saa.nearest_assignment(inst))
            tab = saa.design_table(inst, d)
            tab.insert(0, "year", y); tab.insert(0, "case", case)
            cur_lam = cur["lam"]
            tab["lam_F_current"], tab["lam_M_current"] = cur_lam[:, 0], cur_lam[:, 1]
            cen.append(tab.reset_index(names="center"))
            rows.append(dict(case=case, year=y, arrivals=d.parts["arrivals"], value=d.obj, equip=d.parts["equip"],
                             transport=d.parts["transport"], gain=d.parts["gain"], hold=d.parts["hold"],
                             value_current=cur["value"], transport_current=cur["transport"], gain_current=cur["gain"],
                             tests_current=float(cur["tests_F"].sum()), tests_F=float(d.parts["tests_F"].sum()),
                             tests_M=float(d.parts["tests_M"].sum()), sec=d.sec, gap=d.gap,
                             moved=int((d.a != saa.nearest_assignment(inst)).any(axis=1).sum())))
            print(case, y, {k: round(v, 1) if isinstance(v, float) else v for k, v in rows[-1].items()}, flush=True)
            base = inst.base + d.add                                         # equipment is kept
    return pd.DataFrame(rows), pd.concat(cen)


def stage_plan():
    with mp.Pool(len(PLAN_CASES)) as p:
        out = p.map(_plan_case, list(PLAN_CASES))
    pd.concat([a for a, _ in out]).to_csv("reports/exp5_plan.csv", index=False)
    pd.concat([b for _, b in out]).to_csv("reports/exp5_centers.csv", index=False)


def _current_case(name, N=50):
    """Current network (no additions, nearest center) on the same scenarios, and the full yearly cost of the design
    (every unit added since 2027, annualized). Replaces the *_current columns of stage plan (D-15)."""
    from battery_triage.m10_network import network as net
    cls = classes()
    kw = PLAN_CASES[name]
    cen = pd.read_csv("reports/exp5_centers.csv")
    out_p, out_c = [], []
    for y in YEARS:
        inst = saa.make_instance(y, cls, N=N, seed=y, **kw)                      # base = current equipment
        cur = saa.evaluate(inst, np.zeros((len(inst.centers), 3)), saa.nearest_assignment(inst))
        c = cen[(cen.case == name) & (cen.year == y)].set_index("center").loc[inst.centers]
        tot = c[["pack_ch", "racks", "workers"]].to_numpy(float)
        added = tot - inst.base
        out_p.append(dict(case=name, year=y, value_current=cur["value"], transport_current=cur["transport"],
                          gain_current=cur["gain"], tests_current=float(cur["tests_F"].sum()),
                          equip_total=float((added * inst.cost[None, :]).sum()),
                          added_F=added[:, 0].sum(), added_R=added[:, 1].sum(), added_B=added[:, 2].sum()))
        for j, cid in enumerate(inst.centers):
            out_c.append(dict(case=name, year=y, center=cid, lam_F_current=cur["lam"][j, 0], lam_M_current=cur["lam"][j, 1]))
    return pd.DataFrame(out_p), pd.DataFrame(out_c)


def stage_current():
    with mp.Pool(len(PLAN_CASES)) as p:
        out = p.map(_current_case, list(PLAN_CASES))
    plan = pd.read_csv("reports/exp5_plan.csv").drop(columns=["value_current", "transport_current", "gain_current",
                                                              "tests_current"], errors="ignore")
    plan = plan.merge(pd.concat([a for a, _ in out]), on=["case", "year"])
    # yearly net of the design with every added unit paid for (stage plan's value pays only that year's additions)
    plan["value_design_net"] = plan["value"] + plan["equip"] - plan["equip_total"]
    plan.to_csv("reports/exp5_plan.csv", index=False)
    cen = pd.read_csv("reports/exp5_centers.csv").drop(columns=["lam_F_current", "lam_M_current"], errors="ignore")
    cen.merge(pd.concat([b for _, b in out]), on=["case", "year", "center"]).to_csv("reports/exp5_centers.csv", index=False)
    print(plan[["case", "year", "arrivals", "value_design_net", "value_current", "equip_total", "added_R", "added_B",
                "added_F", "moved"]].round(0).to_string())


if __name__ == "__main__":
    for s in sys.argv[1:] or ["pool", "nstab", "plan", "current"]:
        t = time.time()
        {"pool": stage_pool, "nstab": stage_nstab, "plan": stage_plan, "current": stage_current}[s]()
        print(f"== {s} {time.time() - t:.0f}s", flush=True)
