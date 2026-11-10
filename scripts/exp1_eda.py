"""Experiment 1 EDA: SOH distributions vs grade thresholds, signal strength by measured SOC.

Run: uv run python scripts/exp1_eda.py   -> reports/figures/fig1-01*, fig1-02*, reports/exp1_eda_stats.csv
"""
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from scipy.stats import spearmanr

from battery_triage import viz

viz.setup()
d = pd.read_parquet("data/derived/features.parquet")
b = d.groupby(["dataset", "battery_id"], as_index=False).SOH.first()
import glob
k = pd.concat([pd.read_csv(f) for f in sorted(glob.glob("data/external/keco_auction/notice_[0-9]*.csv"))
                if not f.endswith("_recycle.csv")])      # reuse notices only (recycling notices have no SOH)
N_KOR = len(k)
k = pd.DataFrame({"dataset": "KOREA", "SOH": k.soh_pct / 100})

ORDER = ["NMC_21Ah", "LMO_26Ah", "LMO_10Ah", "LFP_35Ah", "LMO_25Ah", "NMC_2.1Ah", "KOREA"]
LABEL = {"NMC_21Ah": "NMC 21Ah (BEV)", "LMO_26Ah": "LMO 26Ah (HEV)", "LMO_10Ah": "LMO 10Ah (HEV)",
         "LFP_35Ah": "LFP 35Ah (HEV)", "LMO_25Ah": "LMO 25Ah (PHEV)", "NMC_2.1Ah": "NMC 2.1Ah (실험실)",
         "KOREA": f"국내 공공 매각 {N_KOR}개"}
allb = pd.concat([b[["dataset", "SOH"]], k])

# ---- stats table
def stats(s):
    return pd.Series(dict(n=len(s), median=s.median(), share_lt_060=(s < 0.60).mean(),
                          share_085_pm005=((s - 0.85).abs() <= 0.05).mean(), share_ge_085=(s >= 0.85).mean()))
st = allb.groupby("dataset").SOH.apply(stats).unstack().loc[ORDER]
st.loc["FIELD5_POOLED"] = stats(b[b.dataset != "NMC_2.1Ah"].SOH)
st.round(4).to_csv("reports/exp1_eda_stats.csv")

# ---- fig1-01: strip plot colored by grade
rng = np.random.default_rng(0)
fig, ax = plt.subplots(figsize=(8, 4.4))
ax.axvspan(0.80, 0.90, color="#f0efec", zorder=0)
for i, ds in enumerate(ORDER):
    s = allb.loc[allb.dataset == ds, "SOH"].to_numpy()
    y = i + rng.uniform(-0.28, 0.28, len(s))
    g = np.where(s >= 0.85, "RM", np.where(s >= 0.60, "RU", "RC"))
    for gr in ["RM", "RU", "RC"]:
        m = g == gr
        ax.scatter(s[m], y[m], s=14, color=viz.GRADE_COLORS[gr], alpha=0.85, linewidths=0,
                   label=viz.GRADE_LABELS[gr] if i == 0 else None)
    share = st.loc[ds, "share_085_pm005"]
    ax.text(1.065, i, f"{share:.0%}", va="center", ha="right", fontsize=9, color=viz.TEXT_SECONDARY)
for th in (0.60, 0.85):
    ax.axvline(th, color=viz.TEXT_SECONDARY, lw=1, ls="--")
    ax.text(th, len(ORDER) - 0.35, f" {th:.2f}", fontsize=9, color=viz.TEXT_SECONDARY)
ax.text(1.065, len(ORDER) - 0.35, "0.80~0.90 비율", ha="right", fontsize=8.5, color=viz.TEXT_SECONDARY)
ax.set_yticks(range(len(ORDER)), [LABEL[x] for x in ORDER])
ax.set_xlim(0.40, 1.07); ax.set_ylim(-0.6, len(ORDER) - 0.1); ax.invert_yaxis()
ax.set_xlabel("SOH (지금 용량 ÷ 새것 용량)"); ax.grid(axis="y", visible=False); ax.grid(axis="x", visible=True)
pooled = st.loc["FIELD5_POOLED", "share_085_pm005"]; kor = st.loc["KOREA", "share_085_pm005"]
viz.titled(ax, f"재제조 경계(0.85) 근처 배터리 비율: 국내 공고 {kor:.0%}, 연구 데이터 {pooled:.0%}",
           f"배터리 1개 = 점 1개, 색 = 등급. 회색 띠 = 0.85 ± 0.05. 현장 퇴역 5종 {pooled:.1%}, 국내 {kor:.1%}")
ax.legend(loc="upper left", ncol=1, fontsize=9, borderaxespad=0.2)
viz.source_note(fig, "PulseBat 464개 · 순환자원정보센터 공고 20261104001·20261104033 (F61·F69)")
viz.save(fig, "fig1-01_soh_distribution_vs_thresholds")

# ---- fig1-02: max |Spearman rho| between pulse features and SOH, by measured SOC
U = [f"U{i}" for i in range(1, 22)]
rows = []
for ds, g in d.groupby("dataset"):
    for soc, h in g.groupby("SOC"):
        r = [abs(spearmanr(h[u], h.SOH).statistic) for u in U]
        rows.append((ds, soc, max(r)))
r = pd.DataFrame(rows, columns=["dataset", "SOC", "max_abs_rho"])
r.to_csv("reports/exp1_eda_signal_by_soc.csv", index=False)
fig, ax = plt.subplots(figsize=(8, 4.2))
ax.axvspan(4, 21, color="#f0efec", zorder=0)
ax.text(5, 0.17, "공단 보관 SOC(20% 이하, F14)", fontsize=9, color=viz.TEXT_SECONDARY)
HL = {"LFP_35Ah": viz.HIGHLIGHT[0], "NMC_21Ah": viz.HIGHLIGHT[1]}
for ds in ORDER[:-1]:
    h = r[r.dataset == ds].sort_values("SOC")
    hi = ds in HL
    ax.plot(h.SOC, h.max_abs_rho, color=HL.get(ds, "#c9c8c3"), lw=2.4 if hi else 1.3,
            marker="o", ms=5 if hi else 3, zorder=3 if hi else 2)
    if hi:
        ax.text(50.8, h.max_abs_rho.iloc[-1], LABEL[ds], va="center", fontsize=9, color=viz.TEXT_PRIMARY)
ax.text(50.8, 0.995, "LMO 3종·NMC 2.1Ah", va="center", fontsize=8.5, color=viz.TEXT_SECONDARY)
ax.set_xlim(3, 63); ax.set_ylim(0.15, 1.03); ax.set_xticks(range(5, 55, 5))
ax.set_xlabel("측정 SOC (%)"); ax.set_ylabel("펄스 특징과 SOH의 최대 |상관|")
viz.titled(ax, "낮은 SOC에서 재면 펄스 신호가 약해진다 — LFP와 전기차용 NMC가 특히 그렇다",
           "SOC별로 U1~U21 중 SOH와 가장 강한 스피어만 상관의 절댓값")
viz.source_note(fig, "PulseBat 464개, 직접 계산")
viz.save(fig, "fig1-02_signal_strength_by_soc")
print(st.round(3)); print("saved figures")
