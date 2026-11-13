"""Experiment 6: scheduling a Pohang-size center (C2 rolling-horizon MILP vs rules), 2030 packs.

Center: Pohang automated line, 75 pack channels (150 packs/day, F77) + module racks and disassembly workers from
the C1 2030 base design. Two loads: 100 and 200 packs per day (below and above the pack-channel capacity).
Policies: P0R (full test for all, practice until 2023), P0 (2027 rule: BMS reading, else full test),
P4 (VOI rule with the queue-based wait, as in G5), P4L (P4 + the C1 shadow price), MILP (C2 at every window,
7-day horizon), UB (truth known). 8 weeks from an empty yard, 30 replications with common random numbers.
Run: uv run python scripts/exp6_big_center.py
"""
from __future__ import annotations

import multiprocessing as mp
import sys
import time
import warnings

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
POOL = "data/derived/twin_pools/net_base.npz"
_P = {}
DAYS = 56


def design_2030():
    c = pd.read_csv("reports/exp5_centers.csv")
    r = c[(c.case == "base") & (c.year == 2030) & (c.center == "POHANG")].iloc[0]
    return (int(r.pack_ch), int(r.racks), int(r.workers)), (float(r.lam_F), float(r.lam_M))


def task(args):
    from battery_triage.m9_twin.pool import load_pool
    from battery_triage.m9_twin.network_twin import NetConfig, NetTwin, summarize
    if "p" not in _P:
        _P["p"] = load_pool(POOL)
    load, pol, rep, eq, lam = args
    kw = dict(policy="P4" if pol == "P4L" else pol, start="2030-03-04", days=DAYS, centers=["POHANG"],
              rate_periods=[(0, float(load))], equip={2030: {"POHANG": eq}}, milp_time=20.0)
    if pol == "P4L":
        kw["lam"] = {2030: {"POHANG": lam}}
    t = time.time()
    tw = NetTwin(NetConfig(**kw), _P["p"], seed=61, rep=rep).run()
    tot, rows = summarize(tw)
    r = rows[0]
    c = tw.C[0]
    T = DAYS * 24.0
    return dict(load=load, policy=pol, rep=rep, net_per_day=tot["net_per_day"], days_to_label=tot["days_to_label"],
                F_per_day=sum(1 for x in tw.rec if x[5] == "F") / DAYS, M_per_day=sum(1 for x in tw.rec if x[5] == "M") / DAYS,
                now_share=r["now_share"], over_rate=tot["over_rate"],
                util_F=float(c.usedF[c.Wt < T].sum() / max(1, c.offF[c.Wt < T].sum())),
                util_R=float(c.usedR[c.Wt < T].sum() / max(1, c.offR[(c.Wt < T) & np.roll(c.W[:, 1] == 1, 1)].sum())),
                unlabelled_end=tot["unlabelled_end"], storage_max=r["storage_max"],
                solve_max=tot["solve_max"], solve_mean=tot["solve_mean"], wall=time.time() - t)


POLICIES = ["UB", "P0R", "P0", "P4", "P4L", "MILP"]

if __name__ == "__main__":
    eq, lam = design_2030()
    print("Pohang 2030 design (F, R, B)", eq, "lambda", lam, flush=True)
    reps = int(sys.argv[1]) if len(sys.argv) > 1 else 30
    tasks = [(load, p, r, eq, lam) for load in [100, 200] for p in POLICIES for r in range(reps)]
    tasks.sort(key=lambda x: x[1] != "MILP")                      # slow ones first
    t0 = time.time()
    with mp.Pool(11) as pool:
        out = []
        for j, o in enumerate(pool.imap_unordered(task, tasks)):
            out.append(o)
            if (j + 1) % 40 == 0:
                print(f"{j + 1}/{len(tasks)} {(time.time() - t0) / 60:.1f} min", flush=True)
    df = pd.DataFrame(out)
    df.to_csv("reports/exp6_big_center.csv", index=False)
    m = df.groupby(["load", "policy"]).agg(["mean"]).droplevel(1, axis=1)
    print(m[["net_per_day", "days_to_label", "F_per_day", "M_per_day", "now_share", "util_F", "util_R", "over_rate",
             "solve_max", "solve_mean", "wall"]].round(3).to_string())
    for load in [100, 200]:
        piv = df[df.load == load].pivot(index="rep", columns="policy", values="net_per_day")
        for a, b in [("MILP", "P4"), ("MILP", "P4L"), ("P4", "P0"), ("P4", "P0R"), ("P4", "UB"), ("MILP", "UB")]:
            d = piv[a] - piv[b]
            hw = 1.96 * d.std(ddof=1) / np.sqrt(len(d))
            print(f"load {load}: {a} - {b} = {d.mean():+.0f} USD/day [{d.mean() - hw:+.0f}, {d.mean() + hw:+.0f}], "
                  f"ratio {piv[a].mean() / piv[b].mean():.3f}, wins {(d > 0).sum()}/{len(d)}")
