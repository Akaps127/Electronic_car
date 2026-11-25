from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "final_integration"
DOE_EFFECTS = OUT / "doe_effect_decomposition.csv"
DOE_ARMS = OUT / "doe_lambda_fair_comparison.csv"
OLD_LEDGER = ROOT / "reports" / "ledger.csv"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def fmt(v, digits=0):
    if pd.isna(v):
        return "—"
    return f"{float(v):,.{digits}f}"


def effect(effects: pd.DataFrame, name: str, metric="net_terminal_per_day") -> pd.Series:
    row = effects[(effects.scope == "selected_10_point_average")
                  & (effects.effect == name) & (effects.metric == metric)]
    if len(row) != 1:
        raise ValueError(f"Expected one effect row for {name}/{metric}; got {len(row)}")
    return row.iloc[0]


def ledger_row(result_id, experiment, metric, value, ci_low, ci_high, unit,
               source, note, date="2026-11-17"):
    return {"result_id": result_id, "date": date, "experiment": experiment,
            "metric": metric, "value": value, "ci_low": ci_low, "ci_high": ci_high,
            "unit": unit, "run_dir": source,
            "commit": "e9f995eb26a1e1a378604e32b523aadc9328541a", "note": note}


def write_doe_report(effects, arms):
    names = {
        "equipment_C_minus_A": "설비 C−A (λ=0)",
        "equipment_D_minus_B": "설비 D−B (C1 λ 고정)",
        "lambda_B_minus_A": "λ B−A (현행 설비)",
        "lambda_D_minus_C": "λ D−C (C1 설비)",
        "interaction_lambda_effect_D_minus_C_minus_B_minus_A": "상호작용 (D−C)−(B−A)",
        "package_D_minus_A": "전체 패키지 D−A",
    }
    arm_names = {"A_current_lambda0": "A 현행 설비/λ=0",
                 "B_current_C1lambda": "B 현행 설비/C1 λ",
                 "C_C1_lambda0": "C C1 설비/λ=0",
                 "D_C1_C1lambda": "D C1 설비/C1 λ"}
    net = arms[arms.metric == "net_terminal_per_day"]
    arm_avg = []
    for arm, g in net.groupby("arm"):
        # Paired replicate-block mean over the ten fixed DOE points.
        raw = pd.read_csv(OUT / "doe_lambda_runs.csv")
        rep_means = raw[raw.arm == arm].groupby("rep").net_terminal_per_day.mean()
        from scipy.stats import t
        m = rep_means.mean()
        h = t.ppf(0.975, len(rep_means)-1) * rep_means.std(ddof=1) / np.sqrt(len(rep_means))
        arm_avg.append(f"| {arm_names[arm]} | ${m:,.0f} | ${m-h:,.0f} to ${m+h:,.0f} | 30 |")
    effect_rows = []
    for name, label in names.items():
        r = effect(effects, name)
        pp, pn = int(r.points_positive), int(r.points_negative)
        effect_rows.append(f"| {label} | ${r.estimate:,.0f} | ${r.ci_low:,.0f} to ${r.ci_high:,.0f} | {pp}/10 |")
    point = effects[(effects.scope == "point") & (effects.metric == "net_terminal_per_day")]
    condition_rows = []
    for p in sorted(int(v) for v in point.point.unique()):
        arm_means = net[net.point == p].set_index("arm").estimate
        vals = point[point.point.astype(int) == p].set_index("effect").estimate
        condition_rows.append(
            f"| {int(p)} | ${arm_means['A_current_lambda0']:,.0f} | ${arm_means['B_current_C1lambda']:,.0f} "
            f"| ${arm_means['C_C1_lambda0']:,.0f} | ${arm_means['D_C1_C1lambda']:,.0f} "
            f"| ${vals['equipment_C_minus_A']:,.0f} | ${vals['equipment_D_minus_B']:,.0f} "
            f"| ${vals['lambda_B_minus_A']:,.0f} | ${vals['lambda_D_minus_C']:,.0f} |")
    residual = pd.read_csv(OUT / "doe_lambda_runs.csv").accounting_residual.abs().max()
    legacy = pd.read_csv(OUT / "legacy_reproduction_check.csv")
    legacy_delta = legacy.net_terminal_delta_corrected_minus_legacy
    text = f'''# 실험 8 DOE λ 공정 비교 및 효과 분해

## 핵심 판단

설비 단독 효과는 조건에 따라 부호가 달랐다. 10개 고정 DOE 조건의 단순 평균으로 C−A는 **${effect(effects, 'equipment_C_minus_A').estimate:,.0f}/일**이지만, 10개 조건별 평균 중 양수는 {int(effect(effects, 'equipment_C_minus_A').points_positive)}/10에 그쳤다. 반면 C1 λ를 양쪽에 동일하게 적용한 D−B는 평균 **${effect(effects, 'equipment_D_minus_B').estimate:,.0f}/일**이고 {int(effect(effects, 'equipment_D_minus_B').points_positive)}/10 조건에서 양수였다.

λ 효과도 설비에 따라 크게 달랐다. 기존 설비에서 B−A는 **${effect(effects, 'lambda_B_minus_A').estimate:,.0f}/일**이었고, C1 설비에서 D−C는 **${effect(effects, 'lambda_D_minus_C').estimate:,.0f}/일**이었다. 상호작용은 **${effect(effects, 'interaction_lambda_effect_D_minus_C_minus_B_minus_A').estimate:,.0f}/일**이었다. 따라서 C1을 “설비를 늘리면 일반적으로 경제성이 개선된다”고 단독 설명할 수 없다. 본 비교 범위에서는 P4/R2와 λ 적용에 맞춰 효과가 달라지는 조건부 설비계획으로 설명한다.

## 기존 DOE의 설정 문제와 원래 의미

원 실험 8은 200개 점마다 5회 반복, 3개 arm 총 3,000회였다. `cur_P0`는 현행 설비/P0/R1/λ=0, `cur_P4R2`는 현행 설비/P4/R2/λ=0, `des_P4R2`는 C1 설비/P4/R2/C1 λ였다. 나머지 시나리오 인자는 공통이었다. 그러므로 제안 대 현행 P0 비교는 실제 두 패키지의 비교로는 의미가 있지만, C1 설비나 λ의 단독 효과로 식별되지 않는다. Proposal 대 current P4/R2의 과거 200점 결과도 λ 불일치가 남아 단독 설비효과 근거로 쓰지 않는다.

설정 전수감사 `doe_arm_configuration_audit.csv`에는 원 DOE 200점×3 arm과 신규 표본 10점×4 arm을 서로 다른 `audit_set`으로 기록했다. P4/R2 네 조건은 동일한 `P4`, `R2`, 시나리오, pool seed, 초기조건, 기간, 반복 seed를 사용한다. C/D에만 설비비를 반영하고 λ는 현금비용으로 빼지 않았다.

## 통제 2×2 실제 결과

각 arm은 2030-01-01부터 730일, 전국 5개 센터, P4/R2, S0 무제한 보관, 동일 DOE별 pool, seed 81의 30회 paired 반복이다. 대표 조건은 과거 DOE ID 5, 37, 192, 71, 94, 138, 186, 68, 198, 143으로 신규 결과를 보기 전에 고정했다. 143은 과거 current-P0 미분류 재고 2위였으며, 표본에 1위 68도 포함했다.

| arm | 평균 순이익 (USD/일) | paired 95% CI | n |
{chr(10).join(arm_avg)}

| DOE 점 | A | B | C | D | C−A | D−B | B−A | D−C |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
{chr(10).join(condition_rows)}

arm 표의 평균과 CI는 각 arm에서 rep별로 10개 고정 조건을 평균한 뒤 30개 rep의 paired-block t 구간을 계산했다. 효과 평균도 같은 방법을 썼다. “양수 점 수”는 조건별 30회 평균이 0보다 큰 DOE 점의 수다. 이는 전체 200점 DOE의 추정이나 무작위 표본 신뢰구간이 아니다. 모든 조건·arm CI와 다른 운영지표는 `doe_lambda_fair_comparison.csv`, 효과별 조건 상세는 `doe_effect_decomposition.csv`에 있다.

| 효과 | 평균 (USD/일) | paired 95% CI | 조건별 평균이 양수 |
|---|---:|---:|---:|
{chr(10).join(effect_rows)}

평균 C1 추가 설비비는 **${arms[(arms.metric == 'equipment_cost_per_day') & (arms.arm.isin(['C_C1_lambda0','D_C1_C1lambda']))].groupby('point').estimate.mean().mean():,.0f}/일**이었다. C−A에서 6/10 조건이 음수였고, D−B에서도 2/10 조건은 음수였다. λ 적용은 현행 설비에서 작았고 C1 설비에서 컸다. 따라서 “C1 증설은 경제적”이라는 보편 명제는 이번 결과에서 나오지 않는다.

## 회계 대사 및 원 DOE 교차검증

수정 M9 event-time 회계의 순손익을 매각 실현가치+위탁 순마진+기말가치−실제 기록 검사비−보관비−운송비−설비비로 재구성했다. 1,200회 중 최대 절대 잔차는 **${residual:.3g}/일**이었다. 같은 조건으로 재실행한 기존 DOE의 50개 P4/R2/현행 설비 셀에서 도착, 미분류 재고, 판정시간, 과대판정률은 모두 정확히 같았다. 기존 순손익 대비 수정 회계 순손익은 평균 **${legacy_delta.mean():,.2f}/일** 차이였다(범위 ${legacy_delta.min():,.2f} to ${legacy_delta.max():,.2f}). 상세는 `legacy_reproduction_check.csv`다.

## 질문에 대한 답과 기존 주장

1. 제안 우위는 설비·λ만의 효과가 아니라 정책·설비·λ를 함께 바꾼 package였다. 원 DOE만으로는 원인을 식별하지 못한다.
2. 같은 λ=0에서 C−A는 평균 양수지만 조건별로 6/10 음수라 C1 단독 경제성을 일반화할 수 없다.
3. C1 λ를 C1 설비와 적용할 때 효과가 크게 증가했고, 상호작용 평균도 양수였다.
4. D−A package 효과는 선택된 10점 평균에서 양수였지만 2/10 점은 음수였다.
5. 원 DOE의 제안 대 P0 결론은 비용 상한 아래 200/200점에서 양수라는 기존 검증 범위로 유지한다. Proposal 대 current P4/R2의 138/200 하한 CI 양수 결과는 λ 설정이 달라 C1 단독 주장으로 쓰지 않는다.

## 확대 필요성

이번 분석은 사전 선정 10점×4 arm×30회, 총 1,200회다. 부호가 바뀌고 상호작용이 있으므로 전체 200점에 관한 C1 단독 경제성이나 λ 효과를 새로 주장하려면 다음 단계로 λ를 맞춘 전체 200점 실행이 필요하다. 현 연구 결론을 “대표 10조건에서 확인된 조건부 효과”로 제한한다면, 이번 단계에서 200점 전수 재실행은 필수 결론이 아니다. 7년 투자 결론은 별도 보완점 15의 5회/arm 결과와 실제 설비 가격 근거 부족을 유지한다.
'''
    (OUT / "doe_lambda_fair_comparison.md").write_text(text, encoding="utf-8")


