from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.model_selection import GroupShuffleSplit

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
from battery_triage.m2_soh_interval import model

OUT = Path(__file__).resolve().parent
DATA = pd.read_parquet(ROOT / "data/derived/features.parquet")
DATA["group_key"] = DATA.dataset.astype(str) + ":" + DATA.group_id.astype(str)
FIELD5 = ["LMO_10Ah", "NMC_21Ah", "LFP_35Ah", "LMO_25Ah", "LMO_26Ah"]
METHODS = {
    "A_legacy_row": (False, "row"),
    "B_independent_row": (True, "row"),
    "C_independent_group_max": (True, "group_max"),
    "D_legacy_group_max": (False, "group_max"),
    "E_independent_group_one_soc": (True, "group_one"),
}


def qhat(scores: np.ndarray) -> float:
    rank = math.ceil((len(scores) + 1) * 0.90)
    if rank > len(scores):
        return float("inf")
    return float(np.sort(scores)[rank - 1])


def raw_quantiles(proper: pd.DataFrame, target: pd.DataFrame, params, seed: int):
    X, y = proper[model.FEATS].to_numpy(), proper.SOH.to_numpy()
    Xt = target[model.FEATS].to_numpy()
    cols = []
    for level in model.QUANTS:
        estimator = model._lgb(params, objective="quantile", alpha=level, seed=seed)
        estimator.fit(X, y)
        cols.append(estimator.predict(Xt))
    return np.column_stack(cols)


def calibrate(scores, frame, score_mode, seed):
    band = frame.SOC.to_numpy() <= model.LOW_SOC
    values_frame = frame.assign(_score=scores, _band=band)
    if score_mode == "group_one":
        values_frame = values_frame.groupby("group_key", group_keys=False).sample(1, random_state=seed)
    ret = {}
    for is_low in (True, False):
        part = values_frame[values_frame["_band"].eq(is_low)]
        values = part["_score"].to_numpy()
        if score_mode == "group_max":
            groups = part.group_key.to_numpy()
            values = pd.DataFrame({"group": groups, "score": values}).groupby("group", sort=False).score.max().to_numpy()
        ret[is_low] = qhat(values)
    return ret


def interval(raw, frame, qh):
    pred = np.sort(raw.copy(), axis=1)
    lowband = frame.SOC.to_numpy() <= model.LOW_SOC
    ext = np.where(lowband, qh[True], qh[False])
    pred[:, 0] -= ext
    pred[:, -1] += ext
    pred[:, 1] = np.minimum(pred[:, 1], pred[:, 2])
    pred[:, 3] = np.maximum(pred[:, 3], pred[:, 2])
    pred[:, 0] = np.minimum(pred[:, 0], pred[:, 1])
    pred[:, 4] = np.maximum(pred[:, 4], pred[:, 3])
    return pred


def run_dataset(name: str):
    train = DATA[DATA.dataset.ne(name)].copy()
    test = DATA[DATA.dataset.eq(name)].copy()
    seed = 42
    groups = train.group_id.to_numpy()
    proper_idx, cal_idx = next(GroupShuffleSplit(1, test_size=.25, random_state=seed).split(train, groups=groups))
    proper, cal = train.iloc[proper_idx].copy(), train.iloc[cal_idx].copy()
    proper_groups, cal_groups, test_groups = map(lambda x: set(x.group_key.unique()), (proper, cal, test))
    assert not proper_groups & cal_groups and not proper_groups & test_groups and not cal_groups & test_groups
    proper_params = model._select_params(proper[model.FEATS].to_numpy(), proper.SOH.to_numpy(), proper.group_id.to_numpy(), seed)
    legacy_params = model._select_params(train[model.FEATS].to_numpy(), train.SOH.to_numpy(), train.group_id.to_numpy(), seed)
    # Keep every SOC row through prediction. Phase 1 selected one SOC per battery
    # after pooling the full LODO evaluation, which this runner repeats below.
    outputs = []
    for method, (independent, score_mode) in METHODS.items():
        params = proper_params if independent else legacy_params
        cal_raw = raw_quantiles(proper, cal, params, seed)
        # Match original M2: raw q05/q95 endpoints score calibration before test-time sorting.
        scores = np.maximum(cal_raw[:, 0] - cal.SOH.to_numpy(), cal.SOH.to_numpy() - cal_raw[:, -1])
        qh = calibrate(scores, cal, score_mode, seed)
        pred = interval(raw_quantiles(proper, test, params, seed), test, qh)
        out = test[["dataset", "battery_id", "group_id", "group_key", "SOC", "SOH"]].copy()
        for j, level in enumerate(model.QUANTS):
            out[f"q{int(level*100):02d}"] = pred[:, j]
        out["method"] = method
        out["qhat_soc_le_20"] = qh[True]
        out["qhat_soc_gt_20"] = qh[False]
        out["proper_groups"] = len(proper_groups)
        out["calibration_groups"] = len(cal_groups)
        out["test_groups"] = len(test_groups)
        outputs.append(out)
    return pd.concat(outputs, ignore_index=True)


def bootstrap(values, group_ids, seed, B=2000):
    df = pd.DataFrame({"v": values, "g": group_ids}).groupby("g").v.mean()
    vals = df.to_numpy()
    rng = np.random.default_rng(seed)
    draws = vals[rng.integers(0, len(vals), size=(B, len(vals)))].mean(axis=1)
    return float(np.quantile(draws, .025)), float(np.quantile(draws, .975))


