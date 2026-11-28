"""Render Study 3 × M12 decision and cash-flow figures from preserved results."""
from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from battery_triage import viz
from matplotlib.colors import LinearSegmentedColormap

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "study3_m12_capacity_investment"
DIVERGING_CMAP = LinearSegmentedColormap.from_list("study3_effect", viz.DIVERGING)


def _finish(fig, name: str) -> None:
    viz.save(fig, Path(name).stem, OUT)
    plt.close(fig)


def render() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    viz.setup()

    # Reused, formally refined 15-C cells; new M12 study does not overwrite those rows.
    d = pd.read_csv(ROOT / "reports" / "exp15c" / "break_even_paired_summary.csv")
    d = d[d.config.eq("C_reoptimized_C1_P4R2")]
    times, prices = sorted(d.module_test_h.unique()), sorted(d.rack_cost_mult.unique())
    matrix = np.full((len(prices), len(times)), np.nan)
    labels = {}
    for i, price in enumerate(prices):
        for j, hours in enumerate(times):
            r = d[(d.rack_cost_mult == price) & (d.module_test_h == hours)]
            if r.empty:
                continue
            row = r.iloc[0]; matrix[i, j] = row.investment_minus_current / 1000
            decision = "+" if row.ci95_low > 0 else ("−" if row.ci95_high < 0 else "±")
            labels[i, j] = f"{row.investment_minus_current/1000:+.1f}k\n{decision}; n={int(row.repetitions)}"
    fig, ax = plt.subplots(figsize=(8.6, 5.5))
    lim = np.nanmax(np.abs(matrix))
    im = ax.imshow(matrix, cmap=DIVERGING_CMAP, vmin=-lim, vmax=lim, aspect="auto")
    ax.set_xticks(range(len(times)), [f"{x:g} h" for x in times])
    ax.set_yticks(range(len(prices)), [f"{x:g}×" for x in prices])
    ax.set_xlabel("Module inspection time"); ax.set_ylabel("Annualized rack cost scenario")
    viz.titled(ax, "Shorter inspections expand the investment-advantage region",
               "15-C paired M9 results; USD/day, CI sign, and repetitions")
    for (i, j), label in labels.items():
        ax.text(j, i, label, ha="center", va="center", fontsize=8)
    fig.colorbar(im, ax=ax, label="USD thousand/day")
    viz.source_note(fig, "15-C paired summary; 2030 M9 scenario")
    _finish(fig, "fig5-20_inspection_time_investment_cost_map.png")

    # Existing Study 3 flow × price evidence is exploratory (mostly n=5).
    f = pd.read_csv(ROOT / "reports" / "study3" / "flow_price_paired_summary.csv")
    flows, costs = sorted(f.demand_mult.unique()), sorted(f.rack_price_mult.unique())
    matrix = f.pivot(index="demand_mult", columns="rack_price_mult", values="mean").reindex(
        index=flows, columns=costs).to_numpy() / 1000
    fig, ax = plt.subplots(figsize=(8.6, 5.4))
    lim = np.nanmax(np.abs(matrix)); im = ax.imshow(matrix, cmap=DIVERGING_CMAP, vmin=-lim, vmax=lim, aspect="auto")
    ax.set_xticks(range(len(costs)), [f"{x:g}×" for x in costs])
    ax.set_yticks(range(len(flows)), [f"{x:g}×" for x in flows])
    ax.set_xlabel("Rack cost scenario"); ax.set_ylabel("Inflow multiplier")
    viz.titled(ax, "Flow growth alone did not establish C1 investment advantage",
               "Prior Study 3 flow-price pilot; most cells have five paired repetitions")
    for i in range(len(flows)):
        for j in range(len(costs)):
            row = f[(f.demand_mult == flows[i]) & (f.rack_price_mult == costs[j])]
            if not row.empty:
                ax.text(j, i, f"{matrix[i,j]:+.1f}\nn={int(row.iloc[0].n)}", ha="center", va="center", fontsize=8)
    fig.colorbar(im, ax=ax, label="USD thousand/day")
    viz.source_note(fig, "Prior Study 3 flow-price pilot; mostly n=5")
    _finish(fig, "fig5-21_inflow_investment_map_pilot.png")

    p = OUT / "routing_investment_effects.csv"
    if p.exists():
        d = pd.read_csv(p); d = d[d.metric.eq("operating_net")]
        fig, ax = plt.subplots(figsize=(8.5, 4.8))
        x = np.arange(len(d)); y = d["mean"].to_numpy()/1000
        err = np.vstack([y-d.ci_low.to_numpy()/1000, d.ci_high.to_numpy()/1000-y])
        ax.bar(x, y, color=[viz.SEQ_BLUE[3], viz.SEQ_BLUE[3], viz.GRADE_COLORS["RC"]])
        ax.errorbar(x, y, yerr=err, fmt="none", ecolor="black", capsize=4)
        ax.axhline(0, color="black", lw=.8); ax.set_xticks(x, d.contrast, rotation=12)
        ax.set_ylabel("USD/day (thousands)")
        viz.titled(ax, "Routing changes the value of the C1 equipment package", "2030; P4, finite S1, skip_full")
        viz.source_note(fig, "Study 3 × M12, 30 paired repetitions")
        _finish(fig, "fig5-22_routing_equipment_interaction.png")

    p = OUT / "ai_investment_effects.csv"
    if p.exists():
        d = pd.read_csv(p); d = d[(d.metric == "net_terminal") &
                                  d.contrast.isin(["C1_minus_current_at_legacy", "C1_minus_current_at_recal",
                                                   "investment_ai_interaction"])]
        fig, ax = plt.subplots(figsize=(9.2, 5.0))
        groups = list(d.dataset.unique()); contrasts = list(d.contrast.unique())
        width = .23; centers = np.arange(len(groups))
        for k, name in enumerate(contrasts):
            sub = d.set_index(["dataset", "contrast"])
            vals = [sub.loc[(g, name), "mean"]/1000 for g in groups]
            lo = [sub.loc[(g, name), "ci_low"]/1000 for g in groups]
            hi = [sub.loc[(g, name), "ci_high"]/1000 for g in groups]
            y = np.asarray(vals); err = np.vstack([y-np.asarray(lo), np.asarray(hi)-y])
            ax.bar(centers+(k-1)*width, y, width, label=name,
                   color=[viz.SEQ_BLUE[3], viz.POLICY_COLORS["P4"], viz.GRADE_COLORS["RC"]][k])
            ax.errorbar(centers+(k-1)*width, y, yerr=err, fmt="none", ecolor="black", capsize=3)
        ax.axhline(0, color="black", lw=.8); ax.set_xticks(centers, groups)
        ax.set_ylabel("USD/day (thousands)")
        viz.titled(ax, "Recalibration's equipment interaction differs by battery domain", "2033; P4, R2, finite S1, skip_full")
        ax.legend(fontsize=8)
        viz.source_note(fig, "Study 2 held-out paired pools, 30 replications")
        _finish(fig, "fig5-23_ai_recalibration_equipment_interaction.png")

    # Existing 15-C strategies and cost assumptions are shown as 10-pair reference evidence.
    cash = pd.read_csv(ROOT / "reports" / "exp15c" / "longterm_cashflows.csv")
    cash = cash[(cash.life == 5) & (cash.discount == .07) &
                (cash.install_mult == .10) & (cash.maintenance_mult == .05)]
    cash = cash[cash.strategy.ne("S0_current_equipment")]
    cf = cash.groupby(["strategy", "year"], as_index=False).discounted_cashflow.mean()
    fig, ax = plt.subplots(figsize=(9.0, 5.1))
    for strategy, rows in cf.groupby("strategy"):
        rows = rows.sort_values("year")
        ax.plot(rows.year, rows.discounted_cashflow.cumsum()/1e6, marker="o", label=strategy)
    ax.axhline(0, color="black", lw=.8); ax.set_ylabel("Cumulative discounted cash flow (USD M)")
    viz.titled(ax, "Investment strategy rankings change with timing and cost assumptions",
               "Prior 15-C base cost case; ten paired repetitions")
    ax.legend(fontsize=8)
    viz.source_note(fig, "Prior 15-C, five-year life, 7% discount, 10% install, 5% maintenance")
    _finish(fig, "fig5-24_legacy_strategy_cumulative_cashflow.png")

    p = OUT / "longterm_7year_npv_replications.csv"
    if p.exists():
        d = pd.read_csv(p)
        fig, ax = plt.subplots(figsize=(7.2, 4.6))
        order = ["both_terminal_values", "exclude_battery_terminal",
                 "exclude_equipment_salvage", "exclude_both_terminal_values"]
        groups = [d[d.valuation.eq(k)].npv.to_numpy()/1e6 for k in order]
        means = [x.mean() for x in groups]
        half = [1.96 * x.std(ddof=1) / np.sqrt(len(x)) for x in groups]
        labels = ["Both included", "Exclude battery value", "Exclude salvage", "Exclude both"]
        ax.bar(range(len(order)), means, color=viz.POLICY_COLORS["P4"])
        ax.errorbar(range(len(order)), means, yerr=half, fmt="none", ecolor="black", capsize=4)
        ax.axhline(0, color=viz.TEXT_SECONDARY, lw=.8); ax.set_xticks(range(len(order)), labels, rotation=12)
        ax.set_ylabel("Incremental NPV (USD M)")
        viz.titled(ax, "C1's seven-year incremental NPV remains negative across terminal value cases", "Mean and approximate 95% paired-replication interval; 30 repetitions")
        viz.source_note(fig, "Study 3 × M12, M9 long-term evaluation")
        _finish(fig, "fig5-25_seven_year_incremental_npv.png")

        cf = pd.read_csv(OUT / "longterm_7year_cashflows.csv")
        cf_all = cf.copy()
        cf_all["discounted_cumulative"] = cf_all.groupby(["valuation", "rep"]).discounted_cashflow.cumsum()
        trajectory = cf_all.groupby(["valuation", "year"]).discounted_cumulative.agg(["mean", "std", "count"]).reset_index()
        fig, ax = plt.subplots(figsize=(9.0, 5.1))
        for valuation in order:
            part = trajectory[trajectory.valuation.eq(valuation)]
            label = dict(both_terminal_values="Both included", exclude_battery_terminal="Exclude battery value",
                         exclude_equipment_salvage="Exclude salvage", exclude_both_terminal_values="Exclude both")[valuation]
            ax.plot(part.year, part["mean"]/1e6, marker="o", label=label)
        ax.axhline(0, color=viz.TEXT_SECONDARY, lw=.8)
        ax.set_ylabel("Cumulative discounted incremental cash flow (USD M)")
        viz.titled(ax, "C1 investment cash flow stays below zero through 2033", "Means across 30 paired repetitions; four terminal value cases")
        ax.legend(fontsize=8)
        viz.source_note(fig, "Study 3 × M12; incremental cash flow vs current equipment")
        _finish(fig, "fig5-29_seven_year_cumulative_cashflow.png")

        cf = cf[cf.valuation.eq("both_terminal_values")]
        affordable = (cf.operating_delta + cf.terminal_battery_value + cf.equipment_salvage -
                      cf.maintenance - cf.worker_cost) / cf.discount_factor
        by_rep = affordable.groupby(cf.rep).sum()
        actual = cf.assign(discounted_capex=cf.capex/cf.discount_factor).groupby("rep").discounted_capex.sum()
        fig, ax = plt.subplots(figsize=(7.2, 4.6))
        ax.bar(["Affordable CAPEX", "Scenario CAPEX"], [by_rep.mean()/1e6, actual.mean()/1e6],
               color=[viz.SEQ_BLUE[4], viz.GRADE_COLORS["RC"]])
        ax.set_ylabel("Present value (USD M)")
        viz.titled(ax, "The assumed price must stay below discounted break-even CAPEX", "Battery and equipment terminal values included")
        viz.source_note(fig, "Study 3 × M12, 30 paired repetitions")
        _finish(fig, "fig5-26_break_even_capex.png")

    p = OUT / "m12_snapshot_candidate_replications.csv"
    if p.exists():
        d = pd.read_csv(p)
        means = d.groupby("candidate").forecast_net_after_investment_opex.mean()
        costs = d.groupby("candidate")[["capex", "maintenance_cost", "labor_cost"]].mean()
        order = [x for x in ("I0_hold", "I1_C1_immediate", "I1_C1_7d_install",
                             "I1_C1_30d_install", "I2_defer_180d", "I3_half_7d_install")
                 if x in means.index]
        fig, ax = plt.subplots(figsize=(9.2, 4.9))
        ax.bar(range(len(order)), [means.loc[x]/1000 for x in order], color=viz.SEQ_BLUE[3])
        labels = ["Hold", "C1 now", "C1 after 7d", "C1 after 30d", "Defer 180d", "Half C1 after 7d"]
        ax.set_xticks(range(len(order)), [dict(zip(("I0_hold", "I1_C1_immediate", "I1_C1_7d_install",
                                                   "I1_C1_30d_install", "I2_defer_180d", "I3_half_7d_install"), labels))[x]
                                           for x in order], rotation=12)
        ax.set_ylabel("21-day operating value after incremental upkeep (USD k)")
        viz.titled(ax, "The 21-day M12 horizon cannot rank later investments", "Same 2029-07-01 state; CAPEX is separate")
        viz.source_note(fig, "Study 3 × M12, 30 paired forecasts")
        _finish(fig, "fig5-28_m12_investment_candidate_forecast.png")

    # Physical equipment totals from existing C1 schedule; storage is not included.
    centers = pd.read_csv(ROOT / "reports" / "exp5_centers.csv")
    centers = centers[(centers.case == "base") & centers.year.between(2027, 2033)]
    c1 = centers.groupby("year")[["pack_ch", "racks", "workers"]].sum()
    # Existing capacity is recorded in the separate parameter table.
    from battery_triage.m10_network import network as net
    initial = net.center_table(0)[["F0", "R0", "B0"]].sum().to_numpy(float)
    fig, ax = plt.subplots(figsize=(9.0, 5.0))
    ax.plot(c1.index, c1.pack_ch, marker="o", label="C1 pack channels", color=viz.SEQ_BLUE[3])
    ax.plot(c1.index, c1.racks, marker="o", label="C1 racks", color=viz.POLICY_COLORS["P4"])
    ax.plot(c1.index, c1.workers, marker="o", label="C1 workers", color=viz.GRADE_COLORS["RU"])
    ax.axhline(initial[0], ls="--", color=viz.SEQ_BLUE[3], label="Existing pack channels")
    ax.axhline(initial[1], ls="--", color=viz.POLICY_COLORS["P4"], label="Existing racks")
    ax.axhline(initial[2], ls="--", color=viz.GRADE_COLORS["RU"], label="Existing workers")
    ax.set_ylabel("Equipment / workers; excludes storage")
    viz.titled(ax, "C1 adds inspection equipment on the existing center network", "Annual totals; storage is separate")
    ax.legend(ncol=2, fontsize=8)
    viz.source_note(fig, "C1 yearly schedule, reports/exp5_centers.csv")
    _finish(fig, "fig5-27_annual_equipment_counts.png")


if __name__ == "__main__":
    render()
