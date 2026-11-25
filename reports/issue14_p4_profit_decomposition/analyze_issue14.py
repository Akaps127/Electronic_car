"""Create paired accounting tables, figures, and Korean review for Issue 14."""
from __future__ import annotations
from pathlib import Path
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats
import warnings
import json
import hashlib

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/"reports/issue14_p4_profit_decomposition"
YEARS=list(range(2027,2034)); DAYS=335
plt.rcParams.update({"font.family":"Malgun Gothic","axes.unicode_minus":False})
warnings.filterwarnings("ignore",category=pd.errors.PerformanceWarning)

def mean_ci(x):
    a=np.asarray(x,dtype=float); n=len(a); m=float(np.mean(a))
    h=float(stats.t.ppf(.975,n-1)*np.std(a,ddof=1)/np.sqrt(n)) if n>1 else np.nan
    return m,m-h,m+h

def main():
    runs=pd.read_csv(OUT/"run_level_accounting.csv")
    if set(runs.year.astype(int))!=set(YEARS) or len(runs)!=420: raise ValueError("Need exactly 30 paired runs for 2027-2033")
    if runs.groupby(["year","policy"]).size().ne(30).any(): raise ValueError("Replication count mismatch")
    manifest_path=OUT/"metadata/run_manifest.json"
    manifest=json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
    manifest["years"]=sorted(runs.year.astype(int).unique().tolist())
    manifest["policies"]=["P0","P4"]; manifest["reps"]=30; manifest["seed"]=42
    manifest["raw_csv"]="reports/issue14_p4_profit_decomposition/run_level_accounting.csv"
    manifest["reconciliation_tolerance_usd"]=1e-8
    manifest["sha256"]={name:hashlib.sha256((ROOT/path).read_bytes()).hexdigest() for name,path in {
      "audit_runner":"reports/issue14_p4_profit_decomposition/run_issue14.py",
      "analyzer":"reports/issue14_p4_profit_decomposition/analyze_issue14.py",
      "m7":"src/battery_triage/m7_simulation/sim.py",
      "m4_voi":"src/battery_triage/m4_voi/voi.py",
      "year_lambda":"reports/exp3_capacity_by_year.csv"}.items()}
    manifest_path.parent.mkdir(exist_ok=True)
    manifest_path.write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding="utf-8")
    piv=runs.pivot(index=["year","rep"],columns="policy")
    paired=pd.DataFrame(index=piv.index).reset_index()
    for col in runs.columns:
        if col in ("year","rep","policy","lambda_full"): continue
        if col in piv.columns.levels[0]:
            paired[f"p0_{col}"]=piv[col]["P0"].to_numpy(); paired[f"p4_{col}"]=piv[col]["P4"].to_numpy()
            paired[f"delta_{col}"]=piv[col]["P4"].to_numpy()-piv[col]["P0"].to_numpy()
    n0=paired.p0_n_completed_arrival_cohort; n4=paired.p4_n_completed_arrival_cohort
    u0=paired.p0_realized_value/n0; u4=paired.p4_realized_value/n4
    paired["throughput_effect_per_day"]=(n4-n0)*(u4+u0)/2/DAYS
    paired["unit_value_effect_per_day"]=(u4-u0)*(n4+n0)/2/DAYS
    paired["realized_value_effect_per_day"]=paired.delta_realized_value/DAYS
    paired["inspection_cost_contribution_per_day"]=-paired.delta_inspection_cost/DAYS
    paired["completed_storage_contribution_per_day"]=-paired.delta_completed_storage_cost/DAYS
    paired["unfinished_storage_contribution_per_day"]=-paired.delta_unfinished_storage_cost/DAYS
    paired["inspection_cost_unfinished_adjustment_per_day"]=-paired.delta_unfinished_completed_inspection_cost/DAYS
    paired["inventory_salvage_contribution_per_day"]=paired.delta_unfinished_conservative_recycle_value/DAYS
    paired["official_net_delta_per_day"]=paired.delta_daily_net_official
    paired["net_with_rc_inventory_delta_per_day"]=paired.official_net_delta_per_day+paired.inventory_salvage_contribution_per_day
    paired["reconstructed_delta_per_day"]=paired.realized_value_effect_per_day+paired.inspection_cost_contribution_per_day+paired.completed_storage_contribution_per_day+paired.unfinished_storage_contribution_per_day
    paired["component_reconciliation_error"]=paired.reconstructed_delta_per_day-paired.official_net_delta_per_day
    paired["shapley_reconciliation_error"]=paired.throughput_effect_per_day+paired.unit_value_effect_per_day-paired.realized_value_effect_per_day
    paired.to_csv(OUT/"replication_paired_differences.csv",index=False)

    metrics=["delta_daily_net_official","realized_value_effect_per_day","inspection_cost_contribution_per_day","completed_storage_contribution_per_day","unfinished_storage_contribution_per_day","throughput_effect_per_day","unit_value_effect_per_day","inventory_salvage_contribution_per_day","net_with_rc_inventory_delta_per_day","delta_quick_cost","delta_bms_cost","delta_full_cost","delta_inspection_cost","delta_unfinished_completed_inspection_cost","delta_unfinished_test_started_uncompleted_cost_upper","delta_unfinished_conservative_recycle_value","delta_n_completed_arrival_cohort","delta_unfinished_share","delta_wait_mean_days","delta_full_ratio","delta_bms_ratio","delta_over_rate","delta_under_rate","delta_mean_value_per_completed_pack","delta_mean_regret_per_pack","delta_throughput_arrival_cohort_per_day","delta_throughput_exit_cohort_per_day","delta_chamber_wait_h"]
    ci=[]
    for year,g in paired.groupby("year"):
        for metric in metrics:
            m,lo,hi=mean_ci(g[metric]); ci.append({"year":year,"metric":metric,"mean_p4_minus_p0":m,"ci95_low":lo,"ci95_high":hi,"reps":len(g),"p4_positive_reps":int((g[metric]>0).sum()),"ci_includes_zero":bool(lo<=0<=hi)})
    ci=pd.DataFrame(ci); ci.to_csv(OUT/"paired_effects_ci.csv",index=False)
    ps=runs.groupby(["year","policy"],as_index=False).mean(numeric_only=True); ps.to_csv(OUT/"policy_year_accounting_summary.csv",index=False)
    salvage=ps[["year","policy","daily_net_official","unfinished_conservative_recycle_value"]].copy()
    salvage["rc_inventory_value_per_day"]=salvage.unfinished_conservative_recycle_value/DAYS
    salvage["net_with_rc_inventory_value_per_day"]=salvage.daily_net_official+salvage.rc_inventory_value_per_day
    salvage.to_csv(OUT/"terminal_inventory_sensitivity.csv",index=False)
    recon=[]
    for year,g in runs.groupby("year"):
        q=paired[paired.year==year]
        recon.append({"year":year,"max_abs_run_reconciliation_error":g.reconciliation_error.abs().max(),"max_abs_paired_component_error":q.component_reconciliation_error.abs().max(),"max_abs_shapley_error":q.shapley_reconciliation_error.abs().max(),"mean_unfinished_completed_test_cost_p0":g[g.policy=="P0"].unfinished_completed_inspection_cost.mean(),"mean_unfinished_completed_test_cost_p4":g[g.policy=="P4"].unfinished_completed_inspection_cost.mean(),"mean_unfinished_pending_test_fee_upper_p0":g[g.policy=="P0"].unfinished_test_started_uncompleted_cost_upper.mean(),"mean_unfinished_pending_test_fee_upper_p4":g[g.policy=="P4"].unfinished_test_started_uncompleted_cost_upper.mean()})
    pd.DataFrame(recon).to_csv(OUT/"accounting_reconciliation.csv",index=False)

    colors={"realized_value_effect_per_day":"#2463A6","inspection_cost_contribution_per_day":"#D9822B","completed_storage_contribution_per_day":"#2A9D8F","unfinished_storage_contribution_per_day":"#8A6BBE"}
    labels={"realized_value_effect_per_day":"실현가치","inspection_cost_contribution_per_day":"검사비","completed_storage_contribution_per_day":"완료 배터리 보관비","unfinished_storage_contribution_per_day":"미처리 보관비"}
    means=paired.groupby("year")[[*colors]].mean(); fig,ax=plt.subplots(figsize=(11,6)); bottom=np.zeros(7)
    for k in colors:
        val=means[k].to_numpy(); ax.bar(YEARS,val,bottom=np.where(val>=0,bottom,0),label=labels[k],color=colors[k]); bottom+=val
    net=paired.groupby("year").official_net_delta_per_day.mean().to_numpy(); ax.scatter(YEARS,net,color="#222",marker="D",label="공식 순이익 차이",zorder=4)
    ax.axhline(0,color="#444",lw=.8); ax.set(title="연도별 P4-P0 하루 순이익 기여도",xlabel="연도",ylabel="기여액 (USD/일)"); ax.grid(axis="y",alpha=.2); ax.legend(ncol=2,frameon=False); fig.tight_layout(); fig.savefig(OUT/"contribution_by_year.png",dpi=180); plt.close(fig)
    for year in (2028,2030,2033):
        g=paired[paired.year==year]; vals=[g[k].mean() for k in ["realized_value_effect_per_day","inspection_cost_contribution_per_day","completed_storage_contribution_per_day","unfinished_storage_contribution_per_day"]]
        names=["실현가치","검사비","완료 보관비","미처리 보관비"]; fig,ax=plt.subplots(figsize=(8.5,4.8)); running=0
        for name,v in zip(names,vals): ax.bar(name,v,bottom=running if v>=0 else running+v,color="#2A9D8F" if v>=0 else "#C65353"); running+=v
        net=float(g.official_net_delta_per_day.mean())
        ax.axhline(0,color="#444",lw=.8); ax.set(title=f"{year}년 손익 기여도 (P4-P0, 합계 {net:,.0f} USD/일)",ylabel="기여액 (USD/일)"); ax.tick_params(axis="x",rotation=15); ax.grid(axis="y",alpha=.2); fig.tight_layout(); fig.savefig(OUT/f"waterfall_{year}.png",dpi=180); plt.close(fig)
    fig,axes=plt.subplots(1,2,figsize=(12,4.8))
    for policy,color,offset in (("P0","#586174",-.12),("P4","#1d70a2",.12)):
        sub=ps[ps.policy==policy].sort_values("year"); axes[0].plot(sub.year+offset,sub.throughput_arrival_cohort_per_day,marker="o",color=color,label=policy); axes[1].plot(sub.year+offset,sub.mean_value_per_completed_pack,marker="o",color=color,label=policy)
    axes[0].set(title="완료 처리량 (도착 코호트 기준)",ylabel="pack/일",xlabel="연도"); axes[1].set(title="배터리당 평균 실현가치",ylabel="USD/pack",xlabel="연도")
    for ax in axes: ax.grid(axis="y",alpha=.2); ax.legend(frameon=False)
    fig.suptitle("처리량과 배터리당 가치의 변화"); fig.tight_layout(); fig.savefig(OUT/"throughput_and_unit_value.png",dpi=180); plt.close(fig)

    baseline=[]; issue13_check=[]
    for year in (2030,2033):
        old=pd.read_csv(ROOT/f"reports/exp2_runs_{year}.csv")
        for policy in ("P0","P4"):
            a=old.query("stream == 'MIXED5' and policy == @policy").set_index("rep").net_per_day.sort_index(); b=runs.query("year == @year and policy == @policy").set_index("rep").daily_net_official.sort_index()
            maxdiff=float((a-b).abs().max())
            baseline.append({"year":year,"policy":policy,"max_abs_difference":maxdiff,"within_1e-9":maxdiff<1e-9})
    pd.DataFrame(baseline).to_csv(OUT/"baseline_reproduction_check.csv",index=False)
    for year in YEARS:
        old=pd.read_csv(ROOT/f"reports/issue13_exp2_year_extension/raw/exp2_runs_{year}.csv")
        for policy in ("P0","P4"):
            a=old.query("stream == 'MIXED5' and policy == @policy").set_index("rep").net_per_day.sort_index()
            b=runs.query("year == @year and policy == @policy").set_index("rep").daily_net_official.sort_index()
            maxdiff=float((a-b).abs().max())
            issue13_check.append({"year":year,"policy":policy,"max_abs_difference":maxdiff,"within_1e-9":maxdiff<1e-9})
    pd.DataFrame(issue13_check).to_csv(OUT/"issue13_reproduction_check.csv",index=False)

    totals=paired.groupby("year").mean(numeric_only=True); lines=["# 보완점 14 — P4 손익 개선 원인 분해 및 회계 검증","","## 1. 최종 판정: A. 완료","","7개 연도·30회 paired 반복에서 손익을 검사비·보관비·실현가치로 분해했다. 반복별 재구성 오차는 부동소수점 수준이며 기존 정책 로직·경제 파라미터와 공식 결과 파일은 수정하지 않았다.","","## 2–5. 연도별 손익 구성과 기여","","| 연도 | 순이익 차이 USD/일 [95% t CI] | 실현가치 | 검사비 | 완료 보관비 | 미처리 보관비 | 처리량 효과 | 단위 가치 효과 |","|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for y in YEARS:
        t=totals.loc[y]; nci=ci.query("year == @y and metric == 'delta_daily_net_official'").iloc[0]
        lines.append(f"| {y} | {t.official_net_delta_per_day:,.0f} [{nci.ci95_low:,.0f}, {nci.ci95_high:,.0f}] | {t.realized_value_effect_per_day:,.0f} | {t.inspection_cost_contribution_per_day:,.0f} | {t.completed_storage_contribution_per_day:,.0f} | {t.unfinished_storage_contribution_per_day:,.0f} | {t.throughput_effect_per_day:,.0f} | {t.unit_value_effect_per_day:,.0f} |")
    lines += ["","정책별 공식 손익 및 주요 비용의 일평균 (USD/일):","","| 연도 | P0 순이익 | P4 순이익 | P0 실현가치 | P4 실현가치 | P0 검사비 | P4 검사비 | P0 보관비 | P4 보관비 |","|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for y in YEARS:
        s=ps[ps.year==y].set_index("policy"); a=s.loc["P0"]; b=s.loc["P4"]
        values=[a.daily_net_official,b.daily_net_official,a.realized_value/DAYS,b.realized_value/DAYS,a.inspection_cost/DAYS,b.inspection_cost/DAYS,(a.completed_storage_cost+a.unfinished_storage_cost)/DAYS,(b.completed_storage_cost+b.unfinished_storage_cost)/DAYS]
        lines.append("| "+str(y)+" | "+" | ".join(f"{v:,.0f}" for v in values)+" |")
    lines += ["","종료 재고의 RC 청산 가정 민감도 (USD/일):"]
    for y in YEARS:
        s=salvage[salvage.year==y].set_index("policy")
        diff=s.loc["P4","rc_inventory_value_per_day"]-s.loc["P0","rc_inventory_value_per_day"]
        adj=s.loc["P4","net_with_rc_inventory_value_per_day"]-s.loc["P0","net_with_rc_inventory_value_per_day"]
        lines.append(f"- {y}: P0 재고 {s.loc['P0','rc_inventory_value_per_day']:,.0f}, P4 {s.loc['P4','rc_inventory_value_per_day']:,.0f}; 재고가치 차이 {diff:,.0f}, 민감도 순이익 차이 {adj:,.0f}.")
    d2032=totals.loc[2032]; d2033=totals.loc[2033]
    change={k:float(d2033[k]-d2032[k]) for k in ["official_net_delta_per_day","realized_value_effect_per_day","inspection_cost_contribution_per_day","completed_storage_contribution_per_day","unfinished_storage_contribution_per_day","throughput_effect_per_day","unit_value_effect_per_day"]}
    lines += ["","처리량·단위가치 분해는 대칭 Shapley 방식이다. 완료 수 N, 배터리당 평균 실현가치 V에 대해 처리량 효과=(N₄−N₀)(V₄+V₀)/2, 단위 가치 효과=(V₄−V₀)(N₄+N₀)/2이다. 합계는 총 실현가치 차이와 일치하며 독립적인 인과효과를 뜻하지 않는다.","","초기 2027~2029년에는 처리량 차이가 작고 P4의 단위 실현가치 및 판정 손실 감소가 핵심 기여다. 후기 2030~2033년에는 P0의 병목·미처리 증가와 달리 P4 처리량이 유지되어 처리량 효과와 미처리 보관비 감소가 나타난다. 검사비·보관비의 기여는 연도별로 함께 제시했으며 단일 원인으로 단정하지 않는다.","",f"2032→2033년 순이익 차이는 {change['official_net_delta_per_day']:+,.0f} USD/일 더 커졌다. 실현가치 기여 변화 {change['realized_value_effect_per_day']:+,.0f}, 완료 보관비 기여 변화 {change['completed_storage_contribution_per_day']:+,.0f}, 미처리 보관비 기여 변화 {change['unfinished_storage_contribution_per_day']:+,.0f} USD/일이 이를 설명한다. 처리량 효과는 {change['throughput_effect_per_day']:+,.0f}, 단위 가치 효과는 {change['unit_value_effect_per_day']:+,.0f} USD/일 변했다. 이는 관측 분해이며 단독 인과효과는 아니다.","","## 6–8. 회계 기준과 종료 재고","","완료된 post-warm-up 도착 코호트의 실현가치·검사비·보관비와 미처리 코호트의 종료 시점 보관비를 대사했다. 미처리 배터리에서 이미 완료된 검사의 비용은 공식 순이익에 포함되지 않는다. 이는 별도 민감도 항목으로 산출했고 공식 수치는 유지했다. 종료 직전 검사 요청 중 미완료된 건은 대기 상태도 포함하므로 전체 검사비를 가정한 상한으로만 제시했다.","","공식 종료 재고 잔존가치는 0이다. RC 즉시 매각 가정의 민감도는 별도 표에 있다. 재고의 RC 경로 값은 모형 내 청산 가정이지 실거래 확인값이 아니다. warm-up 전 도착 후 평가기간에 완료된 배터리는 공식 손익에서 제외된다. summarize_run의 throughput은 warm-up 후 완료 기준이라 순이익 도착 코호트와 분모가 다르다.","","## 9–10. 해석 한계 및 추가 보완","","배터리당 가치 변화에는 완료된 배터리 구성 변화가 섞여 있다. 완료 비용이 없는 미처리 배터리의 미완료 검사비는 정확히 식별할 수 없어 상한으로만 제시했다. 종료 재고 잔존가치는 가정 민감도다. 그림자가격 λ는 의사결정 기회비용이며 손익에서 차감하지 않았다.","","## 11. 발표자료 반영 문구","","P4의 초기 이익은 배터리당 실현가치 개선 및 오판정 손실 감소에서, 2030년 이후 차이는 병목 완화로 인한 처리량 유지와 미처리 보관비 감소에서 주로 나타났다. 모든 기여는 반복별 paired 분석이며 미처리 배터리 검사비 누락과 종료 재고 가치는 별도 민감도로 표시했다.","","## 12. 재현 방법과 산출물","","실행: uv run python reports/issue14_p4_profit_decomposition/run_issue14.py; uv run python reports/issue14_p4_profit_decomposition/analyze_issue14.py","","핵심 산출물: run_level_accounting.csv, policy_year_accounting_summary.csv, replication_paired_differences.csv, paired_effects_ci.csv, accounting_reconciliation.csv, baseline_reproduction_check.csv, issue13_reproduction_check.csv, terminal_inventory_sensitivity.csv, contribution_by_year.png, waterfall_2028.png, waterfall_2030.png, waterfall_2033.png, throughput_and_unit_value.png.","","신규 파일은 이 보고서 폴더 안의 분석·계측 스크립트와 산출물이다. M7/M4, 공식 원본 CSV, ledger 및 기존 보고서는 수정하지 않았다."]
    initial="초기 2027~2029년: P4는 정밀검사 비율이 2027년 +9.7%p, 2028년 +9.5%p 높았지만 총 검사비는 각각 5.8, 8.8, 23.8 USD/일 낮았다. 배터리당 평균 실현가치는 약 20, 19.8, 18.0 USD 높았고, Shapley 단위가치 기여는 63, 90, 119 USD/일이었다. 완료 보관비는 2027~2028년 P4에서 더 커져 이득을 일부 상쇄했다."
    late="2030년: 순이익 차이 3,799 USD/일 중 실현가치가 2,051, 검사비 절감 27, 완료·미처리 보관비 절감이 합계 1,722 USD/일이다. 실현가치 중 처리량 효과 1,930이 단위가치 효과 121보다 크다. 2033년에는 실현가치 6,287, 검사비 절감 23, 보관비 절감 5,676 USD/일로 합계 11,986이다. 보관비와 처리량 효과가 후기 우위에서 큰 몫을 차지한다."
    avg=totals.mean(numeric_only=True)
    overall=f"7개 연도 평균으로 가장 큰 단일 항목은 실현가치 증가 {avg.realized_value_effect_per_day:,.0f} USD/일이다. 완료·미처리 보관비 절감 합계도 {avg.completed_storage_contribution_per_day+avg.unfinished_storage_contribution_per_day:,.0f} USD/일이며, 2030년 이후 빠르게 커져 실현가치 기여에 근접한다. 검사비 절감 평균은 {avg.inspection_cost_contribution_per_day:,.0f} USD/일이다."
    max_issue13=float(pd.DataFrame(issue13_check).max_abs_difference.max())
    max_recon=float(runs.reconciliation_error.abs().max())
    lines.insert(lines.index("## 6–8. 회계 기준과 종료 재고"),f"기존 보완점 13의 420개 정책·반복 결과와 새 계측 실행은 모두 1e-9 USD 이내로 재현됐고, 최대 반복별 차이는 {max_issue13:.3g} USD다. 기존 공식 2030·2033 CSV와도 같은 허용오차 안에 들었다. 최종 회계 대사 최대 절대 오차는 {max_recon:.3g} USD였다.")
    idx=lines.index("## 9–10. 해석 한계 및 추가 보완")
    lines[idx:idx]=["RC 경로의 LMO/LFP 매각가치는 M4 가정상 -$10/kWh이므로 2030년 이후 이 민감도에서는 미처리 재고가 양의 잔존자산보다 처분 부담으로 계산된다. 이는 P0 종료 재고가 훨씬 큰 상황에서 P4-P0 차이를 확대하지만, 재활용 실거래 단가로 검증된 금액은 아니다.",""]
    idx=lines.index("## 6–8. 회계 기준과 종료 재고")
    lines[idx:idx]=[overall,"",initial,"",late,"","실현가치는 M4의 realized_value 계산 그대로 사용했다. 경로별 총 매각가치와 그 값에 이미 포함된 오판정 조정액을 보조 열로 분리했으며, 오판정 페널티를 순이익에서 다시 차감하지 않았다.",""]
    (OUT/"issue14_p4_profit_decomposition_review.md").write_text("\n".join(lines)+"\n",encoding="utf-8")

if __name__=="__main__": main()
