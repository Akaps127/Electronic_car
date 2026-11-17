"""Isolate the exp8 current-equipment shadow-price omission.

Compare current-equipment P4+R2 with its C1-derived current shadow prices vs
the exp8 implementation (which passes no ``lam`` and thus uses zero prices).
2030-2031, 30 paired replications, fixed pool and common seed/rep IDs.

Run: uv run python scripts/issue11_exp8_lambda.py
"""
from __future__ import annotations

import datetime as dt
import multiprocessing as mp
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "issue11_r2"
POOL = ROOT / "data" / "derived" / "twin_pools" / "net_base.npz"
START, END = 2030, 2032
DAYS = (dt.date(END, 1, 1) - dt.date(START, 1, 1)).days
SEED, REPS = 81, 30


def _current_prices():
    centers = pd.read_csv(ROOT / "reports" / "exp5_centers.csv")
    return {year: {r.center: (float(r.lam_F_current), float(r.lam_M_current))
                   for r in centers[(centers.case == "base") & (centers.year == year)].itertuples()}
            for year in (2030, 2031)}


def _one(job):
    from battery_triage.m9_twin.network_twin import NetConfig, NetTwin, summarize
    from battery_triage.m9_twin.pool import load_pool

    mode, rep = job
    lam = _current_prices() if mode == "precomputed_current_lambda" else {}
    cfg = NetConfig(policy="P4", routing="R2", case="base", start="2030-01-01", days=DAYS, lam=lam)
    tw = NetTwin(cfg, load_pool(str(POOL)), seed=SEED, rep=rep).run()
    total, years = summarize(tw)
    total.update(config=mode, rep=rep, seed=SEED, lambda_source=("exp5 current-equipment duals" if lam else "omitted; code default zero"),
                 equipment="current (default center table)", git_hash="60e5779895f5a79d192625cff17a7bbcbffaf659")
    for y in years:
        y.update(config=mode, rep=rep, seed=SEED)
    return total, years


def run():
    OUT.mkdir(parents=True, exist_ok=True)
    total_path, year_path = OUT / "exp8_lambda_replications.csv", OUT / "exp8_lambda_yearly.csv"
    if total_path.exists() or year_path.exists():
        raise FileExistsError("Refusing to overwrite exp8 lambda outputs")
    jobs = [(m, r) for m in ("precomputed_current_lambda", "zero_lambda_exp8") for r in range(REPS)]
    totals, years = [], []
    with mp.Pool(6) as pool:
        for i, (row, yr) in enumerate(pool.imap_unordered(_one, jobs), 1):
            totals.append(row); years.extend(yr)
            if i % 10 == 0 or i == len(jobs):
                print(f"Completed {i}/{len(jobs)}", flush=True)
    pd.DataFrame(totals).sort_values(["config", "rep"]).to_csv(total_path, index=False)
    pd.DataFrame(years).sort_values(["config", "rep", "year"]).to_csv(year_path, index=False)
    print(f"Saved exp8 lambda controls to {OUT}")


if __name__ == "__main__":
    run()
