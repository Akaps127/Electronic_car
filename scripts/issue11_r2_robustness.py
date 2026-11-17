"""Issue 11 paired audit for the missing C1 P4+R1 control.

This does not change R0/R1/R2 or the base experiment artifacts. It reuses the
exp7 pool, C1 equipment plan, C1 dual prices, seed, and rep IDs, adding only the
missing C1 design + P4 + nearest-center (R1) arm. Results are written to a new
issue11 directory and refuse to overwrite existing files.

Run: uv run python scripts/issue11_r2_robustness.py
"""
from __future__ import annotations

import datetime as dt
import multiprocessing as mp
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "issue11_r2"
POOL = ROOT / "data" / "derived" / "twin_pools" / "net_base.npz"
YEARS = list(range(2027, 2034))
DAYS = (dt.date(2034, 1, 1) - dt.date(2027, 1, 1)).days
SEED = 71
REPS = 30


def _inputs():
    from battery_triage.m10_network import network as net

    centers = pd.read_csv(ROOT / "reports" / "exp5_centers.csv")
    plan = pd.read_csv(ROOT / "reports" / "exp5_plan.csv").set_index(["case", "year"])
    equipment, assignment, lam_design, costs = {}, {}, {}, {}
    for year in YEARS:
        rows = centers[(centers.case == "base") & (centers.year == year)].set_index("center")
        equipment[year] = {
            cid: (int(r.pack_ch), int(r.racks), int(r.workers))
            for cid, r in rows.iterrows()
        }
        lam_design[year] = {
            cid: (float(r.lam_F), float(r.lam_M)) for cid, r in rows.iterrows()
        }
        a = [[0.0] * len(rows) for _ in net.SIDO]
        for j, (cid, row) in enumerate(rows.iterrows()):
            for sido in str(row.sido).split(", "):
                if sido in net.SIDO:
                    a[net.SIDO.index(sido)][j] = 1.0
        assignment[year] = a
        costs[year] = float(plan.loc[("base", year), "equip_total"])
    return equipment, assignment, lam_design, costs


def _run(rep: int):
    from battery_triage.m9_twin.network_twin import NetConfig, NetTwin, summarize
    from battery_triage.m9_twin.pool import load_pool

    equipment, assignment, lam, costs = _inputs()
    cfg = NetConfig(
        policy="P4", routing="R1", case="base", start="2027-01-01", days=DAYS,
        equip=equipment, assign=assignment, lam=lam,
    )
    twin = NetTwin(cfg, load_pool(str(POOL)), seed=SEED, rep=rep).run()
    total, yearly = summarize(twin)
    equip_day = sum(costs[y] for y in YEARS) / len(YEARS) / 365.0
    total.update(config="des_P4R1_issue11", case="base", rep=rep,
                 seed=SEED, git_hash="60e5779895f5a79d192625cff17a7bbcbffaf659",
                 equip_per_day=equip_day,
                 net_after_equip=total["net_per_day"] - equip_day,
                 net_term_after_equip=total["net_terminal_per_day"] - equip_day,
                 lambda_source="exp5 C1 design duals by year", storage="unlimited")
    for row in yearly:
        row.update(config="des_P4R1_issue11", case="base", rep=rep,
                   seed=SEED, equip_per_day=costs[row["year"]] / 365.0)
    return total, yearly


def run():
    OUT.mkdir(parents=True, exist_ok=True)
    totals_path, yearly_path = OUT / "c1_p4r1_replications.csv", OUT / "c1_p4r1_yearly.csv"
    if totals_path.exists() or yearly_path.exists():
        raise FileExistsError(f"Refusing to overwrite issue11 outputs in {OUT}")
    totals, yearly = [], []
    with mp.Pool(6) as pool:
        for n, (total, rows) in enumerate(pool.imap_unordered(_run, range(REPS)), 1):
            totals.append(total)
            yearly.extend(rows)
            if n % 5 == 0 or n == REPS:
                print(f"Completed {n}/{REPS}", flush=True)
    pd.DataFrame(totals).sort_values("rep").to_csv(totals_path, index=False)
    pd.DataFrame(yearly).sort_values(["rep", "year"]).to_csv(yearly_path, index=False)
    print(f"Saved {len(totals)} reps to {totals_path}")


if __name__ == "__main__":
    run()
