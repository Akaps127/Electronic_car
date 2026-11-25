"""Experiment 4 figures (digital twin): V&V, 7-year policy comparison, chambers, error break point, cold start, DOE.

Run: uv run python scripts/exp4_figures.py [doe]
"""
import sys

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from battery_triage import viz

viz.setup()
GRAY_DARK = viz.TEXT_SECONDARY
P4C = viz.POLICY_COLORS["P4"]
P1C = viz.POLICY_COLORS["P1"]
LBL = {"UB": "상한(정답을 안다면)", "P0R": "실제 관행: 전수 정밀검사", "P0": "현행 규칙 P0 (BMS 사용)",
       "P0X": "현행 + 체임버 증설(6대)", "P1": "P1 빠른 검사만", "P2": "P2 범위 규칙", "P3": "P3 정보가치",
       "P4": "P4 제안", "P4X": "P4 + 3번째 체임버"}
STYLE = {"UB": dict(color=viz.BASELINE_GRAY, ls="--", lw=1.6), "P0R": dict(color=GRAY_DARK, ls=":", lw=2.2),
         "P0": dict(color=viz.BASELINE_GRAY, ls="-", lw=2.2), "P0X": dict(color=viz.BASELINE_GRAY, ls="-.", lw=2.0),
         "P4": dict(color=P4C, ls="-", lw=2.8), "P1": dict(color=P1C, ls="-", lw=1.6)}


def ci(x):
    x = np.asarray(x, float)
    return 1.96 * x.std(ddof=1) / np.sqrt(len(x))


def fig_validation():
    v = pd.read_csv("reports/exp4_vv.csv")
    v2 = v[v.tag == "vv2"]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11.6, 4.2), gridspec_kw=dict(width_ratios=[1.25, 1], wspace=0.32))
    order = [("P0_2023", "base", "전수 정밀검사 (기본)"), ("P0_2023", "no_fail", "전수 · 고장 0%"),
             ("P0_2023", "fail_15", "전수 · 고장 15%"), ("P0_2023", "two_shift", "전수 · 2교대"),
             ("P0", "base", "BMS 사용 규칙 (기본)")]
    for j, (pol, var, lab) in enumerate(order):
        s = v2[(v2.policy == pol) & (v2.variant == var)].end_storage
        lo, hi = np.quantile(s, [0.025, 0.975])
        col = P4C if (pol, var) == ("P0_2023", "base") else viz.BASELINE_GRAY
        a1.plot([lo, hi], [j, j], color=col, lw=3, solid_capstyle="round")
        a1.plot(s.mean(), j, "o", color=col, ms=8, mec=viz.SURFACE, mew=1.5)
        a1.text(hi + 25, j, f"{s.mean():,.0f}", va="center", fontsize=9, color=viz.TEXT_SECONDARY)
    a1.axvline(1478, color=viz.GRADE_COLORS["RC"], lw=1.6)
    a1.text(1478, -0.75, " 실제 2026.8: 1,478개 (F53)", color=viz.GRADE_COLORS["RC"], fontsize=9, va="center")
    a1.set_yticks(range(len(order)), [o[2] for o in order]); a1.invert_yaxis(); a1.set_ylim(len(order) - 0.4, -1.1)
    a1.set_xlim(0, 2000); a1.set_xlabel("2026.8 말 전국 공공 보관량 예측 (개, 30회 · 점 = 평균, 막대 = 95% 범위)")
    a1.grid(axis="y", visible=False); a1.grid(axis="x", visible=True)
    base = v2[(v2.policy == "P0_2023") & (v2.variant == "base")]
    viz.titled(a1, "2025.8 실제 상태에서 출발해 1년 뒤 보관량을 맞혔다",
               f"시작: 보관 1,205개 · 미평가 966개 (F13). 예측 출고 {base.shipped.mean():,.0f}개/년 · 실제 2025 공급 1,021개 (F15)")
    # equivalence
    v3 = v[v.tag == "vv3"]
    e = pd.read_csv("reports/exp2_runs_2030.csv"); e = e[e.stream == "MIXED5"]
    pols = ["UB", "P0", "P1", "P2", "P3", "P4"]
    tw = v3.groupby("policy").net_m7window.mean().reindex(pols)
    m7 = e.groupby("policy").net_per_day.mean().reindex(pols)
    x = np.arange(len(pols)); w = 0.38
    a2.bar(x - w / 2, m7, w, color=viz.SEQ_BLUE[1], label="기존 시뮬레이터 (M7)")
    a2.bar(x + w / 2, tw, w, color=viz.SEQ_BLUE[4], label="디지털 트윈 단순 모드")
    for xi, a, b in zip(x, m7, tw):
        a2.text(xi, max(a, b) + 250, f"{(b - a) / a:+.1%}", ha="center", fontsize=8.5, color=viz.TEXT_SECONDARY)
    a2.set_xticks(x, pols); a2.set_ylabel("하루 순이익 (USD, 2030, 30회 평균)"); a2.set_ylim(0, 14500)
    a2.legend(loc="upper center", fontsize=8.5, ncol=2, bbox_to_anchor=(0.5, 1.0))
    viz.titled(a2, "현실 요소를 끄면 기존 시뮬레이터와 같은 답이 나온다", "같은 조건·같은 계산 구간, 숫자 = 차이")
    viz.source_note(fig, "R-601·R-602 · V&V-2·V&V-3 · 결정 #39")
    viz.save(fig, "fig5-50_twin_validation")


