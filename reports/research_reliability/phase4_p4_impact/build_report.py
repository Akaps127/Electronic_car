"""Finalize phase 4 paired tables and written review from saved simulation outputs."""
from __future__ import annotations

from pathlib import Path
import json
import math

import numpy as np
import pandas as pd
from scipy.stats import t

OUT = Path(__file__).resolve().parent


def ci(x):
    a = np.asarray(x, float)
    a = a[np.isfinite(a)]
    if not len(a): return np.nan, np.nan, np.nan
    m = float(a.mean())
    if len(a) < 2: return m, np.nan, np.nan
    h = float(t.ppf(.975, len(a)-1) * a.std(ddof=1) / math.sqrt(len(a)))
    return m, m-h, m+h


def paired_diffs(raw):
    p4 = raw[raw.policy.eq("P4")]
    rows=[]
    for (ds,n), f in p4.groupby(["dataset","calibration_n"]):
        look={m:g.set_index("sim_rep").net_per_day for m,g in f.groupby("method")}
        for candidate,baseline,label in [("C_target","A_lodo","target_minus_lodo"),
                                         ("B_group","A_lodo","group_minus_lodo"),
                                         ("C_target","B_group","target_minus_group")]:
            if candidate not in look or baseline not in look: continue
            delta=look[candidate].sort_index()-look[baseline].sort_index()
            m,lo,hi=ci(delta)
            rows.append(dict(dataset=ds,calibration_n=n,comparison=label,n_sim=len(delta),
                             difference_usd_day=m,ci95_lo=lo,ci95_hi=hi))
        c=f[f.method.eq("C_target")].set_index("sim_rep").net_per_day
        p0=raw[(raw.policy.eq("P0"))&(raw.method.eq("C_target"))&(raw.dataset.eq(ds))
               &(raw.calibration_n.eq(n))].set_index("sim_rep").net_per_day
        delta=c.sort_index()-p0.sort_index()
        m,lo,hi=ci(delta)
        rows.append(dict(dataset=ds,calibration_n=n,comparison="target_P4_minus_P0",n_sim=len(delta),
                         difference_usd_day=m,ci95_lo=lo,ci95_hi=hi))
    out=pd.DataFrame(rows)
    out.to_csv(OUT/"p4_paired_policy_differences.csv",index=False)
    return out


def fmt(x,d=2):
    return "—" if pd.isna(x) else f"{x:,.{d}f}"


