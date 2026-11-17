"""Paired C2 follow-up experiments. Writes only under improvement_12/followup."""
from __future__ import annotations

import argparse
import datetime as dt
import os
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import psutil

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from exp7_network_twin import inputs
from battery_triage.m9_twin.network_twin import NetConfig, NetTwin, summarize
from battery_triage.m9_twin.pool import load_pool

OUT = Path(os.environ.get("ISSUE12_OUTPUT_DIR", str(ROOT / "reports" / "improvement_12" / "followup")))
POOL_PATH = ROOT / "data" / "derived" / "twin_pools" / "net_base.npz"
S1_STORAGE = {"KECO_SH": 1253, "KECO_HS": 1253, "KECO_JE": 1253, "KECO_DS": 1252, "POHANG": 3000}
SEED_ROOT = 71
_POOL = None
_INPUTS = None


def _resources():
    global _POOL, _INPUTS
    if _POOL is None:
        _POOL = load_pool(str(POOL_PATH))
    if _INPUTS is None:
        _INPUTS = inputs("base")
    return _POOL, _INPUTS


def _atomic_upsert(path: Path, rows, keys: list[str]):
    """Persist complete result rows atomically; an unfinished rep is rerun from its start."""
    frame = pd.DataFrame(rows)
    if path.exists():
        previous = pd.read_csv(path)
        frame = pd.concat([previous, frame], ignore_index=True)
    frame = frame.drop_duplicates(keys, keep="last")
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", newline="", encoding="utf-8") as handle:
        frame.to_csv(handle, index=False)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp, path)


def _append_progress(row):
    path = OUT / "execution_progress.csv"
    pd.DataFrame([row]).to_csv(path, mode="a", header=not path.exists(), index=False)
    with path.open("ab") as handle:
        handle.flush()
        os.fsync(handle.fileno())