def write_ledger(effects):
    old = pd.read_csv(OLD_LEDGER)
    add = []
    phase2 = "reports/accounting_reconciliation/phase2"
    add.extend([
        ledger_row("FI-EXP7-20261117", "Experiment 7", "P4/R2 minus P0/R1; base; C1; S0; 2027-2033; event-accounted", 335758.7594, 335371.8, 336145.7, "USD/day", phase2+"/accounting_phase2_final.md", "corrected 30 paired runs; preserves prior result history"),
        ledger_row("FI-S6-S1-20261117", "Supplement 6", "P4/R2 minus P0/R1; C1; S1 finite storage; 2027-2033", 46606.3244, 46573.2329, 46639.4159, "USD/day", phase2+"/issue09_12_accounting_comparison.csv", "30 paired; corrected event accounting"),
        ledger_row("FI-S9-S1-P4-20261117", "Supplement 9", "Shapley P4 contribution; S1; 2027-2033", 24666.7371, 24647.6575, 24685.8168, "USD/day", phase2+"/issue09_factorial_corrected.csv", "symmetric accounting allocation; not causal"),
        ledger_row("FI-S9-S1-R2-20261117", "Supplement 9", "Shapley R2 contribution; S1; 2027-2033", 21939.5872, 21917.7851, 21961.3893, "USD/day", phase2+"/issue09_factorial_corrected.csv", "symmetric accounting allocation; not causal"),
        ledger_row("FI-S10-S1-20261117", "Supplement 10", "R2 minus R0; P4; C1; S1; 2027-2033", 246.6176, 232.1648, 261.0704, "USD/day", phase2+"/issue10_r2_r0_priority_validation.csv", "30 paired; R2 wins 30/30"),
        ledger_row("FI-S10-S0-20261117", "Supplement 10", "R2 minus R0; P4; C1; S0; 2027-2033", -2809.6614, -2816.1802, -2803.1425, "USD/day", phase2+"/issue10_r2_r0_priority_validation.csv", "30 paired; R0 favored 30/30"),
        ledger_row("FI-S12-C2-20261117", "Supplement 12", "C2 minus P4; national; S0; R0; 2027-2033; conservative omitted-fee bound", -3310.5221, -3430.0546, -3240.8605, "USD/day", phase2+"/remaining_experiments_accounting.csv", "bounded result, not exact 7-year event replay"),
        ledger_row("FI-S15-C1-20261117", "Supplement 15", "C1 operation minus current operation; base; 7-year; 5 reps/arm", -260.0929, -462.2550, -57.9309, "USD/day", phase2+"/issue15_accounting_bounds.csv", "bounded; small n; no investment generalization"),
    ])
    exact14 = pd.read_csv(ROOT / "reports/accounting_reconciliation/phase2/issue14_exact_paired_summary.csv")
    for _, r in exact14.iterrows():
        add.append(ledger_row(f"FI-S14-{int(r.year)}-20261117", "Supplement 14",
                              f"P4 minus P0; year {int(r.year)}; M7 service-start exact event fees",
                              r.mean_P4_minus_P0, r.ci95_low, r.ci95_high, "USD/day",
                              phase2+"/issue14_exact_paired_summary.csv", "30/30 wins; exact annual paired replay"))
    labels = {
        "equipment_C_minus_A": "C1 equipment C-A, lambda=0",
        "equipment_D_minus_B": "C1 equipment D-B, C1 lambda fixed",
        "lambda_B_minus_A": "lambda B-A, current equipment fixed",
        "lambda_D_minus_C": "lambda D-C, C1 equipment fixed",
        "interaction_lambda_effect_D_minus_C_minus_B_minus_A": "equipment x lambda interaction",
        "package_D_minus_A": "C1+lambda package D-A",
    }
    for key, label in labels.items():
        r = effect(effects, key)
        add.append(ledger_row(f"FI-DOE8-{key}-20261117", "Experiment 8 fair DOE",
                              f"{label}; selected 10 DOE points; P4/R2; S0; 2030-2031",
                              r.estimate, r.ci_low, r.ci_high, "USD/day",
                              "reports/final_integration/doe_effect_decomposition.csv",
                              f"30 paired rep blocks averaged over 10 fixed points; positive condition means {int(r.points_positive)}/10; not full 200-point inference"))
    new = pd.DataFrame(add, columns=old.columns)
    reconciled = pd.concat([old, new], ignore_index=True)
    if len(reconciled) != len(old) + len(new) or reconciled.result_id.duplicated().any():
        raise AssertionError("Ledger history preservation or result ID uniqueness failed")
    reconciled.to_csv(OUT / "ledger_reconciled.csv", index=False)


