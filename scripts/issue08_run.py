from __future__ import annotations

import argparse
import datetime as dt
import json
import multiprocessing as mp
import os
import platform
import time
from pathlib import Path

import numpy as np
import pandas as pd

from issue08_common import (DAYS, OUT, POOL_PATH, S1_STORAGE, SEED, YEARS, ci, digest,
                            inputs, paired_table, price_table, run_accounting)

_POOL = None
_INPUTS = None
_RECALCULATED = None


def _init_worker(price_maps):
    global _POOL, _INPUTS, _RECALCULATED
    from battery_triage.m9_twin.pool import load_pool

    _POOL = load_pool(str(POOL_PATH))
    _INPUTS = inputs()
    _RECALCULATED = price_maps


def _zero_prices(equipment):
    return {year: {cid: (0.0, 0.0) for cid in centers} for year, centers in equipment.items()}


def _run_one(job):
    from battery_triage.m9_twin.network_twin import NetConfig, NetTwin, summarize

    stage, arm, routing, rep, cost_mult, price_mode, route_mode = job
    equipment, assign, fixed_lam, equip_day, _ = _INPUTS
    if price_mode == "zero":
        decision_lam = _zero_prices(equipment)
    elif price_mode in ("recomputed", "recomputedboth"):
        decision_lam = _RECALCULATED[cost_mult]
    else:
        decision_lam = fixed_lam
    if route_mode == "zero":
        route_lam = _zero_prices(equipment)
    elif route_mode == "fixed":
        route_lam = fixed_lam
    elif route_mode == "recomputed":
        route_lam = _RECALCULATED[cost_mult]
    else:
        route_lam = None
    cfg = NetConfig(policy="P4", routing=routing, case="base", start="2027-01-01", days=DAYS,
                    equip=equipment, assign=assign, lam=decision_lam,
                    route_lam=route_lam, cost_mult=cost_mult, storage=S1_STORAGE)
    twin = NetTwin(cfg, _POOL, seed=SEED, rep=rep).run()
    total, yearly = summarize(twin)
    equip_per_day = float(np.mean([equip_day[y] for y in YEARS]))
    accounting = run_accounting(twin, total, equip_per_day, cost_mult)
    n_arrivals = max(1, int(total["arrivals"]))
    rec = twin.rec
    n_f = sum(r[5] == "F" for r in rec)
    n_m = sum(r[5] == "M" for r in rec)
    n_now = sum(r[5] == "now" for r in rec)
    row = {"stage": stage, "arm": arm, "routing": routing, "rep": rep, "seed": SEED,
           "cost_mult": cost_mult, "price_mode": price_mode, "route_price_mode": route_mode,
           "net_per_day": total["net_per_day"], "net_after_equip_per_day": total["net_per_day"] - equip_per_day,
           "net_terminal_per_day": total["net_terminal_per_day"],
           "net_terminal_after_equip_per_day": total["net_terminal_per_day"] - equip_per_day,
           "terminal_value_per_day": total["terminal_per_day"],
           "days_to_label": total["days_to_label"], "over_rate": total["over_rate"],
           "arrivals": total["arrivals"], "refused": total["refused"],
           "refused_rate": total["refused"] / n_arrivals,
           "outsourced_cost_per_day": total["refused"] * cfg.c_out / DAYS,
           "unlabelled_end": total["unlabelled_end"], "storage_end": total["storage_end"],
           "full_tests": n_f, "module_tests": n_m, "immediate_labels": n_now,
           "full_tests_per_day": n_f / DAYS, "module_tests_per_day": n_m / DAYS,
           "immediate_labels_per_day": n_now / DAYS,
           "inspection_F_cost_per_day": accounting["inspection_F_cost_total"] / DAYS,
           "inspection_M_cost_per_day": accounting["inspection_M_cost_total"] / DAYS,
           "max_storage_occupancy": max((max((x[j + 1] for x in twin.daily), default=0)
                                          for j in range(len(twin.C))), default=0),
           "accounting_reconciliation_error_usd": accounting["reconciliation_error_usd"]}
    # Use the model's daily holding cost as a net metric; the separate ledger is in accounting_reps.csv.
    row["equipment_cost_per_day"] = equip_per_day
    row["outsourced_cost_total"] = accounting["outsourced_cost_total"]
    for j, center in enumerate(twin.C):
        occ = [x[j + 1] for x in twin.daily]
        row[f"storage_max_{center.id}"] = max(occ, default=0)
        row[f"storage_capacity_{center.id}"] = S1_STORAGE.get(center.id, 10**9)
    year_rows = []
    for yr in yearly:
        y = int(yr["year"])
        # Horizon terminal value is credited only to the final year for annual reporting.
        terminal_value = total["terminal_per_day"] * DAYS if y == YEARS[-1] else 0.0
        y_equip_day = equip_day[y]
        year_rows.append({"stage": stage, "arm": arm, "routing": routing, "rep": rep, "seed": SEED,
                          "cost_mult": cost_mult, "price_mode": price_mode, "route_price_mode": route_mode,
                          **yr, "equipment_cost_per_day": y_equip_day,
                          "terminal_value_usd": terminal_value,
                          "net_terminal_after_equip_per_day": yr["net_per_day"] - y_equip_day + terminal_value / 365.0})
    return row, year_rows, {"stage": stage, "arm": arm, "routing": routing, "rep": rep,
                            "cost_mult": cost_mult, "price_mode": price_mode,
                            "route_price_mode": route_mode, **accounting}


