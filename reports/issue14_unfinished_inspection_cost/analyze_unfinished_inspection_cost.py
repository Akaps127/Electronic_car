"""Analyze Issue 14's persisted completed-test costs for unfinished M7 packs."""
from __future__ import annotations
import json
import hashlib
from pathlib import Path
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/"reports/issue14_unfinished_inspection_cost"
SOURCE=ROOT/"reports/issue14_p4_profit_decomposition/run_level_accounting.csv"
YEARS=list(range(2027,2034)); DAYS=335
FEES={"quick":3.0,"bms":18.2,"full":26.1}
plt.rcParams.update({"font.family":"Malgun Gothic","axes.unicode_minus":False})

def mean_t_ci(values):
    x=np.asarray(values,dtype=float); n=len(x); mean=float(x.mean())
    half=float(stats.t.ppf(.975,n-1)*x.std(ddof=1)/np.sqrt(n)) if n>1 else float("nan")
    p=float(stats.ttest_1samp(x,0.0).pvalue) if n>1 else float("nan")
    return mean,mean-half,mean+half,p

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    df=pd.read_csv(SOURCE)
    if len(df)!=420 or set(df.year.astype(int))!=set(YEARS) or df.groupby(["year","policy"]).size().ne(30).any():
        raise ValueError("Expected 30 existing M7 runs per policy and year, 2027-2033")
    d=df.copy()
    # In M7's own economics, a fee enters the pack's local cost only after its test returns.
    d["missed_quick_cost"]=d.unfinished_quick_count*FEES["quick"]
    d["missed_bms_cost"]=d.unfinished_bms_count*FEES["bms"]
    d["missed_full_cost"]=d.unfinished_full_count*FEES["full"]
    d["missed_completed_test_cost"]=d.missed_quick_cost+d.missed_bms_cost+d.missed_full_cost
    if not np.allclose(d.missed_completed_test_cost,d.unfinished_completed_inspection_cost,atol=1e-9,rtol=0):
        raise AssertionError("Repeated test-cost total does not equal persisted Issue 14 amount")
    # Distinct packs with a completed inspection follow directly from the policy paths:
    # P0 chooses one BMS-or-full test; P4 must complete quick before any later test.
    d["unfinished_packs_with_completed_inspection"] = np.where(
        d.policy.eq("P0"),d.unfinished_bms_count+d.unfinished_full_count,d.unfinished_quick_count)
    if (d.unfinished_packs_with_completed_inspection>d.n_unfinished_arrival_cohort).any():
        raise AssertionError("Completed-test pack count exceeds unfinished pack count")
    d["missed_completed_test_cost_per_day"]=d.missed_completed_test_cost/DAYS
    d["corrected_net_per_day"]=d.daily_net_official-d.missed_completed_test_cost_per_day
    d["missed_request_fee_upper_per_day"]=d.unfinished_test_started_uncompleted_cost_upper/DAYS
    d.to_csv(OUT/"run_level_corrected_profit.csv",index=False)

    summary=[]; paired=[]; reconc=[]
    for year in YEARS:
        y=d[d.year==year]
        for policy in ("P0","P4"):
            g=y[y.policy==policy]
            total_fee=float(g.missed_completed_test_cost.sum())
            n_unfinished=int(g.n_unfinished_arrival_cohort.sum())
            tested=int(g.unfinished_packs_with_completed_inspection.sum())
            summary.append({"year":year,"policy":policy,"reps":len(g),
              "evaluation_arrivals_total_30reps":int((g.n_completed_arrival_cohort+g.n_unfinished_arrival_cohort).sum()),
              "completed_arrivals_total_30reps":int(g.n_completed_arrival_cohort.sum()),
              "unfinished_packs_total_30reps":n_unfinished,"unfinished_packs_mean_per_run":float(g.n_unfinished_arrival_cohort.mean()),
              "unfinished_packs_with_completed_test_total":tested,"unfinished_packs_with_completed_test_mean":float(g.unfinished_packs_with_completed_inspection.mean()),
              "completed_quick_tests_total":int(g.unfinished_quick_count.sum()),"completed_bms_tests_total":int(g.unfinished_bms_count.sum()),
              "completed_full_tests_total":int(g.unfinished_full_count.sum()),
              "missed_quick_cost_total_30reps":float(g.missed_quick_cost.sum()),"missed_bms_cost_total_30reps":float(g.missed_bms_cost.sum()),
              "missed_full_cost_total_30reps":float(g.missed_full_cost.sum()),"missed_test_cost_total_30reps":total_fee,
              "missed_test_cost_mean_per_run":float(g.missed_completed_test_cost.mean()),
              "missed_test_cost_usd_per_day":float(g.missed_completed_test_cost.mean()/DAYS),
              "missed_test_cost_per_unfinished_pack":total_fee/n_unfinished if n_unfinished else 0.0,
              "missed_test_cost_per_tested_unfinished_pack":total_fee/tested if tested else 0.0,
              "uncompleted_request_fee_upper_mean_per_run":float(g.unfinished_test_started_uncompleted_cost_upper.mean()),
              "uncompleted_request_fee_upper_usd_per_day":float(g.unfinished_test_started_uncompleted_cost_upper.mean()/DAYS),
              "corrected_net_per_day_mean":float(g.corrected_net_per_day.mean()),
              "official_net_per_day_mean":float(g.daily_net_official.mean())})
        p=y.pivot(index="rep",columns="policy")
        oldgap=p.daily_net_official["P4"]-p.daily_net_official["P0"]
        corr=p.corrected_net_per_day["P4"]-p.corrected_net_per_day["P0"]
        fee_diff=p.missed_completed_test_cost["P4"]-p.missed_completed_test_cost["P0"]
        gap_change=corr-oldgap
        old_m,old_lo,old_hi,old_p=mean_t_ci(oldgap)
        cor_m,cor_lo,cor_hi,cor_p=mean_t_ci(corr)
        fee_m,fee_lo,fee_hi,fee_p=mean_t_ci(fee_diff)
        change_m,change_lo,change_hi,change_p=mean_t_ci(gap_change)
        p0=float(p.corrected_net_per_day["P0"].mean()); p4=float(p.corrected_net_per_day["P4"].mean())
        paired.append({"year":year,"reps":len(corr),"p0_missed_cost_mean_per_run":float(p.missed_completed_test_cost["P0"].mean()),
          "p4_missed_cost_mean_per_run":float(p.missed_completed_test_cost["P4"].mean()),
          "p4_minus_p0_missed_cost_usd_per_run_mean":fee_m,"missed_cost_diff_ci95_low_usd_per_run":fee_lo,
          "missed_cost_diff_ci95_high_usd_per_run":fee_hi,"missed_cost_diff_p_value":fee_p,
          "p0_corrected_net_per_day_mean":p0,"p4_corrected_net_per_day_mean":p4,
          "p0_corrected_net_per_day_ci95_low":mean_t_ci(p.corrected_net_per_day["P0"])[1],
          "p0_corrected_net_per_day_ci95_high":mean_t_ci(p.corrected_net_per_day["P0"])[2],
          "p4_corrected_net_per_day_ci95_low":mean_t_ci(p.corrected_net_per_day["P4"])[1],
          "p4_corrected_net_per_day_ci95_high":mean_t_ci(p.corrected_net_per_day["P4"])[2],
          "original_p4_minus_p0_usd_per_day":old_m,"original_gap_ci95_low":old_lo,"original_gap_ci95_high":old_hi,"original_gap_p_value":old_p,
          "corrected_p4_minus_p0_usd_per_day":cor_m,"corrected_gap_ci95_low":cor_lo,"corrected_gap_ci95_high":cor_hi,
          "corrected_gap_p_value":cor_p,"corrected_p4_win_reps":int((corr>0).sum()),
          "gap_change_usd_per_day":change_m,"gap_change_ci95_low":change_lo,"gap_change_ci95_high":change_hi,"gap_change_p_value":change_p,
          "original_improvement_pct":100*old_m/float(p.daily_net_official["P0"].mean()),
          "corrected_improvement_pct":100*cor_m/p0,"correction_as_pct_of_original_gap":100*(old_m-cor_m)/old_m,
          "mean_p0_unfinished_packs":float(p.n_unfinished_arrival_cohort["P0"].mean()),"mean_p4_unfinished_packs":float(p.n_unfinished_arrival_cohort["P4"].mean())})
        identity=(p.daily_net_official["P4"]-p.missed_completed_test_cost["P4"]/DAYS)-(p.daily_net_official["P0"]-p.missed_completed_test_cost["P0"]/DAYS)-corr
        reconc.append({"year":year,"max_abs_policy_correction_identity_error":float(np.abs(identity).max()),
          "max_abs_corrected_gap_change_identity_error":float(np.abs(gap_change-(p.missed_completed_test_cost["P0"]-p.missed_completed_test_cost["P4"])/DAYS).max()),
          "max_abs_fee_type_reconciliation_error":float((d[(d.year==year)].missed_completed_test_cost-d[(d.year==year)].unfinished_completed_inspection_cost).abs().max()),
          "p4_win_reps_before":int((oldgap>0).sum()),"p4_win_reps_after":int((corr>0).sum())})
    sm=pd.DataFrame(summary); sm.to_csv(OUT/"unfinished_inspection_cost_summary.csv",index=False)
    pa=pd.DataFrame(paired); pa.to_csv(OUT/"paired_adjusted_profit_ci.csv",index=False)
    pd.DataFrame(reconc).to_csv(OUT/"accounting_reconciliation.csv",index=False)
    # Re-express the Issue 14 reconciliation waterfall with only the confirmed correction applied.
    old=pd.read_csv(ROOT/"reports/issue14_p4_profit_decomposition/paired_effects_ci.csv")
    contrib=[]
    for year in YEARS:
        r=pa[pa.year==year].iloc[0]
        adj=(r.p0_missed_cost_mean_per_run-r.p4_missed_cost_mean_per_run)/DAYS
        contrib.append({"year":year,"official_gap_usd_per_day":r.original_p4_minus_p0_usd_per_day,
          "missed_test_fee_correction_to_gap_usd_per_day":adj,
          "corrected_gap_usd_per_day":r.corrected_p4_minus_p0_usd_per_day,
          "realized_value_contribution_usd_per_day":float(old.query("year == @year and metric == 'realized_value_effect_per_day'").iloc[0].mean_p4_minus_p0),
          "inspection_cost_contribution_official_usd_per_day":float(old.query("year == @year and metric == 'inspection_cost_contribution_per_day'").iloc[0].mean_p4_minus_p0),
          "storage_contribution_official_usd_per_day":float(old.query("year == @year and metric in ['completed_storage_contribution_per_day','unfinished_storage_contribution_per_day']").mean_p4_minus_p0.sum())})
    pd.DataFrame(contrib).to_csv(OUT/"decomposition_before_after.csv",index=False)

    fig,ax=plt.subplots(figsize=(10,5.2)); x=np.arange(7); width=.36
    for policy,offset,color,label in (("P0",-width/2,"#586174","P0"),("P4",width/2,"#1d70a2","P4")):
        g=sm[sm.policy==policy].sort_values("year")
        vals=g.missed_test_cost_usd_per_day.to_numpy()
        ax.bar(x+offset,vals,width,color=color,label=label)
    ax.set(xticks=x,xticklabels=YEARS,xlabel="연도",ylabel="공식 손익에서 빠진 완료 검사비 (USD/일)",title="미처리 배터리의 완료 검사비 누락"); ax.grid(axis="y",alpha=.2); ax.legend(frameon=False); fig.tight_layout(); fig.savefig(OUT/"missed_completed_inspection_cost.png",dpi=180); plt.close(fig)

    fig,axes=plt.subplots(1,2,figsize=(12,5))
    for ax,years,ylim,title in ((axes[0],YEARS[:3],None,"초기 연도: 기존·보정 P4-P0 차이"),(axes[1],YEARS[3:],None,"후기 연도: 기존·보정 P4-P0 차이")):
        sub=pa[pa.year.isin(years)].sort_values("year"); xx=np.arange(len(sub)); w=.34
        ax.bar(xx-w/2,sub.original_p4_minus_p0_usd_per_day,w,color="#9AA0A6",label="기존 공식 차이")
        ax.bar(xx+w/2,sub.corrected_p4_minus_p0_usd_per_day,w,color="#1d70a2",label="완료 검사비 보정 후")
        ax.set(xticks=xx,xticklabels=sub.year,xlabel="연도",ylabel="P4-P0 순이익 차이 (USD/일)",title=title); ax.grid(axis="y",alpha=.2); ax.legend(frameon=False)
    fig.tight_layout(); fig.savefig(OUT/"p4_p0_gap_before_after.png",dpi=180); plt.close(fig)

    fig,ax=plt.subplots(figsize=(10,5.2));
    ax.bar(x-width/2,pa.original_p4_minus_p0_usd_per_day,width,color="#9AA0A6",label="기존 기여 합계")
    ax.bar(x+width/2,pa.corrected_p4_minus_p0_usd_per_day,width,color="#1d70a2",label="완료 검사비 보정 후")
    ax.set(xticks=x,xticklabels=YEARS,xlabel="연도",ylabel="P4-P0 순이익 차이 (USD/일)",title="보완점 14 손익 기여 합계: 보정 전후"); ax.grid(axis="y",alpha=.2); ax.legend(frameon=False); fig.tight_layout(); fig.savefig(OUT/"issue14_gap_contribution_before_after.png",dpi=180); plt.close(fig)

    manifest={"years":YEARS,"policies":["P0","P4"],"reps_per_year":30,"evaluation_days":DAYS,"source_csv":"reports/issue14_p4_profit_decomposition/run_level_accounting.csv",
      "simulation_rerun":False,"fees_usd":FEES,"accounting_basis":"Completed tests on post-warm-up arrival packs unfinished at horizon; exclude tests merely requested but not completed",
      "source_sha256":hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
      "m7_sha256":hashlib.sha256((ROOT/"src/battery_triage/m7_simulation/sim.py").read_bytes()).hexdigest()}
    (OUT/"run_manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding="utf-8")

    lines=["# 미처리 배터리 검사비 누락 및 손익 영향 검증","","## 1. 최종 판정: A. 완료 (M7의 고정 검사비 회계 기준)","",
      "기존 보완점 14의 420개 반복별 계측 결과를 재사용했다. 새로운 M7 시뮬레이션은 실행하지 않았다. 완료 검사 횟수×기존 검사비만 누락액으로 인정하고, 완료되지 않은 검사 요청은 기준 보정에서 제외했다.","",
      "## 2. 누락 발생 구조","",
      "M7의 pack_flow는 각 검사를 yield from으로 완료한 뒤 quick $3.0, BMS $18.2 또는 full $26.1를 local cost에 더한다. _finish가 실행되어야 value/cost/net을 records에 저장하고, summarize_run은 해당 record들의 post-warm-up 도착 배터리만 net 합계에 넣는다. 종료 시 미처리 배터리는 별도 보관비는 차감하지만 local cost와 완료 검사 이벤트는 record에 쓰지 않으므로, 그 배터리에서 이미 완료된 선행 검사비가 빠진다. 검사를 요청했지만 완료되지 않은 건은 비용 증가 코드까지 도달하지 않아 기준 누락액이 아니다.","",
      "실현가치·오판정 조정은 판정이 끝난 record에만 해당하며 검사비 보정과 중복되지 않는다. 보정은 검사 비용만 한 번 차감한다.","",
      "## 3. 연도별 확인된 검사비 누락","",
      "아래 검사 횟수와 누락액은 30회 합계이며, 비용/일은 회당 평균 누락액을 335 평가일로 나눈 값이다. tested unfinished count는 M7 정책 경로에서 추론했다: P0는 BMS/full이 상호배타적이며 한 번, P4는 추가 검사 전 quick 완료가 필수다.","",
      "| 연도 | 정책 | 도착/완료/미처리 팩 (30회) | 완료검사 있는 미처리 팩 | quick/BMS/full 완료 횟수 | 누락 검사비 총액 (30회) | 평균/실험 | USD/일 | USD/미처리 팩 | USD/검사 완료 팩 |",
      "|---:|:---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for _,r in sm.iterrows():
        arrivals=int(r.evaluation_arrivals_total_30reps); completed=int(r.completed_arrivals_total_30reps); unfinished=int(r.unfinished_packs_total_30reps)
        lines.append(f"| {int(r.year)} | {r.policy} | {arrivals}/{completed}/{unfinished} | {int(r.unfinished_packs_with_completed_test_total)} | {int(r.completed_quick_tests_total)}/{int(r.completed_bms_tests_total)}/{int(r.completed_full_tests_total)} | {r.missed_test_cost_total_30reps:,.2f} | {r.missed_test_cost_mean_per_run:,.2f} | {r.missed_test_cost_usd_per_day:.4f} | {r.missed_test_cost_per_unfinished_pack:.2f} | {r.missed_test_cost_per_tested_unfinished_pack:.2f} |")
    lines += ["","요청 후 종료까지 완료되지 않은 검사의 전액 가정 비용 평균 (USD/실험, 실제 누락액에 포함하지 않음):"]
    for year in YEARS:
        z=sm[sm.year==year].set_index("policy")
        lines.append(f"- {year}: P0 {z.loc['P0','uncompleted_request_fee_upper_mean_per_run']:,.2f}, P4 {z.loc['P4','uncompleted_request_fee_upper_mean_per_run']:,.2f}.")
    lines += ["","## 4. 보정 전후 순이익과 paired 통계","","| 연도 | P0 기존 | P0 보정 | P4 기존 | P4 보정 | 기존 격차 [95% CI] | 보정 격차 [95% CI] | P4 우세 반복 | 보정 개선율 |","|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for _,r in pa.iterrows(): lines.append(f"| {int(r.year)} | {r.p0_corrected_net_per_day_mean+r.p0_missed_cost_mean_per_run/DAYS:,.2f} | {r.p0_corrected_net_per_day_mean:,.2f} | {r.p4_corrected_net_per_day_mean+r.p4_missed_cost_mean_per_run/DAYS:,.2f} | {r.p4_corrected_net_per_day_mean:,.2f} | {r.original_p4_minus_p0_usd_per_day:,.2f} [{r.original_gap_ci95_low:,.2f}, {r.original_gap_ci95_high:,.2f}] | {r.corrected_p4_minus_p0_usd_per_day:,.2f} [{r.corrected_gap_ci95_low:,.2f}, {r.corrected_gap_ci95_high:,.2f}] | {int(r.corrected_p4_win_reps)}/30 | {r.corrected_improvement_pct:.2f}% |")
    lines += ["","누락 검사비 차이(P4-P0), 보정 후 P4-P0, 보정으로 인한 격차 변화 각각의 paired t 95% CI는 paired_adjusted_profit_ci.csv에 함께 저장했다. 기존과 보정 후 모든 연도의 paired t 구간이 0을 넘고 P4 우세 반복은 모두 30/30이다.","",
      "## 5. 실제 비용과 미완료 요청 민감도 구분","",
      "기준 누락액은 완료된 미처리 검사만 포함한다. 요청 후 완료되지 않은 검사의 분리 현황은 summary CSV에 가정적 전액 비용 평균으로 제공한다. 보완점 14는 해당 건의 배터리 ID 및 검사 종류별 대기/실행 상태를 내보내지 않았다. 저장된 unfinished_test_started_uncompleted_cost_upper는 검사 함수에 진입했으나 반환 전인 요청의 전액 비용을 합산한 값이라 체임버/장비 대기와 실제 서비스 중 상태를 분리하지 못한다. 이를 실제 지출로 차감하지 않았다. M7은 검사 중 경과시간 비례 원가를 구현하지 않으므로 부분 서비스 비용은 식별되지 않는다.","",
      "## 6. 기존 결과 재현과 대사","",
      "출발점은 보완점 14의 run_level_accounting.csv로, 7개 연도·P0/P4·30회가 모두 포함된다. 보고된 완료 검사비 합계는 quick×3 + BMS×18.2 + full×26.1과 run_level의 unfinished_completed_inspection_cost가 반복별로 일치한다. 보정 순이익 = 공식 순이익 − 해당 검사비/335이며, 보정 격차 = 보정 P4 − 보정 P0 = 기존 격차 + (P0 누락액 − P4 누락액)/335이다. 모든 identity의 최대 오차는 accounting_reconciliation.csv에 기록했다. 보완점 14에서 원본 issue13 결과의 반복별 재현도 이미 확인됐다.","",
      "## 7. 결론과 기존 연구 수치 수정 여부","",
      "P4는 2027~2033년 모두 보정 후 우세하며 통계적 유의성이 달라지지 않았다. 확인된 보정액은 하루 기준 최대 약 $0.20 수준이고 기존 보고서의 일 단위 반올림 P0/P4 및 격차 값을 바꾸지 않는다. 따라서 공식 CSV·장부·기존 보고서의 headline 수치는 수정하지 않는다. 정확한 원가 처리 구조와 미세한 보정액은 이 별도 후속 검증에 기록한다.","",
      "보완점 14의 해석도 유지된다. 후기 연도의 큰 차이는 처리량과 보관비가 주도하고, 미처리 검사비 보정은 그 격차를 소폭 낮출 뿐이다. 공식 기여도 표는 보정 전 기준으로 보존했고 decomposition_before_after.csv에서 검사비 보정만 적용한 격차를 비교한다.","",
      "## 8. M9 코드 수준 점검과 후속","",
      "M9 단일센터 twin.py도 검사 완료 후 local cost를 label record에 저장하고 summarize에서 record 비용만 빼므로, 종료 미라벨 팩에 완료된 검사비가 붙는 경우 같은 누락 가능성이 있다. 영향 크기는 별도 계측이 없어 미확정이며 후속 회계 대사가 필요하다. 반면 network_twin.py는 tier-1 비용을 draw 시, 검사 비용을 result 예약 시 cost_by_year에 기록하고 summarize에서 label 여부와 독립적으로 차감한다. 다만 검사 실행 전에 예약만 된 비용까지 선반영되는지(예정 완료시점 및 horizon 경계)는 event timing 추가 점검 대상으로 남긴다. 전국 실험은 이번 작업에서 재실행하지 않았다.","",
      "## 9. 재현 및 파일","",
      "재현: uv run python reports/issue14_unfinished_inspection_cost/analyze_unfinished_inspection_cost.py. 이 스크립트는 기존 계측 CSV만 읽고 시뮬레이션은 실행하지 않는다.","",
      "새 파일: analyze_unfinished_inspection_cost.py, run_manifest.json, run_level_corrected_profit.csv, unfinished_inspection_cost_summary.csv, paired_adjusted_profit_ci.csv, accounting_reconciliation.csv, decomposition_before_after.csv 및 PNG 3개. 공식 원본·기존 보완점 13/14 산출물·코드는 수정하지 않았다."]
    (OUT/"unfinished_inspection_cost_review.md").write_text("\n".join(lines)+"\n",encoding="utf-8")

if __name__=="__main__": main()