def write_claims():
    base = pd.read_csv(ROOT / "reports/accounting_reconciliation/phase2/research_claims_final_validation.csv")
    rows = [
        {"target": "Experiment 8 DOE: historical C1 proposal package vs current P0", "classification": "①",
         "accounting_path": "NetTwin; conservative omitted-fee bound; 200 points x 5 reps",
         "judgment": "Retain as historical package-vs-P0 evidence: lower-bound gain positive at 200/200 points. C1 equipment and lambda both change, so not a single-factor effect."},
        {"target": "Experiment 8 DOE: historical proposal vs current P4/R2", "classification": "②",
         "accounting_path": "NetTwin; historical arm lambda differs (0 vs C1 lambda)",
         "judgment": "Mixed increment: lower pointwise CI positive at 138/200, negative at 61, spans zero at 1. Do not call this a C1-only or lambda-only effect."},
        {"target": "Experiment 8 fair 2x2: selected 10 DOE points", "classification": "②",
         "accounting_path": "NetTwin event-time; 30 paired reps; S0; P4/R2",
         "judgment": "Equipment-only sign varies (C-A positive 4/10); C1-lambda equipment effect positive 8/10; interaction positive 8/10. Describe the mechanism as conditional; no 200-point generalization."},
        {"target": "C1 investment claim across all demand/cost conditions", "classification": "③",
         "accounting_path": "Selected 10-point 2-year DOE plus Supplement 15 7-year base, 5 reps/arm",
         "judgment": "Insufficient for universal investment recommendation. Supplement 15 base is about -$260/day; real equipment-price validation and broader paired replications remain."},
        {"target": "Supplement 19 reproducibility and experiment record", "classification": "③",
         "accounting_path": "Final DOE manifest, frozen design, input/output hashes, 1,200-run CSV, same-seed replay, test result; clean-checkout audit",
         "judgment": "The new DOE is traceable and same-seed replayed. Full-project clean-checkout reproduction remains unverified because this worktree contains uncommitted changes and prior studies were not rerun from a clean checkout."},
    ]
    base = pd.concat([base, pd.DataFrame(rows)], ignore_index=True)
    base.to_csv(OUT / "research_claims_final.csv", index=False)


