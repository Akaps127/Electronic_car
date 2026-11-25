from __future__ import annotations

import argparse
import hashlib
import json
import os
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np
import pandas as pd

from final_integration_doe_audit import ARMS, OUT, SELECTED, configs_for_point

ROOT = Path(__file__).resolve().parents[1]
DESIGN = ROOT / "reports" / "exp8_doe_design.csv"
CENTERS = ROOT / "reports" / "exp5_centers.csv"
POOL_DIR = ROOT / "data" / "derived" / "twin_pools"
RESULTS = OUT / "doe_lambda_runs.csv"
PILOT = OUT / "doe_lambda_pilot.csv"
SEED = 81
REPS = 30
WORKERS = max(1, min(14, (os.cpu_count() or 2) - 1))
_POOL_CACHE: dict[int, dict] = {}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def get_pool(point: int, row: dict):
    from battery_triage.m4_voi.voi import Economics
    from battery_triage.m9_twin.pool import build_pool, load_pool, save_pool

    path = POOL_DIR / f"ndoe_{point}.npz"
    if path.exists():
        return load_pool(str(path))
    oof = pd.read_parquet(ROOT / "data" / "derived" / "m2_oof_predictions.parquet")
    eco = Economics(v_ru=19.4 / 2 * float(row["v_ru_mult"]),
                    penalty_mult=float(row["penalty_mult"]))
    pool = build_pool(oof, n=2000, seed=300 + point, p_bms=0.5,
                      miscal=float(row["miscal"]), eco=eco, K=400)
    save_pool(pool, str(path))
    return pool


def make_jobs(points: list[int], reps: range) -> list[dict]:
    design = pd.read_csv(DESIGN).set_index("point")
    centers = pd.read_csv(CENTERS)
    jobs = []
    for point in points:
        row = design.loc[point].to_dict()
        cfgs = configs_for_point({"point": point, **row}, centers, centers)
        for rep in reps:
            for arm, cfg in cfgs.items():
                jobs.append({"point": point, "rep": rep, "arm": arm, "config": cfg})
    return jobs


def run_one(job: dict) -> dict:
    from battery_triage.m9_twin.network_twin import NetConfig, NetTwin, summarize

    point, rep, arm = int(job["point"]), int(job["rep"]), str(job["arm"])
    cfg0 = job["config"]
    cfg = dict(cfg0)
    cfg["equip"] = cfg.pop("equipment")
    cfg["lam"] = cfg.pop("lambda_prices")
    equipment_cost_per_day = float(cfg.pop("equipment_cost_per_day"))
    for metadata_key in ("seed", "pool_seed", "pool_n"):
        cfg.pop(metadata_key)
    pool = _POOL_CACHE.get(point)
    if pool is None:
        row = pd.read_csv(DESIGN).set_index("point").loc[point].to_dict()
        pool = get_pool(point, row)
        _POOL_CACHE[point] = pool
    tw = NetTwin(NetConfig(**cfg), pool, seed=SEED, rep=rep).run()
    total, years = summarize(tw)
    days = cfg0["days"]
    revenue = sum(float(r[6]) for r in tw.rec if r[3] < days * 24.0)
    refused_margin = sum(float(r[2]) for r in tw.refused)
    terminal_value = total["terminal_per_day"] * days
    booked_costs = sum(sum(v.values()) for v in tw.cost_by_year.values())
    hold_cost = 0.0
    for r in tw.rec:
        hold_cost += cfg0["hold_day"] / 24.0 * max(0.0, min(r[4], days * 24.0) - r[2])
    for u in tw.unlab.values():
        hold_cost += cfg0["hold_day"] / 24.0 * max(0.0, days * 24.0 - u[1])
    transport_cost = (sum(float(r[8]) for r in tw.rec)
                      + sum(float(u[2]) for u in tw.unlab.values())
                      + sum(float(r[3]) for r in tw.refused))
    reconstructed = (revenue + refused_margin + terminal_value - booked_costs
                     - hold_cost - transport_cost) / days - equipment_cost_per_day
    return {
        "point": point, "rep": rep, "arm": arm,
        "net_terminal_per_day": total["net_terminal_per_day"] - equipment_cost_per_day,
        "net_operating_per_day": total["net_per_day"] - equipment_cost_per_day,
        "terminal_per_day": total["terminal_per_day"],
        "equipment_cost_per_day": equipment_cost_per_day,
        "arrivals": total["arrivals"], "refused": total["refused"],
        "unlabelled_end": total["unlabelled_end"],
        "days_to_label": total["days_to_label"], "over_rate": total["over_rate"],
        "storage_end": total["storage_end"],
        "sale_value_per_day": revenue / days,
        "refused_margin_per_day": refused_margin / days,
        "booked_cost_per_day": booked_costs / days,
        "holding_cost_per_day": hold_cost / days,
        "transport_cost_per_day": transport_cost / days,
        "net_reconstructed_per_day": reconstructed,
        "accounting_residual": reconstructed - (total["net_terminal_per_day"] - equipment_cost_per_day),
        "lambda_cash_deduction": 0.0,
        "F_per_day": sum(y["F_per_day"] * (pd.Timestamp(str(y["year"] + 1) + "-01-01") - pd.Timestamp(str(y["year"]) + "-01-01")).days for y in years) / days,
        "M_per_day": sum(y["M_per_day"] * (pd.Timestamp(str(y["year"] + 1) + "-01-01") - pd.Timestamp(str(y["year"]) + "-01-01")).days for y in years) / days,
        "now_share": float(np.nanmean([y["now_share"] for y in years])),
        "util_F": float(np.nanmean([y["util_F"] for y in years])),
        "util_R": float(np.nanmean([y["util_R"] for y in years])),
        "storage_mean": float(np.nanmean([y["storage_mean"] for y in years])),
        "storage_max": max(y["storage_max"] for y in years),
    }


