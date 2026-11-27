"""Paired M12 21-day routing forecasts with independent 180-day validation."""
from __future__ import annotations

import dataclasses
import datetime as dt
import hashlib
import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import issue20_routing_boundary as issue20
from battery_triage.m12_ops import ops_twin
from battery_triage.m12_ops.routing_selection import select_by_forecast, summarize_paired
from battery_triage.m9_twin.pool import load_pool
from battery_triage.m9_twin.network_twin import NetConfig, NetTwin, summarize
from battery_triage.m10_network import network as net

POOL_PATH = ROOT / "data" / "derived" / "twin_pools" / "net_base.npz"
OUT = ROOT / "reports" / "issue20_m12_routing" / "forecast"
START = dt.date(2027, 1, 1)
SNAPSHOT_DATE = dt.date(2029, 7, 1)
HISTORY = {
    ("0.75", "0.5"): "R0",   # Issue 20 seven-year condition A
    ("3", "0.4"): "R2",      # Issue 20 seven-year condition B
}


def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


class CommonInputTwin(NetTwin):
    """Use fixed per-replication inflow and pool streams for paired policies."""
    def __init__(self, cfg, pool, seed, rep, profile):
        super().__init__(cfg, pool, seed, rep)
        self.profile = profile
        self.pool_rng = np.random.default_rng([seed, rep, 2301])
        self.draw_trace = []

    def daily_rate(self, t):
        if self.cfg.rate_sido is not None:
            return np.asarray(self.cfg.rate_sido, dtype=float)
        return (net.national_demand(self.year(t), self.cfg.case)
                * (1 - self.cfg.direct) * self.cfg.volume / 365.0 * self.profile)

    def draw(self, t):
        p = net.bms_share_path(self.year(t), self.cfg.bms_case) if self.cfg.tier1 else 0.0
        src = self.bms_idx if self.pool_rng.random() < p else self.nob_idx
        index = int(src[self.pool_rng.integers(len(src))])
        self.draw_trace.append(index)
        if self.cfg.tier1:
            category, amount = (("tier1_bms", 18.2) if self.P["has_bms"][index]
                                else ("tier1_pulse", 3.0))
            self.record_cost(t, category, amount)
        return index


def _configs(capacity: str, share: str, equipment, assignment, prices, costs):
    profile = issue20._share_profile(share)
    storage = issue20._capacity(capacity)
    days = (SNAPSHOT_DATE - START).days + 181
    years = tuple(range(2027, 2034))
    base = NetConfig(policy="P4", routing="R2", skip_full=True,
                     start=START.isoformat(), days=days,
                     equip={y: equipment[y] for y in years},
                     assign={y: assignment[y] for y in years},
                     lam={y: prices[y] for y in years}, storage=storage)
    return base, profile, storage, float(np.mean([costs[y] for y in years]) / 365.0)


def _forecast(base, snap, pool, profile, seed=8201, reps=10):
    values = {}
    for route in ("R0", "R2"):
        arm = []
        for rep in range(reps):
            cfg = ops_twin.twin_config(base, snap, days=21, routing=route, skip_full=True)
            tw = CommonInputTwin(cfg, pool, seed, rep, profile).run()
            total, _ = summarize(tw)
            arm.append(total["net_terminal_per_day"] * 21.0)
        values[route] = np.asarray(arm, dtype=float)
    if not np.array_equal(values["R0"].shape, values["R2"].shape):
        raise RuntimeError("forecast candidate repetition counts differ")
    return values, select_by_forecast(values["R2"] - values["R0"])


