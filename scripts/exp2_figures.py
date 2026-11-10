"""Experiment 2/3 figures + statistics from reports/exp2_runs_<year>.csv (SimPy, 30 reps, CRN).

Out: fig5-11, fig5-12, fig5-13, reports/exp2_summary.csv, reports/exp2_paired.csv (paired diffs vs P0, rep check #24)
"""
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

from battery_triage import viz

POL = ["P0", "P1", "P2", "P3", "P4", "UB"]
NAME = {"P0": "현행\nP0", "P1": "빠른 검사만\nP1", "P2": "범위 규칙\nP2", "P3": "정보가치\nP3",
        "P4": "혼잡 인지\nP4", "UB": "상한"}
runs = pd.concat([pd.read_csv(f"reports/exp2_runs_{y}.csv") for y in (2030, 2033)])
KPI = ["net_per_day", "throughput", "wait_mean_days", "unfinished_share", "full_ratio", "bms_ratio", "over_rate",
       "under_rate", "net_per_pack"]
summ = runs.groupby(["year", "stream", "policy"])[KPI].agg(["mean", "std", "count"])
summ.columns = ["_".join(c) for c in summ.columns]
summ = summ.reset_index(); summ.to_csv("reports/exp2_summary.csv", index=False)

# paired differences vs P0 (same rep = same arrivals and packs)
rows = []
for (y, st), g in runs.groupby(["year", "stream"]):
    piv = g.pivot(index="rep", columns="policy", values="net_per_day")
    for p in POL[1:]:
        d = piv[p] - piv["P0"]
        hw = 1.96 * d.std(ddof=1) / np.sqrt(len(d))
        rows.append(dict(year=y, stream=st, policy=p, diff=d.mean(), ci_lo=d.mean() - hw, ci_hi=d.mean() + hw,
                         rel_halfwidth=hw / abs(d.mean()) if d.mean() != 0 else np.inf, reps=len(d)))
paired = pd.DataFrame(rows); paired.to_csv("reports/exp2_paired.csv", index=False)

viz.setup()
# ---- fig5-11 net per day by policy, MIXED5, two years
fig, axes = plt.subplots(1, 2, figsize=(10.4, 4.3), sharey=False)
for ax, y in zip(axes, (2030, 2033)):
    s = summ[(summ.year == y) & (summ.stream == "MIXED5")].set_index("policy").loc[POL]
    ci = 1.96 * s.net_per_day_std / np.sqrt(s.net_per_day_count)
    cols = [viz.POLICY_COLORS[p] for p in POL]
    bars = ax.bar(range(len(POL)), s.net_per_day_mean, color=cols, width=0.62, yerr=ci, capsize=0,
                  error_kw=dict(elinewidth=1.4, ecolor=viz.TEXT_PRIMARY))
    bars[-1].set_hatch("//"); bars[-1].set_facecolor("none"); bars[-1].set_edgecolor(viz.BASELINE_GRAY)
    for i, p in enumerate(POL):
        v = s.loc[p, "net_per_day_mean"]; over = s.loc[p, "over_rate_mean"]
        ax.text(i, v + max(s.net_per_day_mean) * 0.03, f"${v:,.0f}", ha="center", fontsize=8.5)
        if p == "P1":
            ax.text(i, v + max(s.net_per_day_mean) * 0.10, f"과대 판정 {over:.1%}", ha="center", fontsize=8,
                    color=viz.GRADE_COLORS["RC"], fontweight="bold")
    ax.set_xticks(range(len(POL)), [NAME[p] for p in POL], fontsize=8.5)
    ax.set_ylim(0, max(s.net_per_day_mean) * 1.2)
    ax.set_title(f"{y}년 (수도권 하루 {runs[runs.year == y].arrivals_per_day.mean():.1f}개)", fontsize=11, loc="left")
    ax.set_ylabel("하루 순이익 (USD)")
p30 = summ[(summ.year == 2030) & (summ.stream == "MIXED5")].set_index("policy")
p33 = summ[(summ.year == 2033) & (summ.stream == "MIXED5")].set_index("policy")
r33 = p33.loc["P4", "net_per_day_mean"] / p33.loc["P0", "net_per_day_mean"]
fig.suptitle(f"혼잡을 아는 정보가치 정책(P4)이 현행보다 2030년 {p30.loc['P4','net_per_day_mean']/p30.loc['P0','net_per_day_mean']:.1f}배, "
             f"2033년 {r33:.1f}배 번다", x=0.01, ha="left", fontsize=13, fontweight="bold")
