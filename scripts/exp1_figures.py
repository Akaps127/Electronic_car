"""Experiment 1 figures from reports/exp1_metrics.csv -> reports/figures/fig5-0x_*.png/svg"""
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

from battery_triage import viz

viz.setup()
m = pd.read_csv("reports/exp1_metrics.csv")
ORDER = ["NMC_21Ah", "LMO_26Ah", "LMO_10Ah", "LFP_35Ah", "LMO_25Ah", "NMC_2.1Ah", "FIELD5_POOLED"]
LABEL = {"NMC_21Ah": "NMC 21Ah", "LMO_26Ah": "LMO 26Ah", "LMO_10Ah": "LMO 10Ah", "LFP_35Ah": "LFP 35Ah",
         "LMO_25Ah": "LMO 25Ah", "NMC_2.1Ah": "NMC 2.1Ah (실험실)", "FIELD5_POOLED": "현장 퇴역 5종 통합"}
cv = m[m["eval"] == "in_dataset_cv"]

# ---- fig5-01 coverage with exact CI, two measurement conditions
fig, ax = plt.subplots(figsize=(7.6, 4.2))
ax.axvline(0.90, color=viz.TEXT_SECONDARY, ls="--", lw=1)
ax.text(0.902, len(ORDER) - 0.45, "목표 0.90", fontsize=9, color=viz.TEXT_SECONDARY)
for j, (mode, col, lab) in enumerate([("random_one", viz.SEQ_BLUE[4], "SOC 무작위"),
                                       ("low_soc", viz.HIGHLIGHT[0], "SOC 20% 이하 (보관 상태)")]):
    s = cv[cv["mode"] == mode].set_index("dataset").loc[ORDER]
    y = np.arange(len(ORDER)) + (j - 0.5) * 0.28
    ax.errorbar(s.coverage, y, xerr=[s.coverage - s.coverage_lo, s.coverage_hi - s.coverage], fmt="o",
                color=col, ms=6, elinewidth=1.6, capsize=0, label=lab)
ax.set_yticks(range(len(ORDER)), [LABEL[x] for x in ORDER]); ax.invert_yaxis()
ax.set_xlim(0.55, 1.01); ax.set_xlabel("90% 예측 범위가 실제 SOH를 담은 비율 (점 = 관측, 선 = 95% 신뢰구간)")
ax.grid(axis="y", visible=False); ax.grid(axis="x", visible=True)
p = cv[(cv["mode"] == "random_one") & (cv.dataset == "FIELD5_POOLED")].iloc[0]
viz.titled(ax, "예측 범위는 약속한 90%를 지킨다 — 보관 상태(저SOC)에서도",
           f"같은 종류 안 교차검증, 통합 {p.coverage:.3f} [{p.coverage_lo:.3f}, {p.coverage_hi:.3f}]. 모든 신뢰구간이 0.90을 포함 (G2 통과)")
ax.legend(loc="lower left", fontsize=9)
viz.source_note(fig, "R-101~R-104 · reports/exp1_metrics.csv")
viz.save(fig, "fig5-01_coverage_by_dataset")

# ---- fig5-02 MAE: same-type CV vs unseen type (leave-one-dataset-out)
lo = m[m["eval"] == "leave_one_dataset_out"].set_index("dataset")
ins = cv[cv["mode"] == "random_one"].set_index("dataset")
ds = [x for x in ORDER if x != "FIELD5_POOLED"]
fig, ax = plt.subplots(figsize=(7.6, 4.0))
for i, x in enumerate(ds):
    a, b = ins.loc[x, "mae_lgb"], lo.loc[x, "mae_lgb"]
    ax.plot([a, b], [i, i], color="#c9c8c3", lw=2, zorder=1)
    ax.scatter([a], [i], color=viz.SEQ_BLUE[4], s=46, zorder=3, label="같은 종류로 학습" if i == 0 else None)
    ax.scatter([b], [i], color=viz.GRADE_COLORS["RC"], s=46, zorder=3, label="처음 보는 종류" if i == 0 else None)
    ax.text(b + 0.004, i, f"×{b / a:.1f}", va="center", fontsize=9, color=viz.TEXT_SECONDARY)
ax.set_yticks(range(len(ds)), [LABEL[x] for x in ds]); ax.invert_yaxis()
ax.set_xlim(0, 0.145); ax.set_xlabel("평균 절대 오차 (SOH)")
ax.grid(axis="y", visible=False); ax.grid(axis="x", visible=True)
ratios = (lo.loc[ds, "mae_lgb"] / ins.loc[ds, "mae_lgb"])
viz.titled(ax, f"처음 보는 종류의 배터리에서는 오차가 {ratios.min():.0f}~{ratios.max():.0f}배 커진다",
           "그래서 펄스 진단은 차종(배터리 종류)별로 보정해서 쓴다 (결정 #31)")
ax.legend(loc="lower right", fontsize=9)
viz.source_note(fig, "R-105 · 데이터셋 하나 빼기 검증")
viz.save(fig, "fig5-02_mae_seen_vs_unseen")

# ---- fig5-03 straddle 0.85 with exact CI
fig, ax = plt.subplots(figsize=(7.6, 3.9))
s = cv[cv["mode"] == "random_one"].set_index("dataset").loc[ORDER]
y = np.arange(len(ORDER))
ax.axvspan(0, 0.10, color="#f0efec", zorder=0)

ax.barh(y, s["straddle_0.85"], height=0.55, color=viz.GRADE_COLORS["RM"], alpha=0.9)
ax.errorbar(s["straddle_0.85"], y, xerr=[s["straddle_0.85"] - s["straddle_0.85_lo"],
            s["straddle_0.85_hi"] - s["straddle_0.85"]], fmt="none", ecolor=viz.TEXT_PRIMARY, elinewidth=1.2)
for yi, v in zip(y, s["straddle_0.85"]):
    ax.text(0.015, yi, f"{v:.0%}", va="center", fontsize=9.5, color="white", fontweight="bold")
ax.set_yticks(y, [LABEL[x] for x in ORDER]); ax.set_ylim(len(ORDER) - 0.5, -0.5); ax.set_xlim(0, 1.0)
ax.set_xlabel("90% 예측 범위가 연구 경계 0.85에 걸친 배터리 비율")
ax.grid(axis="y", visible=False); ax.grid(axis="x", visible=True)
viz.titled(ax, f"빠른 진단만으로는 절반({p['straddle_0.85']:.0%})의 배터리 등급을 확신할 수 없다",
           "연구에서 채택한 0.85 경계(법정 확정 SOH 기준 아님). 이 배터리들이 정밀검사 후보다. 선 = 95% 신뢰구간, 회색 띠 = 10% 미만(선별 가치 작음). 측정 SOC 무작위")
viz.source_note(fig, "R-106 · reports/exp1_metrics.csv")
viz.save(fig, "fig5-03_straddle_085")
print("ratios", ratios.round(1).to_dict())
