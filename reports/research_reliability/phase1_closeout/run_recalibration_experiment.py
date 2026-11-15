from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from sklearn.model_selection import GroupShuffleSplit

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "reports/research_reliability/phase1"))
from battery_triage.m2_soh_interval import model
from recalibration_core import (apply_cqr, assert_disjoint_group_sets, available_calibration_sizes,
                                choose_soc_calibration, conformal_qhat, prediction_metrics,
                                select_one_per_group)

SEED = 42
REPS = 30
BOOT = 1000
SIZES = (10, 20, 40, 60)
FIELD5 = ["LMO_10Ah", "NMC_21Ah", "LFP_35Ah", "LMO_25Ah", "LMO_26Ah"]
DATA = pd.read_parquet(ROOT / "data/derived/features.parquet").copy()
DATA["group_key"] = DATA.dataset.astype(str) + ":" + DATA.group_id.astype(str)
DATA["battery_key"] = DATA.dataset.astype(str) + ":" + DATA.battery_id.astype(str)
DATA["soc_low"] = DATA.SOC <= model.LOW_SOC


def grouped_source_calibration(pred: np.ndarray, frame: pd.DataFrame, groupwise: bool):
    scores = np.maximum(pred[:, 0] - frame.SOH.to_numpy(), frame.SOH.to_numpy() - pred[:, 4])
    if groupwise:
        f = pd.DataFrame({"score": scores, "group": frame.group_key.to_numpy(), "low": frame.soc_low.to_numpy()})
        f = f.groupby(["group", "low"], sort=False).score.max().rename("score").reset_index()
        vals, low = f.score.to_numpy(), f.low.to_numpy()
    else:
        vals, low = scores, frame.soc_low.to_numpy()
    qhats, mode = choose_soc_calibration(vals, low, min_groups_per_band=10)
    return qhats, mode, {"cal_rows": len(scores), "cal_groups": frame.group_key.nunique(),
                         "low_units": int(low.sum()), "high_units": int((~low).sum())}


def source_model(train: pd.DataFrame, target: pd.DataFrame, split_seed: int):
    """Fit legacy and independent variants once per source/target domain; return fixed predictions."""
    groups = train.group_id.to_numpy()
    tr_idx, cal_idx = next(GroupShuffleSplit(1, test_size=.25, random_state=split_seed).split(train, groups=groups))
    proper, cal = train.iloc[tr_idx].copy(), train.iloc[cal_idx].copy()
    assert_disjoint_group_sets(proper.group_key.unique(), cal.group_key.unique(), target.group_key.unique())
    # Legacy tuning leaks source calibration labels into model selection by design; independent tuning does not.
    legacy_params = model._select_params(train[model.FEATS].to_numpy(), train.SOH.to_numpy(), groups, split_seed)
    independent_params = model._select_params(proper[model.FEATS].to_numpy(), proper.SOH.to_numpy(), proper.group_id.to_numpy(), split_seed)
    cache = {}
    result = {}
    for key, params in (("legacy_row", legacy_params), ("independent_group", independent_params)):
        fitted = {q: model._lgb(params, objective="quantile", alpha=q, seed=split_seed).fit(proper[model.FEATS], proper.SOH)
                  for q in model.QUANTS}
        cal_unordered = np.column_stack([fitted[q].predict(cal[model.FEATS]) for q in model.QUANTS])
        cal_sorted = np.sort(cal_unordered, axis=1)
        # Keep calibration scores on the raw q05/q95 model outputs for every method, as original M2 does.
        # Sort only when applying the final test interval; this isolates tuning/group/calibration-data changes.
        calibration_interval = cal_unordered
        qhat, mode, counts = grouped_source_calibration(calibration_interval, cal, groupwise=(key == "independent_group"))
        target_unordered = np.column_stack([fitted[q].predict(target[model.FEATS]) for q in model.QUANTS])
        target_raw = np.sort(target_unordered, axis=1)
        result[key] = {"params": params, "qhats": qhat, "mode": mode, "counts": counts,
                       "raw": target_raw, "raw_unordered": target_unordered, "qhat": qhat}
        cache[key] = fitted
    # Target calibration C reuses exactly the independent group's already fitted quantile models.
    result["new_target_group"] = {"params": independent_params, "raw": result["independent_group"]["raw"],
                                  "raw_unordered": result["independent_group"]["raw_unordered"],
                                  "source_qhats": result["independent_group"]["qhats"]}
    return result


