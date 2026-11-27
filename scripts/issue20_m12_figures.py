"""Plot the M12 routing × skip_full boundary and paired interaction results."""
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "reports" / "issue20_m12_routing" / "final"
FIG = ROOT / "reports" / "issue20_m12_routing"


def main():
    effects = pd.read_csv(DATA / "effects.csv")
    maps = effects[effects.effect.isin(["routing_off", "routing_on"])].copy()
    capacities = ["0.75", "1", "3", "unlimited"]
    shares = ["0.4", "base", "0.5", "0.6", "0.7"]
    fig, axes = plt.subplots(1, 2, figsize=(13, 5), constrained_layout=True)
    vmax = max(1.0, float(np.nanmax(np.abs(maps["mean"]))))
    for ax, effect, title in zip(axes, ("routing_off", "routing_on"),
                                 ("skip_full OFF", "skip_full ON")):
        part = maps[maps.effect == effect]
        grid = np.full((len(capacities), len(shares)), np.nan)
        annotations = {}
        for _, row in part.iterrows():
            i, j = capacities.index(str(row.capacity)), shares.index(str(row.share))
            grid[i, j] = float(row["mean"])
            decision = "R2" if row.ci_low > 0 else "R0" if row.ci_high < 0 else "?"
            annotations[i, j] = f"{decision}\n{row['mean']:.0f}"
        im = ax.imshow(grid, cmap="coolwarm", vmin=-vmax, vmax=vmax, aspect="auto")
        ax.set_title(title)
        ax.set_xticks(range(len(shares)), ["40%", "base", "50%", "60%", "70%"])
        ax.set_yticks(range(len(capacities)), capacities)
        ax.set_xlabel("Metropolitan inflow share")
        ax.set_ylabel("Storage / S1")
        for (i, j), label in annotations.items():
            ax.text(j, i, label, ha="center", va="center", fontsize=8)
    fig.colorbar(im, ax=axes, label="R2 − R0 net value (USD/day)")
    fig.savefig(FIG / "policy_maps.png", dpi=180)
    plt.close(fig)

    interaction = effects[effects.effect == "interaction"].copy()
    interaction["condition"] = interaction.capacity.astype(str) + "×" + interaction.share.astype(str)
    x = np.arange(len(interaction))
    fig, ax = plt.subplots(figsize=(14, 5), constrained_layout=True)
    ax.bar(x, interaction["mean"], color="#617f9e")
    ax.errorbar(x, interaction["mean"],
                yerr=[interaction["mean"] - interaction["ci_low"],
                      interaction["ci_high"] - interaction["mean"]],
                fmt="none", ecolor="#222222", capsize=2, linewidth=0.8)
    ax.axhline(0, color="#333333", linewidth=0.8)
    ax.set_xticks(x, interaction.condition, rotation=50, ha="right")
    ax.set_ylabel("Interaction: (R2−R0)ON − (R2−R0)OFF (USD/day)")
    ax.set_title("Routing × skip_full paired interaction (95% CI)")
    fig.savefig(FIG / "routing_skip_interaction.png", dpi=180)
    plt.close(fig)

    forecast = pd.read_csv(FIG / "forecast" / "forecast_validation_summary.csv")
    labels = [f"{r.capacity}× / {float(r.share):.0%}" for r in forecast.itertuples()]
    fig, axes = plt.subplots(1, len(forecast), figsize=(11, 4.8), constrained_layout=True)
    for ax, (_, row), label in zip(axes, forecast.iterrows(), labels):
        values = [row.forecast_mean_delta, row.actual_mean_delta,
                  row.best_fixed_mean - row.historical_mean]
        bars = ax.bar([0, 1, 2], values, color=["#4477aa", "#ee7733", "#228833"])
        ax.axhline(0, color="#333333", linewidth=0.8)
        ax.set_xticks([0, 1, 2], ["21-day\nforecast", "180-day\nheld-out", "Historic\nregret"])
        ax.set_ylabel("USD/day")
        ax.set_title(label)
        for bar, value in zip(bars, values):
            offset = max(abs(value) * 0.04, 1.0)
            ax.text(bar.get_x() + bar.get_width()/2, value + (offset if value >= 0 else -offset),
                    f"{value:,.0f}", ha="center", va="bottom" if value >= 0 else "top", fontsize=9)
    fig.suptitle("Forecast choice and independent follow-up")
    fig.savefig(FIG / "forecast_policy_comparison.png", dpi=180)
    plt.close(fig)

    annual_path = FIG / "final_7year_annual" / "annual_reps.csv"
    if annual_path.exists():
        annual = pd.read_csv(annual_path)
        annual = annual[annual.arm.isin(["R0_ON", "R2_ON"])]
        grouped = annual.groupby(["capacity", "share", "year", "arm"], as_index=False).net_after_equip_per_day.mean()
        fig, axes = plt.subplots(1, 2, figsize=(12, 4.5), constrained_layout=True, sharey=False)
        for ax, (cap, share) in zip(axes, [("0.75", "0.5"), ("3", "0.4")]):
            part = grouped[(np.isclose(grouped.capacity.astype(float), float(cap)))
                           & (np.isclose(grouped.share.astype(float), float(share)))]
            for arm, label, color in (("R0_ON", "R0 + skip_full", "#537895"),
                                      ("R2_ON", "R2 + skip_full", "#d08b45")):
                series = part[part.arm == arm].sort_values("year")
                ax.plot(series.year, series.net_after_equip_per_day, marker="o", label=label, color=color)
            ax.set_title(f"Storage {cap}×, metro share {float(share):.0%}")
            ax.set_xlabel("Year")
            ax.set_ylabel("Operating net after equipment (USD/day)")
            ax.legend(frameon=False)
        fig.savefig(FIG / "seven_year_policy_comparison.png", dpi=180)
        plt.close(fig)


if __name__ == "__main__":
    main()
