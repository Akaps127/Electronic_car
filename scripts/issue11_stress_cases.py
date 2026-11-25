"""Paired one-year Issue 11 stress cases using the existing national twin.

New assumptions are explicit below. Existing R1/R2 logic is not modified.
Writes once to reports/issue11_r2/stress_*.csv and refuses to overwrite.

Run: uv run python scripts/issue11_stress_cases.py
"""
from __future__ import annotations

import datetime as dt
import multiprocessing as mp
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "issue11_r2"
POOL = ROOT / "data" / "derived" / "twin_pools" / "net_base.npz"
SEED = 811
REPS = 30
YEARS = (2030, 2033)

CAPITAL = ("서울", "인천", "경기")


def _c1_inputs():
    from battery_triage.m10_network import network as net

    centers = pd.read_csv(ROOT / "reports" / "exp5_centers.csv")
    plan_table = pd.read_csv(ROOT / "reports" / "exp5_plan.csv").set_index(["case", "year"])
    plans, prices, equip_cost = {}, {}, {}
    for year in YEARS:
        rows = centers[(centers.case == "base") & (centers.year == year)].set_index("center")
        plans[year] = {cid: (int(r.pack_ch), int(r.racks), int(r.workers))
                       for cid, r in rows.iterrows()}
        prices[year] = {cid: (float(r.lam_F), float(r.lam_M)) for cid, r in rows.iterrows()}
        equip_cost[year] = float(plan_table.loc[("base", year), "equip_total"])
    return plans, prices, equip_cost


def _shares(kind: str):
    from battery_triage.m10_network import network as net

    s = net.sido_share().to_numpy(dtype=float, copy=True)
    cap = np.array([x in CAPITAL for x in net.SIDO])
    if kind == "base":
        return s
    if kind == "capital60":
        s[cap] *= 0.60 / s[cap].sum()
        s[~cap] *= 0.40 / s[~cap].sum()
    elif kind == "noncapital70":
        s[~cap] *= 0.70 / s[~cap].sum()
        s[cap] *= 0.30 / s[cap].sum()
    else:
        raise ValueError(kind)
    return s


def _jobs():
    out = []
    # Experiment A: keep national arrivals fixed; alter only the regional shares.
    for year in YEARS:
        for share in ("base", "capital60", "noncapital70"):
            for route in ("R1", "R2"):
                for rep in range(REPS):
                    out.append(("A", year, share, route, "year_price", rep))
    # Experiment B: one of two KECO_SH pack-test channels unavailable for 14 days.
    for year in YEARS:
        for route in ("R1", "R2"):
            for rep in range(REPS):
                out.append(("B", year, "base", route, "year_price", rep))
    # Experiment C: zero price, frozen 2030 price, and year-specific C1 price.
    for year in YEARS:
        for price_mode in ("zero", "frozen2030", "year_price"):
            for rep in range(REPS):
                out.append(("C", year, "base", "R2", price_mode, rep))
    return out


class StressTwin:
    """Factory wrapper to apply the regional-share assumption without editing M9."""

    def __new__(cls, cfg, pool, seed, rep, share):
        from battery_triage.m10_network import network as net
        from battery_triage.m9_twin.network_twin import NetTwin

        class TwinWithShare(NetTwin):
            def daily_rate(self, t):
                y = self.year(t)
                return (net.national_demand(y, self.cfg.case) * (1 - self.cfg.direct)
                        * self.cfg.volume / 365.0 * share)

        return TwinWithShare(cfg, pool, seed, rep)