def bootstrap_group_ci(frame: pd.DataFrame, metric: str, seed: int):
    # Repeated appearances are first averaged per physical target group, then groups are resampled.
    den_col = f"{metric}__den"
    if den_col in frame:
        sums = frame.groupby("group_key", sort=False)[[metric, den_col]].sum().dropna()
        num, den = sums[metric].to_numpy(), sums[den_col].to_numpy()
    else:
        means = frame.groupby("group_key", sort=False)[metric].mean().dropna()
        num, den = means.to_numpy(), np.ones(len(means))
    if not len(num):
        return float("nan"), float("nan")
    rng = np.random.default_rng(seed)
    ix = rng.integers(0, len(num), size=(BOOT, len(num)))
    draws = num[ix].sum(axis=1) / np.maximum(den[ix].sum(axis=1), 1e-12)
    return float(np.quantile(draws, .025)), float(np.quantile(draws, .975))


def run_domain(evaluation: str, name: str, train: pd.DataFrame, target: pd.DataFrame, all_rows: list, split_rows: list):
    target = target.sort_values(["group_id", "SOC"]).reset_index(drop=True)
    train = train.reset_index(drop=True)
    fixed = source_model(train, target, SEED)
    group_table = target[["group_key", "group_id", "battery_key", "battery_id"]].drop_duplicates().sort_values("group_key")
    G = len(group_table)
    sizes = available_calibration_sizes(G, SIZES, min_test_groups=max(10, math.ceil(.25 * G)))
    if not sizes:
        split_rows.append({"evaluation": evaluation, "target_dataset": name, "n_groups": G,
                           "status": "infeasible", "reason": "cannot retain 10 test groups after n_cal=10"})
        return
    for rep in range(REPS):
        perm = np.random.default_rng(SEED + 10000 + rep).permutation(G)
        n_test = max(10, math.ceil(.25 * G))
        test_pos = perm[:n_test]
        cal_pool_pos = perm[n_test:]
        test_groups = set(group_table.iloc[test_pos].group_key)
        pool_keys = group_table.iloc[cal_pool_pos].group_key.to_numpy()
        test_frame = target[target.group_key.isin(test_groups)].copy()
        test_one = select_one_per_group(test_frame, seed=SEED + rep)
        raw_lookup = {k: v for k, v in zip(target.group_key + "|" + target.SOC.astype(str), np.arange(len(target)))}
        indices = np.array([raw_lookup[g + "|" + str(s)] for g, s in zip(test_one.group_key, test_one.SOC)])
        test_one = test_one.reset_index(drop=True)
        for method in ("legacy_row", "independent_group"):
            pred = apply_cqr(fixed[method]["raw"][indices], test_one.soc_low.to_numpy(), fixed[method]["qhats"])
            for j, q in enumerate(model.QUANTS): test_one[f"q{int(q*100):02d}"] = pred[:, j]
            m = prediction_metrics(test_one.SOH, test_one.q05, test_one.q50, test_one.q95)
            for _, r in test_one.iterrows():
                all_rows.append({"evaluation": evaluation, "target_dataset": name, "replicate": rep,
                                 "n_cal": 0, "method": method, "group_key": r.group_key,
                                 "group_id": r.group_id, "battery_key": r.battery_key, "battery_id": r.battery_id,
                                 "SOC": r.SOC, "SOH": r.SOH, **{f"q{int(q*100):02d}": r[f"q{int(q*100):02d}"] for q in model.QUANTS},
                                 "qhat_low": fixed[method]["qhats"][True], "qhat_high": fixed[method]["qhats"][False],
                                 "soc_calibration_mode": fixed[method]["mode"], "source_tuning": "legacy_outer_train" if method == "legacy_row" else "proper_train_only",
                                 "test_group_count": n_test, "target_labels_used": False})
        for ncal in sizes:
            cal_groups = set(pool_keys[:ncal])
            assert_disjoint_group_sets(cal_groups, test_groups)
            cal_frame = target[target.group_key.isin(cal_groups)]
            cal_one = select_one_per_group(cal_frame, seed=SEED + rep)
            cal_indices = np.array([raw_lookup[g + "|" + str(s)] for g, s in zip(cal_one.group_key, cal_one.SOC)])
            cal_raw = fixed["new_target_group"]["raw_unordered"][cal_indices]
            cal_scores = np.maximum(cal_raw[:, 0] - cal_one.SOH.to_numpy(), cal_one.SOH.to_numpy() - cal_raw[:, 4])
            qhats, qmode = choose_soc_calibration(cal_scores, cal_one.soc_low.to_numpy(), min_groups_per_band=10)
            pred = apply_cqr(fixed["new_target_group"]["raw"][indices], test_one.soc_low.to_numpy(), qhats)
            output = test_one.copy()
            for j, q in enumerate(model.QUANTS): output[f"q{int(q*100):02d}"] = pred[:, j]
            for _, r in output.iterrows():
                all_rows.append({"evaluation": evaluation, "target_dataset": name, "replicate": rep,
                                 "n_cal": ncal, "method": "new_target_group", "group_key": r.group_key,
                                 "group_id": r.group_id, "battery_key": r.battery_key, "battery_id": r.battery_id,
                                 "SOC": r.SOC, "SOH": r.SOH, **{f"q{int(q*100):02d}": r[f"q{int(q*100):02d}"] for q in model.QUANTS},
                                 "qhat_low": qhats[True], "qhat_high": qhats[False],
                                 "soc_calibration_mode": qmode, "cal_low_groups": int(cal_one.soc_low.sum()),
                                 "cal_high_groups": int((~cal_one.soc_low).sum()), "source_tuning": "proper_train_only_fixed_model",
                                 "test_group_count": n_test, "target_labels_used": False})
            split_rows.append({"evaluation": evaluation, "target_dataset": name, "replicate": rep,
                               "n_groups": G, "n_cal": ncal, "n_test": n_test,
                               "n_cal_pool": len(pool_keys), "qhat_low": qhats[True], "qhat_high": qhats[False],
                               "soc_mode": qmode, "cal_low_groups": int(cal_one.soc_low.sum()),
                               "cal_high_groups": int((~cal_one.soc_low).sum()),
                               "cal_precision_tests_cost_usd": round(ncal * 26.1, 2),
                               "test_cal_group_assert": "passed", "source_target_overlap": "none"})


