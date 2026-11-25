"""Figures for experiment 10 (operational twin, decision #53). Writes reports/figures/exp10_*.png/svg.
Usage: uv run python scripts/exp10_figures.py
"""
from __future__ import annotations

import datetime as dt
import pickle
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from battery_triage import viz

ROOT = Path(__file__).resolve().parents[1]
O = ROOT / "reports" / "exp10_ops_twin"
D0 = dt.date(2027, 1, 1)
PROP, BASE, INK, SUB = viz.POLICY_COLORS["P4"], viz.BASELINE_GRAY, viz.TEXT_PRIMARY, viz.TEXT_SECONDARY


def day(s):
    return (dt.date.fromisoformat(s) - D0).days


def fig_forecast():
    """Metro yard during the unannounced surge: synced vs plan-only 14-day forecasts against reality."""
    r = pickle.load(open(O / "raw" / "B_surge_0.pkl", "rb"))
    j = r["ids"].index("KECO_SH")
    a, b = day("2029-01-15"), day("2029-07-15")
    xs = [d for d in sorted(r["daily"]) if a <= d <= b]
    fig, ax = plt.subplots(figsize=(9.5, 3.9))
    ax.axvspan(day("2029-03-01"), day("2029-06-01"), color=viz.SEQ_BLUE[0], alpha=0.6, lw=0)
    ax.text(day("2029-03-04"), 230, "수도권 물량 ×1.3 (트윈은 모름)", fontsize=9, color=SUB, va="bottom")
    ax.plot(xs, [r["daily"][d][j] for d in xs], color=INK, lw=1.6, label="실제 창고 수")
    for k, col, lab, mk in (("s", PROP, "동기화 예측 (14일 전 발표)", "o"), ("p", BASE, "계획값만 쓴 예측", "s")):
        pts = [(x["day"] + 14, x[f"q_{k}14"][1, j], x[f"q_{k}14"][0, j], x[f"q_{k}14"][2, j])
               for x in r["log"] if a <= x["day"] + 14 <= b]
        t, m, lo, hi = map(np.array, zip(*pts))
        ax.errorbar(t + (0.8 if k == "s" else -0.8), m, yerr=[m - lo, hi - m], fmt=mk, ms=4.5, color=col,
                    elinewidth=1, capsize=0, label=lab + (" · 80% 범위" if k == "s" else ""))
    ax.axhline(r["storage"][j], color=SUB, lw=1, ls=":")
    ax.text(b, r["storage"][j] + 4, "창고 한도 1,253", ha="right", va="bottom", fontsize=9, color=SUB)
    ticks = [day(f"2029-{m:02d}-01") for m in range(2, 8)]
    ax.set_xticks(ticks, [f"{m}월" for m in range(2, 8)])
    fig.subplots_adjust(bottom=0.25)
    lo_y = min(min(r["daily"][d][j] for d in xs), 900)
    ax.set_ylim(lo_y - 30, 1330)
    ax.set_ylabel("수도권 센터 창고 (개)")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.12), ncol=3, fontsize=8.5, frameon=False)
    viz.titled(ax, "알리지 않은 물량 급증 때 동기화한 트윈의 14일 예측이 실제에 더 가깝다",
               "2029 수도권 센터, 매주 월요일 예측 · 급증 기간 14일 오차 22.5개 (계획값만 32.4개) · 매달 매각 뒤 창고가 비고 다시 참")
    viz.source_note(fig, "R-743, reports/exp10_ops_twin/B_surge_window_accuracy.csv · 현실 1회차 예시")
    viz.save(fig, "exp10_forecast_surge")
    plt.close(fig)


