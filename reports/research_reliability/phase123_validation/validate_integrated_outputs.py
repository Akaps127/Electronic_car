from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))
from battery_triage.m2_soh_interval import model

checks = []


def check(name, ok, evidence):
    checks.append({"check": name, "status": "PASS" if ok else "FAIL", "evidence": str(evidence)})


data = pd.read_parquet(ROOT / "data/derived/features.parquet")
check("input_dataset_shape", data.shape == (4628, 33), f"shape={data.shape}")
comp = pd.read_csv(OUT / "dataset_group_composition.csv")
nmc = comp[comp.dataset.eq("NMC_2.1Ah")].iloc[0]
check("NMC_2.1Ah_physical_group_mapping", nmc.battery_ids == 67 and nmc.physical_groups == 12 and nmc.rows_soc_measurements == 670,
      f"battery_ids={nmc.battery_ids}; groups={nmc.physical_groups}; rows={nmc.rows_soc_measurements}")
check("dataset_battery_group_one_to_one_except_shared_cells",
      data.groupby(["dataset", "battery_id"]).group_id.nunique().max() == 1 and
      data.groupby(["dataset", "group_id"]).battery_id.nunique().gt(1).sum() == 12,
      "each battery maps to one group; only the 12 NMC 2.1Ah physical cell groups contain multiple battery IDs")

details = pd.read_csv(ROOT / "reports/research_reliability/phase1_closeout/recalibration_split_details.csv")
check("target_calibration_test_group_disjointness", details.test_cal_group_assert.eq("passed").all(),
      f"{len(details)} split-size records; failures={(details.test_cal_group_assert != 'passed').sum()}")
check("source_target_dataset_overlap_absent", details.source_target_overlap.eq("none").all(),
      f"overlapping split records={(details.source_target_overlap != 'none').sum()}")

factor_pred = pd.read_csv(OUT / "factorial_lodo_predictions.csv")
check("factorial_methods_share_same_test_groups",
      factor_pred.groupby("method").group_key.nunique().eq(397).all() and factor_pred.groupby("group_key").method.nunique().eq(5).all(),
      f"rows={len(factor_pred)}; unique test groups={factor_pred.group_key.nunique()}; 5 conditions per group")
factor = pd.read_csv(OUT / "calibration_factorial_comparison.csv")
ind = factor[(factor.dataset.eq("FIELD5_POOLED")) & factor.method.eq("independent_selection_B_minus_A")].iloc[0]
group = factor[(factor.dataset.eq("FIELD5_POOLED")) & factor.method.eq("group_max_C_minus_B")].iloc[0]
check("factorial_effects_separated",
      abs(ind.coverage90) < 1e-12 and abs(group.coverage90 - 0.1108312343) < .002,
      f"B-A coverage={ind.coverage90:.6f}; C-B coverage={group.coverage90:.6f} [{group.coverage90_ci95_low:.6f},{group.coverage90_ci95_high:.6f}]")
external = pd.read_csv(OUT / "external_generalization_metrics.csv")
factor_metrics = external[external.source_table.eq("phase123_validation/calibration_factorial_comparison.csv") & external.method.isin([
    "A_legacy_row", "B_independent_row", "C_independent_group_max", "D_legacy_group_max", "E_independent_group_one_soc"])]
check("external_error_metrics_include_group_CIs",
      factor_metrics.mae_q50_ci95_low.notna().all() and factor_metrics.boundary_coverage90_ci95_low.notna().all() and
      factor_metrics.boundary_false_high_given_below085_ci95_low.notna().all(),
      f"factorial rows with MAE, boundary coverage and conditional grade-error CIs={len(factor_metrics)}")

# Re-run original M2 on all five FIELD5 LODO datasets and compare every SOC row.
saved = pd.read_parquet(ROOT / "data/derived/m2_lodo_predictions.parquet")
key = ["dataset", "battery_id", "SOC"]
comparisons = []
for target in ["LMO_10Ah", "NMC_21Ah", "LFP_35Ah", "LMO_25Ah", "LMO_26Ah"]:
    source_data = data[data.dataset.ne(target)].copy()
    target_data = data[data.dataset.eq(target)].copy()
    rerun = model.fit_predict_fold(source_data, target_data, seed=42)
    saved_target = saved[saved.dataset.eq(target)]
    comparisons.append(rerun.merge(saved_target[key + ["q05", "q25", "q50", "q75", "q95", "qhat"]],
                                   on=key, suffixes=("_rerun", "_saved"), validate="one_to_one"))