def summarize(rows: pd.DataFrame):
    metrics = ["coverage90", "mean_width", "boundary_straddle085", "boundary_miss_rate", "boundary_over_share",
               "boundary_under_share", "boundary_over_given_low", "boundary_under_given_high", "mae_q50"]
    rows = rows.copy()
    y, lo, mid, hi = (rows[c].to_numpy(float) for c in ("SOH", "q05", "q50", "q95"))
    boundary = (y >= .82) & (y <= .88)
    below = y < .85
    above = ~below
    covered = (lo <= y) & (y <= hi)
    over = (mid >= .85) & below
    under = (mid < .85) & above
    rows["coverage90"] = covered.astype(float)
    rows["mean_width"] = hi - lo
    rows["boundary_straddle085"] = ((lo < .85) & (hi > .85) & boundary).astype(float)
    rows["boundary_straddle085__den"] = boundary.astype(float)
    rows["boundary_miss_rate"] = ((~covered) & boundary).astype(float)
    rows["boundary_miss_rate__den"] = boundary.astype(float)
    rows["boundary_over_share"] = (over & boundary).astype(float)
    rows["boundary_over_share__den"] = boundary.astype(float)
    rows["boundary_under_share"] = (under & boundary).astype(float)
    rows["boundary_under_share__den"] = boundary.astype(float)
    rows["boundary_over_given_low"] = (over & boundary).astype(float)
    rows["boundary_over_given_low__den"] = (below & boundary).astype(float)
    rows["boundary_under_given_high"] = (under & boundary).astype(float)
    rows["boundary_under_given_high__den"] = (above & boundary).astype(float)
    rows["mae_q50"] = np.abs(mid - y)
    out = []
    for (evaluation, target, ncal, method), f in rows.groupby(["evaluation", "target_dataset", "n_cal", "method"], dropna=False):
        m = prediction_metrics(f.SOH, f.q05, f.q50, f.q95)
        row = {"evaluation": evaluation, "target_dataset": target, "n_cal": int(ncal), "method": method,
               "n_group_replicate_rows": len(f), "n_unique_test_groups": f.group_key.nunique(),
               "replicates": f.replicate.nunique(), "soc_mode": ";".join(sorted(f.soc_calibration_mode.astype(str).unique()))}
        row.update(m)
        for metric in metrics:
            row[f"{metric}_ci95_low"], row[f"{metric}_ci95_high"] = bootstrap_group_ci(f, metric, SEED + len(out))
        row["cal_precision_tests_cost_usd_per_split"] = int(ncal) * 26.1
        out.append(row)
    return pd.DataFrame(out)


