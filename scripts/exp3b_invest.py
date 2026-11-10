"""Experiment 3-b: when is a 3rd / 4th / 5th chamber worth buying? (equivalent annual cost vs. yearly value)

Input  : reports/exp3_value_curves.csv (experiment 3, two-stage SAA LP; value = USD per year with k chambers)
Rule   : buy the k-th chamber in the first year its extra yearly value >= its yearly equipment cost.
Cost   : price / FX / years of use (straight line, no interest; a 3~8 year range covers the effect of interest).
Prices : base = EV-battery charge/discharge explosion-proof chamber, GBTP acquired 2024.07, 302,428,000 KRW (F66)
         low  = low-voltage cycler order plan 160,000,000 (F67) + 2-channel climatic chamber award 21,120,000 (F68)
Run: uv run python scripts/exp3b_invest.py
"""
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import yaml

from battery_triage import viz

cfg = yaml.safe_load(open("configs/base.yaml", encoding="utf-8"))
FX = cfg["equipment"]["fx_krw_per_usd"]       # KRW per USD (same as COST_FULL_TEST)
PRICE = cfg["equipment"]["chamber_price_krw"]
LIFE = cfg["equipment"]["life_years"]
HAVE = cfg["sim"]["chambers"]                 # chambers the Seoul-metro centre already has (CAP_CHAMBERS)
YEARS = list(range(2027, 2034))

cv = pd.read_csv("reports/exp3_value_curves.csv")
cap = pd.read_csv("reports/exp3_capacity_by_year.csv").set_index("year")
val = cv.pivot(index="year", columns="k", values="value")
marg = pd.DataFrame({k: val[k] - val[k - 1] for k in [3, 4, 5, 6]}).loc[YEARS]   # USD/yr of the k-th chamber


def annual(price: float, years: int) -> float:
    return price / FX / years


def buy_years(cost: float) -> dict:
    out = {}
    for k in marg.columns:
        ok = marg.index[marg[k] >= cost]
        out[k] = int(ok.min()) if len(ok) else None
    return out


rows = []
for pn, p in PRICE.items():
    for ln, n in LIFE.items():
        c = annual(p, n)
        rows.append(dict(price=pn, price_krw=p, life=ln, years=n, annual_cost_usd=round(c),
                         **{f"buy_{k}th": y for k, y in buy_years(c).items()}))
plan = pd.DataFrame(rows)
plan.to_csv("reports/exp3b_invest_plan.csv", index=False)

base_cost = annual(PRICE["base"], LIFE["base"])
base = buy_years(base_cost)
lo_cost, hi_cost = plan.annual_cost_usd.min(), plan.annual_cost_usd.max()

# chambers in use by year: current rule (P0, keep utilisation <= 85%) vs proposal (buy only when it pays)
own = pd.DataFrame(index=YEARS)
own["p0"] = [max(HAVE, int(cap.loc[y, "chambers_p0"])) for y in YEARS]
own["proposal"] = [HAVE + sum(1 for k, by in base.items() if by is not None and by <= y) for y in YEARS]
own.to_csv("reports/exp3b_chambers_by_year.csv")
extra_p0, extra_prop = int(own.p0.max() - HAVE), int(own.proposal.max() - HAVE)
saving_krw = (extra_p0 - extra_prop) * PRICE["base"]
print(marg.round(0).to_string())
print(plan.to_string(index=False))
print(own.to_string())
print(f"extra chambers by 2033: P0 {extra_p0}, proposal {extra_prop}; saving {saving_krw/1e8:.2f} 억원")

# ---------------- figure
viz.setup()
fig, (a1, a2) = plt.subplots(1, 2, figsize=(11.6, 4.3), gridspec_kw=dict(width_ratios=[1.35, 1], wspace=0.28))
a1.axhspan(lo_cost / 1e3, hi_cost / 1e3, color=viz.GRID, alpha=0.55, lw=0)
a1.axhline(base_cost / 1e3, color=viz.TEXT_SECONDARY, lw=1.4, ls="--")
a1.text(YEARS[0], base_cost / 1e3 + 2.5, f"장비 1년치 비용 \\${base_cost/1e3:,.1f}k (3.02억 원 ÷ 5년)",
        fontsize=8.5, color=viz.TEXT_SECONDARY)
a1.text(YEARS[0], hi_cost / 1e3 - 6.5, "회색 띠 = 가격 1.8~3.0억 원 × 사용 3~8년", fontsize=8, color=viz.TEXT_SECONDARY)
style = {3: (viz.HIGHLIGHT[0], 2.6, "3번째 체임버"), 4: (viz.SEQ_BLUE[3], 2.0, "4번째"), 5: (viz.SEQ_BLUE[1], 1.8, "5번째")}
for k, (col, lw, lab) in style.items():
    a1.plot(YEARS, marg[k] / 1e3, marker="o", color=col, lw=lw, label=lab)
    a1.text(YEARS[-1] + 0.12, marg[k].iloc[-1] / 1e3, lab, color=col, fontsize=9, va="center")
if base[3]:
    y3 = marg.loc[base[3], 3] / 1e3
    a1.scatter([base[3]], [y3], s=140, facecolor="none", edgecolor=viz.HIGHLIGHT[0], lw=2, zorder=5)
    a1.annotate(f"{base[3]}년부터 장비값보다\n1년 가치가 크다", (base[3], y3), xytext=(base[3] - 2.3, y3 + 14),
                fontsize=9, color=viz.HIGHLIGHT[0], arrowprops=dict(arrowstyle="-", color=viz.HIGHLIGHT[0], lw=1))
a1.set_xlim(YEARS[0] - 0.3, YEARS[-1] + 1.0); a1.set_ylim(0, 100)
a1.set_xticks(YEARS); a1.set_ylabel("1년에 더 벌어 주는 가치 (천 USD)")
viz.titled(a1, "LP 상한으로는 3번째 체임버가 2031년부터 장비값을 넘는다 (실험 4: 실제 운영에선 불필요)",
           "체임버 한 대를 더 놓을 때 늘어나는 1년 검사 가치 (실험 3의 2단계 LP) vs 장비 1년치 비용")

w = 0.38
x = np.arange(len(YEARS))
a2.bar(x - w / 2, own.p0, w, color=viz.BASELINE_GRAY, label="현행: 밀리지 않으려면 (가동률 85%)")
a2.bar(x + w / 2, own.proposal, w, color=viz.SEQ_BLUE[4], label="제안: 본전이 넘을 때만 산다")
for xi, v in zip(x, own.proposal):
    a2.text(xi + w / 2, v + 0.08, int(v), ha="center", fontsize=8.5, color=viz.SEQ_BLUE[5])
for xi, v in zip(x, own.p0):
    a2.text(xi - w / 2, v + 0.08, int(v), ha="center", fontsize=8.5, color=viz.TEXT_SECONDARY)
a2.set_xticks(x, YEARS); a2.set_ylim(0, 7.4); a2.set_ylabel("체임버 수 (대)")
a2.legend(loc="upper left", fontsize=8.5)
viz.titled(a2, f"2033년까지 추가 구매 {extra_p0}대 → {extra_prop}대, 약 {saving_krw/1e8:.1f}억 원 절약",
           "수도권 거점 (지금 2대), 1대 = 3.02억 원")
viz.source_note(fig, "R-303·R-304 · F66 경북TP 2024 취득가 · F67·F68 · 결정 #38")
viz.save(fig, "fig5-14_chamber_investment")
