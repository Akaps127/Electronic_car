"""Experiment 4 DOE analysis: 200 Latin-hypercube points x 6 policies x 30 reps (digital twin, 2027-2033).

Responses per point (mean over reps, common random numbers):
  gain    = P4 - P0 net USD/day (paired by rep)       -> is the proposal better than the current rule?
  over4   = P4 high-grade misgrade rate                 -> research quality criterion 5% (decision #34)
  eff4    = P4 / UB net                                 -> share of the perfect-information upper bound
Analysis: second-order response surface (main + quadratic + two-way interactions, factors scaled to [-1, 1]) by
least squares; factor importance = drop in R^2 when every term containing the factor is removed (type-II style);
2-D map of the fitted gain over the two most important factors (others at their centre).
Run: uv run python scripts/exp4_doe_analysis.py
"""
from itertools import combinations

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from battery_triage import viz

LABEL = {"vol_mult": "물량 배수", "p_bms": "BMS 가능 비율", "miscal": "예측 과신 배수", "chambers": "체임버 수",
         "shifts": "교대 수", "p_fail": "고장률", "batch_mean": "트럭 묶음 크기", "v_ru_mult": "매각 예정가 대비 재사용 가치 배수",
         "hold_mult": "보관비 배수", "penalty_mult": "오판정 페널티 배수"}

d = pd.read_csv("reports/exp4_doe_design.csv")
t = pd.read_csv("reports/exp4_doe.csv")
F = [c for c in d.columns if c != "point"]

w = t.pivot_table(index=["point", "rep"], columns="policy", values="net_per_day")
o = t.pivot_table(index=["point", "rep"], columns="policy", values="over_rate")
g = (w.P4 - w.P0).groupby("point")
res = pd.DataFrame({"gain": g.mean(), "gain_ci": 1.96 * g.std() / np.sqrt(g.count()),
                    "over4": o.P4.groupby("point").mean(), "over1": o.P1.groupby("point").mean(),
                    "eff4": (w.P4 / w.UB).groupby("point").mean(), "p4_minus_p1": (w.P4 - w.P1).groupby("point").mean(),
                    "net_P0": w.P0.groupby("point").mean(), "net_P4": w.P4.groupby("point").mean(),
                    "best_feasible": None}).reset_index()
# best policy at each point under the research 5% criterion, excluding the upper bound
legal = []
for p_, sub in t[t.policy != "UB"].groupby("point"):
    m = sub.groupby("policy").agg(net=("net_per_day", "mean"), over=("over_rate", "mean"))
    m = m[m.over <= 0.05]
    legal.append(m.net.idxmax() if len(m) else "none")
res["best_feasible"] = legal
res = res.merge(d, on="point")
res.to_csv("reports/exp4_doe_points.csv", index=False)

# ---- response surface
lo = {f: d[f].min() for f in F}; hi = {f: d[f].max() for f in F}
Z = pd.DataFrame({f: 2 * (d[f] - lo[f]) / (hi[f] - lo[f]) - 1 for f in F})
QUAD = {f: Z[f].nunique() > 2 for f in F}          # quadratic term only for factors with > 2 levels


def design(Z, drop=None):
    cols, names = [np.ones(len(Z))], ["1"]
    for f in F:
        if f == drop:
            continue
        cols.append(Z[f].to_numpy()); names.append(f)
        if QUAD[f]:
            cols.append(Z[f].to_numpy() ** 2); names.append(f + "^2")
    for a, b in combinations(F, 2):
        if drop in (a, b):
            continue
        cols.append((Z[a] * Z[b]).to_numpy()); names.append(f"{a}*{b}")
    return np.column_stack(cols), names


def fit(y, drop=None):
    X, names = design(Z, drop)
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    r2 = 1 - ((y - X @ beta) ** 2).sum() / ((y - y.mean()) ** 2).sum()
    return beta, names, r2