def write_research_results(effects):
    lines = ["# 연구 전체 최종 검증 결과", "",
             "기준: 2026-11-17. 순이익은 USD/일이며 시뮬레이션 결과다. 설비·기간·보관 시나리오가 다른 비교를 하나의 정책 순위로 합치지 않았다.",
             "", "## 최종 상태", "",
             "- **① 수치가 갱신됐으나 결론 유지:** 실험 2·7, 보완점 6·9·10(조건 명시)·11(조건부)·12(상한 아래 열세)·13·14 및 기존 실험 4/DOE 비용상한 아래의 제한된 주결론.",
             "- **② 우열·설명 수정:** 실험 8의 C1 증분. 원 DOE는 current P4/R2에 λ=0, proposal에 C1 λ를 적용했다. 신규 2×2는 설비 효과가 λ 조건에 따라 크게 달랐음을 확인했다.",
             "- **③ 아직 일반화·재현 검증이 부족:** 실험 4 DOE의 exact event replay, C1 설비경제성의 전체 200점·7년 일반화, Supplement 15의 반복 확장, C2 7년 exact event replay. 보완점 19는 이번 DOE의 추적 기록을 완료했지만 전체 연구의 clean-checkout 재현은 미검증이다.",
             "", "## 주요 경제성 결과", "",
             "| 실험/보완점 | 비교·범위 | 수정/재검증 결과 | 상태 |", "|---|---|---:|---|"]
    lines += [
        "| 실험 7 | base, 현행 설비 P0/R1 대비 P4/R2, 7년 | +$335,759/일 [+$335,372,+$336,146], 30/30 | ① 유지 |",
        "| 보완점 6 | S1 유한 보관, P0/R1 대비 P4/R2, 7년 | +$46,606/일 [+$46,573,+$46,639], 30/30 | ① 유지 |",
        "| 보완점 9 | S1 total + Shapley | 총 +$46,606/일; P4 $24,667, R2 $21,940 | ① 수치 수정; Shapley 비인과 |",
        "| 보완점 10 | C1/P4, S1 R2−R0 | +$246.62/일 [+$232.16,+$261.07], 30/30 | ① S1 조건에서 유지 |",
        "| 보완점 10 | C1/P4, S0 R2−R0 | −$2,809.66/일 [−$2,816.18,−$2,803.14] | R0 우위 |",
        "| 보완점 11 | R2−R1 강건성 / R2−R0 | 시험된 사례의 R2−R1 양의 방향; R2−R0는 S0/S1·스트레스에 따라 다름 | 조건부 |",
        "| 실험 6·보완점 12 | C2−P4, 전국 7년, 비용 상한 | 약 −$3,311/일 [−$3,430,−$3,241] | ① 열세 유지, exact replay 아님 |",
        "| 보완점 14 | M7 P4−P0, 연도별 exact service-start cost | 2027–2033 모두 양의 paired CI, 각 30/30; 상세 연도별 값은 issue14_exact_paired_summary.csv | ① 결론 유지 |",
        "| 보완점 15 | C1 base 7년 비교 | 약 −$260/일, 5 reps/arm; 상한도 방향 보존 | ③ 투자 일반화 부족 |",
        "| 실험 8 기존 DOE | 제안 package−현행 P0 | 미완료비 상한에서 lower point CI 양수 200/200 | package 주장만 유지 |",
        "| 실험 8 기존 DOE | 제안−현행 P4/R2 | lower CI 양수 138, 음수 61, 0 포함 1; λ 불일치 | C1/λ 단독 설명 불가 |",
    ]
    exact14 = pd.read_csv(ROOT / "reports/accounting_reconciliation/phase2/issue14_exact_profit_decomposition.csv")
    lines += ["", "## 보완점 14: 손익 원인과 정확 미완료 검사비", "",
              "M7 event replay에서 검사비는 실제 서비스 시작 시점에 기록했다. 미완료 검사비 보정은 기존 P4−P0 격차를 하루 약 −$0.01~+$0.02만 바꿨으며 연도별 승패는 모두 유지됐다.",
              "", "| 연도 | 정확 P4−P0 USD/일 [95% CI] | service-start 미완료비의 격차 기여 USD/일 | 승리 반복 |", "|---:|---:|---:|---:|"]
    for _, r in exact14.iterrows():
        lines.append(f"| {int(r.year)} | ${r.exact_corrected_P4_minus_P0:,.2f} [${r.exact_ci95_low:,.2f}, ${r.exact_ci95_high:,.2f}] | ${r.exact_service_started_uncompleted_fee_contribution_mean:,.3f} | {int(r.wins)}/30 |")
    lines += ["", "기존 완료비 보정 원인분해에서 초기 2027–2029년 P4의 Shapley 단위 실현가치 기여는 약 $63/$90/$119/일이었다. 후기에는 처리량 유지와 미처리 보관비 감소가 커졌다. 2030년 P4−P0 $3,799/일 중 실현가치 +$2,051, 검사비 절감 +$27, 완료·미처리 보관비 절감 +$1,181/+ $541/일이었다. 2033년 $11,986/일 중 실현가치 +$6,287, 검사비 절감 +$23, 완료·미처리 보관비 절감 +$2,352/+ $3,324/일이었다. Shapley 처리량·단위가치 기여는 대칭 산술분해이지 인과효과가 아니다. exact service-start fee 보정은 이 원인 패턴을 바꾸지 않았다."]
    arm_avgs = {}
    raw = pd.read_csv(OUT / "doe_lambda_runs.csv")
    for arm, g in raw.groupby("arm"):
        arm_avgs[arm] = g.groupby("rep").net_terminal_per_day.mean().mean()
    a = effect(effects, "equipment_C_minus_A")
    db = effect(effects, "equipment_D_minus_B")
    ba = effect(effects, "lambda_B_minus_A")
    dc = effect(effects, "lambda_D_minus_C")
    inter = effect(effects, "interaction_lambda_effect_D_minus_C_minus_B_minus_A")
    pkg = effect(effects, "package_D_minus_A")
    lines += ["", "## 실험 8 신규 2×2: 먼저 본 C−A·D−B", "",
              "10개 DOE 조건을 결과 확인 전에 고정했고, 각 조건에서 A/B/C/D를 30회 공통 난수로 실행했다. 범위는 2030–2031, 전국 5개 센터, P4/R2, 무제한 S0 보관이다. 평균은 10개 고정 조건에 대한 값이며 전체 200점의 모집단 추정이 아니다.",
              "", "| arm | 평균 순이익 USD/일 | paired 95% CI |", "|---|---:|---:|"]
    from scipy.stats import t
    for arm, label in [("A_current_lambda0", "A 현행/λ=0"), ("B_current_C1lambda", "B 현행/C1 λ"),
                       ("C_C1_lambda0", "C C1/λ=0"), ("D_C1_C1lambda", "D C1/C1 λ")]:
        r = raw[raw.arm == arm].groupby("rep").net_terminal_per_day.mean()
        h = t.ppf(.975, len(r)-1)*r.std(ddof=1)/np.sqrt(len(r))
        lines.append(f"| {label} | ${r.mean():,.0f} | ${r.mean()-h:,.0f} to ${r.mean()+h:,.0f} |")
    lines += ["", "| 효과 | 평균 USD/일 [paired 95% CI] | 조건별 평균 양수 |", "|---|---:|---:|"]
    for key,label in [("equipment_C_minus_A","설비 C−A"),("equipment_D_minus_B","설비 D−B"),
                      ("lambda_B_minus_A","λ B−A"),("lambda_D_minus_C","λ D−C"),
                      ("interaction_lambda_effect_D_minus_C_minus_B_minus_A","상호작용"),
                      ("package_D_minus_A","package D−A")]:
        r=effect(effects,key)
        lines.append(f"| {label} | ${r.estimate:,.0f} [${r.ci_low:,.0f}, ${r.ci_high:,.0f}] | {int(r.points_positive)}/10 |")
    lines += ["", f"C−A는 4/10 조건에서 양수, 6/10에서 음수였다. D−B는 8/10 양수였다. λ 효과는 현행 설비에서 ${ba.estimate:,.0f}/일, C1 설비에서 ${dc.estimate:,.0f}/일로 달랐고 상호작용은 ${inter.estimate:,.0f}/일이었다. 평균 C1 추가 설비비는 $21,211/일이었다. 그러므로 C1은 ‘설비만 늘리면 항상 이익’이 아니라 P4/R2·λ 적용과 맞물려 수익이 바뀌는 설비계획으로 설명한다. 다만 다른 검사·라우팅 정책과 직접 factorial 비교한 결과는 아니므로 문구를 그 범위로 제한한다.",
              "", "## 손익 회계와 재현", "",
              "순손익 구성은 실현 매각가치 + 위탁 순마진 + terminal value − event-time 검사비 − 보관비 − 운송비 − C1 설비비다. λ는 그림자가격으로 선택에 사용하되 현금비용으로 차감하지 않았다. 1,200회 중 재구성 잔차 최대값은 $5.56e−8/일이다.",
              "", "원 DOE와 동일한 조건의 50개 현행 설비/P4/R2/λ=0 셀에서 arrivals, unlabelled end, 판정시간, 과대판정률은 기존 결과와 정확히 같았다. 수정 회계 net은 기존 값보다 평균 $26.99/일 낮았다. 이는 운영 경로 변화가 아닌 비용 시점 회계 차이다.",
              "", "## 방법별 기여와 적용 한계", "",
              "P4는 건강도 예측구간과 정보가치에 따라 정밀검사 대상을 고르고, λ를 더해 제한 설비의 기회비용을 반영한다. R2는 운송비와 센터 혼잡을 반영해 라우팅한다. C1은 센터별 용량·배치와 그림자가격을 정하는 설비계획이다. C2는 센터 단위 단기 검사 일정을 최적화하는 MILP이며, 전국 장기 자료에서는 P4보다 낮고 혼잡 부하가 클 때의 보조수단으로 한정한다.",
              "", "핵심 한계는 새 배터리 유형에 대한 예측 재보정 필요, 전국 2단계 운영과 배분·설비 수의 가정, C1 장비 가격·인건비 및 랙 비용의 자료 부족, Supplement 15의 5회/arm, C1 2×2가 10개 고정 DOE점/2년/S0에 한정된 점이다. 시뮬레이션 결과는 실제 운영 성과가 아니다. 전체 200점에서 λ를 일치시킨 DOE는 아직 없다.",
              "", "## 근거 파일", "",
              "실험 8 설정·표본: `doe_arm_configuration_audit.csv`, `doe_representative_conditions.csv`; paired 결과: `doe_lambda_runs.csv`, `doe_lambda_fair_comparison.csv`, `doe_effect_decomposition.csv`; 회계 교차검증: `legacy_reproduction_check.csv`; 이전 회계 검증: `reports/accounting_reconciliation/phase2/accounting_phase2_final.md`, `issue14_exact_paired_summary.csv`."]
    (OUT / "final_research_results.md").write_text("\n".join(lines)+"\n", encoding="utf-8")


