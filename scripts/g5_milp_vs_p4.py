"""Gate G5: rolling-horizon scheduling MILP (M11) vs the P4 rule on a small center.

Instance (Phase 2 work order, 9장): 50 packs arriving over 7 days, 4 machines (2 pack channels, 1 module rack,
1 disassembly bench with one worker), re-planned at every work window with a 7-day horizon.
30 instances with common random numbers (same packs and arrivals for every policy).
Fail criterion: MILP not solved within 10 minutes at this size.
Run: uv run python scripts/g5_milp_vs_p4.py
"""
import json
import time

import numpy as np
import pandas as pd

from battery_triage.m11_schedule.milp import Center, Costs, make_instance, run
from battery_triage.m9_twin.pool import build_pool

POL = ["UB", "NOW", "P4F", "P4", "MILP"]
oof = pd.read_parquet("data/derived/m2_oof_predictions.parquet")
t0 = time.time()
pool = build_pool(oof, n=2000, seed=5, K=600)
print(f"pool {time.time() - t0:.0f}s")
center, cost = Center(pack_ch=2, racks=1, bench=6), Costs()
rows = []
for s in range(30):
    inst = make_instance(pool, n=50, days_arr=7, seed=s)
    for p in POL:
        r = run(pool, inst, center, cost, p, horizon_days=7)
        rows.append(dict(seed=s, policy=p, **r))
df = pd.DataFrame(rows)
df.to_csv("reports/g5_milp_vs_p4.csv", index=False)
m = df.groupby("policy")[["net_per_pack", "wait", "n_F", "n_M", "n_now", "over", "solve_max", "solve_mean"]].mean()
print(m.loc[POL].round(3).to_string())
piv = df.pivot(index="seed", columns="policy", values="net_per_pack")
out = {}
for a, b in [("MILP", "P4"), ("P4", "P4F"), ("P4", "NOW"), ("MILP", "UB")]:
    d = piv[a] - piv[b]
    hw = 1.96 * d.std(ddof=1) / np.sqrt(len(d))
    out[f"{a}-{b}"] = [round(d.mean(), 2), round(d.mean() - hw, 2), round(d.mean() + hw, 2)]
    print(f"{a} - {b}: {d.mean():+.2f} USD/pack [{d.mean() - hw:+.2f}, {d.mean() + hw:+.2f}]  wins {(d > 0).sum()}/30")
print("P4 / UB", (piv.P4.mean() / piv.UB.mean()).round(3), " MILP / UB", (piv.MILP.mean() / piv.UB.mean()).round(3))
print("MILP solve max", df[df.policy == "MILP"].solve_max.max().round(3), "s")
json.dump(out, open("reports/g5_summary.json", "w"), indent=1)
