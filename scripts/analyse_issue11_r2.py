"""Recompute paired 95% t intervals for the Issue 11 experiment outputs."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "issue11_r2"


def interval(x):
    v = pd.to_numeric(pd.Series(x), errors="coerce").dropna().to_numpy(float)
    if not len(v):
        return np.nan, np.nan, np.nan, 0
    mean = float(v.mean())
    if len(v) == 1:
        return mean, np.nan, np.nan, 1
    half = float(stats.t.ppf(0.975, len(v) - 1) * stats.sem(v))
    return mean, mean - half, mean + half, len(v)


def summarize_groups(df, keys, metrics, outfile):
    path = OUT / outfile
    if path.exists():
        return
    rows = []
    for key, g in df.groupby(keys, dropna=False):
        key = key if isinstance(key, tuple) else (key,)
        row = dict(zip(keys, key))
        for m in metrics:
            mean, lo, hi, n = interval(g[m])
            row.update({f"{m}_mean": mean, f"{m}_ci95_low": lo,
                        f"{m}_ci95_high": hi, f"{m}_n": n})
        rows.append(row)
    pd.DataFrame(rows).to_csv(path, index=False)


def paired_routes(df, keys, metrics, outfile):
    path = OUT / outfile
    if path.exists():
        return
    rows = []
    for key, g in df.groupby(keys, dropna=False):
        key = key if isinstance(key, tuple) else (key,)
        p = g.pivot(index="rep", columns="routing", values=metrics)
        if not {"R1", "R2"}.issubset(set(p.columns.get_level_values(1))):
            continue
        row = dict(zip(keys, key))
        for m in metrics:
            d = p[(m, "R2")] - p[(m, "R1")]
            mean, lo, hi, n = interval(d)
            row.update({f"R2_minus_R1_{m}": mean,
                        f"R2_minus_R1_{m}_ci95_low": lo,
                        f"R2_minus_R1_{m}_ci95_high": hi,
                        f"R2_minus_R1_{m}_wins": int((d > 0).sum()),
                        "paired_reps": n})
        rows.append(row)
    pd.DataFrame(rows).to_csv(path, index=False)


def paired_columns(df, keys, contrasts, metrics, outfile):
    rows = []
    for key, g in df.groupby(keys, dropna=False):
        key = key if isinstance(key, tuple) else (key,)
        row = dict(zip(keys, key))
        for high, low in contrasts:
            p = g.pivot(index="rep", columns=high[0], values=metrics)
            # high/low are (column name, category value)
            for m in metrics:
                d = p[(m, high[1])] - p[(m, low[1])]
                mean, lo, hi, n = interval(d)
                tag = f"{high[1]}_minus_{low[1]}_{m}"
                row.update({tag: mean, f"{tag}_ci95_low": lo,
                            f"{tag}_ci95_high": hi, f"{tag}_wins": int((d > 0).sum()),
                            "paired_reps": n})
        rows.append(row)
    pd.DataFrame(rows).to_csv(OUT / outfile, index=False)


def main():
    stress = pd.read_csv(OUT / "stress_replications.csv")
    summarize_groups(stress, ["family", "year", "share_case", "routing", "lambda_mode"],
                     ["net_terminal_after_equip", "days_to_label", "transport_per_pack",
                      "arrivals", "unlabelled_end", "storage_max", "util_F", "util_R"],
                     "stress_summary.csv")
    paired_routes(stress[stress.family.isin(["A", "B"])], ["family", "year", "share_case"],
                  ["net_terminal_after_equip", "days_to_label", "transport_per_pack"],
                  "stress_paired_routing.csv")

    rack = pd.read_csv(OUT / "rack_fault_replications.csv")
    summarize_groups(rack, ["year", "routing"],
                     ["net_terminal_after_equip", "days_to_label", "transport_per_pack",
                      "arrivals", "storage_max", "util_F", "util_R"],
                     "rack_fault_summary.csv")
    paired_routes(rack.assign(family="rack_fault", share_case="base"),
                  ["family", "year", "share_case"],
                  ["net_terminal_after_equip", "days_to_label", "transport_per_pack"],
                  "rack_fault_paired_routing.csv")

    lam = pd.read_csv(OUT / "exp8_lambda_replications.csv")
    summarize_groups(lam, ["config"], ["net_terminal_per_day", "days_to_label", "arrivals",
                                         "unlabelled_end"], "exp8_lambda_summary.csv")
    p = lam.pivot(index="rep", columns="config", values=["net_terminal_per_day", "days_to_label", "unlabelled_end"])
    rows = []
    for metric in ["net_terminal_per_day", "days_to_label", "unlabelled_end"]:
        d = p[(metric, "precomputed_current_lambda")] - p[(metric, "zero_lambda_exp8")]
        mean, lo, hi, n = interval(d)
        rows.append(dict(metric=metric, comparison="current_lambda - zero_lambda",
                         mean=mean, ci95_low=lo, ci95_high=hi, paired_reps=n,
                         wins=int((d > 0).sum())))
    pd.DataFrame(rows).to_csv(OUT / "exp8_lambda_paired.csv", index=False)

    # R0/R2 from exp7 plus the added same-seed C1 P4+R1 arm.
    old = pd.read_csv(ROOT / "reports" / "exp7_main.csv")
    old = old[(old.case == "base") & (old.variant.fillna("") == "")]
    old = old[old.config.isin(["des_P4", "des_P4R2"])].copy()
    old["routing"] = old.config.map({"des_P4": "R0", "des_P4R2": "R2"})
    old = old.rename(columns={"net_term_after_equip": "net_terminal_after_equip"})
    old_years = pd.read_csv(ROOT / "reports" / "exp7_main_years.csv")
    old_years = old_years[(old_years.case == "base") & (old_years.variant.fillna("") == "")]
    old_transport = old_years[old_years.config.isin(["des_P4", "des_P4R2"])].groupby(["config", "rep"]).transport_per_pack.mean().reset_index()
    old = old.merge(old_transport, on=["config", "rep"], how="left")
    new = pd.read_csv(OUT / "c1_p4r1_replications.csv")
    new["routing"] = "R1"
    new = new.rename(columns={"net_term_after_equip": "net_terminal_after_equip"})
    new_years = pd.read_csv(OUT / "c1_p4r1_yearly.csv")
    new_transport = new_years.groupby("rep").transport_per_pack.mean().reset_index()
    new = new.merge(new_transport, on="rep", how="left")
    c1 = pd.concat([old, new], ignore_index=True)
    summarize_groups(c1, ["routing"], ["net_terminal_after_equip", "days_to_label",
                                         "transport_per_pack", "arrivals", "unlabelled_end"],
                     "c1_routing_summary.csv")
    rows = []
    p = c1.pivot(index="rep", columns="routing", values=["net_terminal_after_equip", "days_to_label"])
    for higher, lower in [("R1", "R0"), ("R2", "R1"), ("R2", "R0")]:
        row = {"comparison": f"{higher} - {lower}"}
        for m in ["net_terminal_after_equip", "days_to_label"]:
            d = p[(m, higher)] - p[(m, lower)]
            mean, lo, hi, n = interval(d)
            row.update({m: mean, f"{m}_ci95_low": lo, f"{m}_ci95_high": hi,
                        f"{m}_wins": int((d > 0).sum()), "paired_reps": n})
        rows.append(row)
    pd.DataFrame(rows).to_csv(OUT / "c1_routing_paired.csv", index=False)
    print("Wrote issue11 summary and paired CI tables.")


if __name__ == "__main__":
    main()
