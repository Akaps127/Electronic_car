"""M6 experiment: chambers needed by year (P0 vs P3) and chamber shadow price (lambda for P4).

Run: uv run python scripts/exp3_capacity.py
"""
import math

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

from battery_triage import viz
from battery_triage.m3_inflow.inflow import PackFactory, regional_daily_rate
from battery_triage.m4_voi.voi import Economics, Posterior, voi
from battery_triage.m6_stochastic_plan.saa import make_scenarios, saa_curve
from battery_triage.m7_simulation.sim import CHEM

eco = Economics()
T_EFF = 8 / 0.667                      # chamber hours per full test (decision #5)
RHO_MAX = 0.85                         # planning utilization cap (decision #36)
P_BMS = 0.414
oof = pd.read_parquet("data/derived/m2_oof_predictions.parquet")
fac = PackFactory(oof, ["LMO_10Ah", "NMC_21Ah", "LFP_35Ah", "LMO_25Ah", "LMO_26Ah"])

# ---- gain pool: value of a full test after the cheap tests (pulse, and BMS when available)
rng = np.random.default_rng(42)
gains = []
for i in range(4000):
    p = fac.draw(rng)
    r = np.random.default_rng([42, i])
    post = Posterior(p["q"], r, K=600)
    if p["has_bms"]:
        post.update_bms(p["bms"], eco.sigma_bms)
    gains.append(voi(eco, CHEM[p["dataset"]], post, r)["full"] - eco.c_full)
gains = np.array(gains)
np.save("data/derived/m6_gain_pool.npy", gains)
share_p3 = float((gains > 0).mean())

# ---- SAA stability (2030): N = 50, 100, 200
stab = []
for N in [50, 100, 200]:
    sc = make_scenarios(gains, regional_daily_rate(2030), N, seed=1)
    for row in saa_curve(sc, [1, 2, 3], T_EFF):
        stab.append(dict(N=N, **row))
stab = pd.DataFrame(stab); stab.to_csv("reports/exp3_saa_stability.csv", index=False)

# ---- by year: value of testing captured with k chambers (LP), P0 requirement, shadow price
years = list(range(2025, 2034))
KS = [1, 2, 3, 4, 5, 6, 7, 8, 12, 20]
rows, curves = [], []
for y in years:
    lam = regional_daily_rate(y)
    need_p0 = lam * (1 - P_BMS) * T_EFF / 24             # chamber-equivalents of mandatory full tests
    sc = make_scenarios(gains, lam, 50, seed=y)
    curve = pd.DataFrame(saa_curve(sc, KS, T_EFF))
    full = float(curve.loc[curve.k == 20, "value"].iloc[0])
    curve["share"] = curve.value / full if full > 0 else 1.0
    curve["year"] = y
    curves.append(curve)
    k95 = int(curve.loc[curve.share >= 0.95, "k"].min())
    rows.append(dict(year=y, rate=lam, chambers_p0=math.ceil(need_p0 / RHO_MAX), chambers_select95=k95,
                     share_k2=float(curve.loc[curve.k == 2, "share"].iloc[0]),
                     shadow_k2=float(curve.loc[curve.k == 2, "shadow_price"].iloc[0]),
                     marginal_value_3rd=float(curve.loc[curve.k == 3, "value"].iloc[0] - curve.loc[curve.k == 2, "value"].iloc[0])))
cap = pd.DataFrame(rows); cap.to_csv("reports/exp3_capacity_by_year.csv", index=False)
cv = pd.concat(curves); cv.to_csv("reports/exp3_value_curves.csv", index=False)
print("tested share if unlimited:", round(share_p3, 3))
print(stab.round(2).to_string(index=False)); print(cap.round(2).to_string(index=False))

viz.setup()
fig, ax = plt.subplots(figsize=(7.6, 4.0))
x = np.array(years)
ax.step(x, cap.chambers_p0, where="mid", color=viz.BASELINE_GRAY, lw=2.4, label="현행 P0: BMS 안 되면 전수 정밀검사 (가동률 85% 이하)")
ax.step(x, cap.chambers_select95, where="mid", color=viz.SEQ_BLUE[4], lw=2.4, label="골라서 검사: 검사 가치의 95%를 얻는 최소 대수")
ax.axhline(2, color=viz.GRADE_COLORS["RC"], ls="--", lw=1.2)
ax.text(2024.75, 2.15, "현재 수도권 체임버 2대", fontsize=9, color=viz.GRADE_COLORS["RC"])
for xx, a, b in zip(x, cap.chambers_p0, cap.chambers_select95):
    ax.text(xx, a + 0.25, f"{a}", ha="center", fontsize=8.5, color=viz.TEXT_SECONDARY)
    ax.text(xx, b - 0.6, f"{b}", ha="center", fontsize=8.5, color=viz.SEQ_BLUE[5])
ax.set_xticks(x); ax.set_ylabel("필요 체임버 수"); ax.set_ylim(0, max(cap.chambers_p0.max(), cap.chambers_select95.max()) + 2)
y33 = cap[cap.year == 2033].iloc[0]
viz.titled(ax, f"2033년 체임버: 현행 방식은 {int(y33.chambers_p0)}대, 골라서 검사하면 {int(y33.chambers_select95)}대",
           "수도권 공공 물량, 정밀검사 1회 = 체임버 12시간(8시간 ÷ OEE 0.667), 2단계 LP 시나리오 50개")
ax.legend(loc="upper left", fontsize=9)
viz.source_note(fig, "R-301 · M6 · 결정 #36")
viz.save(fig, "fig5-20_chambers_by_year")

fig, ax = plt.subplots(figsize=(7.6, 4.0))
for y, col in [(2030, viz.SEQ_BLUE[3]), (2033, viz.SEQ_BLUE[5])]:
    c = cv[(cv.year == y) & (cv.k <= 8)]
    ax.plot(c.k, c.share * 100, marker="o", color=col, lw=2.2, label=f"{y}년")
    for k_, s_, lam_ in zip(c.k, c.share, c.shadow_price):
        if k_ == 2:
            ax.text(4.3, 88 if y == 2030 else 80, f"{y}년, 체임버 2대일 때 1시간 가치 ${lam_:.1f}", fontsize=9, color=col)
ax.axhline(95, color=viz.TEXT_SECONDARY, ls="--", lw=1)
ax.set_xlabel("체임버 수"); ax.set_ylabel("검사로 얻을 수 있는 가치 중 확보한 비율 (%)"); ax.set_ylim(0, 105)
viz.titled(ax, "체임버를 늘릴수록 한 대당 얻는 가치는 줄어든다", "검사 순이득이 큰 배터리부터 체임버를 배정한 2단계 LP, 글자 = 체임버 1시간의 그림자 가격")
ax.legend(loc="lower right", fontsize=9)
viz.source_note(fig, "R-302 · reports/exp3_value_curves.csv")
viz.save(fig, "fig5-21_value_vs_chambers")