rows = []
for resp in ["gain", "over4", "eff4"]:
    y = res.sort_values("point")[resp].to_numpy()
    beta, names, r2 = fit(y)
    for f in F:
        rows.append(dict(response=resp, factor=f, r2_full=r2, r2_drop=r2 - fit(y, drop=f)[2]))
imp = pd.DataFrame(rows)
imp["share"] = imp.r2_drop / imp.groupby("response").r2_drop.transform("sum")
imp.to_csv("reports/exp4_doe_importance.csv", index=False)

# headline numbers
n = len(res)
summary = dict(points=n, runs=len(t), gain_pos_sig=int(((res.gain - res.gain_ci) > 0).sum()),
               gain_min=float(res.gain.min()), gain_median=float(res.gain.median()),
               over4_gt5=int((res.over4 > 0.05).sum()), over1_gt5=int((res.over1 > 0.05).sum()),
               best_is_P4=int((res.best_feasible == "P4").sum()),
               eff4_median=float(res.eff4.median()), r2_gain=float(imp[imp.response == "gain"].r2_full.iloc[0]),
               r2_over4=float(imp[imp.response == "over4"].r2_full.iloc[0]))
pd.Series(summary).to_csv("reports/exp4_doe_summary.csv")
print(pd.Series(summary).round(3).to_string())
print(imp.pivot(index="factor", columns="response", values="share").round(3).sort_values("gain", ascending=False))
print(res.best_feasible.value_counts())

# ---- figures
viz.setup()
fig, (a1, a2) = plt.subplots(1, 2, figsize=(12.4, 4.4), gridspec_kw=dict(wspace=0.75))
for ax, resp, what, sub in [(a1, "gain", "제안의 이득을 가장 크게 좌우", "P4 − 현행 하루 순이익의 응답표면, 요인별 설명 몫"),
                            (a2, "over4", "과대 판정을 가장 크게 좌우", "P4 과대 판정률의 응답표면, 요인별 설명 몫")]:
    s = imp[imp.response == resp].sort_values("share")
    title = f"{what}: {LABEL[s.factor.iloc[-1]]} ({s.share.iloc[-1]:.0%})"
    cols = [viz.POLICY_COLORS["P4"] if x == s.factor.iloc[-1] else viz.SEQ_BLUE[2] for x in s.factor]
    ax.barh([LABEL[f] for f in s.factor], s.share * 100, color=cols, height=0.62)
    for yi, v in enumerate(s.share * 100):
        ax.text(v + 0.8, yi, f"{v:.0f}%", va="center", fontsize=8.8, color=viz.TEXT_SECONDARY)
    ax.set_xlim(0, max(s.share * 100) * 1.18); ax.grid(axis="y", visible=False); ax.grid(axis="x", visible=True)
    ax.set_xlabel(f"설명 몫 (%) · 응답표면 R² = {s.r2_full.iloc[0]:.2f}")
    viz.titled(ax, title, sub)
viz.source_note(fig, f"R-608 · 라틴 하이퍼큐브 {n}점 × 정책 6 × {t.rep.nunique()}회 = {len(t):,}회 · 결정 #39")
viz.save(fig, "fig5-56_doe_importance")

# map over the two most important factors for gain
top = [f for f in imp[imp.response == "gain"].sort_values("share", ascending=False).factor if f not in ("chambers", "shifts")][:2]
fx, fy = top
gx = np.linspace(-1, 1, 81); gy = np.linspace(-1, 1, 81)
GX, GY = np.meshgrid(gx, gy)
Zg = pd.DataFrame({f: np.zeros(GX.size) for f in F}); Zg[fx] = GX.ravel(); Zg[fy] = GY.ravel()
y = res.sort_values("point")["gain"].to_numpy()
beta, names, r2 = fit(y)
Xg, _ = design(Zg)
pred = (Xg @ beta).reshape(GX.shape)
back = lambda z, f: lo[f] + (z + 1) / 2 * (hi[f] - lo[f])
fig, ax = plt.subplots(figsize=(7.8, 5.0))
vmax = np.abs(pred).max()
levels = np.linspace(-vmax, vmax, 15)
from matplotlib.colors import LinearSegmentedColormap
cmap = LinearSegmentedColormap.from_list("div", [viz.DIVERGING[-1], viz.DIVERGING[3], viz.DIVERGING[0]])
cs = ax.contourf(back(GX, fx), back(GY, fy), pred, levels=levels, cmap=cmap, alpha=0.9)
ax.contour(back(GX, fx), back(GY, fy), pred, levels=[0], colors=viz.TEXT_PRIMARY, linewidths=1.6)
sig = (res.gain - res.gain_ci) > 0
ax.scatter(res[fx][sig], res[fy][sig], s=16, color=viz.TEXT_PRIMARY, alpha=0.55, linewidths=0, label="실험점: 제안이 유의하게 이김")
if (~sig).any():
    ax.scatter(res[fx][~sig], res[fy][~sig], s=40, facecolor="none", edgecolor=viz.GRADE_COLORS["RC"], lw=1.6,
               label="실험점: 차이 없음 또는 짐")
