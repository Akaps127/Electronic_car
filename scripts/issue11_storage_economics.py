"""Issue 11: paired P4 R0/R1/R2 storage comparison and cost audit.

Reuses C1 plans, shadow prices, pool, S0/S1 storage assumptions, and existing
M9 accounting. No routing or economic rule is changed. New outputs are isolated
under reports/issue11_r2 and existing issue06/exp7 files are never overwritten.

Run: uv run python scripts/issue11_storage_economics.py
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import multiprocessing as mp
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import t

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "issue11_r2"
POOL_PATH = ROOT / "data" / "derived" / "twin_pools" / "net_base.npz"
YEARS = list(range(2027, 2034))
DAYS = (dt.date(2034, 1, 1) - dt.date(2027, 1, 1)).days
REPS = 30
SEED = 71
STORAGE = {
    "S0_unlimited": None,
    "S1_current": {"KECO_SH": 1253, "KECO_HS": 1253, "KECO_JE": 1253,
                   "KECO_DS": 1252, "POHANG": 3000},
}
ROUTES = ("R0", "R1", "R2")
_POOL = None
_INPUTS = None


def _interval(x):
    a = np.asarray(x, float)
    m = float(a.mean())
    h = float(t.ppf(0.975, len(a) - 1) * a.std(ddof=1) / np.sqrt(len(a))) if len(a) > 1 else np.nan
    return m, m - h, m + h


class AuditTwinFactory:
    """Create a NetTwin subclass that observes, but does not alter, decisions."""

    @staticmethod
    def create(cfg, pool, seed, rep):
        from battery_triage.m9_twin.network_twin import NetTwin
        from battery_triage.m9_twin import network_twin as nt

        class AuditTwin(NetTwin):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self.draw_trace = []
                self.audit = []

            def draw(self, when):
                i = super().draw(when)
                self.draw_trace.append((round(float(when), 5), int(i)))
                return i

            def label(self, pid, i, how, value, cost, t_lab, over=False):
                data = self.unlab.get(pid)
                first_cost = (nt.C_BMS if self.P["has_bms"][i] else nt.C_QUICK) if self.cfg.tier1 else 0.0
                path_cost = max(0.0, float(cost) - first_cost)
                self.audit.append({"pid": int(pid), "center": int(data[0]) if data else -1,
                                   "sido_index": int(data[3]) if data else -1,
                                   "pack_index": int(i), "how": str(how),
                                   "value": float(value), "total_test_cost": float(cost),
                                   "first_tier_cost": float(first_cost), "path_cost": float(path_cost),
                                   "t_arr": float(data[1]) if data else float(t_lab),
                                   "t_label": float(t_lab)})
                return super().label(pid, i, how, value, cost, t_lab, over)

        return AuditTwin(cfg, pool, seed=seed, rep=rep)


def _inputs():
    from battery_triage.m10_network import network as net

    centers = pd.read_csv(ROOT / "reports" / "exp5_centers.csv")
    plan = pd.read_csv(ROOT / "reports" / "exp5_plan.csv").set_index(["case", "year"])
    equip, assign, lam, costs = {}, {}, {}, {}
    for year in YEARS:
        rows = centers[(centers.case == "base") & (centers.year == year)].set_index("center")
        equip[year] = {cid: (int(r.pack_ch), int(r.racks), int(r.workers)) for cid, r in rows.iterrows()}
        lam[year] = {cid: (float(r.lam_F), float(r.lam_M)) for cid, r in rows.iterrows()}
        a = np.zeros((len(net.SIDO), len(rows)))
        for j, (cid, row) in enumerate(rows.iterrows()):
            for s in str(row.sido).split(", "):
                if s in net.SIDO:
                    a[net.SIDO.index(s), j] = 1.0
        assign[year] = a
        costs[year] = float(plan.loc[("base", year), "equip_total"])
    return equip, assign, lam, costs


def _account(tw, total, costs, scenario):
    horizon = tw.cfg.days * 24.0
    rec, unlab, refused = tw.rec, list(tw.unlab.values()), tw.refused
    audit = tw.audit
    first = sum(x["first_tier_cost"] for x in audit)
    full = sum(x["path_cost"] for x in audit if x["how"] == "F")
    module = sum(x["path_cost"] for x in audit if x["how"] == "M")
    label_value = sum(float(r[6]) for r in rec)
    refuse_margin = sum(float(r[2]) for r in refused)
    refuse_value = refuse_margin + len(refused) * tw.cfg.c_out
    external = len(refused) * tw.cfg.c_out
    transport = sum(float(r[8]) for r in rec) + sum(float(u[2]) for u in unlab) + sum(float(r[3]) for r in refused)
    h = tw.cfg.hold_day / 24.0
    held_labelled = sum(max(0.0, min(float(r[4]), horizon) - float(r[2])) for r in rec)
    held_unlabelled = sum(max(0.0, horizon - float(u[1])) for u in unlab)
    holding = h * (held_labelled + held_unlabelled)
    terminal = sum(float(tw.P[f"v{int(tw.P['route1'][u[4]])}"][u[4]]) for u in unlab)
    equip_day = float(np.mean([costs[y] for y in YEARS]) / 365.0)
    # ``refuse_margin`` is already v_best - c_out (see NetTwin.refused);
    # equivalently, gross outsource value minus external test cost.
    net_rebuilt = label_value + refuse_value - external - first - full - module - holding - transport
    net_with_terminal = net_rebuilt + terminal
    pending_first_cost = sum(
        (ntc_bms if tw.P["has_bms"][u[4]] else ntc_quick) if tw.cfg.tier1 else 0.0
        for u in unlab
    )
    # The pending first-tier cost is shown separately: the established M9 net
    # books test expense when a label is recorded and leaves this amount out.
    trace = json.dumps(tw.draw_trace, separators=(",", ":")).encode("utf-8")
    row = dict(scenario=scenario, route=tw.cfg.routing, rep=tw.rep, seed=tw.seed,
               arrivals=total["arrivals"], refused=len(refused), outsourced_rate=len(refused) / max(1, total["arrivals"]),
               label_value=label_value, outsourced_value_gross=refuse_value,
               terminal_value=terminal, tier1_test_cost=first, full_test_cost=full,
               module_test_cost=module, external_test_cost=external, holding_cost=holding,
               transport_cost=transport, equipment_cost_per_day=equip_day,
               m9_net_rebuilt_per_day=net_rebuilt / tw.cfg.days,
               m9_net_reported_per_day=total["net_per_day"],
               m9_net_reconciliation_error=(net_rebuilt / tw.cfg.days) - total["net_per_day"],
               net_ex_terminal_after_equip=(net_rebuilt / tw.cfg.days) - equip_day,
               net_including_terminal_after_equip=(net_with_terminal / tw.cfg.days) - equip_day,
               pending_tier1_cost_not_booked_by_m9=pending_first_cost,
               days_to_label=total["days_to_label"], unlabelled_end=total["unlabelled_end"],
               storage_end=total["storage_end"], draws=len(tw.draw_trace),
               arrival_battery_trace_sha256=hashlib.sha256(trace).hexdigest(),
               battery_value_source="existing net_base.npz", lambda_source="existing exp5 C1 base dual by year")
    return row


ntc_bms = 18.2
ntc_quick = 3.0


def _center_rows(tw, totalrow, scenario):
    daily = np.asarray(tw.daily, float)
    recs = tw.rec
    uns = list(tw.unlab.values())
    refs = tw.refused
    out = []
    for j, cid in enumerate(tw.ids):
        occ = daily[:, j + 1] if len(daily) else np.array([], float)
        rec = [r for r in recs if r[0] == j]
        u = [x for x in uns if x[0] == j]
        rf = [r for r in refs if r[1] == j]
        out.append(dict(scenario=scenario, route=tw.cfg.routing, rep=tw.rep, center=cid,
                        arrivals=len(rec) + len(u) + len(rf), labelled=len(rec),
                        outsourced=len(rf), unlabelled_end=len(u),
                        mean_storage=float(occ.mean()) if len(occ) else 0.0,
                        max_storage=int(occ.max()) if len(occ) else 0,
                        transport_cost=sum(r[8] for r in rec) + sum(x[2] for x in u) + sum(r[3] for r in rf),
                        full_tests=sum(r[5] == "F" for r in rec), module_tests=sum(r[5] == "M" for r in rec)))
    return out


def _run(job):
    global _POOL, _INPUTS
    if _POOL is None:
        from battery_triage.m9_twin.pool import load_pool
        _POOL = load_pool(str(POOL_PATH))
    if _INPUTS is None:
        _INPUTS = _inputs()
    from battery_triage.m9_twin.network_twin import NetConfig, summarize

    scenario, route, rep = job
    equip, assign, lam, costs = _INPUTS
    storage = STORAGE[scenario]
    kw = dict(policy="P4", routing=route, case="base", start="2027-01-01", days=DAYS,
              equip=equip, assign=assign, lam=lam, storage=storage)
    tw = AuditTwinFactory.create(NetConfig(**kw), _POOL, SEED, rep).run()
    total, _ = summarize(tw)
    econ = _account(tw, total, costs, scenario)
    centers = _center_rows(tw, econ, scenario)
    return econ, centers


def _summarize(df):
    metrics = ["m9_net_reported_per_day", "net_ex_terminal_after_equip",
               "net_including_terminal_after_equip", "refused", "outsourced_rate",
               "label_value", "outsourced_value_gross", "terminal_value",
               "tier1_test_cost", "full_test_cost", "module_test_cost", "external_test_cost",
               "transport_cost", "holding_cost", "equipment_cost_per_day",
               "pending_tier1_cost_not_booked_by_m9", "days_to_label", "unlabelled_end", "storage_end"]
    rows, paired = [], []
    for (scenario, route), g in df.groupby(["scenario", "route"]):
        row = {"scenario": scenario, "route": route, "reps": len(g)}
        for m in metrics:
            mean, lo, hi = _interval(g[m]); row.update({f"{m}_mean": mean, f"{m}_ci95_low": lo, f"{m}_ci95_high": hi})
        row["max_abs_reconciliation_error"] = float(g.m9_net_reconciliation_error.abs().max())
        rows.append(row)
    for scenario, g in df.groupby("scenario"):
        for a, b in (("R0", "R1"), ("R0", "R2"), ("R1", "R2")):
            pa = g[g.route == a].set_index("rep")
            pb = g[g.route == b].set_index("rep")
            for m in metrics:
                d = pb.loc[pa.index, m] - pa[m]
                mean, lo, hi = _interval(d)
                paired.append(dict(scenario=scenario, comparison=f"{b}-{a}", metric=m,
                                   mean=d.mean(), ci95_low=lo, ci95_high=hi,
                                   wins=int((d > 0).sum()), paired_reps=len(d)))
    return pd.DataFrame(rows), pd.DataFrame(paired)


def run(reps=REPS, workers=6):
    names = ["storage_economic_replications.csv", "storage_economic_centers.csv",
             "storage_routing_comparison.csv", "routing_economic_decomposition.csv",
             "storage_routing_paired.csv"]
    if any((OUT / n).exists() for n in names):
        raise FileExistsError("Refusing to overwrite Issue 11 storage/economics outputs")
    OUT.mkdir(parents=True, exist_ok=True)
    jobs = [(s, r, rep) for s in STORAGE for r in ROUTES for rep in range(reps)]
    totals, centers = [], []
    with mp.Pool(workers) as pool:
        for i, (row, crows) in enumerate(pool.imap_unordered(_run, jobs), 1):
            totals.append(row); centers.extend(crows)
            if i % 10 == 0 or i == len(jobs):
                print(f"Completed {i}/{len(jobs)}", flush=True)
    df = pd.DataFrame(totals).sort_values(["scenario", "route", "rep"])
    cdf = pd.DataFrame(centers).sort_values(["scenario", "route", "rep", "center"])
    summary, paired = _summarize(df)
    df.to_csv(OUT / "storage_economic_replications.csv", index=False)
    cdf.to_csv(OUT / "storage_economic_centers.csv", index=False)
    summary.to_csv(OUT / "storage_routing_comparison.csv", index=False)
    summary.to_csv(OUT / "routing_economic_decomposition.csv", index=False)
    paired.to_csv(OUT / "storage_routing_paired.csv", index=False)
    print(f"Saved {len(df)} runs; max net reconciliation error {df.m9_net_reconciliation_error.abs().max():.8f}")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--reps", type=int, default=REPS)
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()
    run(args.reps, args.workers)
