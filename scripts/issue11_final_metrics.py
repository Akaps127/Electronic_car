"""Create paired summary tables for the completed Issue 11 add-on runs."""
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import t

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "issue11_r2"


def interval(x):
    x = np.asarray(x, dtype=float)
    h = t.ppf(0.975, len(x) - 1) * x.std(ddof=1) / np.sqrt(len(x))
    return float(x.mean()), float(x.mean() - h), float(x.mean() + h)


def main():
    s1 = pd.read_csv(OUT / "stress_replications.csv")
    r0 = pd.read_csv(OUT / "stress_r0_replications.csv")
    s1 = s1[(s1.year == 2033) & (s1.family == "A") & (s1.lambda_mode == "year_price")]
    cols = ["share_case", "rep", "net_terminal_after_equip", "days_to_label"]
    routes = s1[cols + ["routing"]].pivot(index=["share_case", "rep"], columns="routing")
    r0 = r0[cols].set_index(["share_case", "rep"])
    rows = []
    for metric in ("net_terminal_after_equip", "days_to_label"):
        for route in ("R1", "R2"):
            delta = routes[metric][route] - r0[metric]
            for share in ("base", "capital60", "noncapital70"):
                x = delta.loc[share].to_numpy(dtype=float)
                m, lo, hi = interval(x)
                rows.append(dict(metric=metric, comparison=f"{route}-R0", share_case=share,
                                 mean=m, ci95_low=lo, ci95_high=hi,
                                 positive=int((x > 0).sum()), negative=int((x < 0).sum()),
                                 reps=len(x)))
    pd.DataFrame(rows).to_csv(OUT / "stress_r0_paired.csv", index=False)
    print(pd.DataFrame(rows).to_string(index=False))


if __name__ == "__main__":
    main()