def _jobs(stage: str, reps: int):
    jobs = []
    if stage == "A":
        specs = [
            ("A_R1_lambda0", "R1", 1.0, "zero", "default"),
            ("A_R1_C1lambda", "R1", 1.0, "fixed", "default"),
            ("A_R2_lambda0", "R2", 1.0, "zero", "zero"),
            ("A_R2_C1lambda", "R2", 1.0, "fixed", "fixed"),
            ("A_R2_routeonly", "R2", 1.0, "zero", "fixed"),
            ("A_R2_decisiononly", "R2", 1.0, "fixed", "zero"),
        ]
        for arm, routing, cm, pm, rm in specs:
            jobs.extend(("A", arm, routing, rep, cm, pm, rm) for rep in range(reps))
    if stage == "C":
        for cm in (0.5, 1.0, 2.0):
            for routing in ("R1", "R2"):
                modes = ("fixed", "recomputed") if routing == "R1" else ("fixed",)
                for pm in modes:
                    arm = f"C_{routing}_cost{cm:g}_{pm}lambda"
                    rm = "fixed" if routing == "R2" else "default"
                    jobs.extend(("C", arm, routing, rep, cm, pm, rm) for rep in range(reps))
                if routing == "R2":
                    arm = f"C_R2_cost{cm:g}_recomputedbothlambda"
                    jobs.extend(("C", arm, routing, rep, cm, "recomputedboth", "recomputed")
                                for rep in range(reps))
    return jobs


def _run_stage(stage: str, reps: int, workers: int, price_maps: dict):
    OUT.mkdir(parents=True, exist_ok=True)
    final = {"A": ["a_replications.csv", "a_yearly.csv", "a_accounting_reps.csv", "a_paired.csv", "a_accounting_paired.csv"],
             "C": ["c_replications.csv", "c_yearly.csv", "c_accounting_reps.csv", "c_paired.csv", "c_accounting_paired.csv"]}[stage]
    if any((OUT / name).exists() for name in final):
        raise FileExistsError(f"Stage {stage} output already exists; refusing to overwrite")
    progress = [OUT / f"{stage.lower()}_progress_{i}.csv" for i in range(3)]
    completed = set()
    if progress[0].exists():
        old = pd.read_csv(progress[0])
        completed = {(r.arm, int(r.rep)) for r in old.itertuples()}
    jobs = [job for job in _jobs(stage, reps) if (job[1], job[3]) not in completed]
    print(f"Stage {stage}: {len(jobs)} remaining / {len(_jobs(stage, reps))} jobs; workers={workers}", flush=True)
    raw_rows, yearly_rows, accounting_rows = [], [], []
    started = time.time()
    with mp.Pool(workers, initializer=_init_worker, initargs=(price_maps,)) as pool:
        for n, (row, yr, acct) in enumerate(pool.imap_unordered(_run_one, jobs, chunksize=1), start=1):
            raw_rows.append(row); yearly_rows.extend(yr); accounting_rows.append(acct)
            if n % 5 == 0 or n == len(jobs):
                keys = [("arm", "rep"), ("arm", "rep", "year"), ("arm", "rep")]
                for path, rows, dedupe_key in zip(progress, (raw_rows, yearly_rows, accounting_rows), keys):
                    prior = pd.read_csv(path) if path.exists() else pd.DataFrame()
                    combined = pd.concat([prior, pd.DataFrame(rows)], ignore_index=True)
                    combined = combined.drop_duplicates(subset=list(dedupe_key), keep="last")
                    combined.to_csv(path, index=False)
                print(f"Stage {stage}: completed {len(completed) + n}/{len(_jobs(stage, reps))}; "
                      f"elapsed {time.time() - started:.0f}s", flush=True)
    all_raw = pd.read_csv(progress[0]).sort_values(["arm", "rep"])
    all_yearly = pd.read_csv(progress[1]).sort_values(["arm", "rep", "year"])
    all_accounting = pd.read_csv(progress[2]).sort_values(["arm", "rep"])
    metrics = ["net_terminal_after_equip_per_day", "net_after_equip_per_day", "days_to_label",
               "full_tests_per_day", "module_tests_per_day", "refused_rate", "over_rate",
               "unlabelled_end", "terminal_value_per_day"]
    paired = paired_table(all_raw, stage, metrics)
    accounting_metrics = ["sale_value_per_day", "outsourced_gross_value_per_day", "tier1_cost_per_day",
                          "inspection_cost_per_day", "holding_cost_per_day", "outsourced_cost_per_day",
                          "transport_cost_per_day", "terminal_value_per_day", "equipment_cost_per_day",
                          "net_terminal_after_equip_per_day"]
    accounting_paired = paired_table(all_accounting, stage, accounting_metrics)
    all_raw.to_csv(OUT / final[0], index=False)
    all_yearly.to_csv(OUT / final[1], index=False)
    all_accounting.to_csv(OUT / final[2], index=False)
    paired.to_csv(OUT / final[3], index=False)
    accounting_paired.to_csv(OUT / final[4], index=False)
    for path in progress:
        path.unlink(missing_ok=True)
    print(f"Stage {stage} complete: {len(all_raw)} replications", flush=True)