fig.text(0.01, 0.9, "현장 퇴역 5종 혼합, 30회 반복 평균 ± 95% CI, 같은 배터리·같은 순서(공통 난수). 빗금 = 정답을 안다고 가정한 상한. P4 과대 판정 0.5%, P1은 약 5%",
         fontsize=9, color=viz.TEXT_SECONDARY)
fig.subplots_adjust(top=0.8)
viz.source_note(fig, "R-202 · reports/exp2_summary.csv")
viz.save(fig, "fig5-11_policy_net_value")

# ---- fig5-12 operations: wait, full-test share, unfinished share (MIXED5)
fig, axes = plt.subplots(1, 3, figsize=(11, 3.8))
for ax, (k, lab, fmt) in zip(axes, [("wait_mean_days", "평균 체류 (일)", "{:.1f}"), ("full_ratio", "정밀검사 비율", "{:.0%}"),
                                    ("unfinished_share", "기간 끝까지 미처리 비율", "{:.0%}")]):
    for j, (y, alpha) in enumerate([(2030, 0.55), (2033, 1.0)]):
        s = summ[(summ.year == y) & (summ.stream == "MIXED5")].set_index("policy").loc[POL[:-1]]
        x = np.arange(len(POL) - 1) + (j - 0.5) * 0.36
        ax.bar(x, s[f"{k}_mean"], width=0.34, color=[viz.POLICY_COLORS[p] for p in POL[:-1]], alpha=alpha)
    ax.set_xticks(range(len(POL) - 1), [p for p in POL[:-1]]); ax.set_title(lab, fontsize=11, loc="left")
fig.text(0.01, 0.86, "각 정책의 연한 막대 = 2030년, 진한 막대 = 2033년 (현장 퇴역 5종 혼합, 30회 평균)", fontsize=9, color=viz.TEXT_SECONDARY)
fig.suptitle("현행과 P3는 정밀검사가 몰려 배터리가 쌓인다 — P4는 꼭 필요한 검사만 해서 막히지 않는다",
             x=0.01, ha="left", fontsize=12.5, fontweight="bold")
fig.subplots_adjust(top=0.78, wspace=0.3)
viz.source_note(fig, "R-203 · reports/exp2_summary.csv")
viz.save(fig, "fig5-12_operations_kpis")

# ---- fig5-13 gain of P4 over P0 by chemistry stream (paired CI)
fig, ax = plt.subplots(figsize=(7.6, 4.0))
streams = ["MIXED5", "NMC_21Ah", "LMO_10Ah", "LMO_25Ah", "LMO_26Ah", "LFP_35Ah"]
for j, (y, col) in enumerate([(2030, viz.SEQ_BLUE[3]), (2033, viz.SEQ_BLUE[5])]):
    pp = paired[(paired.year == y) & (paired.policy == "P4")].set_index("stream").loc[streams]
    yy = np.arange(len(streams)) + (j - 0.5) * 0.3
    ax.errorbar(pp["diff"], yy, xerr=[pp["diff"] - pp.ci_lo, pp.ci_hi - pp["diff"]], fmt="o", color=col, ms=6, label=f"{y}년")
ax.axvline(0, color=viz.TEXT_PRIMARY, lw=1)
ax.set_yticks(range(len(streams)), ["5종 혼합"] + [s.replace("_", " ") for s in streams[1:]]); ax.invert_yaxis()
ax.set_xlabel("P4 − 현행 P0 하루 순이익 (USD, 대응 비교 95% CI)")
ax.grid(axis="y", visible=False); ax.grid(axis="x", visible=True)
neg = int((paired[(paired.policy == "P4")]["ci_hi"] <= 0).sum())
viz.titled(ax, "모든 배터리 종류에서 제안 방식이 현행보다 낫다" if neg == 0 else f"{neg}개 조건에서 현행보다 낫지 않다",
           "배터리 종류별 단독 스트림 (결정 #25)")
ax.legend(fontsize=9, loc="lower right")
viz.source_note(fig, "R-204 · reports/exp2_paired.csv")
viz.save(fig, "fig5-13_gain_by_chemistry")

print(summ[summ.stream == "MIXED5"][["year", "policy", "net_per_day_mean", "throughput_mean", "wait_mean_days_mean",
                                      "full_ratio_mean", "over_rate_mean", "under_rate_mean", "unfinished_share_mean"]]
      .round(3).to_string(index=False))
print(paired[paired.stream == "MIXED5"].round(3).to_string(index=False))
print("max rel half-width (P4 vs P0):", paired[paired.policy == "P4"].rel_halfwidth.max().round(3))
