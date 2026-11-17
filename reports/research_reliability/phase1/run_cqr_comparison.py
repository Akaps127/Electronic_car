from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.model_selection import GroupKFold, GroupShuffleSplit

from battery_triage.m2_soh_interval import model

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).parent
DATA = pd.read_parquet(ROOT / "data/derived/features.parquet")
FIELD5 = ["LMO_10Ah", "NMC_21Ah", "LFP_35Ah", "LMO_25Ah", "LMO_26Ah"]
SEED = 42
BOOT = 1000
METHODS = ["legacy_row", "independent_row", "independent_group"]

# Pair calibration rows across methods and prevent collisions between same-named IDs from datasets.
DATA = DATA.copy()
DATA["group_key"] = DATA.dataset.astype(str) + ":" + DATA.group_id.astype(str)
DATA["battery_key"] = DATA.dataset.astype(str) + ":" + DATA.battery_id.astype(str)


def assert_disjoint(*sets):
    for i, left in enumerate(sets):
        for right in sets[i + 1:]:
            assert not (set(left) & set(right)), "physical groups overlap across proper/calibration/test"


def split_train(train: pd.DataFrame, seed: int):
    # group_id is globally unique in the source table; retain its original dtype/order
    # so the legacy GroupShuffleSplit matches model.fit_predict_fold exactly.
    groups = train.group_id.to_numpy()
    gss = GroupShuffleSplit(n_splits=1, test_size=0.25, random_state=seed)
    proper_idx, cal_idx = next(gss.split(train, groups=groups))
    proper = train.iloc[proper_idx].copy()
    cal = train.iloc[cal_idx].copy()
    assert_disjoint(proper.group_key.unique(), cal.group_key.unique())
    return proper, cal


def finite_q(scores):
    n = len(scores)
    if n == 0:
        raise ValueError("empty calibration band")
    level = min(1.0, math.ceil((n + 1) * 0.90) / n)
    return float(np.quantile(np.asarray(scores), level, method="higher"))


def calibrate(scores, frame, groupwise: bool):
    bands = frame.SOC.to_numpy() <= model.LOW_SOC
    qhat = {}
    for band in (True, False):
        take = bands == band
        vals = np.asarray(scores)[take]
        if groupwise:
            keys = frame.loc[take, "group_key"].to_numpy()
            # One conservative nonconformity score per physical battery/cell group,
            # maxed over its repeated SOC rows within the Mondrian SOC band.
            vals = pd.DataFrame({"g": keys, "s": vals}).groupby("g", sort=False).s.max().to_numpy()
        qhat[band] = finite_q(vals)
    return qhat


def predict_quantiles(proper, target, params, seed):
    X = proper[model.FEATS].to_numpy()
    y = proper.SOH.to_numpy()
    Xt = target[model.FEATS].to_numpy()
    out = {}
    for q in model.QUANTS:
        estimator = model._lgb(params, objective="quantile", alpha=q, seed=seed)
        estimator.fit(X, y)
        out[q] = estimator.predict(Xt)
    raw = np.sort(np.column_stack([out[q] for q in model.QUANTS]), axis=1)
    return raw


def add_calibrated(frame, raw, qhat):
    pred = raw.copy()
    band = frame.SOC.to_numpy() <= model.LOW_SOC
    pred[:, 0] -= np.where(band, qhat[True], qhat[False])
    pred[:, -1] += np.where(band, qhat[True], qhat[False])
    pred[:, 1] = np.minimum(pred[:, 1], pred[:, 2])
    pred[:, 3] = np.maximum(pred[:, 3], pred[:, 2])
    pred[:, 0] = np.minimum(pred[:, 0], pred[:, 1])
    pred[:, 4] = np.maximum(pred[:, 4], pred[:, 3])
    return pred


def one_random_soc(pred: pd.DataFrame):
    # Mirrors model.pick_measurement(random_one, seed=42) on a complete evaluation.
    return pred.groupby("battery_id", group_keys=False).sample(1, random_state=SEED).reset_index(drop=True)