cb = fig.colorbar(cs, ax=ax, shrink=0.85); cb.set_label("P4 − 현행 하루 순이익 (USD, 응답표면)")
ax.set_xlabel(LABEL[fx]); ax.set_ylabel(LABEL[fy])
leg = ax.legend(loc="lower right", fontsize=8.5, frameon=True, facecolor=viz.SURFACE if hasattr(viz, "SURFACE") else "white",
                edgecolor="none", framealpha=0.92)
for h in leg.legend_handles: h.set_alpha(1)
lose_min = res.loc[~sig, "miscal"].min() if (~sig).any() else float("nan")
viz.titled(ax, f"{n}개 조건 중 {summary['gain_pos_sig']}개에서 제안이 이긴다",
           f"지는 조건은 모두 과신 {lose_min:.1f}배 이상 · 색 = 응답표면 예측(나머지 요인은 가운데), 검은 선 = 이득 0")
viz.source_note(fig, "R-608 · 결정 #39")
viz.save(fig, "fig5-57_doe_map")

# misgrade vs overconfidence across all conditions
fig, ax = plt.subplots(figsize=(7.6, 4.0))
ax.scatter(res.miscal, res.over4 * 100, s=18, color=viz.POLICY_COLORS["P4"], label="P4 제안", zorder=3)
ax.scatter(res.miscal, res.over1 * 100, s=14, color=viz.POLICY_COLORS["P1"], alpha=0.6, label="P1 빠른 검사만")
ax.axhline(5, color=viz.GRADE_COLORS["RC"], ls="--", lw=1.4)
from matplotlib.transforms import blended_transform_factory
ax.text(1.01, 5, "연구상 기준\n5%", color=viz.GRADE_COLORS["RC"], fontsize=9, ha="left", va="center",
        transform=blended_transform_factory(ax.transAxes, ax.transData))
thr = res.loc[res.over4 > 0.05, "miscal"].min() if (res.over4 > 0.05).any() else res.miscal.max()
safe = res.miscal < thr
ax.axvspan(res.miscal.min() - 0.05, thr, color=viz.GRID, alpha=0.35, lw=0, zorder=0)
ax.text(thr - 0.03, 15.2, f"과신 {thr:.1f}배까지 P4 연구상 기준 초과 0건", ha="right", fontsize=8.8, color=viz.TEXT_SECONDARY)
ax.set_xlabel("예측 과신 배수 (실제 오차 ÷ 모델이 생각하는 오차)"); ax.set_ylabel("과대 판정률 (%)")
ax.legend(loc="upper left", fontsize=8.5)
viz.titled(ax, f"모델이 정직하면 연구상 기준을 충족한다: 과신 {thr:.1f}배 아래 {safe.sum()}/{safe.sum()}개 조건",
           f"전체 통과: P4 {n - summary['over4_gt5']}/{n}, 빠른 검사만(P1) {n - summary['over1_gt5']}/{n} · 각 조건 30회 평균")
viz.source_note(fig, "R-609 · 결정 #33·#39")
viz.save(fig, "fig5-58_doe_misgrade")
