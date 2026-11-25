"""Issue 20: paired R0/R2 boundary experiments over storage and regional shares.

The runner reuses the existing P4/C1 twin and checkpoints completed arm rows so
an interrupted study can resume with the same arguments. It does not edit M9.

Examples:
  uv run python scripts/issue20_routing_boundary.py --stage storage --reps 5 --years 7
  uv run python scripts/issue20_routing_boundary.py --stage demand --reps 30 --years 2033
  uv run python scripts/issue20_routing_boundary.py --stage joint --capacities 0.5,1,2 --shares base,0.6,0.7 --reps 30
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import multiprocessing as mp
import os
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "issue20_routing_boundary" / "followup_7year"
POOL_PATH = ROOT / "data" / "derived" / "twin_pools" / "net_base.npz"
YEARS = tuple(range(2027, 2034))
S1 = {"KECO_SH": 1253, "KECO_HS": 1253, "KECO_JE": 1253,
      "KECO_DS": 1252, "POHANG": 3000}
CAPITAL = ("서울", "인천", "경기")
_POOL = None
_INPUTS = None


def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def _round_capacity(x: float) -> int:
    """Round positive capacity to nearest integer, with halves rounded upward."""
    return int(math.floor(x + 0.5))


def _capacity(multiplier: str) -> dict | None:
    if multiplier == "unlimited":
        return None
    m = float(multiplier)
    return {cid: _round_capacity(n * m) for cid, n in S1.items()}


def _share_profile(share: str) -> np.ndarray:
    from battery_triage.m10_network import network as net

    s = net.sido_share().to_numpy(dtype=float, copy=True)
    capital = np.array([x in CAPITAL for x in net.SIDO])
    if share == "base":
        return s
    if share == "noncapital70":
        s[~capital] *= 0.70 / s[~capital].sum()
        s[capital] *= 0.30 / s[capital].sum()
        return s
    target = float(share)
    if not 0 < target < 1:
        raise ValueError(f"Invalid capital share: {share}")
    s[capital] *= target / s[capital].sum()
    s[~capital] *= (1.0 - target) / s[~capital].sum()
    return s


def _inputs():
    from battery_triage.m10_network import network as net

    centers = pd.read_csv(ROOT / "reports" / "exp5_centers.csv")
    plan = pd.read_csv(ROOT / "reports" / "exp5_plan.csv").set_index(["case", "year"])
    equipment, assignment, prices, costs = {}, {}, {}, {}
    for year in YEARS:
        rows = centers[(centers.case == "base") & (centers.year == year)].set_index("center")
        equipment[year] = {cid: (int(r.pack_ch), int(r.racks), int(r.workers))
                           for cid, r in rows.iterrows()}
        prices[year] = {cid: (float(r.lam_F), float(r.lam_M)) for cid, r in rows.iterrows()}
        a = np.zeros((len(net.SIDO), len(rows)))
        for j, (cid, row) in enumerate(rows.iterrows()):
            for sido in str(row.sido).split(", "):
                if sido in net.SIDO:
                    a[net.SIDO.index(sido), j] = 1.0
        assignment[year] = a
        costs[year] = float(plan.loc[("base", year), "equip_total"])
    return equipment, assignment, prices, costs


def _worker_init():
    global _POOL, _INPUTS
    from battery_triage.m9_twin.pool import load_pool
    _POOL = load_pool(str(POOL_PATH))
    _INPUTS = _inputs()


def _make_jobs(args):
    if args.stage == "storage":
        cells = [(str(x), "base") for x in args.capacities]
    elif args.stage == "demand":
        cells = [("unlimited", str(x)) for x in args.shares]
    else:
        cells = [("0.75", "0.5"), ("3", "0.4")]
    if args.include_noncapital:
        cells.append(("unlimited", "noncapital70"))
    # A seven-year horizon is one scenario cell, not seven independent jobs.
    years = (2033,) if args.years == "7" else (int(args.years),)
    jobs = []
    for capacity, share in cells:
        for year in years:
            for rep in range(args.reps):
                for route in ("R0", "R2"):
                    jobs.append(dict(stage=args.stage, capacity=capacity, share=share,
                                     year=year, years=args.years, route=route, rep=rep,
                                     seed=args.seed, start=f"{year}-01-01" if args.years != "7" else "2027-01-01"))
    if args.max_cells is not None:
        keys = list(dict.fromkeys((x["capacity"], x["share"]) for x in jobs))[:args.max_cells]
        keep = set(keys)
        jobs = [x for x in jobs if (x["capacity"], x["share"]) in keep]
    return jobs


def _run(job):
    from battery_triage.m9_twin.network_twin import NetConfig, NetTwin, summarize

    equipment, assignment, prices, costs = _INPUTS
    if job["years"] == "7":
        year_keys = YEARS
        start = "2027-01-01"
        days = (dt.date(2034, 1, 1) - dt.date(2027, 1, 1)).days
    else:
        year_keys = (job["year"],)
        start = f"{job['year']}-01-01"
        days = (dt.date(job["year"] + 1, 1, 1) - dt.date(job["year"], 1, 1)).days
    eq = {y: equipment[y] for y in year_keys}
    ass = {y: assignment[y] for y in year_keys}
    lam = {y: prices[y] for y in year_keys}
    # Match the historic Issue 10 annualization: mean annual C1 outlay / 365.
    equip_per_day = float(np.mean([costs[y] for y in year_keys]) / 365.0)
    share_profile = _share_profile(job["share"])
    cfg = NetConfig(policy="P4", routing=job["route"], case="base", start=start,
                    days=days, equip=eq, assign=ass, lam=lam,
                    storage=_capacity(job["capacity"]))
    class ScenarioTwin(NetTwin):
        def daily_rate(self, t):
            from battery_triage.m10_network import network as net
            year = self.year(t)
            return (net.national_demand(year, self.cfg.case) * (1 - self.cfg.direct)
                    * self.cfg.volume / 365.0 * share_profile)

    tw = ScenarioTwin(cfg, _POOL, seed=job["seed"], rep=job["rep"]).run()
    total, annual = summarize(tw)
    yearly_net = total["net_terminal_per_day"] - equip_per_day
    horizon = days * 24.0
    label_value = sum(float(r[6]) for r in tw.rec)
    outsource_margin = sum(float(r[2]) for r in tw.refused)
    outsource_fee = len(tw.refused) * cfg.c_out
    inspection_cost = sum(sum(v.values()) for v in tw.cost_by_year.values())
    holding_cost = cfg.hold_day / 24.0 * (
        sum(max(0.0, min(float(r[4]), horizon) - float(r[2])) for r in tw.rec)
        + sum(max(0.0, horizon - float(u[1])) for u in tw.unlab.values()))
    transport_cost = (sum(float(r[8]) for r in tw.rec)
                      + sum(float(u[2]) for u in tw.unlab.values())
                      + sum(float(r[3]) for r in tw.refused))
    terminal_value = total["terminal_per_day"] * days
    rebuilt = (label_value + outsource_margin + outsource_fee - outsource_fee
               - inspection_cost - holding_cost - transport_cost + terminal_value
               - equip_per_day * days)
    row = dict(**job, policy="P4", storage_total=(None if _capacity(job["capacity"]) is None
                                                   else sum(_capacity(job["capacity"]).values())),
               storage_by_center=json.dumps(_capacity(job["capacity"]), ensure_ascii=False, sort_keys=True),
               arrivals=total["arrivals"], refused=total["refused"],
               outsourced_rate=total["refused"] / max(1, total["arrivals"]),
               net_per_day=total["net_per_day"], terminal_per_day=total["terminal_per_day"],
               net_terminal_per_day=total["net_terminal_per_day"], equip_per_day=equip_per_day,
               net_after_equip=total["net_per_day"] - equip_per_day,
               net_terminal_after_equip=yearly_net, days_to_label=total["days_to_label"],
               over_rate=total["over_rate"], unlabelled_end=total["unlabelled_end"],
               label_value_per_day=label_value / days,
               outsource_gross_per_day=(outsource_margin + outsource_fee) / days,
               outsource_fee_per_day=outsource_fee / days,
               inspection_cost_per_day=inspection_cost / days,
               holding_cost_per_day=holding_cost / days,
               transport_cost_per_day=transport_cost / days,
               accounting_rebuilt_per_day=rebuilt / days,
               accounting_residual_per_day=rebuilt / days - yearly_net,
               lambda_source="exp5 base C1 year-specific duals",
               assignment_source="exp5 base C1 fixed assignment; not reoptimized for shares",
               git_hash=os.popen("git rev-parse HEAD").read().strip())
    center_rows = []
    for j, c in enumerate(tw.C):
        records = [r for r in tw.rec if r[0] == j]
        pending = [u for u in tw.unlab.values() if u[0] == j]
        refused = [r for r in tw.refused if r[1] == j]
        center_rows.append(dict(**job, center=c.id, labelled=len(records),
                                unlabelled_end=len(pending), refused=len(refused),
                                full_tests=sum(r[5] == "F" for r in records),
                                module_tests=sum(r[5] == "M" for r in records),
                                transport=sum(r[8] for r in records) + sum(u[2] for u in pending)
                                + sum(r[3] for r in refused),
                                occupancy_max=int(max((x[j + 1] for x in tw.daily), default=0)),
                                storage_capacity=(_capacity(job["capacity"]) or {}).get(c.id, "unlimited")))
    ending_terminal = total["terminal_per_day"] * days
    annual_rows = []
    for item in annual:
        year_days = (dt.date(item["year"] + 1, 1, 1) - dt.date(item["year"], 1, 1)).days
        annual_equip = costs[item["year"]] / year_days
        terminal_credit = ending_terminal if item["year"] == 2033 else 0.0
        annual_record = dict(**job, policy=job["route"], days=year_days,
                                year_net=item["year"])
        annual_rows.append(dict(annual_record, year=item["year"],
                                net_before_equip=item["net_per_day"], equip_per_day=annual_equip,
                                terminal_credit_per_day=terminal_credit / year_days,
                                net_after_equip_terminal=item["net_per_day"] - annual_equip + terminal_credit / year_days,
                                arrivals=item["arrivals"], refused=item["refused"],
                                labelled=item["labelled"], days_to_label=item["days_to_label"],
                                transport_per_pack=item["transport_per_pack"],
                                util_F=item["util_F"], util_R=item["util_R"],
                                storage_mean=item["storage_mean"], storage_max=item["storage_max"],
                                unlabelled_end=item["unlabelled_end"]))
    return row, center_rows, annual_rows


def _append_checkpoint(path: Path, rows: list[dict] | dict) -> None:
    frame = pd.DataFrame([rows] if isinstance(rows, dict) else rows)
    if path.exists():
        columns = pd.read_csv(path, nrows=0).columns.tolist()
        frame = frame.reindex(columns=columns)
    frame.to_csv(path, mode="a", header=not path.exists(), index=False)


def _prepare_checkpoint(path: Path, jobs: list[dict], key_cols: list[str]) -> None:
    """One-time cleanup of stale same-key rows before a resumable batch."""
    if not path.exists() or not jobs:
        return
    existing = pd.read_csv(path)
    keys = set(tuple(str(j[c]) for c in key_cols) for j in jobs)
    keep = [tuple(str(r[c]) for c in key_cols) not in keys for _, r in existing.iterrows()]
    cleaned = existing.loc[keep]
    if len(cleaned) != len(existing):
        tmp = path.with_name(path.stem + ".rewrite.tmp")
        cleaned.to_csv(tmp, index=False)
        tmp.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", choices=("storage", "demand", "joint"), required=True)
    parser.add_argument("--reps", type=int, default=30)
    parser.add_argument("--years", default="7", help="7 or a single year such as 2033")
    parser.add_argument("--seed", type=int, default=811)
    parser.add_argument("--workers", type=int, default=max(1, min(6, os.cpu_count() or 1)))
    parser.add_argument("--max-cells", type=int)
    parser.add_argument("--capacities", default="0.5,0.75,1,1.25,1.5,2,3,unlimited")
    parser.add_argument("--shares", default="base,0.3,0.4,0.5,0.6,0.7")
    parser.add_argument("--include-noncapital", action="store_true")
    args = parser.parse_args()
    args.capacities = [x.strip() for x in args.capacities.split(",") if x.strip()]
    args.shares = [x.strip() for x in args.shares.split(",") if x.strip()]
    if args.reps < 1 or args.workers < 1:
        parser.error("--reps and --workers must be positive")
    if args.years != "7" and not args.years.isdigit():
        parser.error("--years must be '7' or a calendar year")
    if "1" in args.capacities and _capacity("1") != S1:
        raise AssertionError("1.0x capacity does not reproduce S1")

    OUT.mkdir(parents=True, exist_ok=True)
    results_path, centers_path = OUT / "followup_7year_replications.csv", OUT / "followup_7year_centers.csv"
    jobs = _make_jobs(args)
    old = pd.read_csv(results_path) if results_path.exists() else pd.DataFrame()
    key_cols = ["stage", "capacity", "share", "year", "years", "route", "rep", "seed"]
    done = set()
    if not old.empty and "accounting_residual_per_day" in old.columns:
        verified = old[pd.to_numeric(old.accounting_residual_per_day, errors="coerce").abs() < 1e-6]
        done = set(tuple(str(r[c]) for c in key_cols) for _, r in verified.iterrows())
    todo = [j for j in jobs if tuple(str(j[c]) for c in key_cols) not in done]
    print(f"Issue 20 {args.stage}: {len(jobs)} arms planned, {len(todo)} remaining; "
          f"{args.reps} reps, years={args.years}, seed={args.seed}", flush=True)
    if not todo:
        print("All requested arm rows are already checkpointed.")
        return
    _prepare_checkpoint(results_path, todo, key_cols)
    _prepare_checkpoint(centers_path, todo, key_cols)
    manifest_path = OUT / "run_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {"runs": []}
    run_record = {"stage": args.stage, "reps": args.reps, "years": args.years,
                  "seed": args.seed, "capacities": args.capacities, "shares": args.shares,
                  "include_noncapital": args.include_noncapital, "max_cells": args.max_cells,
                  "workers": args.workers, "commit": os.popen("git rev-parse HEAD").read().strip(),
                  "status": "running",
                  "hashes": {p.relative_to(ROOT).as_posix(): _sha(p) for p in
                             [Path(__file__), ROOT / "src/battery_triage/m9_twin/network_twin.py",
                              ROOT / "src/battery_triage/m10_network/network.py",
                              POOL_PATH, ROOT / "reports/exp5_centers.csv",
                              ROOT / "reports/exp5_plan.csv"]}}
    manifest["runs"].append(run_record)
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    annual_path = OUT / "followup_7year_annual_replications.csv"
    with mp.Pool(args.workers, initializer=_worker_init) as pool:
        for n, (row, center_rows, annual_rows) in enumerate(pool.imap_unordered(_run, todo, chunksize=1), 1):
            _append_checkpoint(results_path, row)
            _append_checkpoint(centers_path, center_rows)
            _append_checkpoint(annual_path, annual_rows)
            if n == 1 or n % 10 == 0 or n == len(todo):
                print(f"Completed {n}/{len(todo)} arms", flush=True)
    run_record["status"] = "complete"
    run_record["completed_arms"] = len(todo)
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved checkpoints to {results_path}")


if __name__ == "__main__":
    main()