def evaluate_fold(train, test, evaluation, fold, seed):
    proper, cal = split_train(train, seed)
    assert_disjoint(proper.group_key.unique(), cal.group_key.unique(), test.group_key.unique())
    X, y, g = train[model.FEATS].to_numpy(), train.SOH.to_numpy(), train.group_id.to_numpy()
    Xp, yp, gp = proper[model.FEATS].to_numpy(), proper.SOH.to_numpy(), proper.group_id.to_numpy()
    # Faithful legacy selection sees outer-train (including the later calibration groups).
    legacy_params = model._select_params(X, y, g, seed)
    # Independent selection sees proper-training groups only.
    independent_params = model._select_params(Xp, yp, gp, seed)
    results = []
    for method, params in [("legacy_row", legacy_params),
                           ("independent_row", independent_params),
                           ("independent_group", independent_params)]:
        cal_raw = predict_quantiles(proper, cal, params, seed)
        scores = np.maximum(cal_raw[:, 0] - cal.SOH.to_numpy(), cal.SOH.to_numpy() - cal_raw[:, 4])
        qhat = calibrate(scores, cal, groupwise=(method == "independent_group"))
        test_raw = predict_quantiles(proper, test, params, seed)
        pred = add_calibrated(test, test_raw, qhat)
        out = test[["dataset", "battery_id", "group_id", "group_key", "battery_key", "SOC", "SOH"]].copy()
        for j, q in enumerate(model.QUANTS):
            out[f"q{int(q*100):02d}"] = pred[:, j]
        out["evaluation"] = evaluation
        out["fold"] = fold
        out["split_seed"] = seed
        out["method"] = method
        out["proper_groups"] = proper.group_key.nunique()
        out["calibration_groups"] = cal.group_key.nunique()
        out["test_groups"] = test.group_key.nunique()
        out["qhat_soc_le_20"] = qhat[True]
        out["qhat_soc_gt_20"] = qhat[False]
        results.append(out)
    return pd.concat(results, ignore_index=True)


jobs = []
# FIELD5 internal outer GroupKFold, preserving the repository's battery/cell grouping.
for dataset in FIELD5:
    frame = DATA[DATA.dataset.eq(dataset)].reset_index(drop=True)
    k = min(5, frame.group_key.nunique())
    for fold, (tr, te) in enumerate(GroupKFold(k).split(frame, groups=frame.group_id)):
        jobs.append((frame.iloc[tr].copy(), frame.iloc[te].copy(), "field5_internal_groupkfold", f"{dataset}_fold{fold}", SEED + fold))

# Batch 1 -> authors' held-out Batch 2. Dataset names are also asserted against the recorded batch column.
b1_names = sorted(DATA.loc[DATA.batch.eq(1), "dataset"].unique().tolist())
b2_names = ["LMO_25Ah", "LMO_26Ah"]
assert set(b1_names).isdisjoint(b2_names), (b1_names, b2_names)
train, test = DATA[DATA.dataset.isin(b1_names)].copy(), DATA[DATA.dataset.isin(b2_names)].copy()
assert set(train.batch.unique()) == {1} and set(test.batch.unique()) == {2}
jobs.append((train, test, "batch1_to_batch2", "batch1_to_batch2", SEED))

# LODO, one held-out dataset at a time; laboratory accelerated-aging data remains separately reportable.
for dataset in sorted(DATA.dataset.unique()):
    train, test = DATA[~DATA.dataset.eq(dataset)].copy(), DATA[DATA.dataset.eq(dataset)].copy()
    jobs.append((train, test, "leave_one_dataset_out", dataset, SEED))

preds = []
for i, (train, test, evaluation, fold, seed) in enumerate(jobs, 1):
    print(f"[{i}/{len(jobs)}] {evaluation} {fold}: train_groups={train.group_key.nunique()} test_groups={test.group_key.nunique()}", flush=True)
    preds.append(evaluate_fold(train, test, evaluation, fold, seed))
raw = pd.concat(preds, ignore_index=True)
selected = pd.concat([one_random_soc(g) for _, g in raw.groupby(["evaluation", "method"], sort=False)], ignore_index=True)
selected.to_csv(OUT / "cqr_comparison_reps.csv", index=False)


def group_sums(frame):
    frame = frame.copy()
    frame["abs_err"] = (frame.q50 - frame.SOH).abs()
    frame["covered"] = frame.SOH.between(frame.q05, frame.q95, inclusive="both").astype(float)
    frame["width"] = frame.q95 - frame.q05
    frame["boundary"] = frame.SOH.between(.82, .88).astype(float)
    frame["straddle"] = ((frame.q05 < .85) & (frame.q95 > .85)).astype(float)
    frame["over"] = ((frame.q50 >= .85) & (frame.SOH < .85)).astype(float)
    frame["below"] = (frame.SOH < .85).astype(float)
    for col in ("abs_err", "covered", "width", "straddle", "over", "below"):
        frame[f"b_{col}"] = frame[col] * frame.boundary
    return frame.groupby("group_key", sort=False).agg(
        n=("SOH", "size"), mae=("abs_err", "sum"), covered=("covered", "sum"), width=("width", "sum"),
        bn=("boundary", "sum"), bmae=("b_abs_err", "sum"), bcov=("b_covered", "sum"),
        bstr=("b_straddle", "sum"), bover=("b_over", "sum"), bbelow=("b_below", "sum"))

