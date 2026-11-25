from __future__ import annotations

import hashlib
import sys
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.model_selection import GroupShuffleSplit

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
PHASE1 = ROOT / "reports/research_reliability/phase1"
sys.path.insert(0, str(ROOT / "src"))
from battery_triage.m2_soh_interval import model

checks = []
archive = ROOT / "reports/research_reliability/phase1.zip"
with zipfile.ZipFile(archive) as z:
    members = {Path(x).name: hashlib.sha256(z.read(x)).hexdigest() for x in z.namelist() if not x.endswith("/")}
folder = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in PHASE1.iterdir() if p.is_file() and p.name in members}
checks.append(("phase1_zip_matches_folder", len(members) == 11 and len(folder) == 11 and members == folder,
               f"zip_files={len(members)} matching_files={sum(members.get(k)==v for k,v in folder.items())}"))

metrics = pd.read_csv(PHASE1 / "cqr_comparison_metrics.csv")
lodo = metrics[(metrics.evaluation.eq("leave_one_dataset_out")) & metrics.dataset.eq("FIELD5_POOLED")].set_index("method")
checks.append(("phase1_lodo_48.6_62.5", abs(lodo.loc["legacy_row", "coverage90"]-.486)<.001 and abs(lodo.loc["independent_group", "coverage90"]-.625)<.001,
               f"legacy={lodo.loc['legacy_row','coverage90']:.6f} independent_group={lodo.loc['independent_group','coverage90']:.6f}"))

p4 = pd.read_csv(PHASE1 / "p4_input_impact_reps.csv")
wide = p4.pivot(index="battery_key", columns="method", values="local_action_proxy")
inspection = p4.assign(inspected=p4.local_action_proxy.ne("now")).pivot(index="battery_key", columns="method", values="inspected")
action = p4.assign(action=p4.local_action_proxy.where(p4.local_action_proxy.ne("now"), "none"))
method_flip = action.pivot(index="battery_key", columns="method", values="action")
checks.append(("phase1_p4_zero_inspection_flips", int((inspection.legacy_row != inspection.independent_row).sum()) == 0 and int((inspection.legacy_row != inspection.independent_group).sum()) == 0,
               f"row={int((inspection.legacy_row != inspection.independent_row).sum())} group={int((inspection.legacy_row != inspection.independent_group).sum())}"))
checks.append(("phase1_p4_method_flips_0_and_1", int((method_flip.legacy_row != method_flip.independent_row).sum()) == 0 and int((method_flip.legacy_row != method_flip.independent_group).sum()) == 1,
               f"row={int((method_flip.legacy_row != method_flip.independent_row).sum())} group={int((method_flip.legacy_row != method_flip.independent_group).sum())}"))

# Exact original M2 baseline reproduction on the LFP_35Ah LODO fold.
data = pd.read_parquet(ROOT / "data/derived/features.parquet")
saved = pd.read_parquet(ROOT / "data/derived/m2_lodo_predictions.parquet")
test_ds = "LFP_35Ah"
source, target = data[data.dataset.ne(test_ds)], data[data.dataset.eq(test_ds)]
rerun = model.fit_predict_fold(source.copy(), target.copy(), seed=42)
saved_target = saved[saved.dataset.eq(test_ds)]
key = ["dataset", "battery_id", "SOC"]
cmp = rerun.merge(saved_target[key + ["q05", "q25", "q50", "q75", "q95", "qhat"]], on=key, suffixes=("_run", "_saved"), validate="one_to_one")
maxerr = max(float(np.max(np.abs(cmp[f"q{q:02d}_run"] - cmp[f"q{q:02d}_saved"]))) for q in (5,25,50,75,95))
qhat_err = float(np.max(np.abs(cmp.qhat_run - cmp.qhat_saved)))
ordered = bool((rerun[["q05","q25","q50","q75","q95"]].to_numpy()[:,1:] >= rerun[["q05","q25","q50","q75","q95"]].to_numpy()[:,:-1]).all())
checks.append(("fit_predict_fold_saved_prediction_match", maxerr < 1e-12 and qhat_err < 1e-12,
               f"rows={len(cmp)} max_quantile_absdiff={maxerr:.3g} max_qhat_absdiff={qhat_err:.3g}"))
checks.append(("quantile_order_and_soc_band_qhat", ordered and cmp.groupby(cmp.SOC.le(model.LOW_SOC)).apply(lambda x: x.qhat_run.nunique()==1).all(),
               f"ordered={ordered} low_qhat={cmp.loc[cmp.SOC.le(20),'qhat_run'].iloc[0]:.8g} high_qhat={cmp.loc[cmp.SOC.gt(20),'qhat_run'].iloc[0]:.8g}"))

# Compare legacy Phase 1 method to original predictions after same random_one selection per dataset.
phase = pd.read_csv(PHASE1 / "cqr_comparison_reps.csv")
legacy = phase[(phase.evaluation.eq("leave_one_dataset_out")) & phase.dataset.eq(test_ds) & phase.method.eq("legacy_row")]
selected_m2 = model.pick_measurement(saved[saved.dataset.isin(["LMO_10Ah", "NMC_21Ah", "LFP_35Ah", "LMO_25Ah", "LMO_26Ah"])], "random_one", seed=42)
selected_m2 = selected_m2[selected_m2.dataset.eq(test_ds)]
merged = selected_m2.merge(legacy, on=key, suffixes=("_m2", "_phase1"), validate="one_to_one")
phase_err = max(float(np.max(np.abs(merged[f"q{q:02d}_m2"] - merged[f"q{q:02d}_phase1"]))) for q in (5,25,50,75,95))
phase_legacy = legacy.merge(saved_target, on=key, suffixes=("_phase1", "_m2"), validate="one_to_one")
low_qhat_phase = float(legacy.qhat_soc_le_20.iloc[0])
high_qhat_phase = float(legacy.qhat_soc_gt_20.iloc[0])
low_qhat_m2 = float(cmp.loc[cmp.SOC.le(20), "qhat_run"].iloc[0])
high_qhat_m2 = float(cmp.loc[cmp.SOC.gt(20), "qhat_run"].iloc[0])

