"""Experiment 7: the national network for seven years (2027-2033) in the network twin.

Configurations (equipment / rule / routing):
  cur_P0R   current equipment, full test for all (practice until 2023), nearest center (R1)
  cur_P0    current equipment, 2027 rule (BMS reading, else full test), R1           <- current practice
  cur_P4    current equipment, P4 with the current-network shadow price, R1           <- rule only
  cur_P4R2  current equipment, P4, routing R2 (transport + congestion)               <- rule + routing
  des_P0    C1 design, 2027 rule, C1 assignment (R0)                                  <- equipment only
  des_P4    C1 design, P4 with the C1 shadow price, R0                                <- C1 + C3
  des_P4R2  C1 design, P4, R2
  des_UB    C1 design, truth known (upper bound)
  des_MILP  C1 design, C2 rolling-horizon MILP at every window, R0 (10 replications)
Current equipment = what the 2025-26 data say is in use: Seoul metro 2 chambers, other KECO 0, Pohang 75 channels
(G6 V&V-B, decision #51). Net per day of a design pays the yearly cost of every unit added since 2027.
Cases: demand base (all), low / high (main ones), base_other2 (other KECO keep 2 chambers), p_fail 0.10.
Run: uv run python scripts/exp7_network_twin.py [main|milp]
"""
from __future__ import annotations

import datetime as dt
import multiprocessing as mp
import sys
import time
import warnings

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
POOL = "data/derived/twin_pools/net_base.npz"
YEARS = list(range(2027, 2034))
DAYS = (dt.date(2034, 1, 1) - dt.date(2027, 1, 1)).days
_P = {}

CONFIGS = {
    "cur_P0R": ("P0R", "R1", "cur", None), "cur_P0": ("P0", "R1", "cur", None),
    "cur_P4": ("P4", "R1", "cur", "cur"), "cur_P4R2": ("P4", "R2", "cur", "cur"),
    "des_P0": ("P0", "R0", "des", None), "des_P4": ("P4", "R0", "des", "des"),
    "des_P4R2": ("P4", "R2", "des", "des"), "des_UB": ("UB", "R0", "des", None),
    "des_MILP": ("MILP", "R0", "des", None)}


def inputs(case: str):
    """Equipment, assignment, shadow prices per year from experiment 5; equipment cost per year."""
    from battery_triage.m10_network import network as net
    cen = pd.read_csv("reports/exp5_centers.csv")
    plan = pd.read_csv("reports/exp5_plan.csv").set_index(["case", "year"])
    eq, assign, lam_d, lam_c, cost = {}, {}, {}, {}, {}
    for y in YEARS:
        c = cen[(cen.case == case) & (cen.year == y)].set_index("center")
        eq[y] = {cid: (int(r.pack_ch), int(r.racks), int(r.workers)) for cid, r in c.iterrows()}
        lam_d[y] = {cid: (float(r.lam_F), float(r.lam_M)) for cid, r in c.iterrows()}
        lam_c[y] = {cid: (float(r.lam_F_current), float(r.lam_M_current)) for cid, r in c.iterrows()}
        a = np.zeros((len(net.SIDO), len(c)))
        for j, (cid, r) in enumerate(c.iterrows()):
            for s in str(r.sido).split(", "):
                if s in net.SIDO:
                    a[net.SIDO.index(s), j] = 1
        assign[y] = a
        cost[y] = float(plan.loc[(case, y), "equip_total"])
    return eq, assign, lam_d, lam_c, cost


def task(args):
    from battery_triage.m9_twin.pool import load_pool
    from battery_triage.m9_twin.network_twin import NetConfig, NetTwin, summarize
    if "p" not in _P:
        _P["p"] = load_pool(POOL)
    name, case, variant, rep = args
    pol, routing, eq_src, lam_src = CONFIGS[name]
    plan_case = "base_other2" if variant == "other2" else case
    eq, assign, lam_d, lam_c, cost = inputs(plan_case)
    demand = "base" if case == "base_other2" else case
    kw = dict(policy=pol, routing=routing, case=demand, start="2027-01-01", days=DAYS)
    if variant == "pfail10":
        kw["p_fail"] = 0.10
    if eq_src == "des":
        kw.update(equip=eq, assign=assign)
    elif variant == "other2":
        kw["equip"] = {2027: {c: (2, 0, 0) for c in ["KECO_HS", "KECO_JE", "KECO_DS"]}}
    if lam_src:
        kw["lam"] = lam_d if lam_src == "des" else lam_c
    t = time.time()
    tw = NetTwin(NetConfig(**kw), _P["p"], seed=71, rep=rep).run()
    tot, rows = summarize(tw)
    eq_day = np.mean([cost[y] for y in YEARS]) / 365.0 if eq_src == "des" else 0.0
    tot.update(config=name, case=case, variant=variant, equip_per_day=eq_day, net_after_equip=tot["net_per_day"] - eq_day,
               net_term_after_equip=tot["net_terminal_per_day"] - eq_day,
               wall=time.time() - t)
    for r in rows:
        r.update(config=name, case=case, variant=variant, rep=rep,
                 equip_per_day=cost[r["year"]] / 365.0 if eq_src == "des" else 0.0)
    return tot, rows


def jobs_main(reps=30):
    J = []
    for name in ["cur_P0R", "cur_P0", "cur_P4", "cur_P4R2", "des_P0", "des_P4", "des_P4R2", "des_UB"]:
        J += [(name, "base", "", r) for r in range(reps)]
    for case in ["low", "high"]:
        for name in ["cur_P0", "cur_P4R2", "des_P4", "des_P4R2", "des_UB"]:
            J += [(name, case, "", r) for r in range(reps)]
    for name in ["cur_P0", "cur_P4R2", "des_P4R2"]:
        J += [(name, "base", "other2", r) for r in range(reps)]
    for name in ["cur_P0", "des_P4R2"]:
        J += [(name, "base", "pfail10", r) for r in range(reps)]
    return J


def run(J, tag, procs):
    t0 = time.time()
    tots, rows = [], []
    with mp.Pool(procs) as p:
        for j, (a, b) in enumerate(p.imap_unordered(task, J)):
            tots.append(a); rows.extend(b)
            if (j + 1) % 30 == 0 or j + 1 == len(J):
                el = time.time() - t0
                print(f"[{tag}] {j + 1}/{len(J)} {el / 60:.1f} min, eta {(len(J) - j - 1) * el / (j + 1) / 60:.1f} min", flush=True)
    pd.DataFrame(tots).to_csv(f"reports/exp7_{tag}.csv", index=False)
    pd.DataFrame(rows).to_csv(f"reports/exp7_{tag}_years.csv", index=False)


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "main"
    if what == "main":
        run(jobs_main(), "main", 12)
    elif what == "milp":
        run([("des_MILP", "base", "", r) for r in range(10)] + [("des_P4", "base", "", r) for r in range(10)], "milp", 4)
