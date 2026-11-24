"""Build Study 2 policy tables and figures from the validated saved runs."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "reports/research_reliability/phase4_p4_impact"
OUT = ROOT / "reports/study2_ai_reliability_policy_selection"
OUT.mkdir(parents=True, exist_ok=True)


def main() -> None:
    import sys
    sys.path.insert(0, str(ROOT / "src"))
    from battery_triage import viz

    summary = pd.read_csv(SOURCE / "p4_impact_summary.csv")
    differences = pd.read_csv(SOURCE / "p4_paired_policy_differences.csv")
    a = summary[(summary.method.eq("A_lodo")) & (summary.policy.eq("P4"))].copy()
    b = summary[(summary.method.eq("C_target")) & (summary.policy.eq("P4"))].copy()
    p0 = summary[(summary.method.eq("C_target")) & (summary.policy.eq("P0"))].copy()

    keys = ["dataset", "calibration_n"]
    metrics = [
        "n_test_groups", "net_per_day_mean", "net_per_day_ci95_lo", "net_per_day_ci95_hi",
        "prediction_coverage_mean", "interval_width_mean", "q50_mae_mean", "over_rate_mean",
        "over_rate_ci95_lo", "over_rate_ci95_hi", "under_rate_mean", "full_inspection_rate_mean",
        "bms_inspection_rate_mean", "average_decision_days_mean", "mean_chamber_queue_hours_mean",
        "outsourced_share_mean",
    ]
    table = a[keys + metrics].rename(columns={c: f"A_{c}" for c in metrics}).merge(
        b[keys + metrics].rename(columns={c: f"B_{c}" for c in metrics}), on=keys, validate="one_to_one"
    ).merge(
        p0[keys + ["net_per_day_mean", "net_per_day_ci95_lo", "net_per_day_ci95_hi",
                   "over_rate_mean", "under_rate_mean", "full_inspection_rate_mean", "bms_inspection_rate_mean"]].rename(columns={
            "net_per_day_mean": "P0_net_per_day_mean", "net_per_day_ci95_lo": "P0_net_per_day_ci95_lo",
            "net_per_day_ci95_hi": "P0_net_per_day_ci95_hi", "over_rate_mean": "P0_over_rate_mean",
            "under_rate_mean": "P0_under_rate_mean", "full_inspection_rate_mean": "P0_full_inspection_rate_mean",
            "bms_inspection_rate_mean": "P0_bms_inspection_rate_mean",
        }), on=keys, validate="one_to_one"
    )

    target_lodo = differences[differences.comparison.eq("target_minus_lodo")][
        keys + ["difference_usd_day", "ci95_lo", "ci95_hi"]
    ].rename(columns={"difference_usd_day": "B_minus_A_usd_day", "ci95_lo": "B_minus_A_ci95_lo",
                      "ci95_hi": "B_minus_A_ci95_hi"})
    target_p0 = differences[differences.comparison.eq("target_P4_minus_P0")][
        keys + ["difference_usd_day", "ci95_lo", "ci95_hi"]
    ].rename(columns={"difference_usd_day": "B_P4_minus_P0_usd_day", "ci95_lo": "B_P4_minus_P0_ci95_lo",
                      "ci95_hi": "B_P4_minus_P0_ci95_hi"})
    table = table.merge(target_lodo, on=keys, validate="one_to_one").merge(
        target_p0, on=keys, validate="one_to_one"
    )
    table["economic_choice_A_or_B"] = np.select(
        [table.B_minus_A_ci95_lo.gt(0), table.B_minus_A_ci95_hi.lt(0)],
        ["B_recalibrate_economically", "A_keep_economically"], default="unresolved"
    )
    table["P4_vs_P0_economic_result"] = np.select(
        [table.B_P4_minus_P0_ci95_lo.gt(0), table.B_P4_minus_P0_ci95_hi.lt(0)],
        ["P4_higher_net_observed", "P0_higher_net_observed"], default="unresolved"
    )
    table = table.sort_values(keys).reset_index(drop=True)
    table.to_csv(OUT / "policy_comparison_by_condition.csv", index=False, encoding="utf-8-sig")

    viz.setup()
    dataset_order = ["LFP_35Ah", "LMO_10Ah", "LMO_25Ah", "LMO_26Ah", "NMC_21Ah"]
    colors = dict(zip(dataset_order, viz.CATEGORICAL[:len(dataset_order)]))
    markers = {10: "o", 20: "s", 40: "^", 60: "D"}

    fig, axes = plt.subplots(1, 2, figsize=(13.5, 6.0))
    fig.subplots_adjust(top=.76, bottom=.20, left=.08, right=.98, wspace=.23)
    ax = axes[0]
    for ds in dataset_order:
        rows = table[table.dataset.eq(ds)]
        if rows.empty:
            continue
        first = rows.iloc[0]
        ax.scatter(first.A_q50_mae_mean, first.A_prediction_coverage_mean, marker="X", s=62,
                   color=colors[ds], edgecolor="black", linewidth=.4, zorder=3)
        for _, row in rows.iterrows():
            ax.plot([row.A_q50_mae_mean, row.B_q50_mae_mean],
                    [row.A_prediction_coverage_mean, row.B_prediction_coverage_mean],
                    color=colors[ds], alpha=.22, linewidth=.8, zorder=1)
            ax.scatter(row.B_q50_mae_mean, row.B_prediction_coverage_mean,
                       marker=markers[int(row.calibration_n)], s=50,
                       color=colors[ds], edgecolor="white", linewidth=.5, zorder=2)
    ax.axhline(.90, color=viz.TEXT_SECONDARY, linewidth=1, linestyle="--")
    ax.set_xlabel("q50 MAE (SOH)")
    ax.set_ylabel("Observed 90% interval coverage")
    ax.set_ylim(0, 1.05)
    dataset_legend = [Line2D([0], [0], marker="o", color="none", markerfacecolor=colors[ds],
                             markeredgecolor="white", label=ds.replace("_", " "), markersize=7)
                      for ds in dataset_order if not table[table.dataset.eq(ds)].empty]
    size_legend = [Line2D([0], [0], marker=markers[n], color=viz.TEXT_SECONDARY,
                          label=f"n={n}", markersize=6, linewidth=0)
                   for n in sorted(table.calibration_n.unique())]
    viz.titled(ax, "Target recalibration can raise coverage while q50 MAE stays fixed",
               "X = existing LODO P4; filled markers = recalibrated P4; labels = calibration n")

    ax = axes[1]
    offsets = dict(zip(dataset_order, np.linspace(-1.8, 1.8, len(dataset_order))))
    for ds in dataset_order:
        rows = table[table.dataset.eq(ds)]
        if rows.empty:
            continue
        color = colors[ds]
        for _, row in rows.iterrows():
            diff = row.B_minus_A_usd_day
            lo = row.B_minus_A_ci95_lo
            hi = row.B_minus_A_ci95_hi
            ax.errorbar(row.calibration_n + offsets[ds], diff, yerr=[[diff-lo], [hi-diff]],
                        fmt=markers[int(row.calibration_n)], color=color, markeredgecolor="white",
                        markeredgewidth=.5, capsize=2, alpha=.9)
    ax.axhline(0, color=viz.TEXT_SECONDARY, linewidth=1)
    ax.set_xticks([10, 20, 40, 60])
    ax.set_xlim(6, 64)
    ax.set_xlabel("Target SOH calibration groups")
    ax.set_ylabel("Recalibrated P4 − existing LODO P4 (USD/day)")
    viz.titled(ax, "The economic choice changes by target dataset",
               "Points show paired means; bars show 95% CI across 30 M9 random seeds")
    fig.legend(handles=dataset_legend + size_legend, loc="lower center", ncol=5,
               bbox_to_anchor=(.5, .035), fontsize=8, frameon=False)
    fig.suptitle("Study 2 · Observed reliability and policy economics", fontsize=15, fontweight="bold", y=.97)
    fig.savefig(OUT / "policy_selection_map.png", dpi=300, bbox_inches="tight")
    fig.savefig(OUT / "policy_selection_map.pdf", bbox_inches="tight")
    fig.savefig(OUT / "policy_selection_map.svg", bbox_inches="tight")
    plt.close(fig)

    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, check=True,
                            capture_output=True, text=True).stdout.strip()
    manifest = {
        "source_commit_at_build": commit,
        "source_data": {
            "m9_summary": (SOURCE / "p4_impact_summary.csv").relative_to(ROOT).as_posix(),
            "paired_differences": (SOURCE / "p4_paired_policy_differences.csv").relative_to(ROOT).as_posix(),
            "m9_run_settings": (SOURCE / "run_metadata.json").relative_to(ROOT).as_posix(),
        },
        "analysis_rule": "B if paired 95% CI(B-A) lower>0; A if upper<0; otherwise unresolved. This is economic-only; safety is reported separately.",
        "condition_rows": int(len(table)),
        "figures": ["policy_selection_map.png", "policy_selection_map.pdf", "policy_selection_map.svg"],
        "table": "policy_comparison_by_condition.csv",
    }
    (OUT / "study2_analysis_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Wrote {len(table)} condition rows, three map formats, and study2_analysis_manifest.json")


if __name__ == "__main__":
    main()