def ensure_pools(points: list[int]) -> dict:
    design = pd.read_csv(DESIGN).set_index("point")
    POOL_DIR.mkdir(parents=True, exist_ok=True)
    hashes = {}
    for point in points:
        path = POOL_DIR / f"ndoe_{point}.npz"
        if not path.exists():
            row = design.loc[point].to_dict()
            get_pool(point, row)
        hashes[str(point)] = sha256(path)
    return hashes


def checkpoint_run(points: list[int], reps: range, output: Path) -> None:
    prior = pd.read_csv(output) if output.exists() else pd.DataFrame()
    done = set(zip(prior.point.astype(int), prior.rep.astype(int), prior.arm)) if len(prior) else set()
    jobs = [j for j in make_jobs(points, reps) if (j["point"], j["rep"], j["arm"]) not in done]
    print(f"queued {len(jobs)}; already checkpointed {len(done)}", flush=True)
    start = time.time()
    if not jobs:
        return
    with ProcessPoolExecutor(max_workers=WORKERS) as pool:
        futs = [pool.submit(run_one, j) for j in jobs]
        rows = prior.to_dict("records") if len(prior) else []
        for i, fut in enumerate(as_completed(futs), start=1):
            rows.append(fut.result())
            if i % 4 == 0 or i == len(jobs):
                pd.DataFrame(rows).sort_values(["point", "rep", "arm"]).to_csv(output, index=False)
                elapsed = time.time() - start
                print(f"{i}/{len(jobs)} new runs; elapsed {elapsed/60:.1f} min; "
                      f"rate {i/max(elapsed,1):.2f}/s", flush=True)


def main() -> None:
    global WORKERS
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=("pilot", "run"))
    parser.add_argument("--workers", type=int, default=WORKERS)
    args = parser.parse_args()
    WORKERS = max(1, args.workers)
    points = [p for p, _ in SELECTED]
    pool_hashes = ensure_pools(points)
    manifest_path = OUT / "doe_run_manifest.json"
    manifest = {"seed": SEED, "reps": REPS, "workers": WORKERS,
                "frozen_points": points, "pool_hashes": pool_hashes,
                "pool_definition": "exp8_network_doe._build; n=2000, seed=300+point, p_bms=0.5, K=400",
                "pilot_first": True, "arm_order": list(ARMS)}
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    if args.stage == "pilot":
        checkpoint_run([5], range(1), PILOT)
    else:
        if not PILOT.exists() or len(pd.read_csv(PILOT)) != 4:
            raise RuntimeError("Run the four-cell point-5 pilot first and inspect accounting residuals.")
        pilot = pd.read_csv(PILOT)
        if pilot.accounting_residual.abs().max() > 1e-6:
            raise AssertionError("Pilot accounting reconstruction residual exceeds 1e-6 USD/day")
        checkpoint_run(points, range(REPS), RESULTS)


if __name__ == "__main__":
    main()