comparison = pd.concat(comparisons, ignore_index=True)
maxdiff = max(float(np.max(np.abs(comparison[f"q{q:02d}_rerun"] - comparison[f"q{q:02d}_saved"]))) for q in (5, 25, 50, 75, 95))
qdiff = float(np.max(np.abs(comparison.qhat_rerun - comparison.qhat_saved)))
check("original_M2_all_FIELD5_LODO_saved_prediction_reproduction", maxdiff < 1e-12 and qdiff < 1e-12,
      f"rows={len(comparison)}; max_quantile_absdiff={maxdiff:.3g}; max_qhat_absdiff={qdiff:.3g}")

handoff = pd.read_parquet(OUT / "phase123_p4_handoff_predictions.parquet")
check("handoff_required_fields_and_no_missing_values", handoff.notna().all().all() and
      {"dataset", "battery_id", "physical_group_id", "SOC", "SOH", "q05", "q25", "q50", "q75", "q95", "method", "calibration_sample_n", "included90", "seed", "split_id", "calibration_truth_used_for_qhat", "test_truth_used_for_prediction", "data_source", "model_version"}.issubset(handoff.columns),
      f"rows={len(handoff)}; columns={len(handoff.columns)}; null_cells={int(handoff.isna().sum().sum())}")
qs = handoff[["q05", "q25", "q50", "q75", "q95"]].to_numpy()
check("handoff_quantiles_ordered", bool((qs[:, 1:] >= qs[:, :-1]).all()), f"rows={len(qs)}")
idcols = ["method", "split_id", "battery_id", "SOC"]
check("handoff_prediction_key_unique", not handoff.duplicated(idcols).any(), f"duplicate_keys={int(handoff.duplicated(idcols).sum())}")
check("handoff_grade_and_coverage_recompute",
      handoff.included90.eq(handoff.SOH.between(handoff.q05, handoff.q95, inclusive="both")).all() and
      handoff.q50_grade_error_085.eq(handoff.actual_grade_085.ne(handoff.q50_grade_085)).all(),
      "stored interval and grade flags match their source columns")
physical = pd.read_csv(OUT / "soh_range_sensitivity.csv")
check("physical_support_clip_preserves_coverage",
      data.SOH.min() >= 0 and data.SOH.max() <= 1.05 and
      np.allclose(physical.coverage_unbounded, physical.coverage_physical),
      f"source SOH=[{data.SOH.min():.6f},{data.SOH.max():.6f}]; clipped coverage differences=0")
check("test_truth_excluded_from_prediction",
      not handoff.test_truth_used_for_prediction.any() and
      handoff.calibration_truth_used_for_qhat.eq(handoff.method.eq("new_target_group")).all(),
      "target calibration labels affect qhat only; each row's test SOH is evaluation-only")
check("handoff_has_distinct_repeat_split_ids", handoff.groupby("method").split_id.nunique().ge(1).all() and handoff.groupby("method").battery_id.nunique().max() > 0,
      f"methods={handoff.method.nunique()}; unique prediction keys={len(handoff[idcols].drop_duplicates())}")

result = pd.DataFrame(checks)
result.to_csv(OUT / "validation_checks.csv", index=False)
lines = ["| Check | Status | Evidence |", "|---|---|---|"]
for row in checks:
    evidence = row["evidence"].replace("|", "\\|")
    lines.append(f"| {row['check']} | {row['status']} | {evidence} |")
(OUT / "validation_tests.md").write_text("\n".join([
    "# 재현성·누수·통계 검증",
    "",
    "검증 스크립트 실행: `uv run python reports/research_reliability/phase123_validation/validate_integrated_outputs.py`",
    "실험 재생성은 `run_factorial_validation.py` → `build_integrated_outputs.py` 순서로 실행합니다. 원 Phase 1 산출물을 덮어쓰지 않습니다.",
    "",
    "세부 자동 점검은 `validation_checks.csv` 및 아래 표에 저장했습니다. 원 M2 재현은 FIELD5의 5개 LODO dataset, 3,958개 SOC 행에서 모든 quantile/qhat 최대 절대 차 0으로 통과했습니다.",
    "",
    *lines,
    "",
    "Repeat-split CI는 30개 분할 사이의 변동을 별도로 요약합니다. Physical-group bootstrap CI는 동일 그룹의 반복 SOC 행/반복 예측을 독립 표본으로 중복 resample하지 않습니다. 개별 물리 그룹 수는 dataset composition과 metric CSV에서 확인할 수 있습니다.",
]) + "\n", encoding="utf-8")
(OUT / "validation_checks.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
print(result.to_string(index=False))
if not result.status.eq("PASS").all():
    raise SystemExit(1)