# Recompute source calibration residuals both ways to isolate the historical implementation difference.
g = source.group_id.to_numpy()
tr_idx, cal_idx = next(GroupShuffleSplit(1, test_size=.25, random_state=42).split(source, groups=g))
proper, cal = source.iloc[tr_idx], source.iloc[cal_idx]
params = model._select_params(source[model.FEATS].to_numpy(), source.SOH.to_numpy(), g, 42)
qmodels = {q: model._lgb(params, objective="quantile", alpha=q, seed=42).fit(proper[model.FEATS], proper.SOH) for q in model.QUANTS}
unsorted = np.column_stack([qmodels[q].predict(cal[model.FEATS]) for q in model.QUANTS])
sorted_raw = np.sort(unsorted, axis=1)
crossings = int((unsorted[:, 0] > unsorted[:, 1]).sum() + (unsorted[:, 1] > unsorted[:, 2]).sum() +
                (unsorted[:, 2] > unsorted[:, 3]).sum() + (unsorted[:, 3] > unsorted[:, 4]).sum())
band = cal.SOC.to_numpy() <= 20
def old_qhat(raw):
    scores = np.maximum(raw[:, 0] - cal.SOH.to_numpy(), cal.SOH.to_numpy() - raw[:, 4])
    return [float(np.quantile(scores[band == b], min(1, np.ceil((int((band == b).sum()) + 1)*.9)/int((band == b).sum())), method="higher")) for b in (True, False)]
unsorted_q = old_qhat(unsorted)
sorted_q = old_qhat(sorted_raw)
checks.append(("phase1_legacy_calibration_sorting_difference_isolated",
               max(abs(unsorted_q[0]-low_qhat_m2), abs(unsorted_q[1]-high_qhat_m2)) < 1e-12 and
               max(abs(sorted_q[0]-low_qhat_phase), abs(sorted_q[1]-high_qhat_phase)) < 1e-12,
               f"calibration_quantile_crossings={crossings}; original_unsorted_qhat=({unsorted_q[0]:.9g},{unsorted_q[1]:.9g}); phase1_sorted_qhat=({sorted_q[0]:.9g},{sorted_q[1]:.9g}); saved_M2_qhat=({low_qhat_m2:.9g},{high_qhat_m2:.9g})"))
expected_delta = max(abs(unsorted_q[0]-sorted_q[0]), abs(unsorted_q[1]-sorted_q[1]))
checks.append(("phase1_legacy_nonidentity_explained",
               phase_err > 0 and abs(phase_err-expected_delta) < 1e-12 and
               float(np.max(np.abs(merged[[f"q{q:02d}_m2" for q in (25,50,75)]].to_numpy()-merged[[f"q{q:02d}_phase1" for q in (25,50,75)]].to_numpy()))) < 1e-12,
               f"rows={len(merged)} max_endpoint_absdiff={phase_err:.6g}; central_quantiles_exact=True; expected_qhat_delta={expected_delta:.6g}; reason=Phase1 computes calibration scores after sorting raw quantiles, original M2 computes scores before sorting"))
saved_field = saved[saved.dataset.isin(["LMO_10Ah", "NMC_21Ah", "LFP_35Ah", "LMO_25Ah", "LMO_26Ah"])]
original_selected = model.pick_measurement(saved_field, "random_one", seed=42)
original_boundary = original_selected[original_selected.SOH.between(.82, .88)]
original_all_cov = float(((original_selected.SOH >= original_selected.q05) & (original_selected.SOH <= original_selected.q95)).mean())
original_boundary_cov = float(((original_boundary.SOH >= original_boundary.q05) & (original_boundary.SOH <= original_boundary.q95)).mean())
phase_field = phase[(phase.evaluation.eq("leave_one_dataset_out")) & phase.dataset.isin(["LMO_10Ah", "NMC_21Ah", "LFP_35Ah", "LMO_25Ah", "LMO_26Ah"]) & phase.method.eq("legacy_row")]
phase_boundary = phase_field[phase_field.SOH.between(.82, .88)]
phase_all_cov = float(((phase_field.SOH >= phase_field.q05) & (phase_field.SOH <= phase_field.q95)).mean())
phase_boundary_cov = float(((phase_boundary.SOH >= phase_boundary.q05) & (phase_boundary.SOH <= phase_boundary.q95)).mean())
checks.append(("phase1_reported_coverage_reproduced_with_scope",
               abs(phase_all_cov-.4861460957)<1e-8 and abs(phase_boundary_cov-.7582417582)<1e-8 and abs(original_boundary_cov-phase_boundary_cov)<1e-12,
               f"original_M2 pooled_random_one: coverage_all={original_all_cov:.6f}, boundary={original_boundary_cov:.6f}; phase1 legacy: coverage_all={phase_all_cov:.6f}, boundary={phase_boundary_cov:.6f}; seed=42, 397 groups/91 boundary groups"))

with (OUT / "phase1_verification_checks.csv").open("w", encoding="utf-8", newline="") as f:
    pd.DataFrame(checks, columns=["check", "passed", "evidence"]).to_csv(f, index=False)
for name, ok, evidence in checks:
    print(f"{'PASS' if ok else 'FAIL'} {name}: {evidence}")
if not all(x[1] for x in checks):
    raise SystemExit(1)