preds = pd.concat([run_dataset(ds) for ds in FIELD5], ignore_index=True)
preds = pd.concat([
    g.groupby("battery_id", group_keys=False).sample(1, random_state=42)
    for _, g in preds.groupby("method", sort=False)
], ignore_index=True)
preds["covered90"] = preds.SOH.between(preds.q05, preds.q95, inclusive="both").astype(float)
preds["width90"] = preds.q95 - preds.q05
preds["mae_q50"] = (preds.q50 - preds.SOH).abs()
preds.to_csv(OUT / "factorial_lodo_predictions.csv", index=False)

rows = []
for dataset in FIELD5 + ["FIELD5_POOLED"]:
    frame = preds if dataset == "FIELD5_POOLED" else preds[preds.dataset.eq(dataset)]
    for method, part in frame.groupby("method", sort=False):
        lo_c, hi_c = bootstrap(part.covered90.astype(float), part.group_key, 101 + len(rows))
        lo_w, hi_w = bootstrap(part.width90, part.group_key, 201 + len(rows))
        lo_m, hi_m = bootstrap(part.mae_q50, part.group_key, 301 + len(rows))
        boundary = part[part.SOH.between(.82, .88)]
        rows.append({
            "evaluation": "leave_one_dataset_out", "dataset": dataset, "method": method,
            "n_batteries": part.battery_id.nunique(), "n_physical_groups": part.group_key.nunique(),
            "n_boundary_groups": boundary.group_key.nunique(), "mae_q50": part.mae_q50.mean(),
            "mae_q50_ci95_low": lo_m, "mae_q50_ci95_high": hi_m,
            "coverage90": part.covered90.mean(), "coverage90_ci95_low": lo_c, "coverage90_ci95_high": hi_c,
            "mean_width": part.width90.mean(), "mean_width_ci95_low": lo_w, "mean_width_ci95_high": hi_w,
            "boundary_coverage90": boundary.covered90.mean() if len(boundary) else np.nan,
            "boundary_straddle085": ((boundary.q05 < .85) & (boundary.q95 > .85)).mean() if len(boundary) else np.nan,
            "proper_cal_test_group_assertions": "passed",
        })
metrics = pd.DataFrame(rows)
contrast_rows = []
for ds in metrics.dataset.unique():
    subset = metrics[metrics.dataset.eq(ds)].set_index("method")
    data = preds if ds == "FIELD5_POOLED" else preds[preds.dataset.eq(ds)]
    wide_cov = data.pivot(index="group_key", columns="method", values="covered90")
    wide_width = data.pivot(index="group_key", columns="method", values="width90")
    rng = np.random.default_rng(900 + len(contrast_rows))
    indices = rng.integers(0, len(wide_cov), size=(2000, len(wide_cov)))
    for name, left, right, meaning in [
        ("independent_selection_B_minus_A", "B_independent_row", "A_legacy_row", "calibration-independent hyperparameter selection"),
        ("group_max_C_minus_B", "C_independent_group_max", "B_independent_row", "physical-group maximum-score calibration"),
        ("group_one_E_minus_B", "E_independent_group_one_soc", "B_independent_row", "one randomly selected calibration SOC per physical group"),
        ("group_max_vs_one_C_minus_E", "C_independent_group_max", "E_independent_group_one_soc", "maximum residual versus one selected SOC per group"),
        ("legacy_group_D_minus_A", "D_legacy_group_max", "A_legacy_row", "group-score effect while retaining legacy tuning order"),
        ("interaction_D_minus_A_minus_C_minus_B", "D_legacy_group_max", "A_legacy_row", "difference in group-score effect by tuning order"),
    ]:
        if name == "interaction_D_minus_A_minus_C_minus_B":
            cov_delta = (wide_cov.D_legacy_group_max - wide_cov.A_legacy_row) - (wide_cov.C_independent_group_max - wide_cov.B_independent_row)
            width_delta = (wide_width.D_legacy_group_max - wide_width.A_legacy_row) - (wide_width.C_independent_group_max - wide_width.B_independent_row)
        else:
            cov_delta = wide_cov[left] - wide_cov[right]
            width_delta = wide_width[left] - wide_width[right]
        cov_draw = cov_delta.to_numpy()[indices].mean(axis=1)
        width_draw = width_delta.to_numpy()[indices].mean(axis=1)
        contrast_rows.append({
            "evaluation": "leave_one_dataset_out", "dataset": ds, "method": name,
            "contrast_meaning": meaning, "n_batteries": len(wide_cov), "n_physical_groups": len(wide_cov),
            "mae_q50": np.nan, "coverage90": float(cov_delta.mean()),
            "coverage90_ci95_low": float(np.quantile(cov_draw, .025)), "coverage90_ci95_high": float(np.quantile(cov_draw, .975)),
            "mean_width": float(width_delta.mean()), "mean_width_ci95_low": float(np.quantile(width_draw, .025)),
            "mean_width_ci95_high": float(np.quantile(width_draw, .975)),
            "proper_cal_test_group_assertions": "paired physical-group bootstrap",
        })
    for method in METHODS:
        if method == "A_legacy_row":
            continue
        metrics.loc[(metrics.dataset.eq(ds)) & (metrics.method.eq(method)), "delta_coverage_vs_A"] = subset.loc[method, "coverage90"] - subset.loc["A_legacy_row", "coverage90"]
        metrics.loc[(metrics.dataset.eq(ds)) & (metrics.method.eq(method)), "delta_width_vs_A"] = subset.loc[method, "mean_width"] - subset.loc["A_legacy_row", "mean_width"]
metrics["contrast_meaning"] = "condition"
metrics = pd.concat([metrics, pd.DataFrame(contrast_rows)], ignore_index=True, sort=False)
metrics.to_csv(OUT / "calibration_factorial_comparison.csv", index=False)
print(f"Created matched factorial LODO evaluation: {len(preds)} rows; {len(metrics)} metric rows")
