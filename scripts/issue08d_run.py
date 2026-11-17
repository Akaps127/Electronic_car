from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "issue08_p4_cost_lambda" / "issue08d_accounting"
SOURCE_ROOT = Path(os.environ.get("ISSUE08D_SOURCE_ROOT", ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(SOURCE_ROOT / "src"))

from issue08_common import DAYS, POOL_PATH, SEED, S1_STORAGE, YEARS, inputs

_WORKER_POOL = None
_WORKER_INPUTS = None


def _init_worker():
    global _WORKER_POOL, _WORKER_INPUTS
    from battery_triage.m9_twin.pool import load_pool
    _WORKER_POOL = load_pool(str(POOL_PATH))
    _WORKER_INPUTS = inputs()


def _worker_run(job):
    from battery_triage.m9_twin.network_twin import C_BMS, C_QUICK, NetConfig, NetTwin, summarize

    class AuditedNetTwin(NetTwin):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.refused_tier1_cost = 0.0

        def arrive(self, c, i, s, trans, initial=False):
            if not initial and c.occ >= c.storage and self.cfg.tier1:
                self.refused_tier1_cost += C_BMS if self.P["has_bms"][i] else C_QUICK
            return super().arrive(c, i, s, trans, initial)

    arm, routing, use_lambda, route_lambda, rep = job
    equipment, assign, lambdas, equip_day, _ = _WORKER_INPUTS
    lam = lambdas if use_lambda else {y: {c: (0.0, 0.0) for c in cs} for y, cs in equipment.items()}
    cfg = NetConfig(policy="P4", routing=routing, case="base", start="2027-01-01", days=DAYS,
                    equip=equipment, assign=assign, lam=lam, cost_mult=1.0, storage=S1_STORAGE)
    twin = AuditedNetTwin(cfg, _WORKER_POOL, seed=SEED, rep=rep).run()
    total, annual = summarize(twin)
    T = DAYS * 24.0
    label_cost = sum(float(r[7]) for r in twin.rec)
    labeled_direct = (sum(r[5] == "F" for r in twin.rec) * 26.1
                      + sum(r[5] == "M" for r in twin.rec) * 48.9)
    labeled_tier1 = label_cost - labeled_direct
    tier1_total = sum(amount for categories in twin.cost_by_year.values()
                      for category, amount in categories.items() if category.startswith("tier1_"))
    started_direct = sum(amount for categories in twin.cost_by_year.values()
                         for category, amount in categories.items() if category.startswith("inspection_"))
    omitted_tier1 = tier1_total - labeled_tier1
    omitted_direct = started_direct - labeled_direct
    omitted_total = omitted_tier1 + omitted_direct
    unresolved_tier1 = sum(C_BMS if twin.P["has_bms"][u[4]] else C_QUICK
                           for u in twin.unlab.values()) if cfg.tier1 else 0.0
    in_transit_tier1 = max(0.0, tier1_total - labeled_tier1 - twin.refused_tier1_cost - unresolved_tier1)
    equipment_day = sum(equip_day[y] for y in YEARS) / len(YEARS)
    row = {
        "arm": arm, "routing": routing, "rep": rep, "seed": SEED,
        "legacy_net_per_day": total["net_terminal_per_day"] + omitted_total / DAYS,
        "corrected_net_per_day": total["net_terminal_per_day"],
        "net_after_equipment_per_day": total["net_terminal_per_day"] - equipment_day,
        "omitted_tier1_total": omitted_tier1, "omitted_direct_test_total": omitted_direct,
        "omitted_cost_total": omitted_total, "omitted_cost_per_day": omitted_total / DAYS,
        "tier1_refused": twin.refused_tier1_cost, "tier1_unresolved_end": unresolved_tier1,
        "tier1_in_transit_at_horizon": in_transit_tier1,
        "tier1_total": tier1_total, "tier1_booked_on_label": labeled_tier1,
        "inspection_started_total": started_direct, "inspection_completed_total": labeled_direct,
        "arrivals": total["arrivals"], "refused": total["refused"],
        "unlabelled_end": total["unlabelled_end"], "terminal_value_total": total["terminal_per_day"] * DAYS,
        "labelled_count": len(twin.rec), "full_tests": sum(r[5] == "F" for r in twin.rec),
        "module_tests": sum(r[5] == "M" for r in twin.rec),
        "days_to_label": total["days_to_label"], "over_rate": total["over_rate"],
        "storage_end": total["storage_end"], "equipment_cost_per_day": equipment_day,
    }
    event_rows = [{"arm": arm, "rep": rep, "year_incurred": year,
                   "category": category, "amount_usd": amount,
                   "seed": SEED, "event_count_or_total": "aggregate_cost_usd"}
                  for year, cats in sorted(twin.cost_by_year.items())
                  for category, amount in sorted(cats.items())]
    annual_rows = []
    for yr in annual:
        y = int(yr["year"])
        annual_rows.append({"arm": arm, "rep": rep, "year": y,
                            "legacy_net": yr["net"] + sum(twin.cost_by_year.get(y, {}).values()),
                            "corrected_net": yr["net"],
                            "omitted_cost": sum(twin.cost_by_year.get(y, {}).values()),
                            "year_days": (min(T, (pd.Timestamp(f"{y+1}-01-01") - pd.Timestamp("2027-01-01")).days * 24)
                                          - max(0, (pd.Timestamp(f"{y}-01-01") - pd.Timestamp("2027-01-01")).days * 24)) / 24})
    return row, event_rows, annual_rows


def run(reps: int, resume: bool = True, workers: int = 6):
    OUT.mkdir(parents=True, exist_ok=True)
    raw_path = OUT / "replications.csv"
    event_path = OUT / "cost_events.csv"
    year_path = OUT / "annual.csv"
    done = set()
    rows = pd.read_csv(raw_path).to_dict("records") if resume and raw_path.exists() else []
    events = pd.read_csv(event_path).to_dict("records") if resume and event_path.exists() else []
    annual_rows = pd.read_csv(year_path).to_dict("records") if resume and year_path.exists() else []
    done = {(r["arm"], int(r["rep"])) for r in rows}
    specs = [
        ("R1_lambda0", "R1", False, False),
        ("R1_C1lambda", "R1", True, False),
        ("R2_lambda0", "R2", False, False),
        ("R2_C1lambda", "R2", True, True),
    ]
    jobs = [(arm, routing, use_lambda, route_lambda, rep)
            for arm, routing, use_lambda, route_lambda in specs
            for rep in range(reps) if (arm, rep) not in done]
    started = time.time()
    with ProcessPoolExecutor(max_workers=workers, mp_context=mp.get_context("spawn"),
                             initializer=_init_worker) as executor:
        futures = {executor.submit(_worker_run, job): job for job in jobs}
        for n, future in enumerate(as_completed(futures), 1):
            job = futures[future]
            row, new_events, new_annual = future.result()
            rows.append(row); events.extend(new_events); annual_rows.extend(new_annual)
            pd.DataFrame(rows).to_csv(raw_path, index=False)
            pd.DataFrame(events).to_csv(event_path, index=False)
            pd.DataFrame(annual_rows).to_csv(year_path, index=False)
            print(f"{n}/{len(jobs)} {job[0]} rep={job[4]} corrected={row['corrected_net_per_day']:.2f}/d "
                  f"omitted={row['omitted_cost_per_day']:.2f}/d elapsed={time.time()-started:.0f}s", flush=True)
    return pd.DataFrame(rows), pd.DataFrame(events), pd.DataFrame(annual_rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--reps", type=int, default=30)
    parser.add_argument("--no-resume", action="store_true")
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()
    run(args.reps, resume=not args.no_resume, workers=args.workers)