if __name__ == "__main__":
    if "--summarize-only" in sys.argv:
        existing = pd.read_csv(OUT / "recalibration_comparison.csv")
        summarize(existing).to_csv(OUT / "recalibration_sample_size.csv", index=False)
        sha = __import__("subprocess").check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
        domain_rows = []
        for ds in FIELD5:
            domain_rows.append({"evaluation": "leave_one_dataset_out", "target": ds,
                                "source_datasets": sorted(DATA.loc[DATA.dataset.ne(ds), "dataset"].unique().tolist()),
                                "target_groups": int(DATA.loc[DATA.dataset.eq(ds), "group_id"].nunique())})
        for ds in ("LMO_25Ah", "LMO_26Ah"):
            domain_rows.append({"evaluation": "batch1_to_batch2", "target": ds,
                                "source_datasets": sorted(DATA.loc[DATA.batch.eq(1), "dataset"].unique().tolist()),
                                "target_groups": int(DATA.loc[DATA.dataset.eq(ds), "group_id"].nunique())})
        config = yaml.safe_load((ROOT / "configs/base.yaml").read_text(encoding="utf-8"))
        (OUT / "recalibration_config.json").write_text(json.dumps({
            "git_sha": sha, "seed": SEED, "replicates": REPS, "bootstrap_draws": BOOT,
            "requested_calibration_group_sizes": list(SIZES),
            "test_holdout": "max(10, ceil(25% of physical groups)) fixed per repeat",
            "target_soc_row": "one seeded random SOC row per group, same per split and all methods",
            "target_domains": domain_rows,
            "lab_NMC_2.1Ah": {"groups": int(DATA.loc[DATA.dataset.eq('NMC_2.1Ah'), 'group_id'].nunique()),
                              "status": "excluded from 10-cal experiment: cannot retain 10 disjoint test groups"},
            "model": "LightGBM quantile model fixed after source-only training; C reuses independent-group model",
            "soc_rule": "separate <=20 and >20 qhat only if both calibration bands have at least 10 physical groups; otherwise pooled",
            "conformal_rank": "ceil((n+1)*0.90), 1-indexed order statistic; qhat=inf if rank>n",
            "precision_test_cost_usd_per_group": 26.10, "base_yaml_seed": config["seed"]
        }, ensure_ascii=False, indent=2), encoding="utf-8")
        print("Wrote summary from saved prediction rows", flush=True)
        raise SystemExit(0)
    config = yaml.safe_load((ROOT / "configs/base.yaml").read_text(encoding="utf-8"))
    jobs = []
    for ds in FIELD5:
        jobs.append(("leave_one_dataset_out", ds, DATA[DATA.dataset.ne(ds)].copy(), DATA[DATA.dataset.eq(ds)].copy()))
    b1 = DATA[DATA.batch.eq(1)].copy()
    for ds in ("LMO_25Ah", "LMO_26Ah"):
        jobs.append(("batch1_to_batch2", ds, b1.copy(), DATA[DATA.dataset.eq(ds)].copy()))
    records, splits = [], []
    for i, job in enumerate(jobs, 1):
        print(f"[{i}/{len(jobs)}] {job[0]} {job[1]} source_groups={job[2].group_id.nunique()} target_groups={job[3].group_id.nunique()}", flush=True)
        run_domain(*job, records, splits)
    pred = pd.DataFrame(records)
    pred.to_csv(OUT / "recalibration_comparison.csv", index=False)
    split_df = pd.DataFrame(splits)
    split_df.to_csv(OUT / "recalibration_split_details.csv", index=False)
    summary = summarize(pred)
    summary.to_csv(OUT / "recalibration_sample_size.csv", index=False)
    sha = __import__("subprocess").check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    (OUT / "recalibration_config.json").write_text(json.dumps({
        "git_sha": sha, "seed": SEED, "replicates": REPS, "bootstrap_draws": BOOT,
        "requested_calibration_group_sizes": list(SIZES), "test_holdout": "max(10, ceil(25% of physical groups)) fixed per repeat",
        "target_soc_row": "one seeded random SOC row per group, same per split and all methods",
        "target_domains": [{"evaluation": e, "target": ds, "source_datasets": sorted(tr.dataset.unique().tolist()),
                            "target_groups": int(te.group_id.nunique())} for e, ds, tr, te in jobs],
        "lab_NMC_2.1Ah": {"groups": int(DATA[DATA.dataset.eq('NMC_2.1Ah')].group_id.nunique()),
                          "status": "excluded from 10-cal experiment: cannot retain 10 disjoint test groups"},
        "model": "LightGBM quantile model fixed after source-only training; C reuses independent-group model",
        "soc_rule": "separate <=20 and >20 qhat only if both calibration bands have at least 10 physical groups; otherwise pooled",
        "conformal_rank": "ceil((n+1)*0.90), 1-indexed order statistic; qhat=inf if rank>n",
        "precision_test_cost_usd_per_group": 26.10, "base_yaml_seed": config["seed"],
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Wrote {len(pred)} group prediction rows; {len(summary)} summary rows", flush=True)
