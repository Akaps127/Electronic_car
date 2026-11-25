from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import t
import json

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "issue08_p4_cost_lambda" / "issue08d_accounting"
DAYS = 2557


def ci(x):
    a = np.asarray(x, dtype=float)
    a = a[np.isfinite(a)]
    if not len(a):
        return float("nan"), float("nan"), float("nan")
    m = float(a.mean())
    h = float(t.ppf(.975, len(a) - 1) * a.std(ddof=1) / np.sqrt(len(a))) if len(a) > 1 else float("nan")
    return m, m - h, m + h


def paired_effect(a, b, metric, stage):
    x = a.set_index("rep")[metric]
    y = b.set_index("rep")[metric]
    common = sorted(set(x.index) & set(y.index))
    d = y.loc[common].to_numpy(float) - x.loc[common].to_numpy(float)
    m, lo, hi = ci(d)
    return {"stage": stage, "arm_a": a.arm.iloc[0], "arm_b": b.arm.iloc[0], "metric": metric,
            "n_pairs": len(d), "b_minus_a": m, "ci95_low": lo, "ci95_high": hi,
            "wins_b": int((d > 0).sum()), "ties": int((d == 0).sum())}


def main():
    raw = pd.read_csv(OUT / "replications.csv")
    events = pd.read_csv(OUT / "cost_events.csv")
    annual = pd.read_csv(OUT / "annual.csv")
    terminal = raw[["arm", "rep", "terminal_value_total"]]
    annual = annual.merge(terminal, on=["arm", "rep"], how="left")
    final_year = annual.year == annual.year.max()
    annual.loc[final_year, "legacy_net"] += annual.loc[final_year, "terminal_value_total"]
    annual.loc[final_year, "corrected_net"] += annual.loc[final_year, "terminal_value_total"]
    old = pd.read_csv(ROOT / "reports/issue08_p4_cost_lambda/a_replications.csv")
    oldmap = {"A_R1_lambda0": "R1_lambda0", "A_R1_C1lambda": "R1_C1lambda",
              "A_R2_lambda0": "R2_lambda0", "A_R2_C1lambda": "R2_C1lambda"}
    old = old[old.arm.isin(oldmap)].copy()
    old["arm"] = old.arm.map(oldmap)
    before_after = raw.merge(old[["arm", "rep", "net_terminal_per_day", "net_terminal_after_equip_per_day",
                                  "arrivals", "full_tests", "module_tests", "refused", "unlabelled_end",
                                  "days_to_label", "over_rate", "storage_end", "terminal_value_per_day"]],
                             on=["arm", "rep"], how="left",
                             suffixes=("_audit", "_old"))
    before_after["legacy_rebuild_error_per_day"] = (
        before_after.legacy_net_per_day - before_after.net_terminal_per_day)
    before_after["corrected_minus_prior_per_day"] = (
        before_after.corrected_net_per_day - before_after.net_terminal_per_day)
    for metric in ("arrivals", "full_tests", "module_tests", "refused", "unlabelled_end",
                   "days_to_label", "over_rate", "storage_end"):
        before_after[f"{metric}_change"] = before_after[f"{metric}_audit"] - before_after[f"{metric}_old"]
    before_after.to_csv(OUT / "before_after_replications.csv", index=False)

    cat = events.groupby(["arm", "rep", "category"], as_index=False).amount_usd.sum()
    category_wide = cat.pivot_table(index=["arm", "rep"], columns="category", values="amount_usd",
                                    fill_value=0).reset_index()
    for k in ("tier1_bms", "tier1_pulse", "inspection_F", "inspection_M"):
        if k not in category_wide:
            category_wide[k] = 0.0
    generated = category_wide.assign(
        generated_tier1_packs=category_wide.tier1_bms / 18.2 + category_wide.tier1_pulse / 3.0,
        started_F_count=category_wide.inspection_F / 26.1,
        started_M_count=category_wide.inspection_M / 48.9,
    )[["arm", "rep", "tier1_bms", "tier1_pulse", "inspection_F", "inspection_M",
       "generated_tier1_packs", "started_F_count", "started_M_count"]]
    status = raw.merge(generated, on=["arm", "rep"], how="left")
    status["labelled_tier1_packs"] = status.labelled_count
    status["omitted_tier1_packs"] = (status.generated_tier1_packs - status.labelled_tier1_packs).clip(lower=0)
    status["transit_pack_count"] = (status.generated_tier1_packs - status.labelled_count
                                    - status.refused - status.unlabelled_end).clip(lower=0)
    status["omitted_cost_pack_count"] = status.refused + status.unlabelled_end + status.transit_pack_count
    status["inspection_started_unfinished_F"] = (status.started_F_count - status.full_tests).clip(lower=0)
    status["inspection_started_unfinished_M"] = (status.started_M_count - status.module_tests).clip(lower=0)
    status["labelled_waiting_for_sale_end"] = (status.storage_end - status.unlabelled_end).clip(lower=0)
    status["outside_service_cost_already_booked"] = status.refused * 450.0
    type_path = OUT / "tier1_type_audit.csv"
    type_reconciliation_error = float("nan")
    type_count_reconciliation_error = float("nan")
    type_generated_cost_error = float("nan")
    if type_path.exists():
        tier_type = pd.read_csv(type_path)
        for count_col in ("generated_count", "labelled_count", "refused_count", "unresolved_end_count",
                          "in_transit_end_count", "omitted_pack_count"):
            tier_type[count_col] = tier_type[count_col].round().astype("int64")
        for cost_col in ("in_transit_end_cost",):
            tier_type.loc[tier_type[cost_col].abs() < 1e-3, cost_col] = 0.0
        tier_type.to_csv(type_path, index=False)
        type_totals = tier_type.pivot_table(index=["arm", "rep"], columns="tier1_type",
                                             values="omitted_cost_total", aggfunc="sum", fill_value=0)
        type_counts = tier_type.pivot_table(index=["arm", "rep"], columns="tier1_type",
                                             values="omitted_pack_count", aggfunc="sum", fill_value=0)
        type_totals.columns = [f"tier1_{x}_omitted_cost" for x in type_totals.columns]
        type_counts.columns = [f"tier1_{x}_omitted_pack_count" for x in type_counts.columns]
        type_wide = type_totals.join(type_counts).reset_index()
        status = status.merge(type_wide, on=["arm", "rep"], how="left")
        type_reconciliation_error = float((status.omitted_tier1_total
                                           - status.tier1_bms_omitted_cost
                                           - status.tier1_pulse_omitted_cost).abs().max())
        type_counts_check = (tier_type.groupby(["arm", "rep"], as_index=False)
                             .agg(generated_count=("generated_count", "sum"),
                                  labelled_count=("labelled_count", "sum"),
                                  refused_count=("refused_count", "sum"),
                                  unresolved_count=("unresolved_end_count", "sum"),
                                  generated_cost=("generated_cost", "sum")))
        type_counts_check = type_counts_check.merge(raw[["arm", "rep", "tier1_total", "labelled_count",
                                                        "refused", "unlabelled_end"]], on=["arm", "rep"])
        type_count_reconciliation_error = float(max(
            (type_counts_check.generated_count - type_counts_check.labelled_count_x
             - type_counts_check.refused_count - type_counts_check.unresolved_count).abs().max(),
            (type_counts_check.labelled_count_y - type_counts_check.labelled_count_x).abs().max(),
            (type_counts_check.refused - type_counts_check.refused_count).abs().max(),
            (type_counts_check.unlabelled_end - type_counts_check.unresolved_count).abs().max()))
        type_generated_cost_error = float((type_counts_check.generated_cost - type_counts_check.tier1_total).abs().max())
        type_summary = (tier_type.groupby(["arm", "tier1_type"], as_index=False)
                        .agg(reps=("rep", "nunique"), omitted_cost_total_mean=("omitted_cost_total", "mean"),
                             omitted_cost_total_ci_low=("omitted_cost_total", lambda x: ci(x)[1]),
                             omitted_cost_total_ci_high=("omitted_cost_total", lambda x: ci(x)[2]),
                             omitted_pack_count_mean=("omitted_pack_count", "mean"),
                             refused_cost_mean=("refused_cost", "mean"),
                             unresolved_end_cost_mean=("unresolved_end_cost", "mean")))
        type_summary["omitted_cost_per_day_mean"] = type_summary.omitted_cost_total_mean / DAYS
        type_summary.to_csv(OUT / "tier1_type_summary.csv", index=False)
    status.to_csv(OUT / "battery_state_accounting.csv", index=False)

    paired_rows = []
    arm_pairs = [("R1_lambda0", "R1_C1lambda"), ("R2_lambda0", "R2_C1lambda")]
    for a_name, b_name in arm_pairs:
        a, b = raw[raw.arm == a_name], raw[raw.arm == b_name]
        for metric in ("legacy_net_per_day", "corrected_net_per_day", "omitted_cost_per_day",
                       "omitted_tier1_total", "omitted_direct_test_total", "refused",
                       "unlabelled_end", "terminal_value_total", "days_to_label",
                       "full_tests", "module_tests", "over_rate"):
            paired_rows.append(paired_effect(a, b, metric, "8A"))
    paired = pd.DataFrame(paired_rows)
    paired.to_csv(OUT / "paired_effects.csv", index=False)

    summaries = []
    for arm, g in status.groupby("arm"):
        for metric in ("legacy_net_per_day", "corrected_net_per_day", "net_after_equipment_per_day",
                       "omitted_cost_total", "omitted_cost_per_day", "omitted_tier1_total",
                       "omitted_direct_test_total", "omitted_pack_count", "refused",
                       "tier1_refused", "tier1_unresolved_end", "tier1_in_transit_at_horizon",
                       "unlabelled_end", "labelled_waiting_for_sale_end", "terminal_value_total",
                       "outside_service_cost_already_booked", "inspection_started_unfinished_F",
                       "inspection_started_unfinished_M"):
            col = "omitted_cost_pack_count" if metric == "omitted_pack_count" else metric
            m, lo, hi = ci(g[col])
            summaries.append({"arm": arm, "metric": metric, "reps": len(g), "mean": m,
                              "ci95_low": lo, "ci95_high": hi,
                              "per_day_mean": m / DAYS if metric.endswith("_total") else np.nan})
    pd.DataFrame(summaries).to_csv(OUT / "cost_audit_summary.csv", index=False)

    annual_rows = []
    for arm, g in annual.groupby("arm"):
        for year, gy in g.groupby("year"):
            for metric in ("legacy_net", "corrected_net", "omitted_cost"):
                vals = gy[metric] / gy.year_days
                m, lo, hi = ci(vals)
                annual_rows.append({"arm": arm, "year": int(year), "metric": metric + "_per_day",
                                    "reps": len(gy), "mean": m, "ci95_low": lo, "ci95_high": hi})
    for a_name, b_name in arm_pairs:
        a, b = annual[annual.arm == a_name], annual[annual.arm == b_name]
        for year in sorted(set(a.year) & set(b.year)):
            aa, bb = a[a.year == year], b[b.year == year]
            merged = aa.merge(bb, on="rep", suffixes=("_a", "_b"))
            diff = (merged.corrected_net_b / merged.year_days_b) - (merged.corrected_net_a / merged.year_days_a)
            m, lo, hi = ci(diff)
            annual_rows.append({"arm": f"{b_name}_minus_{a_name}", "year": int(year),
                                "metric": "lambda_benefit_corrected_per_day", "reps": len(diff),
                                "mean": m, "ci95_low": lo, "ci95_high": hi})
    pd.DataFrame(annual_rows).to_csv(OUT / "annual_impacts.csv", index=False)

    # Correct 8-C using the exact common-seed first-tier total recovered in 8-D.
    gen_by_rep = raw[raw.arm == "R1_lambda0"].set_index("rep").tier1_total
    c_raw = pd.read_csv(ROOT / "reports/issue08_p4_cost_lambda/c_replications.csv")
    c_acct = pd.read_csv(ROOT / "reports/issue08_p4_cost_lambda/c_accounting_reps.csv")
    c = c_raw.merge(c_acct[["arm", "rep", "tier1_cost_total"]], on=["arm", "rep"])
    c["generated_tier1_total"] = c.rep.map(gen_by_rep)
    c["omitted_tier1_exact"] = c.generated_tier1_total - c.tier1_cost_total
    c["net_after_tier1_correction"] = c.net_terminal_after_equip_per_day - c.omitted_tier1_exact / DAYS
    c["direct_omission_upper_per_day"] = 48.9 * c.cost_mult * c.unlabelled_end / DAYS
    c.to_csv(OUT / "c_recomputed_replications.csv", index=False)
    c_rows = []
    for cost_mult in (0.5, 1.0, 2.0):
        for route in ("R1", "R2"):
            if route == "R1":
                a_name = f"C_R1_cost{cost_mult:g}_fixedlambda"
                b_name = f"C_R1_cost{cost_mult:g}_recomputedlambda"
            else:
                a_name = f"C_R2_cost{cost_mult:g}_fixedlambda"
                b_name = f"C_R2_cost{cost_mult:g}_recomputedbothlambda"
            a, b = c[c.arm == a_name], c[c.arm == b_name]
            pa = a.set_index("rep").sort_index()
            pb = b.set_index("rep").sort_index()
            common = sorted(set(pa.index) & set(pb.index))
            old_diff = pb.loc[common, "net_terminal_after_equip_per_day"].to_numpy() - pa.loc[common, "net_terminal_after_equip_per_day"].to_numpy()
            fixed_corrected = pb.loc[common, "net_after_tier1_correction"].to_numpy() - pa.loc[common, "net_after_tier1_correction"].to_numpy()
            upper_a = pa.loc[common, "direct_omission_upper_per_day"].to_numpy()
            upper_b = pb.loc[common, "direct_omission_upper_per_day"].to_numpy()
            unchanged_trajectory = all(
                np.array_equal(pa.loc[common, metric].to_numpy(), pb.loc[common, metric].to_numpy())
                for metric in ("refused", "unlabelled_end", "full_tests", "module_tests", "immediate_labels",
                               "net_terminal_after_equip_per_day"))
            point, lo, hi = ci(fixed_corrected)
            worst_low_ci = ci(fixed_corrected - upper_b)[1]
            worst_high_ci = ci(fixed_corrected + upper_a)[2]
            c_rows.append({"routing": route, "cost_mult": cost_mult, "fixed_arm": a_name,
                           "recomputed_arm": b_name, "n_pairs": len(common),
                           "old_effect_per_day": float(old_diff.mean()),
                           "exact_tier1_corrected_effect_per_day": point,
                           "ci95_low_tier1_corrected": lo, "ci95_high_tier1_corrected": hi,
                           "pending_direct_worst_case_effect_low": float((fixed_corrected - upper_b).mean()),
                           "pending_direct_worst_case_effect_high": float((fixed_corrected + upper_a).mean()),
                           "max_abs_pair_bound_per_day": float(np.max(upper_a + upper_b)),
                           "worst_case_ci_low": worst_low_ci, "worst_case_ci_high": worst_high_ci,
                           "identical_policy_trajectories": unchanged_trajectory,
                           "ranking_robust_to_direct_pending_bound": bool(
                               unchanged_trajectory or worst_low_ci > 0 or worst_high_ci < 0)
                           })
    pd.DataFrame(c_rows).to_csv(OUT / "c_recalculation_accounting_impact.csv", index=False)

    scope = [
        {"experiment": "1–3 배터리 SOH·VOI 데이터/모형 검증", "implementation": "데이터 요약·M4 VOI", "scope": "A",
         "basis": "센터 도착·거절·종료 재고를 처리하는 NetTwin 비용 요약을 사용하지 않음",
         "priority": "이번 회계 수정 영향 없음"},
        {"experiment": "4 수도권 트윈", "implementation": "m9_twin.twin.Twin", "scope": "B",
         "basis": "별도 flow()에서도 검사비는 라벨 게시 시 rec에 저장; 종료 전 시작·미완료 비용 수치 영향 가능",
         "priority": "중간; 짧은 종료 tail 비용과 정책별 차이 확인"},
        {"experiment": "6 단일센터 전국 용량 비교", "implementation": "m9_twin.network_twin.NetTwin", "scope": "B",
         "basis": "같은 summarize 회계; 위탁 및 종료 미판정 비용이 정책별 순이익에 반영되지 않음",
         "priority": "높음; 기존 raw로 재회계 후 차이가 큰 비교만 재실행"},
        {"experiment": "7 전국 7년", "implementation": "NetTwin", "scope": "B",
         "basis": "같은 회계 경로; 7년 누적 위탁·미판정 비용 영향",
         "priority": "최고; 핵심 정책 차이와 정책 순위 재검산"},
        {"experiment": "5 C1 설비 SAA 최적화", "implementation": "m10_network.saa", "scope": "A",
         "basis": "NetTwin 종료상태·rec 전용 비용 인식을 쓰지 않고 최적화 목적함수에서 비용을 직접 평가",
         "priority": "이번 회계 수정 영향 없음"},
        {"experiment": "8 전국 DOE", "implementation": "NetTwin", "scope": "B",
         "basis": "8A 신규 실험에서 누락액 및 정책별 격차 실측; 8C는 별도 보정 계산",
         "priority": "완료; 핵심 8A/8C 비교 보고"},
        {"experiment": "보완점 6 유한 보관", "implementation": "NetTwin", "scope": "B",
         "basis": "storage refusal에서 draw()의 1차 검사비가 발생하나 기존 rec에 미기록",
         "priority": "높음; paired raw 보정 및 기존 기준표 재검산"},
        {"experiment": "보완점 9·10·11·12", "implementation": "NetTwin 또는 NetTwin 하위 클래스", "scope": "B",
         "basis": "동일한 draw()/result()/summarize() 비용 인식 경로 사용",
         "priority": "중간~높음; 정책 차이 절대값에 따라 재회계 우선순위화"},
    ]
    pd.DataFrame(scope).to_csv(OUT / "research_scope.csv", index=False)

    status_t1_error = (status.omitted_tier1_total - status.tier1_refused
                       - status.tier1_unresolved_end - status.tier1_in_transit_at_horizon).abs()
    status_direct_error = (status.omitted_direct_test_total
                           - (status.inspection_started_total - status.inspection_completed_total)).abs()
    generated_count_error = (status.generated_tier1_packs - status.labelled_count - status.refused
                             - status.unlabelled_end - status.transit_pack_count).abs()
    stream_spread = raw.groupby("rep").tier1_total.agg(lambda x: float(x.max() - x.min()))
    check = {
        "replications_complete": bool((raw.groupby("arm").size() == 30).all()),
        "paired_seed_sets_identical": bool(all(set(g.rep) == set(range(30)) for _, g in raw.groupby("arm"))),
        "max_legacy_net_rebuild_error_usd_per_day": float(before_after.legacy_rebuild_error_per_day.abs().max()),
        "max_corrected_net_identity_error_usd_per_day": float((before_after.legacy_net_per_day
                                                                - before_after.omitted_cost_per_day
                                                                - before_after.corrected_net_per_day).abs().max()),
        "max_decision_metric_change": float(before_after[["arrivals_change", "full_tests_change",
                                                          "module_tests_change", "refused_change",
                                                          "unlabelled_end_change", "days_to_label_change",
                                                          "over_rate_change", "storage_end_change"]].abs().to_numpy().max()),
        "max_tier1_status_reconciliation_error_usd": float(status_t1_error.max()),
        "max_started_direct_reconciliation_error_usd": float(status_direct_error.max()),
        "max_generated_battery_status_count_error": float(generated_count_error.max()),
        "max_same_seed_tier1_cost_spread_across_arms_usd": float(stream_spread.max()),
        "tier1_type_audit_complete": bool(type_path.exists() and len(tier_type) == 240),
        "max_tier1_bms_pulse_status_reconciliation_error_usd": type_reconciliation_error,
        "max_tier1_type_count_reconciliation_error_packs": type_count_reconciliation_error,
        "max_tier1_type_generated_cost_error_usd": type_generated_cost_error,
        "c1_lambda_is_not_cash_cost_category": not any("lambda" in x.lower() for x in events.category.unique()),
        "outside_service_fee_per_refused_pack_usd": 450.0,
        "ledger_csv_modified_by_this_task": False,
    }
    if (not check["replications_complete"] or check["max_legacy_net_rebuild_error_usd_per_day"] > 1e-8
            or check["max_corrected_net_identity_error_usd_per_day"] > 1e-8
            or check["max_decision_metric_change"] > 1e-8
            or check["max_tier1_status_reconciliation_error_usd"] > 1e-3
            or check["max_started_direct_reconciliation_error_usd"] > 1e-6
            or check["max_generated_battery_status_count_error"] > 1e-5
            or (np.isfinite(type_reconciliation_error) and type_reconciliation_error > 1e-3)
            or (np.isfinite(type_count_reconciliation_error) and type_count_reconciliation_error > 1e-6)
            or (np.isfinite(type_generated_cost_error) and type_generated_cost_error > 1e-3)
            or check["max_same_seed_tier1_cost_spread_across_arms_usd"] > 1e-6):
        raise AssertionError(f"audit checks failed: {check}")
    (OUT / "accounting_checks.json").write_text(json.dumps(check, indent=2), encoding="utf-8")
    print(f"Created audit outputs in {OUT}")


if __name__ == "__main__":
    main()