def _validate(base, snap, pool, profile, storage, equip_per_day,
              seed=8202, reps=30, days=180):
    cap = storage or {}
    occupied = {cid: v["occ"] for cid, v in snap["centers"].items()}
    capital = np.array([sido in issue20.CAPITAL for sido in net.SIDO])
    shock_idx = np.flatnonzero(capital).tolist()
    outages = [("POHANG", 90, 120, 0.5)]
    rows = []
    values = {route: [] for route in ("R0", "R2")}
    traces = {route: [] for route in ("R0", "R2")}
    for rep in range(reps):
        for route in ("R0", "R2"):
            cfg = ops_twin.twin_config(base, snap, days=days, routing=route, skip_full=True)
            cfg = dataclasses.replace(cfg, rate_sido=list(
                net.sido_share().to_numpy(dtype=float)
                * net.national_demand(SNAPSHOT_DATE.year, base.case)
                * (1 - base.direct) / 365.0 * profile),
                shocks=[(30, 60, shock_idx, 1.3)], outages=outages)
            tw = CommonInputTwin(cfg, pool, seed, rep, profile).run()
            total, annual = summarize(tw)
            score = total["net_terminal_per_day"] - equip_per_day
            values[route].append(score)
            exogenous = np.asarray([n for _, n in tw.disp], dtype=np.int64)
            exogenous_hash = hashlib.sha256(exogenous.tobytes()).hexdigest()
            traces[route].append((int(exogenous.sum()), hashlib.sha256(
                exogenous.tobytes()).hexdigest(), hashlib.sha256(
                np.asarray(tw.draw_trace, dtype=np.int64).tobytes()).hexdigest()))
            rows.append(dict(rep=rep, route=route, seed=seed, days=days,
                             net_after_equip=score, net_per_day=total["net_per_day"],
                             terminal_per_day=total["terminal_per_day"],
                             refused=total["refused"], unlabelled_end=total["unlabelled_end"],
                             days_to_label=total["days_to_label"], over_rate=total["over_rate"],
                             storage_end=total["storage_end"],
                             occupancy_now=sum(occupied.values()),
                             storage_total=(sum(cap.values()) if cap else None),
                             exogenous_arrivals=int(exogenous.sum()),
                             exogenous_count_hash=exogenous_hash,
                             arrivals=total["arrivals"], draw_count=len(tw.draw_trace),
                             draw_hash=traces[route][-1][1],
                             max_center_occupancy=max((int(max(
                                 (x[j + 1] for x in tw.daily), default=0))
                                 for j in range(len(tw.C))), default=0)))
    if any(traces["R0"][i][:2] != traces["R2"][i][:2] for i in range(reps)):
        mismatch = [(i, traces["R0"][i][0], traces["R2"][i][0])
                    for i in range(reps)
                    if traces["R0"][i][:2] != traces["R2"][i][:2]]
        raise RuntimeError(f"validation arrival counts differ between routing candidates: {mismatch[:3]}")
    diffs = np.asarray(values["R2"]) - np.asarray(values["R0"])
    return pd.DataFrame(rows), diffs


