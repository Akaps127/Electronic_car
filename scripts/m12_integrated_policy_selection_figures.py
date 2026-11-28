"""Render integrated study figures from immutable source results and new CSVs."""
from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import t

plt.rcParams["font.family"] = "Malgun Gothic"
plt.rcParams["axes.unicode_minus"] = False

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "m12_integrated_policy_selection"


def _save(fig, stem: str) -> None:
    fig.savefig(OUT / f"{stem}.png", dpi=180, bbox_inches="tight")
    fig.savefig(OUT / f"{stem}.svg", bbox_inches="tight")
    plt.close(fig)


def _mean_ci(values: pd.Series) -> tuple[float, float]:
    data = values.dropna().to_numpy(float)
    half = t.ppf(.975, len(data) - 1) * data.std(ddof=1) / np.sqrt(len(data)) if len(data) > 1 else 0
    return float(data.mean()), float(half)


def _structure() -> None:
    fig, ax = plt.subplots(figsize=(13, 4.4))
    ax.set_xlim(0, 13); ax.set_ylim(0, 4.4); ax.axis("off")
    boxes = [
        (0.35, 1.55, 2.3, 1.3, "운영 환경\n도메인 · 수요 · 보관"),
        (3.15, 2.65, 2.3, 1.2, "라우팅\nR0 / R2"),
        (3.15, 0.75, 2.3, 1.2, "검사 정책\nP4 Legacy / Recal"),
        (6.05, 1.55, 2.3, 1.3, "설비 정책\n유지 / C1 / 연기 / 단계"),
        (8.95, 1.55, 1.8, 1.3, "M12 단기\nwhat-if"),
        (11.05, 1.55, 1.65, 1.3, "NetTwin 7년\n현금흐름·서비스"),
    ]
    for x, y, w, h, label in boxes:
        ax.add_patch(plt.Rectangle((x, y), w, h, facecolor="#e8f0fa", edgecolor="#315a7d", lw=1.5))
        ax.text(x+w/2, y+h/2, label, ha="center", va="center", fontsize=10)
    arrows = [((2.65,2.2),(3.15,3.15)),((2.65,2.2),(3.15,1.35)),
              ((5.45,3.25),(6.05,2.5)),((5.45,1.35),(6.05,1.9)),
              ((8.35,2.2),(8.95,2.2)),((10.75,2.2),(11.05,2.2))]
    for start, end in arrows:
        ax.annotate("", xy=end, xytext=start, arrowprops=dict(arrowstyle="->", lw=1.5, color="#526b7a"))
    ax.text(10.0, .65, "정책 선택은 개발 조건에서 고정 → 독립 seed에서 평가", ha="center", fontsize=10, color="#28553f")
    ax.annotate("", xy=(11.8,1.5), xytext=(10.0,1.0), arrowprops=dict(arrowstyle="->", lw=1.2, color="#28553f"))
    ax.set_title("M12 기반 세 정책의 통합 평가 구조", fontsize=15, pad=14)
    _save(fig, "fig01_integrated_study_structure")


def _npv_combinations() -> None:
    data = pd.read_csv(OUT / "factorial_7year_npv_replications.csv")
    keys = ["route", "ai_policy", "investment"]
    groups = list(data.groupby(keys, observed=True))
    labels = ["/".join(k) for k, _ in groups]
    means, errors = zip(*[_mean_ci(g.npv) for _, g in groups])
    fig, ax = plt.subplots(figsize=(11, 5))
    colors = ["#6b7f91" if "I0" in label else "#1f77b4" for label in labels]
    ax.bar(np.arange(len(labels)), np.asarray(means)/1e6, yerr=np.asarray(errors)/1e6,
           color=colors, capsize=3)
    ax.axhline(0, color="black", lw=.9)
    ax.set_xticks(np.arange(len(labels)), labels, rotation=35, ha="right")
    ax.set_ylabel("증분 NPV (백만 USD)")
    ax.set_title("라우팅·검사·설비 조합별 7년 NPV (LMO 10Ah)")
    ax.grid(axis="y", alpha=.25)
    _save(fig, "fig02_factorial_npv_combinations")


