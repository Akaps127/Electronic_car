"""Issue 06: paired 2027-2033 storage-capacity validation.

Writes only to reports/issue06_storage/. Reuses the exp7 battery pool and C1
plan; it does not solve C1 again or modify the existing exp7 artifacts.
"""
from __future__ import annotations

import argparse
import datetime as dt
import multiprocessing as mp
import time
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import t

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "issue06_storage"
POOL = ROOT / "data" / "derived" / "twin_pools" / "net_base.npz"
YEARS = list(range(2027, 2034))
DAYS = (dt.date(2034, 1, 1) - dt.date(2027, 1, 1)).days
PUBLIC_STORAGE = {"KECO_SH": 1253, "KECO_HS": 1253, "KECO_JE": 1253, "KECO_DS": 1252}
BASE_STORAGE = {**PUBLIC_STORAGE, "POHANG": 3000}
SCENARIOS = {
    "S0_unlimited": None,
    "S1_current": BASE_STORAGE,
    "S2_double": {k: 2 * v for k, v in BASE_STORAGE.items()},
    "S3_triple": {k: 3 * v for k, v in BASE_STORAGE.items()},
}
POLICIES = {"P0_R1": ("P0", "R1"), "P4_R2": ("P4", "R2")}
_POOL = None
_INPUTS = None


def _inputs():
    from battery_triage.m10_network import network as net

    centers = pd.read_csv(ROOT / "reports" / "exp5_centers.csv")
    plan = pd.read_csv(ROOT / "reports" / "exp5_plan.csv").set_index(["case", "year"])
    equipment, assignment, lam_des, lam_cur, costs = {}, {}, {}, {}, {}
    for year in YEARS:
        rows = centers[(centers.case == "base") & (centers.year == year)].set_index("center")
        equipment[year] = {cid: (int(r.pack_ch), int(r.racks), int(r.workers))
                           for cid, r in rows.iterrows()}
        lam_des[year] = {cid: (float(r.lam_F), float(r.lam_M)) for cid, r in rows.iterrows()}
        lam_cur[year] = {cid: (float(r.lam_F_current), float(r.lam_M_current))
                         for cid, r in rows.iterrows()}
        a = np.zeros((len(net.SIDO), len(rows)))
        for j, (cid, row) in enumerate(rows.iterrows()):
            for sido in str(row.sido).split(", "):
                if sido in net.SIDO:
                    a[net.SIDO.index(sido), j] = 1
        assignment[year] = a
        costs[year] = float(plan.loc[("base", year), "equip_total"])
    return equipment, assignment, lam_des, lam_cur, costs


def _yearly_center_rows(tw, scenario, policy, rep, capacities, yearly):
    centers = tw.ids
    rows = []
    daily = np.asarray(tw.daily, dtype=float)
    rec = tw.rec
    rec_j = np.fromiter((r[0] for r in rec), dtype=int, count=len(rec))
    rec_arrival = np.fromiter((r[2] for r in rec), dtype=float, count=len(rec))
    rec_label = np.fromiter((r[3] for r in rec), dtype=float, count=len(rec))
    refused = np.asarray(tw.refused, dtype=float).reshape((-1, 4)) if tw.refused else np.zeros((0, 4))
    unlab = list(tw.unlab.values())
    unlab_j = np.fromiter((u[0] for u in unlab), dtype=int, count=len(unlab))
    unlab_arrival = np.fromiter((u[1] for u in unlab), dtype=float, count=len(unlab))
    for year in YEARS:
        start = (dt.date(year, 1, 1) - tw.d0).days
        end = (dt.date(year + 1, 1, 1) - tw.d0).days
        sample = daily[(daily[:, 0] >= start) & (daily[:, 0] < end)]
        yrow = yearly[year - 2027]
        refuse_year = (refused[:, 0] >= start * 24) & (refused[:, 0] < end * 24)
        refuse_j = refused[refuse_year]
        rec_arrive_year = (rec_arrival >= start * 24) & (rec_arrival < end * 24)
        rec_label_year = (rec_label >= start * 24) & (rec_label < end * 24)
        unlab_arrive_year = (unlab_arrival >= start * 24) & (unlab_arrival < end * 24)
        for j, cid in enumerate(centers):
            occupancy = sample[:, j + 1] if len(sample) else np.array([], dtype=float)
            cap = capacities.get(cid, 10**9) if capacities is not None else 10**9
            refused_center = refuse_j[refuse_j[:, 1] == j]
            rows.append({
                "scenario": scenario, "policy_label": policy, "rep": rep, "year": year, "center": cid,
                "capacity": cap if capacities is not None else np.nan,
                "occupancy_mean": float(occupancy.mean()) if len(occupancy) else 0.0,
                "occupancy_max": int(occupancy.max()) if len(occupancy) else 0,
                "occupancy_mean_share": float(occupancy.mean() / cap) if capacities is not None else np.nan,
                "occupancy_max_share": float(occupancy.max() / cap) if capacities is not None and len(occupancy) else np.nan,
                "days_at_capacity": int((occupancy >= cap).sum()) if capacities is not None else 0,
                "arrivals": int(np.sum(rec_arrive_year & (rec_j == j))
                                 + np.sum(unlab_arrive_year & (unlab_j == j)) + len(refused_center)),
                "labelled": int(np.sum(rec_label_year & (rec_j == j))),
                "outsourced": len(refused_center),
                "outsourced_cost": len(refused_center) * tw.cfg.c_out,
                "outsourced_transport": float(refused_center[:, 3].sum()),
                "backlog_at_horizon": int(np.sum(unlab_j == j)),
                "net_per_day": yrow["net_per_day"],
            })
    return rows