def _run(job):
    from battery_triage.m10_network.network import center_table
    from battery_triage.m9_twin.network_twin import NetConfig, summarize
    from battery_triage.m9_twin.pool import load_pool

    family, year, share_case, routing, price_mode, rep = job
    plans, prices, equip_costs = _c1_inputs()
    lam = {} if price_mode == "zero" else {year: prices[year]}
    if price_mode == "frozen2030":
        lam = {year: prices[2030]}
    if family != "C" or price_mode == "year_price":
        lam = {year: prices[year]}
    days = (dt.date(year + 1, 1, 1) - dt.date(year, 1, 1)).days
    cfg = NetConfig(policy="P4", routing=routing, case="base", start=f"{year}-01-01", days=days,
                    equip={year: plans[year]}, lam=lam)
    tw = StressTwin(cfg, load_pool(str(POOL)), SEED, rep, _shares(share_case))
    if family == "B":
        c = next(c for c in tw.C if c.id == "KECO_SH")
        start_day, duration = 120, 14
        lo, hi = start_day * 24, (start_day + duration) * 24
        # Remove one of two existing pack channels during one 14-day outage.
        for k, hour in enumerate(c.Wt):
            if lo <= hour < hi:
                c.capF[k] = max(0.0, c.capF[k] - 1.0)
    tw.run()
    total, annual = summarize(tw)
    year_row = annual[0]
    row = dict(family=family, year=year, share_case=share_case, routing=routing,
               lambda_mode=price_mode, rep=rep, seed=SEED,
               arrivals=total["arrivals"], refused=total["refused"],
               net_per_day=total["net_per_day"], terminal_per_day=total["terminal_per_day"],
               net_terminal_per_day=total["net_terminal_per_day"],
               equip_per_day=equip_costs[year] / 365.0,
               net_after_equip=total["net_per_day"] - equip_costs[year] / 365.0,
               net_terminal_after_equip=total["net_terminal_per_day"] - equip_costs[year] / 365.0,
               days_to_label=total["days_to_label"], unlabelled_end=total["unlabelled_end"],
               storage_max=year_row["storage_max"], transport_per_pack=year_row["transport_per_pack"],
               util_F=year_row["util_F"], util_R=year_row["util_R"],
               outage="KECO_SH: one of two F channels, days 120-133" if family == "B" else "none",
               c1_equipment="C1 base plan fixed", storage="unlimited",
               p_fail=cfg.p_fail, issue6_storage_not_modified=True,
               git_hash="60e5779895f5a79d192625cff17a7bbcbffaf659")
    centers = []
    for j, c in enumerate(tw.C):
        rec = [r for r in tw.rec if r[0] == j]
        u = [u for u in tw.unlab.values() if u[0] == j]
        centers.append(dict(family=family, year=year, share_case=share_case, routing=routing,
                            lambda_mode=price_mode, rep=rep, center=c.id,
                            arrivals=len(rec) + len(u), labelled=len(rec), unlabelled_end=len(u),
                            full_tests=sum(r[5] == "F" for r in rec), module_tests=sum(r[5] == "M" for r in rec),
                            transport=sum(r[8] for r in rec) + sum(u0[2] for u0 in u),
                            storage_max=int(max((x[j + 1] for x in tw.daily), default=0))))
    return row, centers


def run():
    OUT.mkdir(parents=True, exist_ok=True)
    result_path, center_path = OUT / "stress_replications.csv", OUT / "stress_centers.csv"
    if result_path.exists() or center_path.exists():
        raise FileExistsError(f"Refusing to overwrite issue11 stress outputs in {OUT}")
    records, centers = [], []
    jobs = _jobs()
    with mp.Pool(8) as pool:
        for k, (row, center_rows) in enumerate(pool.imap_unordered(_run, jobs, chunksize=2), 1):
            records.append(row)
            centers.extend(center_rows)
            if k % 40 == 0 or k == len(jobs):
                print(f"Completed {k}/{len(jobs)}", flush=True)
    pd.DataFrame(records).sort_values(["family", "year", "share_case", "routing", "lambda_mode", "rep"]).to_csv(result_path, index=False)
    pd.DataFrame(centers).sort_values(["family", "year", "share_case", "routing", "lambda_mode", "rep", "center"]).to_csv(center_path, index=False)
    print(f"Saved {len(records)} reps and center rows to {OUT}")


if __name__ == "__main__":
    run()
