"""Targeted C1 module-rack outage experiment for Issue 11.

One center (KECO_SH) temporarily loses 50% of rack capacity for 14 calendar
days, then returns to normal. This is a stated stress assumption, not measured
failure data. The original routing policies are left untouched.

Run: uv run python scripts/issue11_rack_fault.py
"""
from __future__ import annotations

import datetime as dt
import multiprocessing as mp
from pathlib import Path

import pandas as pd

from issue11_stress_cases import OUT, POOL, REPS, SEED, StressTwin, _c1_inputs, _shares

ROOT = Path(__file__).resolve().parents[1]
YEARS = (2030, 2033)


def _one(job):
    from battery_triage.m9_twin.network_twin import NetConfig, summarize
    from battery_triage.m9_twin.pool import load_pool

    year, route, rep = job
    plans, prices, equip_costs = _c1_inputs()
    days = (dt.date(year + 1, 1, 1) - dt.date(year, 1, 1)).days
    cfg = NetConfig(policy="P4", routing=route, case="base", start=f"{year}-01-01", days=days,
                    equip={year: plans[year]}, lam={year: prices[year]})
    tw = StressTwin(cfg, load_pool(str(POOL)), SEED, rep, _shares("base"))
    center = next(c for c in tw.C if c.id == "KECO_SH")
    start_day, duration = 120, 14
    lo, hi = start_day * 24, (start_day + duration) * 24
    for k, hour in enumerate(center.Wt):
        if lo <= hour < hi:
            center.capR[k] *= 0.5
    tw.run()
    total, annual = summarize(tw)
    yr = annual[0]
    row = dict(year=year, routing=route, rep=rep, seed=SEED,
               arrivals=total["arrivals"], net_per_day=total["net_per_day"],
               terminal_per_day=total["terminal_per_day"],
               net_terminal_per_day=total["net_terminal_per_day"],
               equip_per_day=equip_costs[year] / 365.0,
               net_terminal_after_equip=total["net_terminal_per_day"] - equip_costs[year] / 365.0,
               days_to_label=total["days_to_label"], transport_per_pack=yr["transport_per_pack"],
               util_F=yr["util_F"], util_R=yr["util_R"], storage_max=yr["storage_max"],
               outage="KECO_SH: 50% of module rack slots, days 120-133",
               repair="full nominal capacity restored after 14 days", storage="unlimited",
               lambda_source="year-specific precomputed C1 design dual", c1_equipment="fixed",
               git_hash="60e5779895f5a79d192625cff17a7bbcbffaf659")
    center_rows = []
    for j, c in enumerate(tw.C):
        rec = [r for r in tw.rec if r[0] == j]
        u = [u for u in tw.unlab.values() if u[0] == j]
        center_rows.append(dict(year=year, routing=route, rep=rep, center=c.id,
                                arrivals=len(rec) + len(u), labelled=len(rec), unlabelled_end=len(u),
                                full_tests=sum(r[5] == "F" for r in rec),
                                module_tests=sum(r[5] == "M" for r in rec),
                                transport=sum(r[8] for r in rec) + sum(v[2] for v in u),
                                storage_max=int(max((d[j + 1] for d in tw.daily), default=0))))
    return row, center_rows


def run():
    total_path, center_path = OUT / "rack_fault_replications.csv", OUT / "rack_fault_centers.csv"
    if total_path.exists() or center_path.exists():
        raise FileExistsError("Refusing to overwrite rack fault outputs")
    jobs = [(y, r, rep) for y in YEARS for r in ("R1", "R2") for rep in range(REPS)]
    totals, centers = [], []
    with mp.Pool(8) as pool:
        for k, (row, crow) in enumerate(pool.imap_unordered(_one, jobs, chunksize=2), 1):
            totals.append(row); centers.extend(crow)
            if k % 20 == 0 or k == len(jobs):
                print(f"Completed {k}/{len(jobs)}", flush=True)
    pd.DataFrame(totals).sort_values(["year", "routing", "rep"]).to_csv(total_path, index=False)
    pd.DataFrame(centers).sort_values(["year", "routing", "rep", "center"]).to_csv(center_path, index=False)
    print(f"Saved rack fault outputs to {OUT}")


if __name__ == "__main__":
    run()