def fig_plans():
    c = pd.read_csv(O / "C_plan_summary.csv").set_index("plan")
    h = pd.read_csv(O / "C_hold_summary.csv")
    lab = {"bid_twice": "매각 월 2회 (1일·16일)", "all_x1.5": "모든 창고 ×1.5 (+4,006자리)",
           "add_KECO_SH": "수도권 창고 +250", "add_KECO_HS": "충청권 창고 +250", "add_POHANG": "포항 창고 +250",
           "add_KECO_JE": "호남권 창고 +250", "add_KECO_DS": "영남권 창고 +250"}
    order = list(lab)[::-1]
    fig, ax = plt.subplots(figsize=(9.5, 3.9))
    y = np.arange(len(order))
    ax.barh(y, [c.loc[p, "gain_per_day"] for p in order], color=[PROP if p in ("bid_twice", "all_x1.5") else viz.SEQ_BLUE[2]
                                                               for p in order], height=0.6)
    for i, p in enumerate(order):
        v = c.loc[p, "gain_per_day"]
        right = v
        for hv, mk in ((2.75, "D"), (0.0, "x")):
            row = h[(h.hold == hv) & (h.plan == p)]
            if len(row):
                ax.plot(row.gain_per_day.iloc[0], i, mk, color=INK, ms=5, mew=1.2)
                right = max(right, row.gain_per_day.iloc[0])
        ax.text(right + 350, i, f"\\${v:,.0f}", va="center", fontsize=9, color=INK)
    ax.plot([], [], "D", color=INK, ms=5, label="보관비 절반 (\\$2.75/일)")
    ax.plot([], [], "x", color=INK, ms=5, mew=1.2, label="보관비 0")
    ax.legend(loc="lower right", fontsize=8.5, frameon=False)
    ax.set_yticks(y, [lab[p] for p in order], fontsize=9)
    ax.set_xlim(0, 21000)
    ax.set_xlabel("지금 그대로 대비 하루 이득 (USD, 비용 미포함 = 손익분기 금액)")
    viz.titled(ax, "2030년 창고 포화는 매각 월 2회나 창고 50% 증설로 하루 1.3만~1.7만 달러를 지킨다",
               "2029.7.1 트윈 상태에서 18개월 앞 · 30회 모두 같은 방향 · 막대 = 보관비 \\$5.5/일(결정 #37)")
    viz.source_note(fig, "R-747~R-753, reports/exp10_ops_twin/C_plan_summary.csv, C_hold_summary.csv")
    viz.save(fig, "exp10_plan_compare")
    plt.close(fig)


def fig_levels():
    """Where the twin earns its keep: three checks with the no-twin comparator next to it."""
    lo = pd.read_csv(O / "B_outsourcing_onsets.csv")
    ly = pd.read_csv(O / "B_yard_full_onsets.csv")
    a = pd.read_json(O / "A_rule_summary.json", typ="series")
    rows = [("넘침 경고 (위탁 시작)", lo.lead_twin.mean(), lo.lead_trend_nat.mean(), "일 전"),
            ("넘침 경고 (창고 가득)", ly.lead_twin.mean(), ly.lead_trend.mean(), "일 전")]
    fig, ax = plt.subplots(figsize=(9.5, 2.8))
    for i, (name, t, b, u) in enumerate(rows):
        ax.barh(i + 0.17, t, height=0.32, color=PROP)
        ax.barh(i - 0.17, b, height=0.32, color=BASE)
        ax.text(t + 0.15, i + 0.17, f"트윈 {t:.1f}{u}", va="center", fontsize=9)
        ax.text(b + 0.15, i - 0.17, f"추세 연장 {b:.1f}{u}", va="center", fontsize=9, color=SUB)
    ax.set_yticks(range(len(rows)), [r[0] for r in rows], fontsize=9)
    ax.set_xlim(0, 13)
    ax.set_xlabel("평균 며칠 전에 경고했나")
    viz.titled(ax, "경고 시점은 단순 추세 연장과 비슷하다",
               f"2028~2030 매주, 상황 3가지 × 현실 3회 · 꽉 찬 창고 피하기 규칙은 7년 하루 +\\${a.gain_per_day:,.0f} (30/30)")
    viz.source_note(fig, "R-740, R-745, R-746, reports/exp10_ops_twin/B_*_onsets.csv")
    viz.save(fig, "exp10_warning_lead")
    plt.close(fig)


if __name__ == "__main__":
    viz.setup()
    fig_forecast()
    fig_plans()
    fig_levels()
