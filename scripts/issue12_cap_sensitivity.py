from __future__ import annotations

import sys
import time
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from exp7_network_twin import inputs
from battery_triage.m9_twin.network_twin import NetConfig, NetTwin, summarize
from battery_triage.m9_twin.pool import load_pool

POOL = "data/derived/twin_pools/net_base.npz"
P = load_pool(POOL)
EQ, ASSIGN, _, _, _ = inputs("base")
OUT = ROOT / "reports" / "improvement_12"
OUT.mkdir(parents=True, exist_ok=True)
OUT_FILE = OUT / "issue12_cap_sensitivity.csv"

orig_plan = NetTwin._plan


def instrumented_plan(self, c, k, rng):
    s = self.issue12_stats
    n = len(c.wait)
    s["plan_calls"] += 1
    s["max_queue"] = max(s["max_queue"], n)
    if n > self.cfg.milp_max_wait:
        s["cap_calls"] += 1
        s["forced_now"] += n - self.cfg.milp_max_wait
    return orig_plan(self, c, k, rng)


NetTwin._plan = instrumented_plan

for year in [2030, 2033]:
    tw = NetTwin(
        NetConfig(
            policy="MILP",
            routing="R0",
            case="base",
            start=f"{year}-01-01",
            days=365,
            equip=EQ,
            assign=ASSIGN,
            milp_max_wait=1200,
        ),
        P,
        seed=71,
        rep=0,
    )
    tw.issue12_stats = dict(plan_calls=0, cap_calls=0, forced_now=0, max_queue=0)
    t0 = time.time()
    tw.run()
    wall = time.time() - t0
    tot, rows = summarize(tw)
    r = rows[0]
    row = dict(
        year=year,
        policy="MILP",
        rep=0,
        max_wait=1200,
        net_per_day=tot["net_per_day"],
        terminal_per_day=tot["terminal_per_day"],
        net_terminal_per_day=tot["net_terminal_per_day"],
        days_to_label=tot["days_to_label"],
        F_per_day=r["F_per_day"],
        M_per_day=r["M_per_day"],
        now_share=r["now_share"],
        util_F=r["util_F"],
        util_R=r["util_R"],
        storage_mean=r["storage_mean"],
        unlabelled_end=tot["unlabelled_end"],
        solve_max=tot["solve_max"],
        solve_mean=tot["solve_mean"],
        wall_sec=wall,
        plan_calls=tw.issue12_stats["plan_calls"],
        cap_calls=tw.issue12_stats["cap_calls"],
        forced_now=tw.issue12_stats["forced_now"],
        max_queue=tw.issue12_stats["max_queue"],
    )
    pd.DataFrame([row]).to_csv(
        OUT_FILE, mode="a", header=not OUT_FILE.exists(), index=False
    )
    print(
        f"done year={year} cap=1200 wall={wall / 60:.1f}m "
        f"net={row['net_per_day']:.1f} forced={row['forced_now']} "
        f"max_queue={row['max_queue']}",
        flush=True,
    )
