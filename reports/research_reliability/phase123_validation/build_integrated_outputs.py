from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
OUT.mkdir(parents=True, exist_ok=True)
DATA = pd.read_parquet(ROOT / "data/derived/features.parquet")
REPS = ROOT / "reports/research_reliability/phase1"
CLOSE = ROOT / "reports/research_reliability/phase1_closeout"
GIT_SHA = "60e5779895f5a79d192625cff17a7bbcbffaf659"


def bootstrap_mean_ci(values, seed, B=2000):
    values = np.asarray(values, dtype=float)
    rng = np.random.default_rng(seed)
    draws = values[rng.integers(0, len(values), size=(B, len(values)))].mean(axis=1)
    return float(np.quantile(draws, .025)), float(np.quantile(draws, .975))

# Dataset composition and physical-group nesting.
composition = []
for ds, f in DATA.groupby("dataset", sort=True):
    group_soc = f.groupby("group_id").SOC.agg(lambda s: set(s.astype(float)))
    low = {g for g, levels in group_soc.items() if any(x <= 20 for x in levels)}
    high = {g for g, levels in group_soc.items() if any(x > 20 for x in levels)}
    composition.append({
        "dataset": ds, "chemistry": ds.split("_")[0], "rows_soc_measurements": len(f),
        "battery_ids": f.battery_id.nunique(), "physical_groups": f.group_id.nunique(),
        "unique_soc_levels": f.SOC.nunique(), "groups_in_low_soc_band": len(low),
        "groups_in_high_soc_band": len(high), "groups_in_both_soc_bands": len(low & high),
        "min_rows_per_group": int(f.groupby("group_id").size().min()),
        "max_rows_per_group": int(f.groupby("group_id").size().max()),
        "multi_battery_physical_groups": int((f.groupby("group_id").battery_id.nunique() > 1).sum()),
    })
pd.DataFrame(composition).to_csv(OUT / "dataset_group_composition.csv", index=False)

# Assemble external generalization table from the existing full metrics, corrected
# LODO factor comparison, and existing 30-split recalibration evaluation.
old = pd.read_csv(REPS / "cqr_comparison_metrics.csv")
factor = pd.read_csv(OUT / "calibration_factorial_comparison.csv")
records = []
original = pd.read_csv(ROOT / "reports/exp1_metrics.csv")
original = original[(original["mode"].eq("random_one")) & original["eval"].isin(["in_dataset_cv", "batch1_to_batch2"])]
for _, r in original.iterrows():
    records.append({
        "evaluation": r["eval"], "dataset": r.dataset, "method": "original_M2",
        "n_batteries": r.n_batteries, "n_physical_groups": r.n_groups,
        "mae_q50": r.mae_q50, "coverage90": r.coverage,
        "mae_q50_ci95_low": r.mae_q50_lo, "mae_q50_ci95_high": r.mae_q50_hi,
        "coverage90_ci95_low": r.coverage_lo, "coverage90_ci95_high": r.coverage_hi,
        "mean_width": r.width, "boundary_coverage90": np.nan,
        "boundary_straddle085": r["straddle_0.85"],
        "boundary_false_high_given_below085": np.nan,
        "source_table": "reports/exp1_metrics.csv (random_one)",
    })
for _, r in old.iterrows():
    if r.evaluation == "leave_one_dataset_out":
        continue  # corrected, exact-M2 factorial LODO values replace these
    records.append({
        "evaluation": r.evaluation, "dataset": r.dataset, "method": r.method,
        "n_batteries": r.n_batteries, "n_physical_groups": r.n_physical_groups,
        "mae_q50": r.mae_q50, "coverage90": r.coverage90,
        "mae_q50_ci95_low": r.mae_q50_ci95_low, "mae_q50_ci95_high": r.mae_q50_ci95_high,
        "coverage90_ci95_low": r.coverage90_ci95_low, "coverage90_ci95_high": r.coverage90_ci95_high,
        "mean_width": r.mean_width, "boundary_coverage90": r.boundary_coverage90,
        "boundary_straddle085": r.boundary_straddle085,
        "boundary_false_high_given_below085": r.boundary_false_high_given_below085,
        "source_table": "phase1/cqr_comparison_metrics.csv",
    })
