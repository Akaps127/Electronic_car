"""Replay Issue 10 controls under event-time M9 accounting.

The exact S1 P4/R2 arm is supplied by the Issue 8-D event-cost audit; this
script executes S0 P4/R0, S0 P4/R2, and S1 P4/R0 with the original seeds.
All new artifacts are isolated under reports/accounting_reconciliation/phase2.
"""
from __future__ import annotations

import datetime as dt
import json
import multiprocessing as mp
import time
from collections import defaultdict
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
STORAGE = {"KECO_SH": 1253, "KECO_HS": 1253, "KECO_JE": 1253,
           "KECO_DS": 1252, "POHANG": 3000}
_POOL = None
_INPUTS = None


def run_one(job):
    global _POOL, _INPUTS
    from battery_triage.m10_network import network as net
    from battery_triage.m9_twin.network_twin import C_BMS, C_QUICK, C_FULL, C_MOD, NetConfig, NetTwin, summarize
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
    scenario, routing, rep = job
    equipment, assignment, lam, yearly_costs = _INPUTS

    class InstrumentedTwin(NetTwin):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.route_counts = defaultdict(int)

        def route(self, s, i, t):
            j = super().route(s, i, t)
            self.route_counts[(self.year(t), self.ids[j], self.sido[s])] += 1
            return j

    cfg = NetConfig(policy="P4", routing=routing, case="base", start="2027-01-01", days=DAYS,
                    equip=equipment, assign=assignment, lam=lam,
                    storage=STORAGE if scenario == "S1" else None)
    start = time.time()
    tw = InstrumentedTwin(cfg, _POOL, seed=SEED, rep=rep).run()
    total, yearly = summarize(tw)
    T = cfg.days * 24.0
    terminal = sum(float(tw.P[f"v{int(tw.P['route1'][u[4]])}"][u[4]]) for u in tw.unlab.values())
    ref_values = sum(float(r[2]) + cfg.c_out for r in tw.refused)
    refusal_count = len(tw.refused)
    transport = float(sum(r[8] for r in tw.rec) + sum(u[2] for u in tw.unlab.values()) + sum(r[3] for r in tw.refused))
    h = cfg.hold_day / 24.0
    holding = sum(h * max(0.0, min(r[4], T) - r[2]) for r in tw.rec)
    holding += sum(h * max(0.0, T - u[1]) for u in tw.unlab.values())
    costs = defaultdict(float)
    for by_year in tw.cost_by_year.values():
        for k, v in by_year.items():
            costs[k] += float(v)
    tier1 = costs["tier1_bms"] + costs["tier1_pulse"]
    inspection = costs["inspection_F"] + costs["inspection_M"]
    # The existing Issue 10 convention annualizes the mean annual plan cost.
    equipment_per_day = float(np.mean([yearly_costs[y] for y in YEARS])) / 365.0
    sale_value = sum(float(r[6]) for r in tw.rec)
    # Legacy accounting booked test fees only for labeled records. Reconstruct
    # that baseline from the same trajectory, then compare against exact costs.
    legacy_test_cost = sum(float(r[7]) for r in tw.rec)
    legacy_net_total = sale_value + ref_values + terminal - legacy_test_cost - holding - transport
    corrected_net_total = sale_value + ref_values + terminal - tier1 - inspection - refusal_count * cfg.c_out - holding - transport
    # Refused values are stored net of c_out in NetTwin, so use their stored
    # net margin directly for both totals, without a second service-fee charge.
    refused_margin = sum(float(r[2]) for r in tw.refused)
    legacy_net_total = sale_value + refused_margin + terminal - legacy_test_cost - holding - transport
    corrected_net_total = sale_value + refused_margin + terminal - tier1 - inspection - holding - transport
    T1_count = sum(v for k, v in costs.items() if k.startswith("tier1_"))
    metrics = {
        "scenario": scenario, "routing": routing, "rep": rep, "seed": SEED,
        "arrivals": total["arrivals"], "refused": refusal_count, "unlabelled_end": total["unlabelled_end"],
        "days_to_label": total["days_to_label"], "over_rate": total["over_rate"],
        "storage_end": total["storage_end"], "terminal_value_total": terminal,
        "sale_value_total": sale_value, "outsourced_margin_total": refused_margin,
        "outsourced_service_cost_total": refusal_count * cfg.c_out,
        "outsourced_transport_total": float(sum(r[3] for r in tw.refused)),
        "holding_cost_total": holding, "transport_cost_total": transport,
        "tier1_bms_cost_total": costs["tier1_bms"], "tier1_pulse_cost_total": costs["tier1_pulse"],
        "inspection_F_cost_total": costs["inspection_F"], "inspection_M_cost_total": costs["inspection_M"],
        "tier1_cost_total": tier1, "inspection_cost_total": inspection,
        "legacy_test_cost_total": legacy_test_cost, "equipment_cost_per_day": equipment_per_day,
        "legacy_net_after_equipment_per_day": legacy_net_total / DAYS - equipment_per_day,
        "corrected_net_after_equipment_per_day": corrected_net_total / DAYS - equipment_per_day,
        "omitted_cost_per_day": (tier1 + inspection - legacy_test_cost) / DAYS,
        "accounting_rebuild_residual_per_day": (corrected_net_total / DAYS - total["net_terminal_per_day"]),
        "full_tests": sum(1 for r in tw.rec if r[5] == "F"),
        "module_tests": sum(1 for r in tw.rec if r[5] == "M"),
        "wall_seconds": time.time() - start,
    }
    for row in yearly:
        row.update(scenario=scenario, routing=routing, rep=rep)
    flows = [dict(scenario=scenario, routing=routing, rep=rep, year=k[0], center=k[1], sido=k[2], routed=v)
             for k, v in tw.route_counts.items()]
    events = [dict(scenario=scenario, routing=routing, rep=rep, year=year, category=category, amount_usd=amount)
              for year, cats in tw.cost_by_year.items() for category, amount in cats.items()]
    tw.route_counts.clear()
    return metrics, yearly, flows, events


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    chk = OUT / "issue10_checkpoints"
    chk.mkdir(exist_ok=True)
    jobs = [(sc, rt, rep) for sc, rt in [("S0", "R0"), ("S0", "R2"), ("S1", "R0")]
            for rep in range(REPS)]
    pending = [j for j in jobs if not (chk / f"{j[0]}_{j[1]}_{j[2]:02d}.json").exists()]
    start = time.time()
    if pending:
        with mp.Pool(6) as pool:
            for n, result in enumerate(pool.imap_unordered(run_one, pending), 1):
                key = result[0]
                (chk / f"{key['scenario']}_{key['routing']}_{key['rep']:02d}.json").write_text(
                    json.dumps(result, allow_nan=True), encoding="utf-8")
                if n % 2 == 0 or n == len(pending):
                    print(f"Issue 10 replay: {n}/{len(pending)} new runs in {time.time()-start:.1f}s", flush=True)
    metrics, yearly, flows, events = [], [], [], []
    for sc, rt, rep in jobs:
        result = json.loads((chk / f"{sc}_{rt}_{rep:02d}.json").read_text(encoding="utf-8"))
        a, b, c, d = result
        metrics.append(a); yearly.extend(b); flows.extend(c); events.extend(d)
    pd.DataFrame(metrics).sort_values(["scenario", "routing", "rep"]).to_csv(OUT / "issue10_replay_runs.csv", index=False)
    pd.DataFrame(yearly).to_csv(OUT / "issue10_replay_yearly.csv", index=False)
    pd.DataFrame(flows).to_csv(OUT / "issue10_replay_routed_flows.csv", index=False)
    pd.DataFrame(events).to_csv(OUT / "issue10_replay_cost_events.csv", index=False)
    manifest = {
        "issue": 10, "seed": SEED, "reps": REPS, "days": DAYS,
        "executed_arms": ["S0 P4/R0", "S0 P4/R2", "S1 P4/R0"],
        "reused_arm": "S1 P4/R2 from exact seed 71 reps 0-29 corrected under 8-D event accounting",
        "storage": STORAGE, "source_head": "e9f995eb26a1e1a378604e32b523aadc9328541a",
        "script": "scripts/accounting_reconcile_phase2_issue10.py", "runtime_seconds": time.time()-start,
        "outputs": ["issue10_replay_runs.csv", "issue10_replay_yearly.csv", "issue10_replay_routed_flows.csv", "issue10_replay_cost_events.csv"],
    }
    (OUT / "issue10_replay_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