def _run_one(job):
    global _POOL, _INPUTS
    if _POOL is None:
        from battery_triage.m9_twin.pool import load_pool
        _POOL = load_pool(str(POOL))
    if _INPUTS is None:
        _INPUTS = _inputs()
    from battery_triage.m9_twin.network_twin import NetConfig, NetTwin, summarize

    scenario, policy, rep, historic = job
    equipment, assignment, lam_des, lam_cur, costs = _INPUTS
    pol, route = POLICIES[policy]
    if historic:
        # Exact exp7 R-705 reproduction: in-use equipment and current-equipment duals.
        equipment_run, assign_run, lam_run, equipment_cost = {}, {}, lam_cur, 0.0
        capacities = None
        scenario_name = "S0_historic_reproduction"
    else:
        equipment_run, assign_run, lam_run = equipment, assignment, lam_des
        capacities = SCENARIOS[scenario]
        equipment_cost = float(np.mean([costs[y] for y in YEARS]) / 365.0)
        scenario_name = scenario
    kw = dict(policy=pol, routing=route, case="base", start="2027-01-01", days=DAYS,
              equip=equipment_run, assign=assign_run, lam=lam_run)
    if historic:
        kw["equip"] = {}
        if policy == "P4_R2":
            # Same as exp7 cur_P4R2: current equipment, C1 duals for current equipment.
            kw["lam"] = lam_cur
        else:
            kw["lam"] = {}
    if capacities is not None:
        kw["storage"] = capacities
    start = time.time()
    tw = NetTwin(NetConfig(**kw), _POOL, seed=71, rep=rep).run()
    total, years = summarize(tw)
    yearly = {r["year"]: r for r in years}
    refused = tw.refused
    outsourced_value = sum(r[2] + tw.cfg.c_out for r in refused)
    total.update({
        "scenario": scenario_name, "rep": rep, "policy_label": policy,
        "equip_cost_per_day": equipment_cost,
        "net_after_equip": total["net_per_day"] - equipment_cost,
        "net_terminal_after_equip": total["net_terminal_per_day"] - equipment_cost,
        "outsourced_cost": len(refused) * tw.cfg.c_out,
        "outsourced_transport": float(sum(r[3] for r in refused)),
        "outsourced_value_before_cost": float(outsourced_value),
        "outsourced_net_margin": float(sum(r[2] for r in refused)),
        "first_overflow_year": (min(tw.year(r[0]) for r in refused) if refused else np.nan),
        "first_overflow_center": (tw.ids[next(r[1] for r in refused if tw.year(r[0]) == min(tw.year(x[0]) for x in refused))]
                                   if refused else ""),
        "wall_seconds": time.time() - start,
    })
    for r in years:
        r.update(scenario=scenario_name, rep=rep, policy_label=policy,
                 equip_cost_per_day=equipment_cost,
                 net_after_equip_per_day=r["net_per_day"] - equipment_cost,
                 outsourced_cost=r["refused"] * tw.cfg.c_out)
    center_rows = _yearly_center_rows(tw, scenario_name, policy, rep, capacities, years)
    return total, years, center_rows