def main():
    pool = load_pool(str(POOL_PATH))
    equipment, assignment, prices, costs = issue20._inputs()
    OUT.mkdir(parents=True, exist_ok=True)
    summary_rows, forecast_rows, outcome_rows = [], [], []
    for cap, share in (("0.75", "0.5"), ("3", "0.4")):
        base, profile, storage, equip_per_day = _configs(cap, share, equipment,
                                                          assignment, prices, costs)
        live = CommonInputTwin(base, pool, seed=8101, rep=0, profile=profile).start()
        warmup_days = (SNAPSHOT_DATE - START).days
        live.env.run(until=warmup_days * 24.0)
        snap = ops_twin.snapshot(live)
        if snap["date"] != SNAPSHOT_DATE:
            raise RuntimeError(f"unexpected snapshot date: {snap['date']}")
        forecasts, selection = _forecast(base, snap, pool, profile)
        historical_policy = HISTORY[(cap, share)]
        selected = selection["policy"] if selection["policy"] != "uncertain" else historical_policy
        fdelta = forecasts["R2"] - forecasts["R0"]
        forecast_summary = summarize_paired(fdelta)
        forecast_rows.extend(dict(capacity=cap, share=share, rep=i,
                                  forecast_r0=forecasts["R0"][i],
                                  forecast_r2=forecasts["R2"][i],
                                  forecast_delta=fdelta[i]) for i in range(len(fdelta)))
        outcomes, actual_delta = _validate(base, snap, pool, profile, storage,
                                           equip_per_day, seed=8202, reps=30)
        outcomes.insert(0, "share", share)
        outcomes.insert(0, "capacity", cap)
        outcome_rows.extend(outcomes.to_dict("records"))
        actual_summary = summarize_paired(actual_delta)
        selected_mean = float(outcomes[outcomes.route == selected].net_after_equip.mean())
        historical_mean = float(outcomes[outcomes.route == historical_policy].net_after_equip.mean())
        best_fixed = max(float(outcomes[outcomes.route == r].net_after_equip.mean())
                         for r in ("R0", "R2"))
        summary_rows.append(dict(capacity=cap, share=share, snapshot_date=str(snap["date"]),
                                 current_occupancy=sum(x["occ"] for x in snap["centers"].values()),
                                 storage_total=(sum(storage.values()) if storage else None),
                                 forecast_mean_delta=forecast_summary["mean"],
                                 forecast_ci_low=forecast_summary["ci_low"],
                                 forecast_ci_high=forecast_summary["ci_high"],
                                 forecast_decision=selection["policy"],
                                 selected_policy=selected, historical_policy=historical_policy,
                                 actual_mean_delta=actual_summary["mean"],
                                 actual_ci_low=actual_summary["ci_low"],
                                 actual_ci_high=actual_summary["ci_high"],
                                 actual_wins=actual_summary["wins"],
                                 forecast_sign_matches_actual=(np.sign(forecast_summary["mean"])
                                                               == np.sign(actual_summary["mean"])),
                                 selected_mean=selected_mean, historical_mean=historical_mean,
                                 best_fixed_mean=best_fixed,
                                 selected_loss_vs_best_fixed=max(0.0, best_fixed-selected_mean),
                                 historical_loss_vs_best_fixed=max(0.0, best_fixed-historical_mean),
                                 followup_days=180, followup_reps=30,
                                 hidden_surge="capital provinces ×1.3 on days 30–59",
                                 hidden_outage="POHANG capacity −50% on days 90–119"))
    pd.DataFrame(summary_rows).to_csv(OUT / "forecast_validation_summary.csv", index=False)
    pd.DataFrame(forecast_rows).to_csv(OUT / "forecast_candidate_reps.csv", index=False)
    pd.DataFrame(outcome_rows).to_csv(OUT / "forecast_followup_reps.csv", index=False)
    manifest = dict(snapshot_date=SNAPSHOT_DATE.isoformat(), snapshot_history_from=START.isoformat(),
                    forecast_days=21, forecast_reps=10, independent_followup_days=180,
                    followup_reps=30, forecast_seed=8201, validation_seed=8202,
                    conditions=[{"capacity": "0.75", "share": "0.5", "historic_policy": "R0"},
                                {"capacity": "3", "share": "0.4", "historic_policy": "R2"}],
                    skip_full=True, policy="P4", common_inputs="paired per-day demand counts and pack-pool draw traces; final accepted/refused counts may differ endogenously",
                    unknown_events="capital inflow ×1.3 days 30–59; Pohang capacity −50% days 90–119",
                    commit=os.popen("git rev-parse HEAD").read().strip(),
                    hashes={p.relative_to(ROOT).as_posix(): _sha(p) for p in
                            (Path(__file__), ROOT / "scripts/issue20_m12_routing.py",
                             ROOT / "src/battery_triage/m12_ops/ops_twin.py",
                             ROOT / "src/battery_triage/m9_twin/network_twin.py", POOL_PATH)})
    (OUT / "run_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"wrote M12 forecast validation: {OUT}")


if __name__ == "__main__":
    main()