def write_report(raw, summary, diffs, split):
    p4=summary[summary.policy.eq("P4")].copy()
    lookup={(r.dataset,int(r.calibration_n),r.method):r for r in p4.itertuples()}
    p0lookup={(r.dataset,int(r.calibration_n),r.method):r for r in summary[summary.policy.eq("P0")].itertuples()}
    diff={(r.dataset,int(r.calibration_n),r.comparison):r for r in diffs.itertuples()}
    lines=[]
    lines += ["# P4 paired impact validation report", "",
      "**Status: 조건부 완료** — 기존 LODO·group 보정·실제 target qhat 예측을 같은 held-out physical group/SOC에 적용해 M9 단일 센터 P4 운영 성과를 paired 비교했습니다. 30회 공통 난수 시뮬레이션과 통계 검증을 완료했습니다. 실제 calibration 완료 시점에 맞춰 예측 버전을 전환하고 acquisition 부담까지 통합하는 실험 B는 아직 구현하지 않았습니다.", "",
      "## ① 기존 연구에서 이미 검증한 것", "",
      "실험 4-4(R-606)는 실제 신규 target LODO handoff가 아니라 `miscal`/`widen`으로 오차를 인위적으로 조정한 합성 스트레스 테스트입니다. 과신 2.6배에서 연구상 과대판정 5% 위험관리 기준을 넘었고, P4 순이익은 과신 5배까지 P0보다 높았습니다.", "",
      "실험 4-5(R-607)는 신규 차종 진입 때 첫 20/40/60개를 도착 기준으로 완전검사한 뒤 이상적 예측으로 바꾸는 기존 시나리오입니다. 코드 확인 결과 검사비·8시간 체임버 작업·고장/재검사·대기는 반영하지만, 40개는 검사 완료가 아니라 도착 시점에 세고, 실제 정답으로 모델 또는 qhat을 재보정하지 않습니다. 41번째 도착부터 기존 OOF pool을 씁니다. 기존 R-606/R-607 CSV와 ledger는 보존했습니다.", "",
      "이번 실험은 이를 실제 LODO 기반 qhat prediction으로 연결했지만, 4-5의 cold-start event-time 로직을 대체하거나 재실행하지 않았습니다.", "",
      "## ② 보완점 1~3 결과가 P4에 미치는 영향", "",
      "handoff의 원 LODO에서 90% interval coverage는 낮고, target qhat-only 재보정은 q50 중앙값을 바꾸지 않으면서 q05/q95 폭을 넓힙니다. 넓어진 구간은 위험 경계 0.85에 걸리는 비율과 BMS/full 정밀검사 선택을 바꿉니다. 실제로 17개 feasible dataset × calibration-size 조건 모두에서 split 0 target interval 폭은 기존 LODO보다 커졌습니다. 과대판정 감소는 상당수 조건에서 관찰됐지만, 더 많은 검사·대기와 낮은 판매가치로 P4 순이익이 감소한 조건도 있었습니다.", "",
      "예측 점수의 변화가 운영 지표 변화의 원인으로 관찰되었지만, 이는 기존 M9 가치·도착·설비 가정 안에서의 시뮬레이션 비교입니다. 현장 인과효과로 일반화하지 않습니다.", "",
      "## ③ 핵심 paired 비교표", "",
      "각 행의 test 집단은 신규 차종 후보 dataset 자체이며, split 0의 같은 물리 그룹과 같은 SOC 측정을 A/B/C 조건에 연결했습니다. P0는 같은 실제 truth population, BMS 상태, module realization, arrival seed를 사용합니다. 값은 연간 운영 조건 2030년 단일 센터, 체임버 2대, 30회 common-random-number 반복의 평균입니다. P4 순이익 CI는 고정 test split/pool 조건부 simulation-seed 95% t CI입니다. coverage와 width의 physical-group bootstrap CI는 `p4_prediction_split_variation.csv`의 split 0 행을 보십시오.", "",
      "| Dataset | target n | test 그룹 | Coverage A→C / 폭 A→C / 0.85걸침 A→C | P4 과대/과소 A/B/C/P0 | A P4 net /일 | B-group P4 net /일 | C-target P4 net /일 | P0 net /일 | C−A $/일 (paired 95% CI) | C−P0 $/일 (paired 95% CI) | 검사율 full/BMS A·B·C·P0 | C 결정일 / queue h / 외부위탁 |",
      "|---|---:|---:|---|---|---:|---:|---:|---:|---:|---:|---|---:|"]
    for ds in sorted(p4.dataset.unique()):
      ns=sorted(p4.loc[p4.dataset.eq(ds),"calibration_n"].astype(int).unique())
      for n in ns:
        a=lookup[(ds,n,"A_lodo")]; b=lookup[(ds,n,"B_group")]; c=lookup[(ds,n,"C_target")]
        p0=p0lookup[(ds,n,"C_target")]
        dca=diff[(ds,n,"target_minus_lodo")]; dp0=diff[(ds,n,"target_P4_minus_P0")]
        sa=split[(split.dataset.eq(ds))&(split.calibration_n.eq(0))&(split.method.eq("A_lodo"))&(split.split_repeat.eq(0))]
        sc=split[(split.dataset.eq(ds))&(split.calibration_n.eq(n))&(split.method.eq("C_target"))&(split.split_repeat.eq(0))]
        if len(sa) and len(sc):
          cov=f"{sa.coverage90.iloc[0]:.3f}→{sc.coverage90.iloc[0]:.3f}"
          wid=f"{sa.mean_width.iloc[0]:.3f}→{sc.mean_width.iloc[0]:.3f}"
          strad=f"{sa.straddle_085.iloc[0]:.3f}→{sc.straddle_085.iloc[0]:.3f}"
        else: cov=wid=strad="—"
        inspect=lambda x: f"{x.full_inspection_rate_mean:.1%}/{x.bms_inspection_rate_mean:.1%}"
        over=f"{a.over_rate_mean:.1%}/{a.under_rate_mean:.1%} · {b.over_rate_mean:.1%}/{b.under_rate_mean:.1%} · {c.over_rate_mean:.1%}/{c.under_rate_mean:.1%} · {p0.over_rate_mean:.1%}/{p0.under_rate_mean:.1%}"
        lines.append(f"| {ds} | {n} | {c.n_test_groups:.0f} | {cov}; {wid}; {strad} | {over} | {fmt(a.net_per_day_mean)} | {fmt(b.net_per_day_mean)} | {fmt(c.net_per_day_mean)} | {fmt(p0.net_per_day_mean)} | {fmt(dca.difference_usd_day)} [{fmt(dca.ci95_lo)}, {fmt(dca.ci95_hi)}] | {fmt(dp0.difference_usd_day)} [{fmt(dp0.ci95_lo)}, {fmt(dp0.ci95_hi)}] | {inspect(a)} · {inspect(b)} · {inspect(c)} · {inspect(p0)} | {c.average_decision_days_mean:.1f} / {c.mean_chamber_queue_hours_mean:.1f} / {c.outsourced_share_mean:.2%} |")
    lines += ["", "현행 P0와 target P4의 순이익 차이는 모든 dataset/n 조합에서 양수였고, simulation CI도 0보다 높았습니다. 다만 이 결과는 이 5개 PulseBat dataset의 작은 holdout group을 M9 pool population으로 반복 사용한 conditional evidence이며 전국 실물 퇴역 팩의 이익 보증이 아닙니다.", "",
      "target P4의 30회 운영 simulation CI 기준으로 연구상 과대판정 위험관리선 5% 이하가 확인된 조합은 17개 중 16개이며 LMO 10Ah n=10만 상한이 약 10.0%로 넘었습니다. 이 CI는 고정 test population/pool 조건부 Twin 난수 변동입니다. 5%는 연구상 관리 기준이지 법적 강제 기준이 아니고, 독립 physical-group 표본 불확실성을 포함한 현장 위험 보증으로 읽으면 안 됩니다.", "",
      "**순이익 하락 사례:** LFP 35Ah n=10에서 P4 net은 A 대비 약 $769/일 낮아졌고, LMO 10Ah n=20/40/60에서는 각각 낮아졌습니다. LMO 25Ah n=10은 A 대비 크게 낮았습니다. 반대로 LMO 26Ah 조건은 개선됐습니다. target qhat 효과는 n이 커질수록 단조롭게 좋아지지 않았습니다.", "",
      "대표적인 순이익 하락 원인을 보면, LMO 10Ah n=20에서 과대판정률은 9.6%→0.6%로 낮아졌지만 full 검사 선택은 26.8%→30.7%, BMS는 26.7%→48.2%로 늘었습니다. 평균 판정 소요일은 11.9→27.4일, chamber 요청 대기는 1,036→2,109시간으로 증가했고 실현가치는 하루 약 $701 감소했습니다. LMO 25Ah n=10에서도 과대판정 11.8%→2.3% 감소와 함께 BMS 검사 증가, 평균 지연 11.0→28.1일, 실현가치 하루 약 $977 감소가 관찰됐습니다. 반면 LMO 26Ah n=10에서는 예측구간 확대에 따라 검사가 늘었지만 실현가치가 약 $1,226/일 높아져 net도 약 $1,108/일 개선됐습니다. 이는 고정 M9 가정 하에서의 결과 분해이며 원인 효과의 현장 인과 추정은 아닙니다.", "",
      "## ④ 40개 검사 규칙 판단", "",
      "| Dataset | C20 P4 net/일 | C40 P4 net/일 | C60 P4 net/일 | 40개 직접비 | 40개 체임버 시간 | 판단 참고 |",
      "|---|---:|---:|---:|---:|---:|---|"]
    for ds in sorted(p4.dataset.unique()):
      get=lambda n: lookup.get((ds,n,"C_target"))
      vals=[get(n) for n in (20,40,60)]
      v=[fmt(x.net_per_day_mean) if x else "불가" for x in vals]
      rows=pd.read_csv(OUT/"cold_start_acquisition_costs.csv")
      r=rows[(rows.dataset.eq(ds))&(rows.calibration_n.eq(40))].iloc[0]
      lines.append(f"| {ds} | {v[0]} | {v[1]} | {v[2]} | ${r.direct_inspection_cost_usd:,.0f} | {r.required_chamber_hours:.0f} h | {('C40 unavailable' if not vals[1] else 'net gain is not monotone; see paired table')} |")
    lines += ["", "40개 재보정이 가능한 LMO 10/25/26Ah와 LFP 35Ah에서는 40개 결과가 해당 dataset의 최고 순이익 조건이 아니었습니다. LMO 10Ah에서는 target coverage가 올라가고 과대판정이 줄었으나 full/BMS 검사 및 대기가 늘며 P4 net이 기존 LODO보다 감소했습니다. LMO 25Ah n=40은 n=20보다 net이 더 낮았고, n=60에서 일부 회복했습니다. LFP 35Ah n=40은 n=20 대비 조금 나아졌으나 기존 LODO보다 낮았습니다. LMO 26Ah는 10개부터 이미 P4 net이 높았고 40/60의 추가 이득은 작았습니다. 이 데이터만으로 40개 무조건 규칙을 지지할 수 없습니다.", "",
      "직접 확보비용은 n×$26.10이고 40개는 $1,044, 추가 체임버 작업은 320 chamber-hours(2대 기준 순수 가동시간 160시간)입니다. 실제 queue·opportunity cost를 포함한 동적 acquisition 경제성은 미구현이므로 이 비용을 P4 순이익에서 차감해도 이득이 회복된다고 말할 수 없습니다.", "",
      "### 30회 split 및 시뮬레이션 변동", "",
      "운영 비교는 calibration repeat 0을 고정하고 Twin simulation seed 30개를 반복했습니다. 이를 30개 독립 배터리 표본으로 계산하지 않았습니다. calibration split 변동은 원 Phase 1의 30회 split별 coverage/폭/경계 지표를 별도 `p4_prediction_split_variation.csv`에 저장했습니다. 따라서 P4 운영 CI에는 split 변동이 포함되지 않았고, split 0에 조건부입니다.", "",
      "## ⑤ 최종 결론", "",
      "1. **신규 배터리 예측 오류의 P4 영향:** 실제 LODO 기반 handoff의 동일 물리 그룹·SOC 예측을 M9 P4에 넣어 검사율, 과대·과소판정, 순이익, 대기시간 변화를 검증했습니다. 다만 이 결과는 작은 PulseBat holdout 그룹 기반 시뮬레이션입니다.",
      "2. **재보정의 운영 효과:** 모든 조건에서 coverage가 좋아졌다고 P4 운영이 좋아지지는 않았습니다. 일부에서는 과대판정이 줄었지만 넓은 interval과 증가한 BMS/full검사, queue/holding, 보수적 등급 선택에 따른 가치 감소가 P4 net을 낮췄습니다. LMO 26Ah 등 개선 사례도 있어 차종별 차이가 큽니다.",
      "3. **P4 경제성의 조건:** 이 분석의 모든 target 조건에서 P4는 동일 population의 P0보다 net이 높았습니다. 그러나 기존 LODO P4 대비 target recalibration P4 net이 낮아진 조합이 있어 P4 우위의 크기는 예측 오차·불확실성·설비 부하에 따라 달라집니다. 전국 혼합 fleet, 실제 국내 pack, 다른 수요·chamber 조건 검증은 별도입니다.", "",
      "**전체 배터리 vs 신규 차종:** 이 paired design은 비교 목적에 맞춰 각 신규 dataset의 heldout 집단만 운영 Twin에 넣었습니다. 기존차종과 신규차종을 섞은 전체 fleet 결과는 계산하지 않았으므로 전체/신규 집단을 분리한 국가 단위 효과로 확대 해석하지 않습니다.", "",
      "### 생성 파일", "",
      "- `p4_paired_comparison.csv`: condition × Twin replication 운영 결과",
      "- `p4_impact_summary.csv`: policy/method/dataset 조건 요약 및 CI",
      "- `p4_paired_policy_differences.csv`: paired P4 대비 LODO/group/P0 차이와 CI",
      "- `p4_prediction_split_variation.csv`: test physical-group 지표와 calibration split 변동",
      "- `cold_start_acquisition_costs.csv`: calibration 직접비·체임버 시간 feasibility",
      "- `cold_start_recalibration_review.md`: 기존 R-607 구조 검토 및 Experiment B gap",
      "- `validation_tests.md`, `limitations_and_recommendations.md`: 검증·한계 기록", "",
      "## Reproduction", "",
      "```powershell", "uv run python reports/research_reliability/phase4_p4_impact/run_p4_impact.py", "uv run python reports/research_reliability/phase4_p4_impact/validate_outputs.py", "uv run python reports/research_reliability/phase4_p4_impact/build_report.py", "uv run pytest reports/research_reliability/phase4_p4_impact/test_paired_adapter.py -q", "```", "",
      "All new outputs are local. No GitHub push/merge was performed."]
    (OUT/"p4_impact_validation_report.md").write_text("\n".join(lines),encoding="utf-8")


def main():
    raw=pd.read_csv(OUT/"p4_paired_comparison.csv")
    summary=pd.read_csv(OUT/"p4_impact_summary.csv")
    split=pd.read_csv(OUT/"p4_prediction_split_variation.csv")
    differences=paired_diffs(raw)
    write_report(raw,summary,differences,split)
    meta={"sim_reps":int(raw.sim_rep.nunique()),"days":365,"start":"2030-01-01","chambers":2,
          "pool_size":600,"posterior_samples":400,"voi_samples":128,"calibration_split_repeat":0,
          "datasets":sorted(raw.dataset.unique()),"feasible_scenarios":int(raw[["dataset","calibration_n"]].drop_duplicates().shape[0]),
          "handoff":"reports/research_reliability/phase123_validation/phase123_p4_handoff_predictions.parquet",
          "command":"uv run python reports/research_reliability/phase4_p4_impact/run_p4_impact.py"}
    (OUT/"run_metadata.json").write_text(json.dumps(meta,indent=2),encoding="utf-8")


if __name__=="__main__": main()
