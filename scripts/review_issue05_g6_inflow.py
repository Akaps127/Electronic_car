"""Reproduce the G6-B inflow timing sensitivity without changing official outputs.

This is a sensitivity scenario, not a corrected validation: it retains the
original four-center scope and the unobserved proportional allocation of 2025
initial stock. It changes only the Sep-Dec 2025 collection-rate assumption.
"""
from __future__ import annotations

import datetime as dt
import multiprocessing as mp
from pathlib import Path

import pandas as pd

from g6_network_vv import run_net
from battery_triage.m10_network import network as net


def main() -> None:
    Path("reports/review").mkdir(parents=True, exist_ok=True)
    keco = ["KECO_SH", "KECO_HS", "KECO_JE", "KECO_DS"]
    d = net.distance_matrix()[keco]
    shares = net.sido_share()
    c_share = shares.groupby(d.idxmin(axis=1)).sum().reindex(keco).fillna(0.0)
    days = (dt.date(2026, 8, 31) - dt.date(2025, 8, 31)).days
    day_2026 = (dt.date(2026, 1, 1) - dt.date(2025, 8, 31)).days
    init_u = {c: round(966 * c_share[c]) for c in keco}
    init_l = {c: round((1205 - 966) * c_share[c]) for c in keco}

    # F13 gives Jan-Aug 2025 collection=770; F51 gives full-year 2025=1,323.
    # If the definitions match, Sep-Dec is 553 across 123 days. F51 also gives
    # Jan-Aug 2026=778. The second modeled interval is 242 days.
    rates = [(0, 553 / day_2026), (day_2026, 778 / 243)]
    tasks = []
    for rep in range(30):
        kw = dict(
            policy="P0R", start="2025-08-31", days=days, centers=keco,
            tier1=False, rate_periods=rates,
            equip={2025: {c: (2 if c == "KECO_SH" else 0, 0, 0) for c in keco}},
            storage={c: 1253 for c in keco}, init_uneval=init_u,
            init_labelled=init_l,
        )
        tasks.append(("E2_seasonal_inflow", kw, rep, {"p_fail": 0.05}))

    with mp.Pool(min(8, mp.cpu_count())) as pool:
        rows = pool.map(run_net, tasks)
    out = pd.DataFrame(rows)
    out.to_csv("reports/review/issue05_g6_inflow_sensitivity.csv", index=False)

    baseline = pd.read_csv("reports/g6_vv.csv")
    baseline = baseline[(baseline.tag == "B") & (baseline.k_other == 0)].copy()
    baseline["experiment"] = "E0_original"
    out["experiment"] = "E2_seasonal_inflow_sensitivity"
    combined = pd.concat([baseline, out], ignore_index=True, sort=False)
    summary = combined.groupby("experiment").agg(
        n=("storage_end", "size"), mean_end_stock=("storage_end", "mean"),
        p2_5=("storage_end", lambda x: x.quantile(.025)),
        p97_5=("storage_end", lambda x: x.quantile(.975)),
        mean_shipped=("shipped", "mean"), mean_tested=("tested", "mean"),
        mean_labelled=("labelled", "mean"), mean_days_to_label=("days_to_label", "mean"),
    ).reset_index()
    summary.to_csv("reports/review/issue05_g6_inflow_summary.csv", index=False)
    print(summary.round(2).to_string(index=False))
    original_inflow = day_2026 * 1323 / 365 + (days - day_2026) * 778 / 243
    scenario_inflow = 553 + (days - day_2026) * 778 / 243
    print(f"modeled days={days}; first segment={day_2026}; expected original inflow="
          f"{original_inflow:.2f}; scenario inflow={scenario_inflow:.2f}; "
          f"difference={scenario_inflow-original_inflow:.2f}")


if __name__ == "__main__":
    main()
