from __future__ import annotations

import datetime as dt
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from exp7_network_twin import inputs
from battery_triage.m9_twin import network_twin as nt
from battery_triage.m9_twin.network_twin import NetConfig, NetTwin, summarize
from battery_triage.m9_twin.pool import load_pool

POOL = "data/derived/twin_pools/net_base.npz"
P = load_pool(POOL)
EQ, ASSIGN, LAM_D, _, _ = inputs("base")
OUT = ROOT / "reports" / "improvement_12"
OUT.mkdir(parents=True, exist_ok=True)
RUN_FILE = OUT / "issue12_diagnostic_runs.csv"
YEAR_FILE = OUT / "issue12_diagnostic_yearly.csv"

orig_plan = NetTwin._plan


def instrumented_plan(self, c, k, rng):
    stat = self.issue12_stats
    n = len(c.wait)
    stat["plan_calls"] += 1
    stat["max_queue"] = max(stat["max_queue"], n)
    if n > self.cfg.milp_max_wait:
        stat["cap_calls"] += 1
        stat["forced_now"] += n - self.cfg.milp_max_wait
    return orig_plan(self, c, k, rng)


NetTwin._plan = instrumented_plan
orig_label = NetTwin.label


def ledger_label(self, pid, i, how, value, cost, t_lab, over=False):
    self.issue12_label_ledger.append((int(i), how, float(cost)))
    return orig_label(self, pid, i, how, value, cost, t_lab, over)


NetTwin.label = ledger_label


def run_one(year, policy, rep=0):
    days = 365
    kw = dict(
        policy=policy,
        routing="R0",
        case="base",
        start=f"{year}-01-01",
        days=days,
        equip=EQ,
        assign=ASSIGN,
    )
    if policy == "P4":
        kw["lam"] = LAM_D
    tw = NetTwin(NetConfig(**kw), P, seed=71, rep=rep)
    tw.issue12_stats = dict(plan_calls=0, cap_calls=0, forced_now=0, max_queue=0)
    tw.issue12_label_ledger = []
    t0 = time.time()
    tw.run()
    wall = time.time() - t0
    tot, rows = summarize(tw)
    assert len(rows) == 1 and rows[0]["year"] == year

    base = rows[0]
    a = max(0.0, (dt.date(year, 1, 1) - tw.d0).days * 24.0)
    b = min(days * 24.0, (dt.date(year + 1, 1, 1) - tw.d0).days * 24.0)
    ledger = tw.issue12_label_ledger
    assert len(ledger) == len(tw.rec), f"ledger/record mismatch: {len(ledger)} != {len(tw.rec)}"
    year_rec = [(r, entry) for r, entry in zip(tw.rec, ledger) if a <= r[3] < b]
    tier1 = sum(
        min(entry[2], nt.C_BMS if tw.P["has_bms"][entry[0]] else nt.C_QUICK)
        for _, entry in year_rec
    )
    f_cost = sum(
        max(0.0, entry[2] - (nt.C_BMS if tw.P["has_bms"][entry[0]] else nt.C_QUICK))
        for _, entry in year_rec
        if entry[1] == "F"
    )
    m_cost = sum(
        max(0.0, entry[2] - (nt.C_BMS if tw.P["has_bms"][entry[0]] else nt.C_QUICK))
        for _, entry in year_rec
        if entry[1] == "M"
    )
    unlabelled = list(tw.unlab.values())
    h = tw.cfg.hold_day / 24.0
    horizon = days * 24.0
    ua = np.array([u[1] for u in unlabelled])
    utr = np.array([u[2] for u in unlabelled])
    completed_hold = h * np.clip(
        np.minimum(np.array([r[4] for r in tw.rec]), horizon)
        - np.maximum(np.array([r[2] for r in tw.rec]), a),
        0,
        None,
    ).sum()
    open_hold = h * np.clip(b - np.maximum(ua, a), 0, None).sum() if len(ua) else 0.0
    transport = sum(r[8] for r in tw.rec if a <= r[2] < b)
    if len(ua):
        transport += utr[(ua >= a) & (ua < b)].sum()
    revenue = sum(r[6] for r in tw.rec if a <= r[3] < b)
    reconstructed = revenue - tier1 - f_cost - m_cost - completed_hold - open_hold - transport
    result = dict(
        year=year,
        policy=policy,
        rep=rep,
        days=days,
        net_per_day=tot["net_per_day"],
        terminal_per_day=tot["terminal_per_day"],
        net_terminal_per_day=tot["net_terminal_per_day"],
        sale_value=revenue,
        tier1_cost=tier1,
        F_test_cost=f_cost,
        M_test_cost=m_cost,
        holding_cost=completed_hold + open_hold,
        transport_cost=transport,
        reconstructed_net=reconstructed,
        accounting_error=reconstructed - base["net"],
        F_per_day=base["F_per_day"],
        M_per_day=base["M_per_day"],
        now_share=base["now_share"],
        days_to_label=base["days_to_label"],
        util_F=base["util_F"],
        util_R=base["util_R"],
        storage_mean=base["storage_mean"],
        storage_max=base["storage_max"],
        unlabelled_end=tot["unlabelled_end"],
        solve_max=tot["solve_max"],
        solve_mean=tot["solve_mean"],
        wall_sec=wall,
        plan_calls=tw.issue12_stats["plan_calls"],
        cap_calls=tw.issue12_stats["cap_calls"],
        forced_now=tw.issue12_stats["forced_now"],
        max_queue=tw.issue12_stats["max_queue"],
    )
    pd.DataFrame([result]).to_csv(
        RUN_FILE, mode="a", header=not RUN_FILE.exists(), index=False
    )
    pd.DataFrame([dict(**result, accounting_base_net=base["net"])]) .to_csv(
        YEAR_FILE, mode="a", header=not YEAR_FILE.exists(), index=False
    )
    print(
        f"done year={year} policy={policy} rep={rep} wall={wall / 60:.1f}m "
        f"accounting_error={result['accounting_error']:.4f} "
        f"cap_calls={result['cap_calls']} forced={result['forced_now']}",
        flush=True,
    )


for focal_year in [2030, 2033]:
    for focal_policy in ["MILP", "P4"]:
        run_one(focal_year, focal_policy, 0)

print(pd.read_csv(RUN_FILE).to_string(index=False), flush=True)