def _effects() -> None:
    data = pd.read_csv(OUT / "factorial_7year_npv_effects.csv")
    fig, ax = plt.subplots(figsize=(9, 4.8))
    y = np.arange(len(data))
    x = data.estimate.to_numpy()/1e6
    low = (data.estimate-data.ci95_low).to_numpy()/1e6
    high = (data.ci95_high-data.estimate).to_numpy()/1e6
    ax.errorbar(x, y, xerr=np.vstack([low, high]), fmt="o", capsize=4, color="#4a6b8a")
    ax.axvline(0, color="black", lw=.9)
    ax.set_yticks(y, data.effect.str.replace("_x_", " × "))
    ax.set_xlabel("paired factorial contrast (백만 USD NPV)")
    ax.set_title("세 정책의 7년 NPV 주효과와 상호작용")
    ax.grid(axis="x", alpha=.25)
    _save(fig, "fig03_npv_factorial_interactions")


def _selection() -> None:
    data = pd.read_csv(OUT / "policy_selection_validation_summary.csv")
    data = data[data.metric.eq("npv")].copy()
    fig, ax = plt.subplots(figsize=(8, 4.6))
    order = ["T0", "T1", "T2", "T3", "T4"]
    data["policy"] = pd.Categorical(data.policy, categories=order, ordered=True)
    data = data.sort_values("policy")
    ax.errorbar(data["mean"]/1e6, data.policy.astype(str),
                xerr=np.vstack([(data["mean"]-data.ci95_low)/1e6,
                                (data.ci95_high-data["mean"])/1e6]),
                fmt="o", capsize=4, color="#28775a")
    ax.axvline(0, color="black", lw=.9)
    ax.set_xlabel("검증 seed NPV (백만 USD)")
    ax.set_title("개별 선택과 통합 선택의 독립 검증")
    ax.grid(axis="x", alpha=.25)
    ax.text(.02, -.22, "T4는 사후 oracle 참고값이며 적용 정책이 아님", transform=ax.transAxes, fontsize=9)
    _save(fig, "fig04_selection_comparison")


def _operating_vs_capex() -> None:
    data = pd.read_csv(OUT / "factorial_7year_npv_replications.csv")
    grouped = data.groupby(["route", "ai_policy", "investment"], observed=True).agg(
        operating_delta_pv=("operating_delta_pv", "mean"), npv=("npv", "mean"),
        capex_pv=("capex_pv", "mean")).reset_index()
    fig, ax = plt.subplots(figsize=(8.2, 5.3))
    markers = {"R0": "o", "R2": "s"}
    colors = {"Legacy": "#c67c32", "Recal": "#427ca5"}
    for _, row in grouped[grouped.investment.eq("I1")].iterrows():
        ax.scatter(row.operating_delta_pv/1e6, row.npv/1e6,
                   s=90, marker=markers[row.route], color=colors[row.ai_policy])
        ax.annotate(f"{row.route} {row.ai_policy}",
                    (row.operating_delta_pv/1e6, row.npv/1e6), xytext=(5, 5),
                    textcoords="offset points", fontsize=9)
    ax.axhline(0, color="black", lw=.8); ax.axvline(0, color="black", lw=.8)
    ax.set_xlabel("C1 추가 운영 현금흐름 PV (백만 USD)")
    ax.set_ylabel("CAPEX·OPEX·종료가치 포함 증분 NPV (백만 USD)")
    ax.set_title("운영 개선과 설비 투자 경제성")
    ax.grid(alpha=.2)
    _save(fig, "fig05_operation_vs_investment_economics")