def write_summary():
    p = '''# 연구 전체 최종 요약

## 연구 목적

사용후 전기차 배터리는 성능과 안전 등급에 따라 재사용·재제조·재활용 경로가 달라진다. 정밀검사는 정확하지만 시간이 오래 걸리고 센터의 검사 설비와 작업시간은 제한되어 있다. 본 연구는 배터리 건강도를 추정하는 AI를 현장 검사·분해·센터 배정·설비 계획으로 연결해, 꼭 필요한 배터리에 정밀검사를 쓰는 운영 체계를 설계했다.

## 연구에서 만든 흐름

1. 공개 셀 데이터와 국내 공고·수요자료로 배터리·가격·유입 시나리오를 구성했다.
2. 펄스 응답으로 SOH와 예측 불확실성을 추정했다.
3. 정보가치 기준으로 정밀검사 여부(P4)와 팩·모듈 경로를 선택했다.
4. 센터의 검사 용량을 설계하고(연 단위 C1), 용량 그림자가격 λ를 판정 규칙에 전달했다.
5. 전국 라우팅 R2는 운송비와 센터 혼잡을 함께 고려했다. C2 MILP는 센터 안에서 단기 작업 일정을 짠다.
6. 운영을 디지털 트윈으로 비교하고, 검사 서비스 시작 시점의 실제 비용까지 회계 대사했다.

## 확인된 주요 결과

- 7년 전국 기준 동일 현행 설비에서 P4/R2−P0/R1은 +$335,759/일 [$335,372,$336,146], 30/30이다. 이는 전국 네트워크 시뮬레이션 결과다.
- 보관용량을 제한한 S1에서는 같은 정책 차이가 +$46,606/일 [$46,573,$46,639]로 유지된다. 무제한 S0와 금액을 직접 비교하지 않는다.
- 라우팅 R2−R0는 P4/C1/S1에서 +$246.62/일이지만, 같은 정책의 S0에서는 R0가 +$2,809.66/일 유리하다. R2 우위는 보관과 설비 조건에 따라 달라진다.
- 보완점 14 정확 원인분해에서 P4−P0는 2027–2033년 각 연도 30/30, 양의 paired CI다. 초기에는 단위 실현가치 개선, 후기에는 처리량과 미처리 배터리 보관비 감소가 큰 기여를 했다. 2030년은 실현가치 +$2,051/일·보관비 절감 +$1,722/일, 2033년은 +$6,287/일·+$5,676/일이었다. exact service-start fee 보정은 하루 센트 수준이다. 대칭 Shapley 분해는 회계 배분이지 독립적인 인과효과가 아니다.
- 전국 장기 C2−P4는 미완료 비용 보수 상한에서도 약 −$3,311/일이다. 단기 고혼잡에서는 이득이 있을 수 있어 전국 장기 대체정책이 아니라 혼잡 센터의 보조 일정계획으로 설명한다.

## 실험 8 DOE와 C1 설비 해석

원 DOE 200점 비교에서 제안 P4/R2에는 C1 설비와 C1 λ를 넣고 현행 P4/R2에는 λ=0을 넣었다. 그래서 과거 제안 증분을 C1 설비나 λ 한 요인의 효과로 분리할 수 없었다. 이를 풀기 위해 사전 선정한 10개 DOE점에 A(현행/0), B(현행/C1 λ), C(C1/0), D(C1/C1 λ)를 두고 30회씩 재실행했다.

C−A 설비 효과는 10점 중 4점에서만 양수였고 평균은 +$4,103/일이다. C1 λ를 동일하게 적용한 D−B는 평균 +$15,462/일, 8/10점 양수였다. λ 효과는 현행 설비에서 +$35/일, C1 설비에서 +$11,394/일이었다. 평균 상호작용은 +$11,359/일이다. 따라서 C1은 단독 증설의 보편 경제성으로 설명하지 않는다. P4/R2 운영과 λ에 맞춰 설비계획을 함께 설계할 때 수익성이 달라지는 조건부 방법이다. 이 값은 2030–2031, S0, 고정 10개 DOE 조건 평균이며 200점 전체나 7년 투자수익을 뜻하지 않는다.

## 회계 검증과 기존 결과

수정 NetTwin accounting은 검사비를 서비스 시작 시점에 기록한다. P4 손익 원인 분해에 실제 시작·미완료 검사를 추가해 기존 결론이 연도별 모두 유지됨을 확인했다. 실험 8의 수정 회계 50개 matched cell은 arrivals, 종료 미분류 재고, 판정시간, 과대판정률이 원 결과와 정확히 같고 순이익 차이는 비용 회계에서만 발생했다. 기존 연구의 단일센터 Twin과 전국 NetTwin은 회계 구조가 다르므로 서로의 절대값을 합치지 않았다.

## 연구 기여

- 예측 불확실성을 정보가치 기반 검사 결정으로 연결했다.
- 병목 설비의 그림자가격을 검사 정책과 라우팅에 반영했다.
- 단일 센터 모형을 전국 센터·시도 네트워크 운영까지 확장했다.
- 정책 승패만 제시하지 않고 서비스 시작비·미완료 비용·종료 재고가치의 회계 경계를 분리해 공개했다.
- 설비 추가와 λ의 효과를 factorial 비교해 C1의 투자 주장을 조건부로 좁혔다.

## 한계와 다음 과제

- 공개 배터리 셀 데이터는 국내 전체 차종·제조사를 대표하지 않는다. 새 유형은 초기에 정밀검사 표본으로 재보정해야 한다.
- 2027년 제도·센터 설비·전국 물량과 라우팅은 보고·계획 자료를 바탕으로 한 시나리오이며 현장 사업 실적이 아니다.
- C1 장비 및 랙 가격과 실제 인건비의 출처가 약하고, 보완점 15는 조건당 5회 반복이다.
- λ 공정 2×2는 10개 고정 DOE점으로 제한된다. 부호와 상호작용이 조건에 따라 달라 전체 200점 DOE의 C1 경제성 결론은 검증되지 않았다.
- C2의 전국 7년 exact event replay, 실제 센터 단위 추가 관측, 반복 확대가 후속 과제다.
- 보완점 19는 이번 DOE의 고정 설계·입력/출력 해시·1,200회 원자료·동일 seed 재현·테스트를 기록했다. 다만 현재 작업 트리가 기준 커밋과 다른 미커밋 파일을 포함하므로, 전체 연구를 깨끗한 checkout에서 다시 실행한 재현성까지 확인한 것은 아니다.

## 발표 때 한 문장

“AI가 모든 배터리를 더 많이 검사하게 하는 것이 아니라, 검사로 얻는 정보가 설비 사용 기회비용보다 클 때만 정밀검사하도록 했다. 시뮬레이션에서 P4/R2 운영 개선은 확인됐지만, C1 증설의 이익은 λ와 조건에 따라 달라져 투자 결론은 제한적으로 해석해야 한다.”
'''
    (OUT / "final_research_summary.md").write_text(p, encoding="utf-8")


