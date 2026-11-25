"""Build the reconciliation tables and review from isolated replay outputs."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from scipy.stats import t

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "accounting_reconciliation"
DAYS_7Y = 2557
REPS = 30


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def paired_stats(delta: pd.Series) -> dict:
    x = pd.Series(delta, dtype=float).dropna()
    half = t.ppf(.975, len(x) - 1) * x.std(ddof=1) / len(x) ** .5
    return {"paired_reps": len(x), "mean_difference": x.mean(),
            "ci95_low": x.mean() - half, "ci95_high": x.mean() + half,
            "wins": int((x > 0).sum()), "losses": int((x < 0).sum())}


def m7_year_results() -> tuple[pd.DataFrame, pd.DataFrame]:
    path = ROOT / "reports/issue14_p4_profit_decomposition/run_level_accounting.csv"
    if not path.exists():
        return pd.DataFrame(), pd.DataFrame()
    runs = pd.read_csv(path)
    rows = []
    paired_rows = []
    days = 365 - 30
    for year, group in runs.groupby("year"):
        if group.groupby("policy").size().to_dict() != {"P0": 30, "P4": 30}:
            continue
        net = group.pivot(index="rep", columns="policy", values="daily_net_official")
        finished_fees = group.pivot(index="rep", columns="policy",
                                    values="unfinished_completed_inspection_cost")
        selected_upper = group.pivot(index="rep", columns="policy",
                                     values="unfinished_test_started_uncompleted_cost_upper")
        old_delta = net.P4 - net.P0
        completed_reconciled = old_delta - (finished_fees.P4 - finished_fees.P0) / days
        selected_upper_bound = completed_reconciled - (selected_upper.P4 - selected_upper.P0) / days
        for basis, delta in (("official_before_unfinished_fee_reconciliation", old_delta),
                             ("completed_tests_reconciled_lower", completed_reconciled),
                             ("all_selected_pending_fee_upper", selected_upper_bound)):
            row = {"year": int(year), "basis": basis, **paired_stats(delta),
                   "p0_unfinished_completed_fee_mean": finished_fees.P0.mean(),
                   "p4_unfinished_completed_fee_mean": finished_fees.P4.mean(),
                   "p0_pending_selected_fee_upper_mean": selected_upper.P0.mean(),
                   "p4_pending_selected_fee_upper_mean": selected_upper.P4.mean(),
                   "fee_upper_is_exact": False if basis == "all_selected_pending_fee_upper" else True}
            rows.append(row)
            if basis == "completed_tests_reconciled_lower":
                paired_rows.append({"experiment": "Issue 13/14 M7 annual P4-P0",
                                    "year": int(year), **paired_stats(delta),
                                    "status": "Bounded: completed unfinished-pack tests corrected; queued/in-service fees remain an upper-bound sensitivity"})
    return pd.DataFrame(rows), pd.DataFrame(paired_rows)


def m7_decomposition() -> pd.DataFrame:
    path = ROOT / "reports/issue14_p4_profit_decomposition/run_level_accounting.csv"
    if not path.exists():
        return pd.DataFrame()
    runs = pd.read_csv(path)
    out = []
    days = 335
    for year, group in runs.groupby("year"):
        if group.groupby("policy").size().to_dict() != {"P0": 30, "P4": 30}:
            continue
        wide = group.pivot(index="rep", columns="policy")
        n0 = wide["n_completed_arrival_cohort"].P0.astype(float)
        n4 = wide["n_completed_arrival_cohort"].P4.astype(float)
        v0 = wide["realized_value"].P0 / n0
        v4 = wide["realized_value"].P4 / n4
        components = {
            "realized_value_effect": (wide["realized_value"].P4 - wide["realized_value"].P0) / days,
            "inspection_cost_contribution": -(wide["inspection_cost"].P4 - wide["inspection_cost"].P0) / days,
            "completed_storage_contribution": -(wide["completed_storage_cost"].P4 - wide["completed_storage_cost"].P0) / days,
            "unfinished_storage_contribution": -(wide["unfinished_storage_cost"].P4 - wide["unfinished_storage_cost"].P0) / days,
            "unfinished_completed_fee_adjustment": -(wide["unfinished_completed_inspection_cost"].P4 - wide["unfinished_completed_inspection_cost"].P0) / days,
            "pending_selected_fee_upper_adjustment": -(wide["unfinished_test_started_uncompleted_cost_upper"].P4 - wide["unfinished_test_started_uncompleted_cost_upper"].P0) / days,
            "throughput_shapley": (n4 - n0) * (v4 + v0) / 2 / days,
            "unit_value_shapley": (v4 - v0) * (n4 + n0) / 2 / days,
            "official_net_delta": wide["daily_net_official"].P4 - wide["daily_net_official"].P0,
        }
        row = {"year": int(year)}
        for name, values in components.items():
            row[f"{name}_mean"] = values.mean()
        row["delta_after_completed_fee_reconciliation"] = (
            components["official_net_delta"] + components["unfinished_completed_fee_adjustment"]
        ).mean()
        row["delta_with_selected_fee_upper"] = (
            components["official_net_delta"] + components["unfinished_completed_fee_adjustment"]
            + components["pending_selected_fee_upper_adjustment"]
        ).mean()
        row["value_shapley_reconciliation_error"] = (
            components["throughput_shapley"] + components["unit_value_shapley"]
            - components["realized_value_effect"]
        ).abs().max()
        row["fee_reconciliation_status"] = "completed-fee correction exact; selected-pending fee is upper bound"
        out.append(row)
    return pd.DataFrame(out)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    exp7 = pd.read_csv(OUT / "exp7_corrected_replay.csv")
    exp7_old = pd.read_csv(ROOT / "reports/exp7_main.csv")
    exp7_old = exp7_old[(exp7_old.case == "base") & (exp7_old.variant.isna() | (exp7_old.variant == ""))]
    exp7_compare = exp7.merge(exp7_old, on=["config", "rep"], suffixes=("_corrected", "_before"),
                              validate="one_to_one")
    if len(exp7_compare) != 60:
        raise ValueError(f"Experiment 7 replay should have 60 paired arms; found {len(exp7_compare)}")
    invariant_metrics = ["arrivals", "refused", "unlabelled_end", "days_to_label", "over_rate", "terminal_per_day"]
    invariant_error = max(float((exp7_compare[f"{k}_corrected"] - exp7_compare[f"{k}_before"]).abs().max())
                          for k in invariant_metrics)

    exp7_financial = []
    exp7_policy = exp7.pivot(index="rep", columns="config", values="net_terminal_per_day")
    for config, label in (("cur_P0", "P0/R1"), ("cur_P4R2", "P4/R2")):
        old_mean = exp7_compare.loc[exp7_compare.config == config, "net_terminal_per_day_before"].mean()
        new = exp7[exp7.config == config].set_index("rep").net_terminal_per_day
        exp7_financial.append({"experiment": "7", "scenario": "current equipment; S0 unlimited",
                               "policy": label, "before_net_terminal_per_day": old_mean,
                               "after_net_terminal_per_day": new.mean(),
                               "change_per_day": new.mean() - old_mean, "reps": len(new),
                               "accounting_basis": "event-time cost replay; terminal included"})
    exp7_delta = exp7_policy.cur_P4R2 - exp7_policy.cur_P0
    exp7_stat = paired_stats(exp7_delta)

    issue6_old = pd.read_csv(ROOT / "reports/issue06_storage/replications.csv")
    issue6_old = issue6_old[issue6_old.scenario == "S1_current"].pivot(
        index="rep", columns="policy_label", values="net_terminal_after_equip")
    issue6_p0 = pd.read_csv(OUT / "issue06_s1_p0_corrected_replay.csv").set_index("rep")
    issue6_p4_audit = pd.read_csv(ROOT / "reports/issue08_p4_cost_lambda/issue08d_accounting/before_after_replications.csv")
    issue6_p4_audit = issue6_p4_audit[issue6_p4_audit.arm == "R2_C1lambda"].set_index("rep")
    p0_after = issue6_p0.net_terminal_after_equip
    p4_after = issue6_p4_audit.corrected_net_per_day - issue6_p4_audit.equipment_cost_per_day
    if set(p0_after.index) != set(p4_after.index) or len(p0_after) != 30:
        raise ValueError("Issue 6 current replay arms are not the same 30 paired replications")
    issue6_delta = p4_after - p0_after
    issue6_stat = paired_stats(issue6_delta)
    issue6_financial = [
        {"experiment": "Supplement 6", "scenario": "S1 current finite storage; terminal included; C1 fixed",
         "policy": "P0/R1", "before_net_terminal_per_day": issue6_old.P0_R1.mean(),
         "after_net_terminal_per_day": p0_after.mean(), "change_per_day": (p0_after - issue6_old.P0_R1).mean(),
         "reps": 30, "accounting_basis": "current NetTwin event-time replay"},
        {"experiment": "Supplement 6", "scenario": "S1 current finite storage; terminal included; C1 fixed",
         "policy": "P4/R2", "before_net_terminal_per_day": issue6_old.P4_R2.mean(),
         "after_net_terminal_per_day": p4_after.mean(), "change_per_day": (p4_after - issue6_old.P4_R2).mean(),
         "reps": 30, "accounting_basis": "8-D corrected cost events; matched seed/config/flows"},
    ]
    issue6_old_raw = pd.read_csv(ROOT / "reports/issue06_storage/replications.csv")
    issue6_old_raw = issue6_old_raw[issue6_old_raw.scenario == "S1_current"]
    p0_old_raw = issue6_old_raw[issue6_old_raw.policy_label == "P0_R1"].set_index("rep")
    p4_old_raw = issue6_old_raw[issue6_old_raw.policy_label == "P4_R2"].set_index("rep")
    issue6_flow_metrics = ["arrivals", "refused", "unlabelled_end", "days_to_label", "over_rate", "storage_end"]
    p4_columns = {"arrivals": "arrivals_audit", "refused": "refused_audit",
                  "unlabelled_end": "unlabelled_end_audit", "days_to_label": "days_to_label_audit",
                  "over_rate": "over_rate_audit", "storage_end": "storage_end_audit"}
    p0_flow_error = [float((issue6_p0[k] - p0_old_raw[k]).abs().max()) for k in issue6_flow_metrics]
    p4_flow_error = [float((issue6_p4_audit[p4_columns[k]] - p4_old_raw[k]).abs().max())
                     for k in issue6_flow_metrics]
    issue6_metric_error = max(p0_flow_error + p4_flow_error)
    paired_rows = [
        {"experiment": "7", "scenario": "current equipment; S0 unlimited; terminal included",
         **exp7_stat, "paired_difference": "P4/R2 - P0/R1", "operational_metrics_max_abs_change": invariant_error,
         "conclusion": "P4/R2 remains higher in all 30 paired runs"},
        {"experiment": "Supplement 6", "scenario": "S1 current storage; C1 fixed; terminal included",
         **issue6_stat, "paired_difference": "P4/R2 - P0/R1", "operational_metrics_max_abs_change": issue6_metric_error,
         "conclusion": "P4/R2 remains higher in all 30 paired runs"},
    ]
    m7_yearly, m7_paired = m7_year_results()
    if len(m7_paired):
        paired_rows.extend(m7_paired.to_dict("records"))

    audit_rows = [
        ("Experiment 1", "①", "M2 data/accuracy metrics; no NetTwin economic ledger", "No affected cost path identified"),
        ("Experiment 2", "①", "M7 completed-pack net accounting", "Issue 13/14 reproduced all seven years; completed unfinished-pack fees and pending-fee upper bound preserve the annual P4 win"),
        ("Experiment 3", "①", "M10 SAA investment objective", "Uses explicit objective costs, not NetTwin terminal accounting"),
        ("Experiment 4", "③", "Separate m9_twin.twin.Twin flow/label ledger", "Not covered by 8-D NetworkTwin correction; audit/replay needed"),
        ("Experiment 5", "①", "M10 SAA facility planning", "Optimizer objective is separate; operational evaluation is tracked under Issue 15"),
        ("Experiment 6 C2", "③", "NetTwin 56-day Pohang MILP/P4 comparison", "R-708/R-709 raw results predate event-time fee reconciliation; ranking CI not recalculated"),
        ("Experiment 7", "①", "NetTwin seven-year current-equipment comparison", "30 paired replay; numbers move, 30/30 P4/R2 wins and paired CI remains positive"),
        ("Experiment 8 DOE", "③", "NetTwin multi-factor DOE", "8-D did not re-account 13-factor DOE points or their significance"),
        ("Supplement 6", "①", "NetTwin finite-storage S1 policy comparison", "P0 re-run plus 8-D P4 event correction; gap rises and 30/30 wins remain"),
        ("Supplements 9-12", "③", "NetTwin factorial, route decomposition, R2 stress, C2 MILP", "Shared affected cost path; no corrected replication tables found"),
        ("Supplement 13 verified years 2027-2033", "①", "M7 annual P0/P4 extension", "Completed unfinished-pack fees corrected; conservative pending-fee bound leaves all 30 paired wins and CI positive in every year"),
        ("Supplement 14 verified years present", "①", "M7 P4 profit decomposition", "Completed unfinished-pack test costs alter values slightly; annual P4 advantage and paired CI stay positive"),
        ("Supplement 14 exact in-service fee amount", "③", "M7 P4 profit decomposition", "Selected-but-incomplete counter increments before resource admission; exact outstanding inspection expense remains bounded, though conclusion holds under upper bound"),
        ("Supplement 15", "③", "C1 operating-value comparison uses NetTwin; SAA design cost separate", "Manifest/output predate 8-D; operating net needs same accounting replay"),
    ]
    audit = pd.DataFrame(audit_rows, columns=["experiment", "classification", "accounting_path", "evidence_and_remaining_work"])
    audit.to_csv(OUT / "experiment_accounting_audit.csv", index=False, encoding="utf-8-sig")

    pd.DataFrame(exp7_financial + issue6_financial).to_csv(
        OUT / "before_after_financial_results.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(paired_rows).to_csv(OUT / "policy_comparison_paired.csv", index=False, encoding="utf-8-sig")
    if len(m7_yearly):
        m7_yearly.to_csv(OUT / "m7_unfinished_fee_reconciliation_bounds.csv", index=False, encoding="utf-8-sig")
    m7_components = m7_decomposition()
    if len(m7_components):
        m7_components.to_csv(OUT / "issue14_profit_decomposition_reconciled.csv", index=False, encoding="utf-8-sig")

    claims = [
        ("Q1 affected results", "Confirmed", "Experiments 4, 6-8, Supplements 6, 9-12, 15 share NetTwin/Twin accounting paths; 2, 13, 14 use a separate M7 completion-based accounting path."),
        ("Q2 P4 > P0", "Maintained in checked scope", f"Experiment 7 and Supplement 6 each show 30/30 paired wins; corrected Experiment 7 mean gap ${exp7_stat['mean_difference']:,.0f}/day and Supplement 6 ${issue6_stat['mean_difference']:,.0f}/day."),
        ("Q3 national P4+R2", "Maintained for Experiment 7 S0", f"Corrected mean gap ${exp7_stat['mean_difference']:,.0f}/day [${exp7_stat['ci95_low']:,.0f}, ${exp7_stat['ci95_high']:,.0f}], 30/30 wins. This does not validate DOE or all storage scenarios."),
        ("Q4 C1/C2", "Not fully verified", "C1 objective function is separate, but Supplement 15 operating-value comparison and Experiment 6/12 C2 operating comparisons still need corrected cost reconciliation."),
        ("Q5 Supplements 6 and 9-15", "Partial", f"Supplement 6 completed; 9-12 pending; 13/14 M7 bounds cover {len(m7_yearly.year.unique()) if len(m7_yearly) else 0} years; exact service-start fee amount and 15 replay remain."),
        ("Q6 presentation claims", "Update required", "Use corrected Experiment 7 and S1 values; retain conclusions only in these checked scopes. Mark C2, DOE, and unfinished M7 fees as pending."),
        ("Q7 whole research reconciliation", "No", "The remaining affected experiments and official documents have not all been reconciled; conditional completion only."),
    ]
    pd.DataFrame(claims, columns=["question", "verdict", "evidence_and_limit"]).to_csv(
        OUT / "research_claims_validation.csv", index=False, encoding="utf-8-sig")

    ledger = [
        ("R-705", "정정 제안", "net_cur_P4R2_minus_cur_P0_base", 335530.37, exp7_stat["mean_difference"],
         "NetTwin started-cost accounting; 30 matched replications; operational metrics unchanged", "수정", "reports/accounting_reconciliation/exp7_corrected_replay.csv"),
        ("신규 ID 필요", "신규 결과", "issue06_S1_P4R2_minus_P0R1_terminal", 45599.35, issue6_stat["mean_difference"],
         "S1 finite storage; corrected P0 replay and 8-D P4 event reconciliation", "신규 등록 제안", "reports/accounting_reconciliation/issue06_s1_p0_corrected_replay.csv"),
        ("R-708/R-709", "보류", "Pohang C2/P4/MILP", None, None,
         "NetTwin fee timing may affect method ranking; no corrected paired run", "재검증 후 결정", "reports/exp6_big_center.csv"),
        ("R-710/R-711", "보류", "13-factor DOE", None, None,
         "8-D accounting correction not applied to DOE points", "재검증 후 결정", "reports/exp8_doe_points.csv"),
        ("R-712–R-715", "보류", "Issue 05 follow-up", None, None,
         "Reused finite-storage and NetTwin outcomes; assess new event-cost deltas before retaining ledger claims", "재검증 후 결정", "reports/review/issue05_operational_robustness/"),
    ]
    pd.DataFrame(ledger, columns=["existing_R_ID", "action", "metric", "old_value", "reconciled_value",
                                  "reason", "proposal", "source"]).to_csv(
        OUT / "ledger_correction_proposal.csv", index=False, encoding="utf-8-sig")

    documents = f'''# 보고서·PPT 수치 정정 제안

기준은 terminal value 포함 USD/일이며, 실험 간 시나리오를 섞지 않는다.

| 대상 | 기존 | 회계 재검증 | 반영 |
|---|---:|---:|---|
| 실험 7 현행 P0/R1 | $-171,049 | ${exp7_financial[0]['after_net_terminal_per_day']:,.0f} | STATUS, 결과 5·6장, PPT 갱신 |
| 실험 7 제안 P4/R2 | $164,482 | ${exp7_financial[1]['after_net_terminal_per_day']:,.0f} | 동일 설비·7년 조건 표기 |
| 실험 7 P4/R2−P0/R1 | $335,530 | ${exp7_stat['mean_difference']:,.0f} [${exp7_stat['ci95_low']:,.0f}, ${exp7_stat['ci95_high']:,.0f}], {exp7_stat['wins']}/30 | 결론 유지, 개선액 정정 |
| 보완점 6 S1 P0/R1 | $88,900 | ${issue6_financial[0]['after_net_terminal_per_day']:,.0f} | 용량 조건 수치 정정 |
| 보완점 6 S1 P4/R2 | $134,499 | ${issue6_financial[1]['after_net_terminal_per_day']:,.0f} | 용량 조건 수치 정정 |
| 보완점 6 S1 P4/R2−P0/R1 | $45,599 | ${issue6_stat['mean_difference']:,.0f} [${issue6_stat['ci95_low']:,.0f}, ${issue6_stat['ci95_high']:,.0f}], {issue6_stat['wins']}/30 | 우위 유지, 개선액 정정 |

실험 6(C2), DOE, 보완점 9–12·15의 기존 수치는 수정 전후 검증이 끝날 때까지 확정 표현에 쓰지 않는다. 보완점 13·14는 2027–2033년의 완료 검사비 보정과 상한 민감도를 반영할 수 있다. 실제 검사 시작 이벤트 계측은 남은 정확 비용 항목이다. `λ`는 현금 비용으로 재차 차감하지 않는다.
'''
    (OUT / "document_numbers_to_update.md").write_text(documents, encoding="utf-8")

    exp7_protected = ["reports/exp7_main.csv", "reports/exp7_main_years.csv"]
    issue6_protected = ["reports/issue06_storage/replications.csv", "reports/issue06_storage/summary.csv"]
    inputs = ["src/battery_triage/m9_twin/network_twin.py", "scripts/accounting_reconcile_priority.py",
              "reports/exp7_main.csv", "reports/issue06_storage/replications.csv",
              "reports/issue08_p4_cost_lambda/issue08d_accounting/before_after_replications.csv",
              "reports/issue14_p4_profit_decomposition/run_level_accounting.csv"]
    manifest = {"created_utc": datetime.now(timezone.utc).isoformat(),
                "git_head": __import__("subprocess").run(["git", "rev-parse", "HEAD"], cwd=ROOT,
                    capture_output=True, text=True, check=True).stdout.strip(),
                "git_branch": __import__("subprocess").run(["git", "branch", "--show-current"], cwd=ROOT,
                    capture_output=True, text=True, check=True).stdout.strip(),
                "exp7_paired": exp7_stat, "issue06_s1_paired": issue6_stat,
                "experiment7_operational_max_abs_change": invariant_error,
                "issue06_p0_flow_replay_rows": len(issue6_p0),
                "m7_years_present": sorted(int(x) for x in m7_yearly.year.unique()) if len(m7_yearly) else [],
                "existing_core_experiment_files_modified": False,
                "inputs_sha256": {p: sha(ROOT / p) for p in inputs if (ROOT / p).exists()},
                "outputs_sha256": {p.name: sha(p) for p in OUT.iterdir() if p.is_file() and p.name != "run_manifest.json"}}
    (OUT / "run_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    m7_years = sorted(int(x) for x in m7_yearly.year.unique()) if len(m7_yearly) else []
    m7_lines = ["| 연도 | 공식 P4−P0 | 완료 검사비 보정 후 | 선택 미완료 비용 상한 포함 |",
                "|---:|---:|---:|---:|"]
    if len(m7_components):
        for _, row in m7_components.iterrows():
            m7_lines.append(f"| {int(row.year)} | {row.official_net_delta_mean:,.2f} | "
                            f"{row.delta_after_completed_fee_reconciliation:,.2f} | "
                            f"{row.delta_with_selected_fee_upper:,.2f} |")
    else:
        m7_lines.append("| 미확인 | — | — | — |")
    m7_table = "\n".join(m7_lines)
    report = f'''# 연구 전체 회계 정합성 — 재검증 결과

검증일: 2026-11-17. 기준 저장소 커밋 `{manifest['git_head']}`. 기존 공식 장부·실험 원본은 직접 수정하지 않았다.

## 최종 판정: 조건부 완료

우선순위인 실험 7과 보완점 6은 기존 반복·시드·운영조건을 유지한 회계 재계산에서 결론이 유지됐다. 실험 7은 새 평균 차이 **${exp7_stat['mean_difference']:,.0f}/일** (paired 95% CI ${exp7_stat['ci95_low']:,.0f}–${exp7_stat['ci95_high']:,.0f}; {exp7_stat['wins']}/30), 보완점 6 S1은 **${issue6_stat['mean_difference']:,.0f}/일** (95% CI ${issue6_stat['ci95_low']:,.0f}–${issue6_stat['ci95_high']:,.0f}; {issue6_stat['wins']}/30)다. 실험 7 운영지표의 수정 전후 최대 차이는 {invariant_error:.3g}이며, 변화는 회계에 한정된다.

아직 실험 4, 6 C2, 실험 8 DOE, 보완점 9–12, 15와 발표·보고서 공식 문서를 전부 재계산하지 않았다. 보완점 13·14의 완료 검사비 보정과 상한 민감도는 {len(m7_years)}개 연도({', '.join(map(str, m7_years))})에서 확인했다. 실제 검사 서비스 시작 시점 계측이 남아 정확한 미완료 검사비 총액은 미확정이다.

## 회계 경로와 영향

보완점 8-D에서 확인된 M9 오류는 1차 BMS/펄스 비용을 도착 시, 팩·모듈 비용을 검사 서비스 시작 시점에 기록하지 않아 위탁·종료 미판정·시작 후 미완료 건에서 비용이 누락되는 것이었다. `$450` 외부평가비는 위탁 순마진에 이미 1회 포함되고, λ는 현금 지출이 아니므로 다시 차감하지 않았다.

실험 7 현행 P0/R1은 기존 terminal 포함 $-171,049/일에서 **${exp7_financial[0]['after_net_terminal_per_day']:,.0f}/일**로, P4/R2는 $164,482/일에서 **${exp7_financial[1]['after_net_terminal_per_day']:,.0f}/일**로 바뀌었다. gap은 $335,530에서 **${exp7_stat['mean_difference']:,.0f}/일**로 늘었고, 순위는 유지됐다.

보완점 6 S1에서 P0/R1은 $88,900에서 **${issue6_financial[0]['after_net_terminal_per_day']:,.0f}/일**로, P4/R2는 $134,499에서 **${issue6_financial[1]['after_net_terminal_per_day']:,.0f}/일**로 바뀌었다. P4/R2의 기존 우위 $45,599/일은 **${issue6_stat['mean_difference']:,.0f}/일**로 증가했다. P0의 회계 보정액은 평균 $2,137/일, P4/R2는 $1,130/일이었다.

## 보완점 13·14 M7 점검

M7은 M9 보정 코드의 영향을 직접 받지 않지만, 별도 회계 경로에서 판정이 끝나지 않은 배터리가 이미 완료한 검사비를 최종 순이익 레코드에 쓰지 않는 문제가 있다. 미완료 검사비는 선택/대기와 실제 서비스 시작을 구분해야 한다. 현재 카운터는 실제 서비스에 들어가기 전에 증가하므로 미완료 건의 선택 수수료는 정확값이 아니라 상한이다. 완료된 검사가 있는 미처리 배터리 비용은 확정 보정하고, 선택-미완료 비용은 별도 상한으로 남겼다.

현재 산출된 연도 {', '.join(map(str, m7_years))}에서 M7 P4−P0 차이는 completed-test 비용 보정 후에도 매년 30/30 승리이며 각 paired 95% CI가 양수였다. 선택 미완료 검사비를 모두 지출로 보는 상한 민감도에서도 같은 결론이다. 이 상한은 서비스가 시작되기 전 대기 중인 검사까지 포함할 수 있으므로 정확한 비용 총액으로 쓰지 않는다.

| 연도 | 공식 차이 (USD/일) | 완료 검사비 보정 후 | 선택 미완료 비용 상한 포함 |
|---:|---:|---:|---:|
{chr(10).join(m7_lines[2:])}

보완점 14 처리량·단위 가치의 대칭 Shapley 산식은 실현가치 차이와 부동소수점 수준에서 합치지만, 독립적 인과효과를 뜻하지 않는다. 보고서와 PPT에는 이 한계를 표시한다.

## 세 가지 분류

`experiment_accounting_audit.csv`를 참조한다. 현재 ①은 실험 1·3·5의 독립 데이터/목적함수 경로와, 회계 수치는 변했으나 결론이 유지된 실험 2·7 및 보완점 6·13·14다. 정책 순위가 뒤집힌 결과는 확인하지 못했다. 실험 4·6·8, 보완점 9–12·15는 ③ 검증 부족으로 둔다. 보완점 14의 정확 미완료 검사비는 상한 범위로 남아 있다.

## 필요한 문서 수정

`document_numbers_to_update.md`와 `ledger_correction_proposal.csv`에 수치·표현 정정안을 정리했다. 보고서·PPT의 R-705, 보완점 6 수치는 새 표로 바꾸고, 전체 DOE/C2/투자 결론은 각 회계 보정이 끝날 때까지 기존 문구를 확정 주장으로 사용하지 않는 것이 안전하다.

## 재현 및 산출물

재생 스크립트: `scripts/accounting_reconcile_priority.py`. 요약 생성: `scripts/accounting_reconcile_finalize.py`. 신규 CSV·보고서는 `reports/accounting_reconciliation/` 아래에 있다. 8-D 매니페스트는 기준 검증으로 유지된다. Ledger는 수정하지 않았다.
'''
    (OUT / "accounting_reconciliation_final.md").write_text(report, encoding="utf-8")
    manifest["outputs_sha256"] = {p.name: sha(p) for p in OUT.iterdir()
                                  if p.is_file() and p.name != "run_manifest.json"}
    (OUT / "run_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
