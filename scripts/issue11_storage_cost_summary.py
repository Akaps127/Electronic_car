"""Put 7-year paired storage accounting differences on a per-day scale."""
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "issue11_r2"
DAYS = 2557


def main():
    paired = pd.read_csv(OUT / "storage_routing_paired.csv")
    money_total = ["label_value", "outsourced_value_gross", "terminal_value", "tier1_test_cost",
             "full_test_cost", "module_test_cost", "external_test_cost", "transport_cost",
             "holding_cost", "pending_tier1_cost_not_booked_by_m9"]
    money_day = ["net_including_terminal_after_equip"]
    operating = ["net_including_terminal_after_equip", "days_to_label", "refused",
                 "outsourced_rate", "unlabelled_end"]
    view = paired[paired.metric.isin(money_total + money_day + operating)].copy()
    view["mean_delta_per_day"] = view["mean"]
    view["ci95_low_per_day"] = view["ci95_low"]
    view["ci95_high_per_day"] = view["ci95_high"]
    mask = view.metric.isin(money_total)
    for col in ("mean_delta_per_day", "ci95_low_per_day", "ci95_high_per_day"):
        view.loc[mask, col] /= DAYS
    view["unit"] = view.metric.map({m: "USD/day" for m in money_total + money_day})
    view.loc[view.metric.isin(["days_to_label"]), "unit"] = "days"
    view.loc[view.metric.isin(["refused", "unlabelled_end"]), "unit"] = "packs / 7 years"
    view.loc[view.metric.eq("outsourced_rate"), "unit"] = "fraction"
    cols = ["scenario", "comparison", "metric", "unit", "mean_delta_per_day",
            "ci95_low_per_day", "ci95_high_per_day", "wins", "paired_reps"]
    view[cols].to_csv(OUT / "storage_cost_delta_per_day.csv", index=False)
    print(view[cols].to_string(index=False))


if __name__ == "__main__":
    main()
