"""Add the fixed C1 R0 arm to existing 2033 regional concentration runs."""
from __future__ import annotations

import datetime as dt
import multiprocessing as mp
from pathlib import Path

import numpy as np
import pandas as pd

from issue11_stress_cases import OUT, POOL, REPS, SEED, StressTwin, _c1_inputs, _shares

ROOT = Path(__file__).resolve().parents[1]
YEAR = 2033
SHARES = ("base", "capital60", "noncapital70")


def _assignment():
    from battery_triage.m10_network import network as net
    centers = pd.read_csv(ROOT / "reports" / "exp5_centers.csv")
    rows = centers[(centers.case == "base") & (centers.year == YEAR)].set_index("center")
    a = np.zeros((len(net.SIDO), len(rows)))
    for j, (_, r) in enumerate(rows.iterrows()):
        for s in str(r.sido).split(", "):
            if s in net.SIDO:
                a[net.SIDO.index(s), j] = 1.0
    return a


def _one(job):
    from battery_triage.m9_twin.network_twin import NetConfig, summarize
    from battery_triage.m9_twin.pool import load_pool

    share_case, rep = job
    plans, prices, costs = _c1_inputs()
    days = (dt.date(YEAR + 1, 1, 1) - dt.date(YEAR, 1, 1)).days
    cfg = NetConfig(policy="P4", routing="R0", case="base", start=f"{YEAR}-01-01", days=days,
                    equip={YEAR: plans[YEAR]}, assign={YEAR: _assignment()}, lam={YEAR: prices[YEAR]})
    tw = StressTwin(cfg, load_pool(str(POOL)), SEED, rep, _shares(share_case)).run()
    total, annual = summarize(tw)
    yr = annual[0]
    row = dict(year=YEAR, route="R0", share_case=share_case, rep=rep, seed=SEED,
               arrivals=total["arrivals"], net_per_day=total["net_per_day"],
               terminal_per_day=total["terminal_per_day"],
               net_terminal_per_day=total["net_terminal_per_day"],
               equip_per_day=costs[YEAR] / 365.0,
               net_terminal_after_equip=total["net_terminal_per_day"] - costs[YEAR] / 365.0,
               days_to_label=total["days_to_label"], unlabelled_end=total["unlabelled_end"],
               transport_per_pack=yr["transport_per_pack"], util_F=yr["util_F"], util_R=yr["util_R"],
               storage_max=yr["storage_max"], lambda_source="base C1 dual fixed",
               assignment_source="base 2033 C1 assignment fixed; not reoptimized for concentration",
               git_hash="60e5779895f5a79d192625cff17a7bbcbffaf659")
    centers = []
    for j, c in enumerate(tw.C):
        rec = [r for r in tw.rec if r[0] == j]
        unlabelled = [u for u in tw.unlab.values() if u[0] == j]
        centers.append(dict(year=YEAR, route="R0", share_case=share_case, rep=rep,
                            center=c.id, arrivals=len(rec) + len(unlabelled), labelled=len(rec),
                            unlabelled_end=len(unlabelled), full_tests=sum(r[5] == "F" for r in rec),
                            module_tests=sum(r[5] == "M" for r in rec),
                            transport=sum(r[8] for r in rec) + sum(u[2] for u in unlabelled),
                            storage_max=int(max((r[j + 1] for r in tw.daily), default=0))))
    return row, centers


def run():
    total_path, center_path = OUT / "stress_r0_replications.csv", OUT / "stress_r0_centers.csv"
    if total_path.exists() or center_path.exists():
        raise FileExistsError("Refusing to overwrite R0 stress outputs")
    jobs = [(s, r) for s in SHARES for r in range(REPS)]
    totals, centers = [], []
    with mp.Pool(6) as pool:
        for i, (row, crow) in enumerate(pool.imap_unordered(_one, jobs), 1):
            totals.append(row); centers.extend(crow)
            if i % 10 == 0 or i == len(jobs):
                print(f"Completed {i}/{len(jobs)}", flush=True)
    pd.DataFrame(totals).sort_values(["share_case", "rep"]).to_csv(total_path, index=False)
    pd.DataFrame(centers).sort_values(["share_case", "rep", "center"]).to_csv(center_path, index=False)
    print(f"Saved {len(totals)} R0 stress runs")


if __name__ == "__main__":
    run()