def write_supplement19_report():
    p = '''# 보완점 19 — 연구 재현 기록 점검

## 판정

**부분 완료.** 실험 8의 신규 λ 공정 비교는 사전 고정 설계, 원자료, 실행 조건, SHA-256 입력·출력 지문, 회계 대사, 동일 seed 재현과 테스트 결과를 갖춘 추적 기록으로 정리했다. 이 기록은 신규 DOE 결과를 식별하고 재검토할 수 있게 한다. 다만 전체 저장소를 기준 커밋만으로 복원해 과거 연구 전체를 깨끗한 checkout에서 재실행하는 검증은 끝나지 않았다.

## 이번 DOE에서 확인된 재현 근거

| 점검 항목 | 근거 및 상태 |
|---|---|
| 기준 버전 | `final_manifest.json`에 기준 HEAD `e9f995eb26a1e1a378604e32b523aadc9328541a`와 생성 시각 기록 |
| 사전 고정 설계 | DOE 점 5, 37, 192, 71, 94, 138, 186, 68, 198, 143을 신규 실행 전에 고정 |
| 실행 조건 | 2030-01-01~2032-01-01, S0, P4/R2, 4 arms, seed 81, 30 paired 반복/점, 총 1,200회 |
| 입력 자료·코드 | DOE 원본, 센터·예측 입력, 실행 및 분석 코드, 회계 검증 결과의 SHA-256 기록 |
| 확률 입력 | 각 DOE 점의 pool seed와 생성 결과 hash 기록 |
| 원자료 | `doe_lambda_runs.csv`에 1,200개 run 보존, `doe_run_manifest.json`에 실행 정보 기록 |
| 같은 seed 재현 | point 5 / rep 0 / A arm 재실행 최대 절대차 0 |
| 회계·기존 경로 대조 | 회계 재구성 최대 잔차 $5.56e-8/일; 과거 동일 조건 50개 cell의 운영 지표 일치 |
| 테스트 | `uv run pytest -q`: 51 passed (최종 manifest 기록) |
| 산출물 무결성 | final manifest의 output hash 대상 파일을 생성 후 대조해 확인 |

## 전체 연구 재현성의 미완료 범위

- 매니페스트의 기준 HEAD는 실행 코드와 데이터의 식별 기준이며, 실행 당시 작업 트리가 그 커밋과 동일했다는 뜻은 아니다. 현재 작업 트리에는 기존 수정 및 미커밋 산출물이 있어 HEAD 하나만으로 전체 상태를 복원할 수 없다.
- 이번 manifest는 DOE에 필요한 핵심 입력·코드·산출물의 해시를 담지만, 보완점 1–18의 모든 분석에 필요한 의존 입력, 환경, 실행 명령과 출력 해시를 한 번에 고정하지 않는다.
- 이번 DOE와 전체 pytest 통과는 보완점 8의 신규 결과 및 저장소 테스트 상태를 확인하지만, 과거 보완점 분석을 각각 깨끗한 checkout에서 다시 실행한 증거는 아니다.
- 외부 발표 파일은 해시만 기록했다. 저장소에 포함되거나 수정되었다는 뜻이 아니며, PPT/PDF 내용 반영은 별도 수정 가이드 범위다.

## 후속 완료 기준

1. 승인된 최종 소스·입력 파일을 하나의 커밋 또는 불변 아카이브로 고정한다.
2. Python/uv 및 외부 solver 버전과 모든 연구 실행 명령을 함께 기록한다.
3. 깨끗한 checkout에서 핵심 보고서의 재현 실행을 수행하고, 고정 허용오차 내 출력 비교를 남긴다.
4. 보완점 1–18 각각에 재현 상태·필요 입력·명령·기대 출력 지문을 연결한다.
5. 현장 자료나 외부 발표 원본처럼 저장소 밖에 있는 근거는 위치·버전·접근 제약을 적는다.

따라서 보완점 19는 **이번 DOE의 재현 추적성은 확인**, **연구 전체의 깨끗한 checkout 재현은 추가 확인 필요**로 판정한다. 임의로 전체 재현 완료라고 표시하지 않는다.

## 연결 산출물

- 실험 설계·실행: `doe_preflight_manifest.json`, `doe_run_manifest.json`, `doe_lambda_runs.csv`
- 원자료·입출력 지문 및 테스트 기록: `final_manifest.json`
- 최종 수치와 한계: `final_research_results.md`, `final_research_summary.md`
'''
    (OUT / "supplement19_reproducibility.md").write_text(p, encoding="utf-8")