for _, r in factor.iterrows():
    records.append({
        "evaluation": r.evaluation, "dataset": r.dataset, "method": r.method,
        "n_batteries": r.n_batteries, "n_physical_groups": r.n_physical_groups,
        "mae_q50": r.mae_q50, "coverage90": r.coverage90,
        "mae_q50_ci95_low": r.mae_q50_ci95_low, "mae_q50_ci95_high": r.mae_q50_ci95_high,
        "coverage90_ci95_low": r.coverage90_ci95_low, "coverage90_ci95_high": r.coverage90_ci95_high,
        "mean_width": r.mean_width, "boundary_coverage90": r.boundary_coverage90,
        "boundary_straddle085": r.boundary_straddle085,
        "boundary_false_high_given_below085": np.nan,
        "source_table": "phase123_validation/calibration_factorial_comparison.csv",
    })
factor_predictions = pd.read_csv(OUT / "factorial_lodo_predictions.csv")
for ds in list(factor_predictions.dataset.unique()) + ["FIELD5_POOLED"]:
    subset = factor_predictions if ds == "FIELD5_POOLED" else factor_predictions[factor_predictions.dataset.eq(ds)]
    for method, f in subset.groupby("method", sort=False):
        b = f[f.SOH.between(.82, .88)]
        below = b.SOH < .85
        above = b.SOH >= .85
        over = (b.q50 >= .85) & below
        under = (b.q50 < .85) & above
        match = next(x for x in records if x.get("source_table") == "phase123_validation/calibration_factorial_comparison.csv" and x.get("dataset") == ds and x.get("method") == method)
        seed = len(records) + 500
        b_cov_ci = bootstrap_mean_ci(b.SOH.between(b.q05, b.q95, inclusive="both"), seed)
        b_str_ci = bootstrap_mean_ci((b.q05 < .85) & (b.q95 > .85), seed + 1)
        b_miss_ci = bootstrap_mean_ci(~b.SOH.between(b.q05, b.q95, inclusive="both"), seed + 2)
        over_share_ci = bootstrap_mean_ci(over, seed + 3)
        over_cond_ci = bootstrap_mean_ci(over[below], seed + 4) if below.sum() else (np.nan, np.nan)
        under_cond_ci = bootstrap_mean_ci(under[above], seed + 5) if above.sum() else (np.nan, np.nan)
        grade_ci = bootstrap_mean_ci((f.SOH >= .85) != (f.q50 >= .85), seed + 6)
        match.update({
            "mae_q50_ci95_low": next(x for x in factor.itertuples() if x.dataset == ds and x.method == method and x.contrast_meaning == "condition").mae_q50_ci95_low,
            "mae_q50_ci95_high": next(x for x in factor.itertuples() if x.dataset == ds and x.method == method and x.contrast_meaning == "condition").mae_q50_ci95_high,
            "boundary_miss_rate": 1 - float(b.SOH.between(b.q05, b.q95, inclusive="both").mean()),
            "boundary_miss_rate_ci95_low": b_miss_ci[0], "boundary_miss_rate_ci95_high": b_miss_ci[1],
            "boundary_coverage90_ci95_low": b_cov_ci[0], "boundary_coverage90_ci95_high": b_cov_ci[1],
            "boundary_straddle085_ci95_low": b_str_ci[0], "boundary_straddle085_ci95_high": b_str_ci[1],
            "boundary_q50_overestimate_share": float(over.mean()),
            "boundary_q50_overestimate_share_ci95_low": over_share_ci[0], "boundary_q50_overestimate_share_ci95_high": over_share_ci[1],
            "boundary_q50_underestimate_share": float(under.mean()),
            "boundary_false_high_given_below085": float(over.sum() / below.sum()) if below.sum() else np.nan,
            "boundary_false_high_given_below085_ci95_low": over_cond_ci[0], "boundary_false_high_given_below085_ci95_high": over_cond_ci[1],
            "boundary_false_low_given_above085": float(under.sum() / above.sum()) if above.sum() else np.nan,
            "boundary_false_low_given_above085_ci95_low": under_cond_ci[0], "boundary_false_low_given_above085_ci95_high": under_cond_ci[1],
            "q50_grade_error085": float(((f.SOH >= .85) != (f.q50 >= .85)).mean()),
            "q50_grade_error085_ci95_low": grade_ci[0], "q50_grade_error085_ci95_high": grade_ci[1],
            "boundary_groups_below085": int(below.sum()), "boundary_groups_at_or_above085": int(above.sum()),
        })
pd.DataFrame(records).to_csv(OUT / "external_generalization_metrics.csv", index=False)