def _run_one(scenario: str, rep: int, variant: str, horizon: int):
    pool, (equip, assign, lam_des, _, eq_cost) = _resources()
    if scenario == "S1":
        start, days, storage, horizon_days = "2027-01-01", 2556, S1_STORAGE, 7
    elif scenario == "S0_2030":
        start, days, storage, horizon_days = "2030-01-01", 365, None, horizon
    elif scenario == "S0_2033":
        start, days, storage, horizon_days = "2033-01-01", 365, None, horizon
    elif scenario == "S0_7yr":
        start, days, storage, horizon_days = "2027-01-01", 2556, None, 7
    else:
        raise ValueError(scenario)

    cfg_kw = dict(policy="P4" if variant == "P4" else "MILP", routing="R0", case="base",
                  start=start, days=days, equip=equip, assign=assign, storage=storage)
    if variant == "P4":
        cfg_kw["lam"] = lam_des
    else:
        cfg_kw.update(horizon_days=horizon_days, milp_calendar_horizon=True,
                      milp_objective={"C2-Base": "base", "C2-A": "sale", "C2-B": "future"}[variant])
        if variant == "C2-B":
            cfg_kw["lam"] = lam_des
    tw = NetTwin(NetConfig(**cfg_kw), pool, seed=SEED_ROOT, rep=rep)
    tw.issue12_labels = []
    tw.issue12_plan_calls = 0
    tw.issue12_candidate_sum = 0
    tw.issue12_candidate_max = 0
    tw.issue12_solver_sum = 0.0
    tw.issue12_solver_max = 0.0
    proc = psutil.Process(os.getpid())
    started = time.monotonic()
    cpu_started = sum(proc.cpu_times()[:2])
    max_rss = proc.memory_info().rss
    original_label = NetTwin.label
    original_plan = NetTwin._plan

    def ledger_label(self, pid, i, how, value, cost, t_lab, over=False):
        self.issue12_labels.append((int(i), str(how), float(cost), float(t_lab)))
        return original_label(self, pid, i, how, value, cost, t_lab, over)

    def progress_plan(self, c, k, rng):
        nonlocal max_rss
        n_candidates = len(c.wait)
        plan_started = time.perf_counter()
        result = original_plan(self, c, k, rng)
        plan_seconds = time.perf_counter() - plan_started
        self.issue12_plan_calls += 1
        self.issue12_candidate_sum += n_candidates
        self.issue12_candidate_max = max(self.issue12_candidate_max, n_candidates)
        self.issue12_solver_sum += plan_seconds
        self.issue12_solver_max = max(self.issue12_solver_max, plan_seconds)
        if self.issue12_plan_calls % 250 == 0:
            rss = proc.memory_info().rss
            max_rss = max(max_rss, rss)
            elapsed = time.monotonic() - started
            cpu_now = sum(proc.cpu_times()[:2])
            stamp = dt.datetime.now().astimezone().isoformat(timespec="seconds")
            progress = dict(timestamp=stamp, scenario=scenario, variant=variant, rep=rep,
                            horizon_days=horizon_days, milp_replans=self.issue12_plan_calls,
                            elapsed_seconds=elapsed, process_cpu_seconds=cpu_now - cpu_started,
                            rss_mb=rss / 1024**2, peak_rss_mb=max_rss / 1024**2,
                            candidate_mean=self.issue12_candidate_sum / self.issue12_plan_calls,
                            candidate_max=self.issue12_candidate_max,
                            mean_plan_wall_seconds=self.issue12_solver_sum / self.issue12_plan_calls,
                            max_plan_wall_seconds=self.issue12_solver_max)
            print("  " + ", ".join(f"{k}={v}" for k, v in progress.items()), flush=True)
            _append_progress(progress)
        return result

    NetTwin.label = ledger_label
    NetTwin._plan = progress_plan
    then = time.time()
    try:
        tw.run()
    finally:
        NetTwin.label = original_label
        NetTwin._plan = original_plan
    wall = time.time() - then
    cpu_seconds = sum(proc.cpu_times()[:2]) - cpu_started
    max_rss = max(max_rss, proc.memory_info().rss)
    total, years = summarize(tw)
    if scenario == "S0_2030":
        yearly_cost = float(eq_cost[2030] / 365.0)
    elif scenario == "S0_2033":
        yearly_cost = float(eq_cost[2033] / 365.0)
    else:
        yearly_cost = float(np.mean([eq_cost[y] for y in range(2027, 2034)]) / 365.0)
    # Paired decision ledger for a cost reconciliation independent of summarize().
    tier1 = sum(18.2 if pool["has_bms"][i] else 3.0 for i, _, _, _ in tw.issue12_labels)
    direct = sum(max(0.0, c - (18.2 if pool["has_bms"][i] else 3.0))
                 for i, _, c, _ in tw.issue12_labels)
    f_cost = sum(max(0.0, c - (18.2 if pool["has_bms"][i] else 3.0))
                 for i, how, c, _ in tw.issue12_labels if how == "F")
    m_cost = sum(max(0.0, c - (18.2 if pool["has_bms"][i] else 3.0))
                 for i, how, c, _ in tw.issue12_labels if how == "M")
    T = days * 24.0
    held = 5.5 / 24.0 * (
        sum(max(0.0, min(r[4], T) - r[2]) for r in tw.rec)
        + sum(max(0.0, T - u[1]) for u in tw.unlab.values())
    )
    transport = (sum(r[8] for r in tw.rec) + sum(u[2] for u in tw.unlab.values())
                 + sum(r[3] for r in tw.refused))
    refused_cost = len(tw.refused) * tw.cfg.c_out
    net_rebuilt = (sum(r[6] for r in tw.rec) + sum(r[2] for r in tw.refused)
                   - sum(r[7] for r in tw.rec) - held - transport)
    cost_error = net_rebuilt / days - total["net_per_day"]
    assert abs(cost_error) < 0.02, f"cost reconciliation error={cost_error:.4f}"

    ident = dict(scenario=scenario, variant=variant, horizon_days=horizon_days, rep=rep,
                 seed_root=SEED_ROOT, policy=total["policy"], routing=total["routing"])
    total_row = dict(**ident, arrivals=total["arrivals"], refused=total["refused"],
                     refusal_rate=total["refused"] / max(1, total["arrivals"]),
                     net_per_day=total["net_per_day"], net_terminal_per_day=total["net_terminal_per_day"],
                     net_after_equipment=total["net_per_day"] - yearly_cost,
                     net_terminal_after_equipment=total["net_terminal_per_day"] - yearly_cost,
                     terminal_per_day=total["terminal_per_day"], terminal_excluded_net=total["net_per_day"],
                     days_to_label=total["days_to_label"],
                     F_per_day=sum(y["F_per_day"] * ((dt.date(y["year"] + 1, 1, 1) -
                                                       dt.date(y["year"], 1, 1)).days)
                                   for y in years) / days,
                     M_per_day=sum(y["M_per_day"] * ((dt.date(y["year"] + 1, 1, 1) -
                                                       dt.date(y["year"], 1, 1)).days)
                                   for y in years) / days,
                     solve_mean=total["solve_mean"],
                     solve_max=total["solve_max"], wall_seconds=wall, tier1_cost_per_day=tier1 / days,
                     F_test_cost_per_day=f_cost / days, M_test_cost_per_day=m_cost / days,
                     total_direct_cost_per_day=direct / days, holding_cost_per_day=held / days,
                     transport_cost_per_day=transport / days, outsourced_cost_per_day=refused_cost / days,
                     storage_end=total["storage_end"], unlabelled_end=total["unlabelled_end"],
                     accounting_error_per_day=cost_error, process_cpu_seconds=cpu_seconds,
                     peak_rss_mb=max_rss / 1024**2,
                     candidate_mean=tw.issue12_candidate_sum / max(1, tw.issue12_plan_calls),
                     candidate_max=tw.issue12_candidate_max,
                     mean_plan_wall_seconds=tw.issue12_solver_sum / max(1, tw.issue12_plan_calls),
                     max_plan_wall_seconds=tw.issue12_solver_max,
                     completed_at=dt.datetime.now().astimezone().isoformat(timespec="seconds"))
    year_rows = []
    for y in years:
        year_rows.append(dict(**ident, year=y["year"], net_per_day=y["net_per_day"],
                              terminal_excluded_net_per_day=y["net_per_day"],
                              days_to_label=y["days_to_label"], F_per_day=y["F_per_day"],
                              M_per_day=y["M_per_day"], now_share=y["now_share"],
                              util_F=y["util_F"], util_R=y["util_R"],
                              storage_mean=y["storage_mean"], storage_max=y["storage_max"],
                              unlabelled_end=y["unlabelled_end"], refused=y["refused"],
                              net_after_equipment_per_day=y["net_per_day"] - eq_cost[y["year"]] / 365.0))
    center_rows = []
    if scenario == "S1":
        for j, c in enumerate(tw.C):
            center_rows.append(dict(**ident, center=c.id, capacity=S1_STORAGE[c.id],
                                    storage_end=c.occ, storage_max=int(np.max([r[j + 1] for r in tw.daily]))
                                    if tw.daily else 0,
                                    refused=sum(r[1] == j for r in tw.refused),
                                    queue_end=len(c.wait) + len(c.qF) + len(c.qM)))
    return total_row, year_rows, center_rows