METRICS = {
    "mae_q50": ("mae", "n"), "coverage90": ("covered", "n"), "mean_width": ("width", "n"),
    "boundary_mae_q50": ("bmae", "bn"), "boundary_coverage90": ("bcov", "bn"),
    "boundary_straddle085": ("bstr", "bn"), "boundary_overestimate_share": ("bover", "bn"),
    "boundary_false_high_given_below085": ("bover", "bbelow")
}


def boot_metric(sums, metric, rng):
    num, den = METRICS[metric]
    vals_num, vals_den = sums[num].to_numpy(), sums[den].to_numpy()
    n = len(sums)
    idx = rng.integers(0, n, size=(BOOT, n))
    d = vals_den[idx].sum(axis=1)
    v = vals_num[idx].sum(axis=1) / np.where(d == 0, np.nan, d)
    return float(np.nanquantile(v, .025)), float(np.nanquantile(v, .975))


def point_metric(frame, metric):
    num, den = METRICS[metric]
    sums = group_sums(frame)
    d = sums[den].sum()
    return float(sums[num].sum() / d) if d else float("nan")


def eval_subsets(frame):
    subsets = [(d, frame[frame.dataset.eq(d)]) for d in sorted(frame.dataset.unique())]
    if "field5_internal_groupkfold" in frame.evaluation.unique():
        subsets.append(("FIELD5_POOLED", frame[frame.dataset.isin(FIELD5)]))
    if "batch1_to_batch2" in frame.evaluation.unique():
        subsets.append(("BATCH2_POOLED", frame[frame.dataset.isin(b2_names)]))
    if "leave_one_dataset_out" in frame.evaluation.unique():
        subsets.append(("FIELD5_POOLED", frame[frame.dataset.isin(FIELD5)]))
        subsets.append(("NMC_2.1Ah_LAB_SEPARATE", frame[frame.dataset.eq("NMC_2.1Ah")]))
    return subsets


metric_rows = []
for evaluation in selected.evaluation.unique():
    ev = selected[selected.evaluation.eq(evaluation)]
    for dataset_name, subset in eval_subsets(ev):
        # Avoid including lab accelerated-aging cells in the field-data pooled estimate.
        if subset.empty:
            continue
        per_method = {m: subset[subset.method.eq(m)] for m in METHODS}
        sums = {m: group_sums(x) for m, x in per_method.items()}
        for method in METHODS:
            row = {"evaluation": evaluation, "dataset": dataset_name, "method": method,
                   "n_batteries": per_method[method].battery_key.nunique(),
                   "n_physical_groups": per_method[method].group_key.nunique(),
                   "n_boundary_batteries": int(per_method[method].SOH.between(.82, .88).sum()),
                   "proper_cal_test_group_assertions": "passed"}
            for metric in METRICS:
                row[metric] = point_metric(per_method[method], metric)
                lo, hi = boot_metric(sums[method], metric, np.random.default_rng(SEED + 100 + len(metric_rows)))
                row[f"{metric}_ci95_low"], row[f"{metric}_ci95_high"] = lo, hi
            if method != "legacy_row":
                gkeys = sorted(set(per_method[method].group_key) & set(per_method["legacy_row"].group_key))
                sums_new, sums_base = sums[method].loc[gkeys], sums["legacy_row"].loc[gkeys]
                rng = np.random.default_rng(SEED + 500 + len(metric_rows))
                picks = rng.integers(0, len(gkeys), size=(BOOT, len(gkeys)))
                for metric, (num, den) in METRICS.items():
                    nn, nd = sums_new[num].to_numpy(), sums_new[den].to_numpy()
                    bn, bd = sums_base[num].to_numpy(), sums_base[den].to_numpy()
                    ndraw, bdraw = nd[picks].sum(axis=1), bd[picks].sum(axis=1)
                    new_draw = nn[picks].sum(axis=1) / np.where(ndraw == 0, np.nan, ndraw)
                    base_draw = bn[picks].sum(axis=1) / np.where(bdraw == 0, np.nan, bdraw)
                    delta_vals = new_draw - base_draw
                    row[f"delta_{metric}_vs_legacy"] = point_metric(per_method[method], metric) - point_metric(per_method["legacy_row"], metric)
                    row[f"delta_{metric}_ci95_low"], row[f"delta_{metric}_ci95_high"] = np.nanquantile(delta_vals, [.025, .975])
            metric_rows.append(row)
pd.DataFrame(metric_rows).to_csv(OUT / "cqr_comparison_metrics.csv", index=False)
print(f"Completed {len(jobs)} matched outer evaluations; selected predictions={len(selected)}; metrics={len(metric_rows)}", flush=True)