def _run_preparation(reps: int, workers: int):
    OUT.mkdir(parents=True, exist_ok=True)
    pool_path = POOL_PATH
    if not pool_path.exists():
        raise FileNotFoundError(pool_path)
    _, _, _, _, centers = inputs()
    from battery_triage.m9_twin.pool import load_pool
    pool = load_pool(str(pool_path))
    prices = {}
    rows = []
    for multiplier in (0.5, 1.0, 2.0):
        if multiplier == 1.0:
            # Cost-neutral re-extraction checks C1's published prices against the exact original design.
            prices[multiplier], table = price_table(multiplier, centers, pool)
        else:
            prices[multiplier], table = price_table(multiplier, centers, pool)
        rows.extend(table)
        print(f"Recomputed C1 prices for cost multiplier {multiplier:g}", flush=True)
    path = OUT / "c1_lambda_recomputed.csv"
    if path.exists():
        raise FileExistsError(path)
    pd.DataFrame(rows).to_csv(path, index=False)
    maps_path = OUT / "_recomputed_price_maps.json"
    maps_path.write_text(json.dumps({str(k): v for k, v in prices.items()}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved fixed-design duals to {path}", flush=True)
    return prices


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", choices=("prepare", "A", "C", "all", "verify"), default="all")
    parser.add_argument("--reps", type=int, default=30)
    parser.add_argument("--workers", type=int, default=max(1, min(6, os.cpu_count() or 1)))
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    if args.stage in ("prepare", "all"):
        price_maps = _run_preparation(args.reps, args.workers)
    else:
        maps_path = OUT / "_recomputed_price_maps.json"
        if not maps_path.exists():
            raise FileNotFoundError("Run --stage prepare before stage C")
        saved = json.loads(maps_path.read_text(encoding="utf-8"))
        price_maps = {float(k): {int(year): val for year, val in years.items()} for k, years in saved.items()}
    if args.stage in ("A", "all"):
        _run_stage("A", args.reps, args.workers, price_maps)
    if args.stage in ("C", "all"):
        _run_stage("C", args.reps, args.workers, price_maps)
    if args.stage == "verify":
        _init_worker(price_maps)
        rerun, _, accounting = _run_one(("A", "A_R1_C1lambda", "R1", 0, 1.0, "fixed", "default"))
        saved = pd.read_csv(OUT / "a_replications.csv")
        expected = saved[(saved.arm == "A_R1_C1lambda") & (saved.rep == 0)].iloc[0]
        compared = ["net_per_day", "net_terminal_per_day", "net_terminal_after_equip_per_day",
                    "days_to_label", "full_tests", "module_tests", "refused_rate", "over_rate"]
        differences = {key: float(rerun[key] - expected[key]) for key in compared}
        if any(abs(value) > 1e-9 for value in differences.values()):
            raise AssertionError(f"deterministic rerun differs: {differences}")
        path = OUT / "reproducibility_check.json"
        path.write_text(json.dumps({"arm": "A_R1_C1lambda", "rep": 0, "seed": SEED,
                                   "max_abs_difference": max(abs(x) for x in differences.values()),
                                   "differences": differences,
                                   "accounting_reconciliation_error_usd": accounting["reconciliation_error_usd"]},
                                  indent=2), encoding="utf-8")
        print(f"Deterministic rerun matched saved replication: {path}", flush=True)


if __name__ == "__main__":
    main()