# Recalibration: retain group-level CIs from the prior report and add the
# distribution across the 30 repeated physical-group splits as a separate quantity.
summary = pd.read_csv(CLOSE / "recalibration_sample_size.csv")
pred = pd.read_csv(CLOSE / "recalibration_comparison.csv")
detail = pd.read_csv(CLOSE / "recalibration_split_details.csv")
rep_rows = []
for keys, f in pred.groupby(["evaluation", "target_dataset", "n_cal", "method", "replicate"], sort=False):
    ev, ds, ncal, method, rep = keys
    cov = f.SOH.between(f.q05, f.q95, inclusive="both")
    b = f[f.SOH.between(.82, .88)]
    rep_rows.append({"evaluation": ev, "target_dataset": ds, "n_cal": ncal, "method": method,
                     "replicate": rep, "coverage90": cov.mean(), "mean_width": (f.q95-f.q05).mean(),
                     "boundary_straddle085": ((b.q05 < .85) & (b.q95 > .85)).mean() if len(b) else np.nan})
rep_metrics = pd.DataFrame(rep_rows)
rep_spread = rep_metrics.groupby(["evaluation", "target_dataset", "n_cal", "method"], as_index=False).agg(
    replicate_count=("replicate", "nunique"), split_coverage_sd=("coverage90", "std"),
    split_coverage_p025=("coverage90", lambda s: s.quantile(.025)),
    split_coverage_p975=("coverage90", lambda s: s.quantile(.975)),
    split_width_sd=("mean_width", "std"),
    split_straddle_sd=("boundary_straddle085", "std"))
recal = summary.merge(rep_spread, on=["evaluation", "target_dataset", "n_cal", "method"], how="left")
# The split details have one row per replicate and calibration size; report their
# overall validation counts in validation_tests.md rather than row-expanding metrics.
recal.to_csv(OUT / "recalibration_evaluation.csv", index=False)