def fig_policy():
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.4), sharey=True, gridspec_kw=dict(wspace=0.08))
    for ax, name, title in [(axes[0], "main", "연구 데이터(PulseBat) 배터리"), (axes[1], "korea", "한국형 배터리 (국내 공고 50개 분포, 합성 ①)")]:
        y = pd.read_csv(f"reports/exp4_{name}_years.csv")
        piv = y.pivot_table(index="year", columns="policy_label", values="net_per_day", aggfunc="mean")
        for p in ["UB", "P4", "P0X", "P0", "P0R"]:
            ax.plot(piv.index, piv[p] / 1e3, marker="o", ms=5, **STYLE[p], label=LBL[p])
        t = pd.read_csv(f"reports/exp4_{name}.csv").groupby("policy_label").net_per_day.mean()
        sub = (f"7년 평균 하루: P4 \\${t['P4']:,.0f} · 현행 \\${t['P0']:,.0f} · 실제 관행 \\${t['P0R']:,.0f}")
        ax.set_title(title + "\n" + sub, fontsize=10, color=viz.TEXT_PRIMARY, pad=6, linespacing=1.5)
        ax.set_xticks(piv.index); ax.axhline(0, color=viz.GRID, lw=1)
    axes[0].set_ylabel("하루 순이익 (천 USD, 30회 평균)"); axes[0].set_ylim(-2.5, 17)
    axes[1].legend(loc="lower right", fontsize=8.3)
    fig.suptitle("물량이 늘수록 제안(P4)과 현행의 차이가 벌어지고, 체임버를 6대로 늘린 현행보다도 높다",
                 x=0.06, ha="left", fontsize=13, fontweight="bold", y=1.115)
    fig.text(0.06, 1.035, "수도권 공공 거점 디지털 트윈 2027~2033 연속 운영: 교대 근무·트럭 입고·월 1회 매각·보관 한도·고장 포함",
             fontsize=9, color=viz.TEXT_SECONDARY)
    viz.source_note(fig, "R-603·R-604 · 결정 #39")
    viz.save(fig, "fig5-51_twin_policy_by_year")


def fig_operations():
    y = pd.read_csv("reports/exp4_main_years.csv")
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11.6, 4.0), gridspec_kw=dict(wspace=0.28))
    for p in ["P0R", "P0", "P0X", "P4"]:
        s = y[y.policy_label == p].groupby("year")
        a1.plot(s.refused.mean().index, s.refused.mean(), marker="o", ms=5, **STYLE[p], label=LBL[p])
        a2.plot(s.days_to_label.mean().index, s.days_to_label.mean(), marker="o", ms=5, **STYLE[p], label=LBL[p])
    a1.set_ylabel("보관장이 차서 외부로 보낸 배터리 (개/년)"); a2.set_ylabel("입고에서 판정까지 평균 (일)")
    a2.set_yscale("symlog", linthresh=10); a2.set_yticks([0, 1, 3, 10, 30, 100, 300], ["0", "1", "3", "10", "30", "100", "300"])
    a1.legend(loc="upper left", fontsize=8.3)
    viz.titled(a1, "현행은 2030년부터 보관장이 넘쳐 외부로 보낸다", "보관 한도 1,097개 (F18), 초과분은 개당 $450에 외부 평가 (F17)")
    viz.titled(a2, "제안은 판정까지 2~7일, 현행은 수개월", "세로축 로그 눈금")
    viz.source_note(fig, "R-604 · 결정 #39")
    viz.save(fig, "fig5-52_twin_operations")