def run(scenarios: list[str], variants: list[str], horizons: list[int], reps: list[int]):
    OUT.mkdir(parents=True, exist_ok=True)
    exp_path = OUT / "issue12_followup_experiments.csv"
    yearly_path = OUT / "issue12_followup_yearly.csv"
    s1_path = OUT / "issue12_followup_s1.csv"
    seen = set()
    if exp_path.exists():
        old = pd.read_csv(exp_path)
        seen = set(zip(old.scenario, old.variant, old.horizon_days, old.rep))
    for scenario in scenarios:
        for variant in variants:
            hs = [7] if variant == "P4" or scenario in ("S1", "S0_7yr") else horizons
            for horizon in hs:
                for rep in reps:
                    key = (scenario, variant, horizon, rep)
                    if key in seen:
                        continue
                    print(f"start {key}", flush=True)
                    total, years, centers = _run_one(scenario, rep, variant, horizon)
                    ident_cols = ["scenario", "variant", "horizon_days", "rep"]
                    _atomic_upsert(yearly_path, years, ident_cols + ["year"])
                    if centers:
                        _atomic_upsert(s1_path, centers, ident_cols + ["center"])
                    # The aggregate row is the completion marker, written last.
                    _atomic_upsert(exp_path, [total], ident_cols)
                    seen.add(key)
                    print(f"done {key} net={total['net_per_day']:.2f} term={total['net_terminal_per_day']:.2f} "+
                          f"days={total['days_to_label']:.3f} wall={total['wall_seconds']/60:.1f}m", flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--scenarios", default="S0_2030,S0_2033")
    p.add_argument("--variants", default="P4,C2-Base,C2-A,C2-B")
    p.add_argument("--horizons", default="7")
    p.add_argument("--reps", type=int, default=1, help="Run replications 0 through reps-1")
    p.add_argument("--rep-ids", default="", help="Explicit comma-separated rep IDs override --reps")
    a = p.parse_args()
    run(a.scenarios.split(","), a.variants.split(","), [int(x) for x in a.horizons.split(",")],
        [int(x) for x in a.rep_ids.split(",")] if a.rep_ids else list(range(a.reps)))
