"""Replay missing Issue 9 factorial cells under corrected M9 accounting."""
from __future__ import annotations

import datetime as dt
import json
import multiprocessing as mp
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "accounting_reconciliation" / "phase2"
POOL_PATH = ROOT / "data" / "derived" / "twin_pools" / "net_base.npz"
YEARS = list(range(2027, 2034))
DAYS = (dt.date(2034, 1, 1) - dt.date(2027, 1, 1)).days
SEED = 71
REPS = 30
STORAGE = {"KECO_SH": 1253, "KECO_HS": 1253, "KECO_JE": 1253, "KECO_DS": 1252, "POHANG": 3000}
_POOL = None
_INPUTS = None


def run_one(job):
    global _POOL, _INPUTS
    from battery_triage.m10_network import network as net
    from battery_triage.m9_twin.factorial import p0_r2_wait_score
    from battery_triage.m9_twin.network_twin import NetConfig, NetTwin, summarize
    from battery_triage.m9_twin.pool import load_pool
    if _POOL is None:
        _POOL = load_pool(str(POOL_PATH))
    if _INPUTS is None:
        centers = pd.read_csv(ROOT / "reports" / "exp5_centers.csv")
        plan = pd.read_csv(ROOT / "reports" / "exp5_plan.csv").set_index(["case", "year"])
        equipment, assignment, lam, costs = {}, {}, {}, {}
        for year in YEARS:
            rows = centers[(centers.case == "base") & (centers.year == year)].set_index("center")
            equipment[year] = {cid: (int(r.pack_ch), int(r.racks), int(r.workers)) for cid, r in rows.iterrows()}
            lam[year] = {cid: (float(r.lam_F), float(r.lam_M)) for cid, r in rows.iterrows()}
            a = np.zeros((len(net.SIDO), len(rows)))
            for j, (_, row) in enumerate(rows.iterrows()):
                for sido in str(row.sido).split(", "):
                    if sido in net.SIDO:
                        a[net.SIDO.index(sido), j] = 1
            assignment[year] = a
            costs[year] = float(plan.loc[("base", year), "equip_total"])
        _INPUTS = equipment, assignment, lam, costs
    scenario, policy, routing, rep = job
    equipment, assignment, lam, yearly_costs = _INPUTS
    cfg = NetConfig(policy=policy, routing=routing, case="base", start="2027-01-01", days=DAYS,
                    equip=equipment, assign=assignment, lam=lam,
                    storage=STORAGE if scenario == "S1" else None)
    if policy == "P0" and routing == "R2":
        class P0AwareTwin(NetTwin):
            def route(self, s, i, tm):
                best, arg = -float("inf"), 0
                for j, c in enumerate(self.C):
                    rF = c.rate_per_day("F", tm)
                    wF = (len(c.qF) + c.transit) / rF if rF > 0 else float("inf")
                    score = p0_r2_wait_score(has_bms=bool(self.P["has_bms"][i]),
                                              tier1=self.cfg.tier1, wait_days=wF,
                                              hold_day=self.cfg.hold_day)
                    score -= self.tr[s, j]
                    if score > best:
                        best, arg = score, j
                return arg
        twin = P0AwareTwin(cfg, _POOL, seed=SEED, rep=rep)
    else:
        twin = NetTwin(cfg, _POOL, seed=SEED, rep=rep)
    start = time.time()
    twin.run()
    total, yearly = summarize(twin)
    T = cfg.days * 24.0
    terminal = sum(float(twin.P[f"v{int(twin.P['route1'][u[4]])}"][u[4]]) for u in twin.unlab.values())
    sale = sum(float(r[6]) for r in twin.rec)
    refused_margin = sum(float(r[2]) for r in twin.refused)
    refused_n = len(twin.refused)
    transport = sum(float(r[8]) for r in twin.rec) + sum(float(u[2]) for u in twin.unlab.values()) + sum(float(r[3]) for r in twin.refused)
    h = cfg.hold_day / 24.0
    holding = sum(h * max(0.0, min(r[4], T) - r[2]) for r in twin.rec)
    holding += sum(h * max(0.0, T - u[1]) for u in twin.unlab.values())
    costs = {}
    for year_cost in twin.cost_by_year.values():
        for category, amount in year_cost.items():
            costs[category] = costs.get(category, 0.0) + float(amount)
    tier1 = costs.get("tier1_bms", 0.0) + costs.get("tier1_pulse", 0.0)
    inspect_f, inspect_m = costs.get("inspection_F", 0.0), costs.get("inspection_M", 0.0)
    equipment_day = float(np.mean(list(yearly_costs.values())) / 365.0)
    legacy_test = sum(float(r[7]) for r in twin.rec)
    legacy_net = sale + refused_margin + terminal - legacy_test - holding - transport
    corrected_net = sale + refused_margin + terminal - tier1 - inspect_f - inspect_m - holding - transport
    row = dict(scenario=scenario, policy=policy, routing=routing, rep=rep, seed=SEED,
               arrivals=total["arrivals"], refused=refused_n, unlabelled_end=total["unlabelled_end"],
               days_to_label=total["days_to_label"], over_rate=total["over_rate"], storage_end=total["storage_end"],
               terminal_value_total=terminal, sale_value_total=sale, outsourced_net_margin_total=refused_margin,
               outsourced_service_cost_total=refused_n * cfg.c_out,
               holding_cost_total=holding, transport_cost_total=transport,
               tier1_bms_cost_total=costs.get("tier1_bms", 0.0), tier1_pulse_cost_total=costs.get("tier1_pulse", 0.0),
               inspection_F_cost_total=inspect_f, inspection_M_cost_total=inspect_m,
               legacy_test_cost_total=legacy_test, omitted_cost_per_day=(tier1+inspect_f+inspect_m-legacy_test)/DAYS,
               equipment_cost_per_day=equipment_day,
               legacy_net_terminal_after_equipment_per_day=legacy_net/DAYS-equipment_day,
               corrected_net_terminal_after_equipment_per_day=corrected_net/DAYS-equipment_day,
               accounting_residual_per_day=corrected_net/DAYS-total["net_terminal_per_day"],
               full_tests=sum(r[5] == "F" for r in twin.rec), module_tests=sum(r[5] == "M" for r in twin.rec),
               wall_seconds=time.time()-start)
    return row


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    chk = OUT / "issue09_checkpoints"
    chk.mkdir(exist_ok=True)
    jobs = [(scenario, policy, routing, rep)
            for scenario in ("S0", "S1")
            for policy, routing in (("P0", "R1"), ("P0", "R2"), ("P4", "R1"))
            for rep in range(REPS)]
    pending = [j for j in jobs if not (chk / f"{j[0]}_{j[1]}_{j[2]}_{j[3]:02d}.json").exists()]
    start = time.time()
    if pending:
        with mp.Pool(6) as pool:
            for n, row in enumerate(pool.imap_unordered(run_one, pending), 1):
                (chk / f"{row['scenario']}_{row['policy']}_{row['routing']}_{row['rep']:02d}.json").write_text(
                    json.dumps(row, allow_nan=True), encoding="utf-8")
                if n % 5 == 0 or n == len(pending):
                    print(f"Issue 9 replay: {n}/{len(pending)} new runs in {time.time()-start:.1f}s", flush=True)
    rows = [json.loads((chk / f"{s}_{p}_{r}_{rep:02d}.json").read_text(encoding="utf-8"))
            for s, p, r, rep in jobs]
    pd.DataFrame(rows).sort_values(["scenario", "policy", "routing", "rep"]).to_csv(OUT / "issue09_replay_runs.csv", index=False)
    (OUT / "issue09_replay_manifest.json").write_text(json.dumps({
        "issue": 9, "seed": SEED, "reps": REPS, "days": DAYS,
        "executed_arms": ["S0/S1 P0/R1", "S0/S1 P0/R2 BMS-aware score", "S0/S1 P4/R1"],
        "reused_arms": ["S0 P4/R2 from Issue 10 replay", "S1 P4/R1 and P4/R2 from exact Issue 8-D event-cost audit"],
        "source_head": "e9f995eb26a1e1a378604e32b523aadc9328541a",
        "script": "scripts/accounting_reconcile_phase2_issue09.py", "runtime_seconds": time.time()-start,
    }, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