def fig_chambers():
    t = pd.read_csv("reports/exp4_p0k.csv")
    g = t.groupby(["policy_label", "k"]).net_per_day.agg(["mean", ci]).reset_index()
    fig, ax = plt.subplots(figsize=(7.8, 4.2))
    for p in ["P4", "P0", "P0R"]:
        s = g[g.policy_label == p]
        ax.errorbar(s.k, s["mean"] / 1e3, yerr=s["ci"] / 1e3, marker="o", ms=6, capsize=0, **STYLE[p], label=LBL[p])
    p4_2 = float(g[(g.policy_label == "P4") & (g.k == 2)]["mean"].iloc[0])
    ax.axhline(p4_2 / 1e3, color=P4C, lw=1, ls=":")
    ax.annotate("현행은 8대가 있어야\n제안(2대)과 같아진다", (8, float(g[(g.policy_label == "P0") & (g.k == 8)]["mean"].iloc[0]) / 1e3),
                xytext=(8.6, 4.8), fontsize=9, color=viz.TEXT_SECONDARY, arrowprops=dict(arrowstyle="-", color=viz.TEXT_SECONDARY, lw=1))
    ax.set_xlabel("체임버 수 (대, 7년 내내 고정)"); ax.set_ylabel("하루 순이익 (천 USD, 7년 평균)")
    ax.set_xticks([2, 3, 4, 5, 6, 8, 10, 12]); ax.set_ylim(0, 10); ax.legend(loc="lower right", fontsize=8.5)
    viz.titled(ax, "제안은 지금 있는 체임버 2대로, 현행이 8대일 때의 성과를 낸다",
               "체임버 1대 3.02억 원(F66) → 현행이 따라잡으려면 6대 추가, 약 18억 원")
    viz.source_note(fig, "R-605 · 10회 평균 ± 95% CI · 결정 #39")
    viz.save(fig, "fig5-53_twin_chambers_needed")


def fig_error():
    e = pd.read_csv("reports/exp4_error.csv")
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11.6, 4.2), gridspec_kw=dict(wspace=0.28))
    m = e[e.kind == "miscal"].groupby(["policy_label", "mult"]).over_rate.mean().unstack(0)
    for p, col, lab in [("P4", P4C, LBL["P4"]), ("P1", P1C, LBL["P1"]), ("P0", viz.BASELINE_GRAY, LBL["P0"])]:
        a1.plot(m.index, m[p] * 100, marker="o", ms=6, color=col, lw=2.4 if p == "P4" else 1.8, label=lab)
    a1.axhline(5, color=viz.GRADE_COLORS["RC"], lw=1.4, ls="--")
    a1.text(5.0, 4.3, "연구상 품질관리 기준 5% (결정 #34)", color=viz.GRADE_COLORS["RC"], fontsize=8.8, ha="right", va="top")
    xs = np.linspace(1, 5, 401); yi = np.interp(xs, m.index, m["P4"])
    k5 = float(xs[np.argmax(yi > 0.05)])
    a1.axvline(k5, color=P4C, lw=1, ls=":")
    a1.text(k5 + 0.08, 0.6, f"P4가 기준을 넘는 지점\n실제 오차 = 모델 생각의 {k5:.1f}배", fontsize=8.8, color=viz.TEXT_SECONDARY, va="bottom")
    a1.set_xlabel("모델이 과신하는 정도 (실제 오차 ÷ 모델이 생각하는 오차)"); a1.set_ylabel("과대 판정률 (%)")
    a1.set_xticks([1, 1.5, 2, 3, 5]); a1.legend(loc="upper left", fontsize=8.3)
    viz.titled(a1, f"모델이 자기 오차를 {k5:.1f}배 넘게 과신하면 연구상 5% 기준을 넘는다", "합성 ②: 실제 SOH를 모델 범위보다 더 흩뜨림 (10회)")
    for kind, ls, lab in [("miscal", "-", "과신하는 모델"), ("widen", "--", "자기 오차를 아는 모델(범위가 넓어짐)")]:
        s = e[e.kind == kind].pivot_table(index=["mult", "rep"], columns="policy_label", values="net_per_day")
        d = (s.P4 - s.P0).groupby("mult")
        a2.errorbar(d.mean().index, d.mean() / 1e3, yerr=d.apply(ci) / 1e3, color=P4C, ls=ls, marker="o", ms=6, lw=2.2, label=lab)
    a2.axhline(0, color=viz.TEXT_SECONDARY, lw=1)
    a2.set_xlabel("예측 오차 배수"); a2.set_ylabel("P4 − 현행 하루 순이익 (천 USD)"); a2.set_xticks([1, 1.5, 2, 3, 5])
    a2.set_ylim(-0.5, 5); a2.legend(loc="upper right", fontsize=8.5)
    viz.titled(a2, "돈으로는 오차가 5배여도 제안이 현행을 이긴다", "7년 평균 차이 ± 95% CI")
    viz.source_note(fig, "R-606 · 결정 #29·#33·#39")
    viz.save(fig, "fig5-54_twin_error_breakpoint")


