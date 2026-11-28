"""Create Study 2 × M12 figures from persisted paired outputs."""
from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports/study2_m12_ai_reliability"


def _save(fig, name):
    fig.savefig(OUT / f"{name}.png", dpi=300, bbox_inches="tight")
    fig.savefig(OUT / f"{name}.svg", bbox_inches="tight")
    plt.close(fig)


def build(prefix: str, routing_prefix: str = "routing_interaction",
          congestion_prefix: str = "congestion_interaction",
          skip_full_prefix: str = "skip_full_interaction",
          longterm_prefix: str = "final_7year"):
    import sys
    sys.path.insert(0, str(ROOT / "src"))
    from battery_triage import viz
    viz.setup()
    raw = pd.read_csv(OUT / f"{prefix}_replicates.csv")
    effects = pd.read_csv(OUT / f"{prefix}_paired_effects.csv")
    reliability = pd.read_csv(OUT / f"{prefix}_prediction_metrics.csv")
    labels = sorted(raw.dataset.unique())

    fig, ax = plt.subplots(figsize=(12, 5.6))
    x = np.arange(len(labels))
    for arm, marker, color in (("P0", "o", viz.CATEGORICAL[0]),
                               ("P4-Legacy", "s", viz.CATEGORICAL[1]),
                               ("P4-Recal", "^", viz.CATEGORICAL[2])):
        means, lows, highs = [], [], []
        for ds in labels:
            values = raw.loc[(raw.dataset == ds) & (raw.arm == arm), "net_after_equip_per_day"].to_numpy()
            mean = float(values.mean())
            half = 1.96 * float(values.std(ddof=1) / np.sqrt(len(values))) if len(values) > 1 else 0.0
            means.append(mean); lows.append(mean - half); highs.append(mean + half)
        ax.errorbar(x, means, yerr=[np.array(means) - lows, np.array(highs) - means],
                    marker=marker, color=color, capsize=3, label=arm)
    ax.set_xticks(x, [f"{d.replace('_', ' ')}\nn={int(raw.loc[raw.dataset.eq(d), 'calibration_n'].iloc[0])}" for d in labels])
    ax.set_ylabel("Net value after equipment ($/day)")
    ax.set_title("National M12 policy economics by held-out domain")
    ax.legend(frameon=False, ncol=3)
    _save(fig, "fig1_national_policy_economics")

    pivot = effects.pivot(index=["dataset", "calibration_n"], columns="contrast", values="mean").reset_index()
    r = reliability.pivot(index=["dataset", "calibration_n"], columns="arm", values="coverage90").reset_index()
    cov = r["P4-Recal"] - r["P4-Legacy"]
    fig, ax = plt.subplots(figsize=(8, 6))
    ax.axhline(0, color=viz.TEXT_SECONDARY, linewidth=.8)
    for i, row in pivot.iterrows():
        ax.scatter(cov.iloc[i], row["P4-Recal_minus_P4-Legacy"], s=65)
        ax.annotate(row.dataset.replace("_", " "), (cov.iloc[i], row["P4-Recal_minus_P4-Legacy"]),
                    xytext=(4, 4), textcoords="offset points", fontsize=8)
    ax.set_xlabel("Change in 90% coverage (Recal − Legacy)")
    ax.set_ylabel("Change in net value ($/day)")
    ax.set_title("Coverage change does not determine economic value")
    _save(fig, "fig2_coverage_economics")

    congestion = raw.groupby(["dataset", "arm"], as_index=False).agg(
        occupancy=("mean_occupancy", "mean"), net=("net_after_equip_per_day", "mean"))
    legacy = congestion[congestion.arm.eq("P4-Legacy")].set_index("dataset")
    recal = congestion[congestion.arm.eq("P4-Recal")].set_index("dataset")
    fig, ax = plt.subplots(figsize=(8, 6))
    ax.axhline(0, color=viz.TEXT_SECONDARY, linewidth=.8)
    for ds in labels:
        delta = recal.loc[ds, "net"] - legacy.loc[ds, "net"]
        ax.scatter((recal.loc[ds, "occupancy"] + legacy.loc[ds, "occupancy"]) / 2, delta, s=70)
        ax.annotate(ds.replace("_", " "), ((recal.loc[ds, "occupancy"] + legacy.loc[ds, "occupancy"]) / 2, delta),
                    xytext=(4, 4), textcoords="offset points", fontsize=8)
    ax.set_xlabel("Mean national occupancy (packs)")
    ax.set_ylabel("Recalibration effect on net value ($/day)")
    ax.set_title("Inspection crowding and recalibration effect")
    _save(fig, "fig3_crowding_effect")

    route_path = OUT / f"{routing_prefix}_effects.csv"
    if route_path.exists():
        route = pd.read_csv(route_path).sort_values(["dataset", "contrast"]).reset_index(drop=True)
        fig, ax = plt.subplots(figsize=(9, 5.6))
        for i, row in route.iterrows():
            ax.scatter(i, row["mean"])
            ax.vlines(i, row.ci_low, row.ci_high, linewidth=2)
        ax.axhline(0, color=viz.TEXT_SECONDARY, linewidth=.8)
        ax.set_xticks(range(len(route)), [f"{r.dataset.replace('_', ' ')} {r.contrast}" for r in route.itertuples()], rotation=35, ha="right")
        ax.set_ylabel("Paired change in net value ($/day)")
        ax.set_title("Recalibration × routing interaction (skip_full ON)")
        _save(fig, "fig4_routing_interaction")

    congestion_path = OUT / f"{congestion_prefix}_effects.csv"
    if congestion_path.exists():
        congestion = pd.read_csv(congestion_path).sort_values(["dataset", "contrast"]).reset_index(drop=True)
        fig, ax = plt.subplots(figsize=(9, 5.6))
        for i, row in congestion.iterrows():
            ax.scatter(i, row["mean"])
            ax.vlines(i, row.ci_low, row.ci_high, linewidth=2)
        ax.axhline(0, color=viz.TEXT_SECONDARY, linewidth=.8)
        ax.set_xticks(range(len(congestion)), [f"{r.dataset.replace('_', ' ')} {r.contrast}"
                                                for r in congestion.itertuples()], rotation=35, ha="right")
        ax.set_ylabel("Paired change in net value ($/day)")
        ax.set_title("Recalibration × inflow crowding interaction")
        _save(fig, "fig4b_congestion_interaction")

    skip_path = OUT / f"{skip_full_prefix}_effects.csv"
    if skip_path.exists():
        skip = pd.read_csv(skip_path).sort_values(["dataset", "contrast"]).reset_index(drop=True)
        fig, ax = plt.subplots(figsize=(9, 5.6))
        for i, row in skip.iterrows():
            ax.scatter(i, row["mean"])
            ax.vlines(i, row.ci_low, row.ci_high, linewidth=2)
        ax.axhline(0, color=viz.TEXT_SECONDARY, linewidth=.8)
        ax.set_xticks(range(len(skip)), [f"{r.dataset.replace('_', ' ')} {r.contrast}"
                                          for r in skip.itertuples()], rotation=35, ha="right")
        ax.set_ylabel("Paired change in net value ($/day)")
        ax.set_title("Recalibration × full-capacity avoidance interaction")
        _save(fig, "fig4c_skip_full_interaction")

    long_path = OUT / f"{longterm_prefix}_annual.csv"
    if long_path.exists():
        annual = pd.read_csv(long_path)
        fig, ax = plt.subplots(figsize=(9, 5.6))
        for (ds, arm), group in annual.groupby(["dataset", "arm"]):
            if arm not in ("P0", "P4-Legacy", "P4-Recal"):
                continue
            by_year = group.groupby("year").net_after_equip_per_day.mean()
            ax.plot(by_year.index, by_year.values, marker="o", label=f"{ds}: {arm}")
        ax.set_xlabel("Year")
        ax.set_ylabel("Net operating value after equipment ($/day)")
        ax.set_title("Seven-year national operating outcomes")
        ax.legend(frameon=False, fontsize=8, ncol=2)
        _save(fig, "fig5_seven_year_outcomes")

    rows = []
    for row in effects.loc[effects.contrast.eq("P4-Recal_minus_P4-Legacy")].itertuples():
        decision = "Recal" if row.ci_low > 0 else "Legacy" if row.ci_high < 0 else "Uncertain"
        rows.append([f"{row.dataset} (n={row.calibration_n})", f"{row.mean:,.0f}",
                     f"[{row.ci_low:,.0f}, {row.ci_high:,.0f}]", decision])
    fig, ax = plt.subplots(figsize=(10, 3.3))
    ax.axis("off")
    table = ax.table(cellText=rows, colLabels=["Condition", "Recal − Legacy", "95% CI", "Observed choice"],
                     loc="center", cellLoc="left")
    table.auto_set_font_size(False); table.set_fontsize(9); table.scale(1, 1.45)
    ax.set_title("Evidence-bounded policy choice map", pad=14)
    _save(fig, "fig6_policy_choice_map")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prefix", default="final_1year")
    parser.add_argument("--routing-prefix", default="routing_interaction")
    parser.add_argument("--congestion-prefix", default="congestion_interaction")
    parser.add_argument("--skip-full-prefix", default="skip_full_interaction")
    parser.add_argument("--longterm-prefix", default="final_7year")
    args = parser.parse_args()
    build(args.prefix, args.routing_prefix, args.congestion_prefix,
          args.skip_full_prefix, args.longterm_prefix)


if __name__ == "__main__":
    main()