def _jobs(reps: int, historic_reproduction: bool):
    jobs = [(s, p, r, False) for s in SCENARIOS for p in POLICIES for r in range(reps)]
    if historic_reproduction:
        jobs.extend(("", p, r, True) for p in POLICIES for r in range(reps))
    return jobs


def _ci(values):
    x = np.asarray(values, dtype=float)
    mean = float(x.mean())
    if len(x) < 2:
        return mean, np.nan, np.nan
    half = float(t.ppf(0.975, len(x) - 1) * x.std(ddof=1) / np.sqrt(len(x)))
    return mean, mean - half, mean + half


def _summaries(totals: pd.DataFrame):
    metrics = ["net_per_day", "net_terminal_per_day", "net_after_equip", "net_terminal_after_equip",
               "refused", "outsourced_cost", "outsourced_transport", "days_to_label", "unlabelled_end",
               "storage_end", "arrivals"]
    summary = []
    for (scenario, policy), group in totals.groupby(["scenario", "policy_label"]):
        row = {"scenario": scenario, "policy": policy, "reps": len(group)}
        for metric in metrics:
            mean, lo, hi = _ci(group[metric])
            row[f"{metric}_mean"] = mean
            row[f"{metric}_ci95_low"] = lo
            row[f"{metric}_ci95_high"] = hi
        summary.append(row)
    paired = []
    for scenario, group in totals.groupby("scenario"):
        p0 = group[group.policy_label == "P0_R1"].set_index("rep")
        p4 = group[group.policy_label == "P4_R2"].set_index("rep")
        common = sorted(set(p0.index) & set(p4.index))
        for metric in metrics:
            diffs = [float(p4.loc[r, metric] - p0.loc[r, metric]) for r in common]
            mean, lo, hi = _ci(diffs)
            paired.append({"scenario": scenario, "metric": metric, "paired_reps": len(common),
                           "P4_R2_minus_P0_R1_mean": mean, "ci95_low": lo, "ci95_high": hi,
                           "wins": int(sum(x > 0 for x in diffs)) if metric in ("net_per_day", "net_terminal_per_day", "net_after_equip", "net_terminal_after_equip") else np.nan})
    return pd.DataFrame(summary), pd.DataFrame(paired)


def run(reps=30, workers=8, historic_reproduction=True):
    OUT.mkdir(parents=True, exist_ok=True)
    jobs = _jobs(reps, historic_reproduction)
    results = []
    started = time.time()
    with mp.Pool(workers) as pool:
        for k, result in enumerate(pool.imap_unordered(_run_one, jobs), start=1):
            results.append(result)
            if k % 10 == 0 or k == len(jobs):
                elapsed = time.time() - started
                print(f"[{k}/{len(jobs)}] {elapsed / 60:.1f} min", flush=True)
    totals = pd.DataFrame([r[0] for r in results]).sort_values(["scenario", "policy_label", "rep"])
    years = pd.DataFrame([y for r in results for y in r[1]]).sort_values(["scenario", "policy_label", "rep", "year"])
    centers = pd.DataFrame([c for r in results for c in r[2]]).sort_values(["scenario", "policy_label", "rep", "year", "center"])
    summary, paired = _summaries(totals)
    totals.to_csv(OUT / "replications.csv", index=False)
    years.to_csv(OUT / "yearly.csv", index=False)
    centers.to_csv(OUT / "center_yearly.csv", index=False)
    summary.to_csv(OUT / "summary.csv", index=False)
    paired.to_csv(OUT / "paired_differences.csv", index=False)
    print(f"Saved {len(totals)} replications to {OUT}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--reps", type=int, default=30)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--skip-historic-reproduction", action="store_true")
    args = parser.parse_args()
    run(args.reps, args.workers, not args.skip_historic_reproduction)