def fig_cold():
    c = pd.read_csv("reports/exp4_cold.csv")
    c = c[c.cold_mode != "P0"]
    c["mode"] = c.cold_mode + c.n_cold_v.astype(str)
    order = [("oracle40", "처음부터 보정됨 (이상)"), ("rule20", "처음 20개 정밀검사"), ("rule40", "처음 40개 정밀검사 (결정 #31)"),
             ("rule60", "처음 60개 정밀검사"), ("naive40", "보정 없이 그냥 쓰기")]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11.6, 3.9), gridspec_kw=dict(wspace=0.75))
    base = c[c["mode"] == "oracle40"].groupby(["new_model_ds", "rep"]).net_per_day.mean()
    for j, (k, lab) in enumerate(order):
        d = c[c["mode"] == k].groupby(["new_model_ds", "rep"]).net_per_day.mean() - base
        col = viz.GRADE_COLORS["RC"] if k == "naive40" else (P4C if k == "rule40" else viz.BASELINE_GRAY)
        a1.barh(j, d.mean() * 365 / 1e3, color=col, height=0.6)
        a1.text(min(0, d.mean() * 365 / 1e3) - 2, j, f"{d.mean() * 365 / 1e3:,.1f}", va="center", ha="right", fontsize=9, color=viz.TEXT_SECONDARY)
        o = c[c["mode"] == k].new_over.mean() * 100
        a2.barh(j, o, color=col, height=0.6)
        a2.text(o + 0.05, j, f"{o:.1f}%", va="center", fontsize=9, color=viz.TEXT_SECONDARY)
    for a in (a1, a2):
        a.set_yticks(range(len(order)), [o[1] for o in order]); a.invert_yaxis(); a.grid(axis="y", visible=False); a.grid(axis="x", visible=True)
    a1.set_xlim(-100, 8); a1.set_xlabel("이상적인 경우 대비 연간 이익 차이 (천 USD/년)")
    a2.set_xlabel("새 차종 첫해 과대 판정률 (%)"); a2.set_yticklabels([])
    viz.titled(a1, "새 차종은 처음 몇십 개만 정밀검사하면 손실이 거의 없다", "차종 5개를 하나씩 새 차종으로 두고 10회씩 (그 차종을 빼고 배운 모델의 예측)")
    viz.titled(a2, "보정 없이 쓰면 오판정이 6배", "새 차종 배터리만 집계")
    viz.source_note(fig, "R-607 · 결정 #31·#39")
    viz.save(fig, "fig5-55_twin_cold_start")


if __name__ == "__main__":
    if "doe" in sys.argv[1:]:
        import exp4_doe_analysis  # noqa: F401  (separate script; DOE figures)
    else:
        fig_validation(); fig_policy(); fig_operations(); fig_chambers(); fig_error(); fig_cold()
        print("saved fig5-50..55")