# Handoff predictions: one row per selected external test prediction/method/split.
phase = pd.read_csv(REPS / "cqr_comparison_reps.csv")
phase["calibration_sample_n"] = phase.calibration_groups
phase["calibration_repeat"] = 0
phase["split_id"] = phase.evaluation.astype(str) + ":" + phase.fold.astype(str) + ":seed=" + phase.split_seed.astype(str)
phase["target_recalibration_labels_used"] = False
phase["calibration_truth_used_for_qhat"] = False
phase["test_truth_used_for_prediction"] = False
phase["prediction_source"] = "Phase1 saved paired predictions; source: PulseBat processed features"
phase["model_version"] = GIT_SHA + ":src/battery_triage/m2_soh_interval/model.py"
phase["calibration_scope"] = phase.method.map({"legacy_row": "source-domain SOC rows", "independent_row": "source-domain SOC rows, split before tuning", "independent_group": "source-domain physical-group maximum score"})
fac = pd.read_csv(OUT / "factorial_lodo_predictions.csv")
fac["evaluation"] = "leave_one_dataset_out"
fac["calibration_sample_n"] = fac.calibration_groups
fac["calibration_repeat"] = 0
fac["repeat_or_fold"] = fac.dataset.astype(str)
fac["split_id"] = "leave_one_dataset_out:" + fac.dataset.astype(str) + ":seed=42"
fac["seed"] = 42
fac["target_recalibration_labels_used"] = False
fac["calibration_truth_used_for_qhat"] = False
fac["test_truth_used_for_prediction"] = False
fac["prediction_source"] = "Phase123 matched exact-M2 factorial; source: PulseBat processed features"
fac["model_version"] = GIT_SHA + ":src/battery_triage/m2_soh_interval/model.py"
fac["calibration_scope"] = fac.method.map({
    "A_legacy_row": "legacy tune then split; SOC row scores",
    "B_independent_row": "split then tune on proper groups; SOC row scores",
    "C_independent_group_max": "split then tune on proper groups; physical-group maximum score",
    "D_legacy_group_max": "legacy tune then split; physical-group maximum score",
    "E_independent_group_one_soc": "split then tune on proper groups; one SOC row per calibration group",
})
rec = pred.copy()
rec["dataset"] = rec.target_dataset
rec["calibration_sample_n"] = rec.n_cal
rec["calibration_repeat"] = rec.replicate
rec["seed"] = 42 + 10000 + rec.replicate.astype(int)
rec["split_id"] = rec.evaluation.astype(str) + ":" + rec.target_dataset.astype(str) + ":rep=" + rec.replicate.astype(str) + ":ncal=" + rec.n_cal.astype(str)
rec["target_recalibration_labels_used"] = rec.method.eq("new_target_group")
rec["calibration_truth_used_for_qhat"] = rec.method.eq("new_target_group")
rec["test_truth_used_for_prediction"] = False
rec["prediction_source"] = "Phase1 closeout matched target split; source: PulseBat processed features"
rec["model_version"] = GIT_SHA + ":LightGBM quantile fixed; C changes qhat only"
rec["calibration_scope"] = rec.method.map({"legacy_row": "source-domain SOC rows", "independent_group": "source-domain physical-group maximum score", "new_target_group": "target-domain physical-group calibration; model fixed"})
handoff = pd.concat([
    phase.rename(columns={"fold": "repeat_or_fold", "split_seed": "seed", "group_key": "physical_group_id"}),
    fac.rename(columns={"group_key": "physical_group_id"}),
    rec.rename(columns={"replicate": "repeat_or_fold", "group_key": "physical_group_id"}),
], ignore_index=True, sort=False)
handoff["chemistry"] = handoff.dataset.astype(str).str.split("_").str[0]
handoff["included90"] = handoff.SOH.between(handoff.q05, handoff.q95, inclusive="both")
handoff["actual_grade_085"] = np.where(handoff.SOH >= .85, "SOH_ge_0.85", "SOH_lt_0.85")
handoff["q50_grade_085"] = np.where(handoff.q50 >= .85, "SOH_ge_0.85", "SOH_lt_0.85")
handoff["q50_grade_error_085"] = handoff.actual_grade_085.ne(handoff.q50_grade_085)
handoff["data_source"] = "PulseBat processed battery data; see data/raw/pulsebat_processed/UPSTREAM_README.md"
handoff["repeat_or_fold"] = handoff.repeat_or_fold.astype("string")
handoff["seed"] = pd.to_numeric(handoff.seed, errors="coerce").astype("Int64")
handoff["calibration_sample_n"] = pd.to_numeric(handoff.calibration_sample_n, errors="coerce").astype("Int64")
cols = ["evaluation", "dataset", "chemistry", "battery_id", "physical_group_id", "SOC", "SOH",
        "q05", "q25", "q50", "q75", "q95", "method", "calibration_scope", "calibration_sample_n",
        "included90", "actual_grade_085", "q50_grade_085", "q50_grade_error_085", "calibration_repeat",
        "repeat_or_fold", "split_id", "seed", "calibration_truth_used_for_qhat", "test_truth_used_for_prediction", "data_source", "model_version"]
handoff[cols].to_parquet(OUT / "phase123_p4_handoff_predictions.parquet", index=False)

# Physical support sensitivity, justified by the project SOH contract [0, 1.05]
# and observed source SOH values within that support.
sens = handoff.copy()
sens["width_unbounded"] = sens.q95 - sens.q05
sens["covered_unbounded"] = sens.SOH.between(sens.q05, sens.q95, inclusive="both")
sens["q05_physical"] = sens.q05.clip(lower=0, upper=1.05)
sens["q95_physical"] = sens.q95.clip(lower=0, upper=1.05)
sens["width_physical"] = sens.q95_physical - sens.q05_physical
sens["covered_physical"] = sens.SOH.between(sens.q05_physical, sens.q95_physical, inclusive="both")
physical = sens.groupby(["evaluation", "dataset", "method", "calibration_sample_n"], dropna=False, as_index=False).agg(
    n_predictions=("SOH", "size"), source_soh_min=("SOH", "min"), source_soh_max=("SOH", "max"),
    coverage_unbounded=("covered_unbounded", "mean"), coverage_physical=("covered_physical", "mean"),
    mean_width_unbounded=("width_unbounded", "mean"), mean_width_physical=("width_physical", "mean"),
    count_q95_above_1=("q95", lambda s: int((s > 1).sum())),
    count_q95_above_1_05=("q95", lambda s: int((s > 1.05).sum())),
    count_q05_below_0=("q05", lambda s: int((s < 0).sum())))
physical.to_csv(OUT / "soh_range_sensitivity.csv", index=False)

print("Created external_generalization_metrics.csv, recalibration_evaluation.csv, dataset_group_composition.csv, and phase123_p4_handoff_predictions.parquet")
