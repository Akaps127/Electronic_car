"""Summarize 7-year center loads from the paired storage accounting runs."""
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "issue11_r2"


def main():
    src = pd.read_csv(OUT / "storage_economic_centers.csv")
    metrics = ["arrivals", "labelled", "outsourced", "unlabelled_end", "max_storage",
               "transport_cost", "full_tests", "module_tests"]
    rows = []
    for (scenario, route, center), g in src.groupby(["scenario", "route", "center"]):
        row = dict(scenario=scenario, route=route, center=center, reps=len(g))
        for metric in metrics:
            row[f"{metric}_mean"] = float(g[metric].mean())
            row[f"{metric}_p95"] = float(g[metric].quantile(.95))
            row[f"{metric}_max"] = float(g[metric].max())
        rows.append(row)
    out = pd.DataFrame(rows).sort_values(["scenario", "route", "center"])
    out.to_csv(OUT / "storage_center_summary.csv", index=False)
    print(out[out.scenario == "S1_current"][["route", "center", "arrivals_mean", "labelled_mean",
                                             "outsourced_mean", "max_storage_mean", "max_storage_max"]].to_string(index=False))


if __name__ == "__main__":
    main()
