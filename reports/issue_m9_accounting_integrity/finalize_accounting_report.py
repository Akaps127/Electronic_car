from __future__ import annotations

import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import t

OUT = Path("reports/issue_m9_accounting_integrity")
DAYS = 2557


def ci(values):
    x = np.asarray(values, float)
    m = float(x.mean())
    h = float(t.ppf(.975, len(x) - 1) * x.std(ddof=1) / np.sqrt(len(x))) if len(x) > 1 else np.nan
    return m, m - h, m + h


def main():
    single = pd.read_csv(OUT / "m9_single_center_accounting.csv")
    event_exceptions = pd.read_csv(OUT / "event_level_cost_audit.csv", low_memory=False)
    omitted_flag = event_exceptions.omitted_from_official.astype(str).str.lower().eq("true")
    exact_omissions = event_exceptions[
        (event_exceptions.simulator == "single_center") & omitted_flag
    ].groupby(["policy", "rep", "year_completed"], dropna=False).amount.sum()
    single["omitted_completed_cost"] = [exact_omissions.get((r.policy, r.rep, r.year), 0.0)
                                        for r in single.itertuples()]
    single["annual_accounting_adjustment"] = single.official_label_cost - single.verified_completed_cost
    single.to_csv(OUT / "m9_single_center_accounting.csv", index=False)
    network = pd.read_csv(OUT / "network_accounting_by_year.csv")
    reconciliation = pd.read_csv(OUT / "accounting_reconciliation.csv")
    single_missing = single.groupby(["policy", "rep"]).omitted_completed_cost.sum()
    single_rows = reconciliation.simulator.eq("single_center")
    reconciliation.loc[single_rows, "verified_completed_cost"] = [
        single_missing.get((r.config, r.rep), 0.0)
        for r in reconciliation.loc[single_rows].itertuples()
    ]
    reconciliation.loc[single_rows, "verified_profit"] = (
        reconciliation.loc[single_rows, "official_profit"] -
        reconciliation.loc[single_rows, "verified_completed_cost"] / DAYS
    )
    reconciliation["omitted_completed_cost"] = np.where(
        reconciliation.simulator.eq("network"),
        reconciliation.verified_completed_cost - reconciliation.official_recorded_cost,
        reconciliation.verified_completed_cost,
    )
    reconciliation["identity_residual"] = np.where(
        reconciliation.simulator.eq("network"),
        reconciliation.verified_profit - (reconciliation.official_profit +
                                           (reconciliation.official_recorded_cost -
                                            reconciliation.verified_completed_cost) / DAYS),
        reconciliation.verified_profit - (reconciliation.official_profit -
                                           reconciliation.omitted_completed_cost / DAYS),
    )
    reconciliation.to_csv(OUT / "accounting_reconciliation.csv", index=False)
    profit = pd.read_csv(OUT / "policy_profit_before_after.csv")
    paired = pd.read_csv(OUT / "paired_accounting_effects_ci.csv")
    paired = paired[paired.scope.isin(["year", "7y"])].copy()
    profit["simulator"] = profit.get("simulator", pd.Series(index=profit.index, dtype=object)).fillna("network")
    profit = profit[profit.simulator == "network"].copy()

    # Add single-center seven-year profit pairs from the already observed 30 reruns.
    sr = reconciliation[reconciliation.simulator == "single_center"]
    single_profit = pd.DataFrame([dict(
        simulator="single_center", config=r.config, rep=int(r.rep),
        official_net_per_day=float(r.official_profit),
        corrected_net_per_day=float(r.verified_profit),
        correction_per_day=float(r.verified_profit - r.official_profit),
        official_net_terminal_per_day=np.nan, corrected_net_terminal_per_day=np.nan,
        correction_per_7y_total=float(r.verified_profit - r.official_profit) * DAYS,
        official_unlabelled_end=int(single[(single.policy == r.config) & (single.rep == r.rep)]
                                     .sort_values("year").iloc[-1].unlabelled_end))
        for r in sr.itertuples()])
    profit = pd.concat([single_profit, profit], ignore_index=True, sort=False)
    profit.to_csv(OUT / "policy_profit_before_after.csv", index=False)

    added = []
    for y in sorted(single.year.unique()):
        a = single[(single.policy == "P0") & (single.year == y)].set_index("rep")
        b = single[(single.policy == "P4") & (single.year == y)].set_index("rep")
        ids = sorted(set(a.index) & set(b.index))
        for metric, vals in (("official_P4_minus_P0", [b.loc[i, "official_net_per_day"] - a.loc[i, "official_net_per_day"] for i in ids]),
                             ("verified_P4_minus_P0", [b.loc[i, "verified_net_per_day"] - a.loc[i, "verified_net_per_day"] for i in ids])):
            m, lo, hi = ci(vals)
            added.append(dict(scope="single_center_year", year=y, metric=metric, n=len(vals), mean=m,
                              ci95_low=lo, ci95_high=hi, wins=sum(v > 0 for v in vals)))
    a = profit[(profit.simulator == "single_center") & (profit.config == "P0")].set_index("rep")
    b = profit[(profit.simulator == "single_center") & (profit.config == "P4")].set_index("rep")
    ids = sorted(set(a.index) & set(b.index))
    for metric, col in (("official_P4_minus_P0", "official_net_per_day"),
                        ("verified_P4_minus_P0", "corrected_net_per_day")):
        vals = [b.loc[i, col] - a.loc[i, col] for i in ids]
        m, lo, hi = ci(vals)
        added.append(dict(scope="single_center_7y", year="all", metric=metric, n=len(vals), mean=m,
                          ci95_low=lo, ci95_high=hi, wins=sum(v > 0 for v in vals)))
    ids = set(paired.loc[paired.scope == "7y", "year"].astype(str))
    netprofit = profit[profit.simulator == "network"]
    a = netprofit[netprofit.config == "cur_P0"].set_index("rep")
    b = netprofit[netprofit.config == "cur_P4R2"].set_index("rep")
    ids = sorted(set(a.index) & set(b.index))
    for metric, col in (("official_terminal_P4R2_minus_P0R1", "official_net_terminal_per_day"),
                        ("verified_terminal_P4R2_minus_P0R1", "corrected_net_terminal_per_day")):
        vals = [b.loc[i, col] - a.loc[i, col] for i in ids]
        m, lo, hi = ci(vals)
        added.append(dict(scope="7y_terminal", year="all", metric=metric, n=len(vals), mean=m,
                          ci95_low=lo, ci95_high=hi, wins=sum(v > 0 for v in vals)))
    for config in ["cur_P0", "cur_P4R2"]:
        vals = (netprofit[netprofit.config == config].corrected_net_per_day -
                netprofit[netprofit.config == config].official_net_per_day).to_numpy()
        m, lo, hi = ci(vals)
        added.append(dict(scope="7y_cost_correction", year="all", metric=f"profit_change_{config}",
                          n=len(vals), mean=m, ci95_low=lo, ci95_high=hi, wins=np.nan))
    gap_delta = [(b.loc[i, "corrected_net_per_day"] - a.loc[i, "corrected_net_per_day"])
                 - (b.loc[i, "official_net_per_day"] - a.loc[i, "official_net_per_day"])
                 for i in ids]
    m, lo, hi = ci(gap_delta)
    added.append(dict(scope="7y_cost_correction", year="all", metric="change_in_policy_gap",
                      n=len(gap_delta), mean=m, ci95_low=lo, ci95_high=hi, wins=np.nan))
    paired = pd.concat([paired, pd.DataFrame(added)], ignore_index=True)
    paired.to_csv(OUT / "paired_accounting_effects_ci.csv", index=False)

    # Reconcile exact replay behavior against the official source CSVs.
    replay = []
    official = pd.read_csv("reports/exp7_main.csv")
    official = official[(official.case == "base") & (official.variant.fillna("") == "") &
                        official.config.isin(["cur_P0", "cur_P4R2"])].set_index(["config", "rep"])
    for r in netprofit.itertuples():
        s = official.loc[(r.config, r.rep)]
        yrs = network[(network.config == r.config) & (network.rep == r.rep)]
        replay.append(dict(simulator="network", config=r.config, rep=r.rep,
                           profit_abs_diff=abs(r.official_net_per_day - s.net_per_day),
                           terminal_abs_diff=abs(r.official_net_terminal_per_day - s.net_terminal_per_day),
                           arrivals_match=int(int(yrs.arrivals.sum()) == int(s.arrivals)),
                           labelled_match=np.nan, unlabelled_match=int(r.official_unlabelled_end == int(s.unlabelled_end))))
    e4 = pd.read_csv("reports/exp4_main.csv")
    e4 = e4[(e4.tag == "main") & e4.policy_label.isin(["P0", "P4"])].set_index(["policy_label", "rep"])
    for r in single_profit.itertuples():
        s = e4.loc[(r.config, r.rep)]
        yrs = single[(single.policy == r.config) & (single.rep == r.rep)]
        replay.append(dict(simulator="single_center", config=r.config, rep=r.rep,
                           profit_abs_diff=abs(r.official_net_per_day - s.net_per_day),
                           terminal_abs_diff=np.nan,
                           arrivals_match=int(int(yrs.arrivals.sum()) == int(s.arrivals)),
                           labelled_match=np.nan,
                           unlabelled_match=int(r.official_unlabelled_end == int(s.unlabelled_end))))
    pd.DataFrame(replay).to_csv(OUT / "replay_validation.csv", index=False)

    # Compact charts, per-run dollar values unless stated otherwise.
    colors = {"P0": "#718096", "P4": "#2B6CB0", "cur_P0": "#718096", "cur_P4R2": "#2F855A"}
    omissions = pd.DataFrame([
        {"policy": "M9 single P0", "amount": single[single.policy == "P0"].groupby("rep").omitted_completed_cost.sum().mean()},
        {"policy": "M9 single P4", "amount": single[single.policy == "P4"].groupby("rep").omitted_completed_cost.sum().mean()},
        {"policy": "Network P0/R1", "amount": (reconciliation[(reconciliation.simulator == "network") & (reconciliation.config == "cur_P0")].verified_completed_cost - reconciliation[(reconciliation.simulator == "network") & (reconciliation.config == "cur_P0")].official_recorded_cost).mean()},
        {"policy": "Network P4/R2", "amount": (reconciliation[(reconciliation.simulator == "network") & (reconciliation.config == "cur_P4R2")].verified_completed_cost - reconciliation[(reconciliation.simulator == "network") & (reconciliation.config == "cur_P4R2")].official_recorded_cost).mean()},
    ])
    fig, ax = plt.subplots(figsize=(8, 4.5))
    bars = ax.bar(omissions.policy, omissions.amount, color=["#718096", "#2B6CB0", "#718096", "#2F855A"])
    ax.set_ylabel("Additional completed inspection cost per 7-year run (USD)")
    ax.set_title("Inspection cost omitted from official profit")
    ax.tick_params(axis="x", rotation=12)
    ax.bar_label(bars, fmt="$%.0f", padding=3)
    fig.tight_layout(); fig.savefig(OUT / "inspection_cost_correction.png", dpi=180); plt.close(fig)

    annual = network.groupby(["config", "year"], as_index=False).accounting_adjustment.mean()
    fig, ax = plt.subplots(figsize=(8, 4.5))
    for config in ["cur_P0", "cur_P4R2"]:
        d = annual[annual.config == config]
        ax.plot(d.year, d.accounting_adjustment, marker="o", label=config, color=colors[config])
    ax.axhline(0, color="#777", linewidth=.8)
    ax.set_ylabel("Official profit adjustment per run (USD/year)")
    ax.set_title("Network annual correction: label-year vs cost-event year")
    ax.legend(); fig.tight_layout(); fig.savefig(OUT / "network_annual_correction.png", dpi=180); plt.close(fig)

    gaps = paired[(paired.scope == "7y") & paired.metric.isin(["official_P4R2_minus_P0R1", "verified_P4R2_minus_P0R1"])]
    gaps_term = paired[(paired.scope == "7y_terminal") & paired.metric.isin(["official_terminal_P4R2_minus_P0R1", "verified_terminal_P4R2_minus_P0R1"])]
    fig, axes = plt.subplots(1, 2, figsize=(9, 4.5))
    for ax, data, title in ((axes[0], gaps, "Terminal value excluded"), (axes[1], gaps_term, "Terminal value included")):
        labels = ["Official", "Cost-event corrected"]
        data = data.reset_index(drop=True)
        means = data["mean"].to_numpy()
        err = np.vstack([means - data.ci95_low.to_numpy(), data.ci95_high.to_numpy() - means])
        ax.bar(labels, means, yerr=err, capsize=4, color=["#718096", "#2F855A"])
        ax.set_title(title); ax.set_ylabel("P4/R2 − P0/R1 (USD/day)")
        ax.tick_params(axis="x", rotation=10)
    fig.tight_layout(); fig.savefig(OUT / "national_policy_profit_gap.png", dpi=180); plt.close(fig)

    summary = dict(
        reps=30,
        national={
            c: dict(official_net_per_day=float(g.official_net_per_day.mean()),
                    corrected_net_per_day=float(g.corrected_net_per_day.mean()),
                    correction_per_day=float(g.correction_per_day.mean()),
                    terminal_official_per_day=float(g.official_net_terminal_per_day.mean()),
                    terminal_corrected_per_day=float(g.corrected_net_terminal_per_day.mean()))
            for c, g in netprofit.groupby("config")},
        single_center_missing_cost_per_run={
            c: float(g.groupby("rep").omitted_completed_cost.sum().mean())
            for c, g in single.groupby("policy")},
        replay_max_abs_profit_diff=float(pd.DataFrame(replay).profit_abs_diff.max()),
        replay_all_arrivals_match=bool(pd.DataFrame(replay).arrivals_match.fillna(1).astype(bool).all()),
        replay_all_end_unlabelled_match=bool(pd.DataFrame(replay).unlabelled_match.fillna(1).astype(bool).all()),
    )
    (OUT / "audit_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