def _investment_strategies() -> None:
    data = pd.read_csv(ROOT / "reports/exp15c/longterm_cashflows.csv")
    base = data[(data.life.eq(5)) & (data.discount.eq(.07)) &
                (data.install_mult.eq(.1)) & (data.maintenance_mult.eq(.05))]
    fig, ax = plt.subplots(figsize=(9.5, 5.2))
    for strategy, group in base.groupby("strategy", observed=True):
        annual = group.groupby("year", observed=True).discounted_cashflow.mean().sort_index()
        ax.plot(annual.index, annual.cumsum()/1e6, marker="o", label=f"15-C {strategy}")
    ax.axhline(0, color="#777777", lw=1.1, ls="--", label="현행 설비 유지 기준")
    m12 = pd.read_csv(OUT / "factorial_7year_npv_cashflows.csv")
    for strategy, group in m12.groupby("investment", observed=True):
        if strategy == "I0":
            continue
        annual = group.groupby("year", observed=True).discounted_cashflow.mean().sort_index()
        ax.plot(annual.index, annual.cumsum()/1e6, marker="s",
                label=f"M12 {strategy} (mean across route/AI arms)")
    ax.axhline(0, color="black", lw=.8)
    ax.set_xticks(range(2027, 2034))
    ax.set_ylabel("누적 할인 현금흐름 (백만 USD)")
    ax.set_title("투자전략별 누적 현금흐름")
    ax.legend(fontsize=8); ax.grid(alpha=.2)
    ax.text(.02, -.22, "15-C와 M12 factorial은 운영 조건·반복설계가 달라 직접 순위 비교 금지",
            transform=ax.transAxes, fontsize=9)
    _save(fig, "fig06_investment_strategy_cumulative_cashflow")


def _choice_map() -> None:
    data = pd.read_csv(OUT / "factorial_7year_npv_replications.csv")
    means = data.groupby(["investment", "route", "ai_policy"], observed=True).npv.mean()
    fig, axes = plt.subplots(1, 2, figsize=(8.5, 4.2), sharey=True)
    for ax, investment in zip(axes, ("I0", "I1")):
        matrix = np.array([[means.loc[(investment, route, ai)]/1e6
                            for ai in ("Legacy", "Recal")]
                           for route in ("R0", "R2")])
        image = ax.imshow(matrix, cmap="RdYlGn", aspect="auto")
        ax.set_xticks([0, 1], ["Legacy", "Recal"])
        ax.set_yticks([0, 1], ["R0", "R2"])
        ax.set_title("기존 설비" if investment == "I0" else "C1 설비")
        for i in range(2):
            for j in range(2):
                ax.text(j, i, f"{matrix[i,j]:.1f}M", ha="center", va="center")
    fig.colorbar(image, ax=axes, label="증분 NPV (백만 USD)", shrink=.82)
    fig.suptitle("운영 환경별 정책 조합 지도 — LMO 10Ah 대표 조건")
    _save(fig, "fig07_policy_choice_map")


def _cost_sensitivity() -> None:
    data = pd.read_csv(OUT / "investment_cost_sensitivity_summary.csv")
    data = data[data.valuation.eq("both_terminal_values") & data.investment.eq("I1")]
    fig, ax = plt.subplots(figsize=(8.4, 5.1))
    for (route, ai), group in data.groupby(["route", "ai_policy"], observed=True):
        group = group.sort_values("price_multiplier")
        ax.errorbar(group.price_multiplier, group.npv_mean/1e6,
                    yerr=np.vstack([(group.npv_mean-group.ci95_low)/1e6,
                                    (group.ci95_high-group.npv_mean)/1e6]),
                    marker="o", capsize=3, label=f"{route} · {ai}")
    ax.axhline(0, color="black", lw=.9)
    ax.set_xlabel("기존 설비비 대용치 배수 (견적 아님)")
    ax.set_ylabel("증분 NPV (백만 USD)")
    ax.set_title("운영경로 재사용 투자비 민감도")
    ax.legend(fontsize=9); ax.grid(alpha=.2)
    _save(fig, "fig08_capex_sensitivity")


def main() -> None:
    _structure()
    _npv_combinations()
    _effects()
    _selection()
    _operating_vs_capex()
    _investment_strategies()
    _choice_map()
    _cost_sensitivity()
    print(f"Wrote 8 figure pairs to {OUT}")


if __name__ == "__main__":
    main()