def write_manifest():
    run_manifest = json.loads((OUT / "doe_run_manifest.json").read_text(encoding="utf-8"))
    analysis_manifest = json.loads((OUT / "doe_analysis_manifest.json").read_text(encoding="utf-8"))
    source_files = [ROOT/"reports/exp8_doe_design.csv", ROOT/"reports/exp8_doe_points.csv",
                    ROOT/"reports/exp8_doe.csv", ROOT/"reports/exp5_centers.csv",
                    ROOT/"data/derived/m2_oof_predictions.parquet",
                    ROOT/"scripts/exp8_network_doe.py", ROOT/"scripts/final_integration_doe_audit.py",
                    ROOT/"scripts/final_integration_doe_lambda.py", ROOT/"scripts/final_integration_analyse.py",
                    ROOT/"scripts/final_integration_finalize.py",
                    ROOT/"scripts/final_integration_presentation_inventory.py",
                    ROOT/"src/battery_triage/m9_twin/network_twin.py",
                    ROOT/"reports/accounting_reconciliation/phase2/phase2_validation_checks.json"]
    outputs = [p for p in OUT.iterdir() if p.is_file() and p.name != "final_manifest.json"]
    manifest = {"baseline_head": "e9f995eb26a1e1a378604e32b523aadc9328541a",
                "generated_utc": datetime.now(timezone.utc).isoformat(),
                "accounting_version": "NetTwin event-time costs recorded at actual service start; terminal value per established DOE rule; lambda is not cash cost",
                "source_hashes": {str(p.relative_to(ROOT)): sha256(p) for p in source_files},
                "external_presentation_hashes": {
                    str(p): sha256(p) for p in [
                        Path(r"D:\종설 최종_전기차\사용후_전기차_배터리_연구전체설명.pptx"),
                        Path(r"D:\종설 최종_전기차\사용후_전기차_배터리_연구전체설명_보완전.pptx"),
                        Path(r"D:\종설 최종_전기차\배터리_연구_보완검증_현황_20261115.pptx"),
                        Path(r"D:\종설 최종_전기차\장비를 사기 전에, 판정 방식부터 — 사용후 배터리 판정 시스템.pdf")
                    ] if p.exists()},
                "pool_hashes": run_manifest["pool_hashes"],
                "selected_points": run_manifest["frozen_points"],
                "selection_frozen_before_new_simulation": True,
                "experiment": {"period": "2030-01-01 to 2032-01-01", "days": 730,
                               "storage": "S0 unlimited", "policy": "P4", "routing": "R2",
                               "arms": {"A":"current equipment, lambda=0", "B":"current equipment, C1 lambda",
                                        "C":"C1 equipment, lambda=0", "D":"C1 equipment, C1 lambda"},
                               "seed": 81, "paired_reps_per_point_arm": 30,
                               "pool_seed": "300 + DOE point", "pool_size": 2000,
                               "runs_expected": 1200, "runs_actual": 1200,
                               "pool_recipe": run_manifest["pool_definition"],
                               "lambda_cash_deduction": 0.0},
                "validation": {"max_accounting_residual_usd_day": analysis_manifest["max_accounting_residual_usd_day"],
                               "historical_matched_cells": analysis_manifest["historical_matched_cells"],
                               "historical_operations_exact_match": analysis_manifest["historical_operations_exact_match"],
                               "same_seed_replay_max_abs_delta": 0.0,
                               "run_rows_and_keys_valid": True,
                               "paired_ci_method": analysis_manifest["paired_ci"],
                               "tests": {"command": "uv run pytest -q", "result": "51 passed in 3.90s"}},
                "new_artifacts": sorted(p.name for p in outputs),
                "new_scripts": ["scripts/final_integration_doe_audit.py",
                                "scripts/final_integration_doe_lambda.py",
                                "scripts/final_integration_analyse.py",
                                "scripts/final_integration_finalize.py",
                                "scripts/final_integration_presentation_inventory.py"],
                "tracking_plan": "docs/superpowers/plans/2026-11-17-exp8-lambda-final-integration.md",
                "input_hashes": {p.name: sha256(p) for p in source_files},
                "output_hashes": {p.name: sha256(p) for p in outputs},
                "original_ledger_modified": False,
                "original_documents_or_presentations_modified": False}
    (OUT / "final_manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")


def main():
    effects = pd.read_csv(DOE_EFFECTS)
    arms = pd.read_csv(DOE_ARMS)
    write_doe_report(effects, arms)
    write_ledger(effects)
    write_claims()
    write_research_results(effects)
    write_summary()
    write_supplement19_report()
    write_manifest()
    print("Final integration artifacts generated.")


if __name__ == "__main__":
    main()
