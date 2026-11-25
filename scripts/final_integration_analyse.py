from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import t

from final_integration_doe_audit import ARMS, OUT

ROOT = Path(__file__).resolve().parents[1]
RUNS = OUT / "doe_lambda_runs.csv"
METRICS = ["net_terminal_per_day", "net_operating_per_day", "terminal_per_day",
           "days_to_label", "over_rate", "unlabelled_end", "storage_end",
           "arrivals", "refused", "F_per_day", "M_per_day", "now_share",
           "util_F", "util_R", "storage_mean", "storage_max",
           "equipment_cost_per_day", "booked_cost_per_day", "holding_cost_per_day",
           "transport_cost_per_day", "accounting_residual"]
EFFECTS = {
    "equipment_C_minus_A": ("C_C1_lambda0", "A_current_lambda0"),
    "equipment_D_minus_B": ("D_C1_C1lambda", "B_current_C1lambda"),
    "lambda_B_minus_A": ("B_current_C1lambda", "A_current_lambda0"),
    "lambda_D_minus_C": ("D_C1_C1lambda", "C_C1_lambda0"),
    "interaction_lambda_effect_D_minus_C_minus_B_minus_A": None,
    "package_D_minus_A": ("D_C1_C1lambda", "A_current_lambda0"),
}


def ci(values) -> tuple[float, float, float, int]:
    x = np.asarray(values, dtype=float)
    x = x[np.isfinite(x)]
    n = len(x)
    if n == 0:
        return float("nan"), float("nan"), float("nan"), 0
    mean = float(x.mean())
    if n == 1:
        return mean, float("nan"), float("nan"), n
    half = float(t.ppf(0.975, n - 1) * x.std(ddof=1) / np.sqrt(n))
    return mean, mean - half, mean + half, n


def main() -> None:
    x = pd.read_csv(RUNS)
    expected = 10 * 30 * 4
    if len(x) != expected or x.duplicated(["point", "rep", "arm"]).any():
        raise ValueError(f"Need exactly {expected} unique runs; got {len(x)}")
    if set(x.arm) != set(ARMS) or x.groupby("point").size().ne(120).any():
        raise ValueError("Incomplete DOE cells or replication groups")
    if x.accounting_residual.abs().max() > 1e-6:
        raise AssertionError("Event accounting does not reconstruct net within $1e-6/day")
    for metric in METRICS:
        if metric not in x:
            raise ValueError(f"Missing metric {metric}")

    # Paired CIs for each frozen DOE condition and each policy effect.
    rows = []
    for metric in METRICS:
        p = x.pivot(index=["point", "rep"], columns="arm", values=metric)
        diff = {
            "equipment_C_minus_A": p["C_C1_lambda0"] - p["A_current_lambda0"],
            "equipment_D_minus_B": p["D_C1_C1lambda"] - p["B_current_C1lambda"],
            "lambda_B_minus_A": p["B_current_C1lambda"] - p["A_current_lambda0"],
            "lambda_D_minus_C": p["D_C1_C1lambda"] - p["C_C1_lambda0"],
            "interaction_lambda_effect_D_minus_C_minus_B_minus_A":
                (p["D_C1_C1lambda"] - p["C_C1_lambda0"])
                - (p["B_current_C1lambda"] - p["A_current_lambda0"]),
            "package_D_minus_A": p["D_C1_C1lambda"] - p["A_current_lambda0"],
        }
        for effect, vals in diff.items():
            for point in sorted(x.point.unique()):
                v = vals.xs(point, level="point").to_numpy()
                mean, lo, hi, n = ci(v)
                rows.append(dict(scope="point", point=int(point), effect=effect, metric=metric,
                                 estimate=mean, ci_low=lo, ci_high=hi, n=n,
                                 positive_replications=int(np.sum(v > 0)),
                                 negative_replications=int(np.sum(v < 0))))
            # Average each common replication over the 10 fixed DOE conditions,
            # then form the replication CI; this is descriptive of this fixed set.
            by_rep = vals.groupby(level="rep").mean().to_numpy()
            mean, lo, hi, n = ci(by_rep)
            point_means = vals.groupby(level="point").mean()
            rows.append(dict(scope="selected_10_point_average", point="ALL_FIXED",
                             effect=effect, metric=metric, estimate=mean, ci_low=lo,
                             ci_high=hi, n=n,
                             positive_replications=int(np.sum(by_rep > 0)),
                             negative_replications=int(np.sum(by_rep < 0)),
                             points_positive=int(np.sum(point_means > 0)),
                             points_negative=int(np.sum(point_means < 0))))
    effects = pd.DataFrame(rows)
    effects.to_csv(OUT / "doe_effect_decomposition.csv", index=False)

    arm_rows = []
    for metric in METRICS:
        for (point, arm), g in x.groupby(["point", "arm"]):
            mean, lo, hi, n = ci(g[metric])
            arm_rows.append(dict(point=int(point), arm=arm, metric=metric,
                                 estimate=mean, ci_low=lo, ci_high=hi, n=n))
    pd.DataFrame(arm_rows).to_csv(OUT / "doe_lambda_fair_comparison.csv", index=False)

    # Compare corrected accounting against the historical 5-rep DOE rows on
    # the identical P4/R2/current-equipment/lambda=0 cells.
    old = pd.read_csv(ROOT / "reports" / "exp8_doe.csv")
    old = old[(old.config == "cur_P4R2") & (old.rep < 5)]
    new = x[(x.arm == "A_current_lambda0") & (x.rep < 5)]
    match = old.merge(new, on=["point", "rep"], suffixes=("_old", "_corrected"), validate="one_to_one")
    match["net_terminal_delta_corrected_minus_legacy"] = (
        match.net_terminal_per_day - match.net
    )
    for col in ("arrivals", "unlabelled_end", "days_to_label", "over_rate"):
        match[f"{col}_delta_corrected_minus_legacy"] = match[f"{col}_corrected"] - match[f"{col}_old"]
    match.to_csv(OUT / "legacy_reproduction_check.csv", index=False)

    effect_json = effects[(effects.scope == "selected_10_point_average")
                          & (effects.metric == "net_terminal_per_day")].to_dict("records")
    manifest = {"runs": expected, "points": sorted(int(v) for v in x.point.unique()),
                "reps_per_arm_point": 30, "paired_ci": "two-sided Student t 95%, paired by rep",
                "selected_10_aggregate": "per-rep mean over the 10 fixed DOE points; descriptive, not full-DOE inference",
                "max_accounting_residual_usd_day": float(x.accounting_residual.abs().max()),
                "effect_summary_net": effect_json,
                "historical_matched_cells": int(len(match)),
                "historical_operations_exact_match": bool(all(
                    np.allclose(match[f"{m}_delta_corrected_minus_legacy"], 0, atol=1e-9)
                    for m in ("arrivals", "unlabelled_end", "days_to_label", "over_rate")
                ))}
    (OUT / "doe_analysis_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(effects[(effects.scope == "selected_10_point_average")
                  & (effects.metric == "net_terminal_per_day")][
                      ["effect", "estimate", "ci_low", "ci_high", "points_positive", "points_negative"]
                  ].to_string(index=False))
    print(f"max accounting residual=${x.accounting_residual.abs().max():.3g}/day; "
          f"legacy matched cells={len(match)}; exact ops match={manifest['historical_operations_exact_match']}")


if __name__ == "__main__":
    main()
