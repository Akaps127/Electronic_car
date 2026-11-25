"""Build report-ready study-3 figures from stored experiment and legacy results."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

from battery_triage import viz
from battery_triage.study3_capacity_investment import paired_delta

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "study3"


def _save(fig, name: str) -> None:
    viz.save(fig, name, OUT)
    plt.close(fig)


def plot_flow_price() -> None:
    data = pd.read_csv(OUT / "flow_price_paired_summary.csv")
    flows = sorted(data.demand_mult.unique())
    prices = sorted(data.rack_price_mult.unique())
    values = data.pivot(index="demand_mult", columns="rack_price_mult", values="mean").reindex(
        index=flows, columns=prices)
    fig, ax = plt.subplots(figsize=(9.5, 5.8), constrained_layout=True)
    image = ax.imshow(values.to_numpy(), cmap="RdBu", vmin=-20000, vmax=20000, aspect="auto")
    for row, flow in enumerate(flows):
        for col, price in enumerate(prices):
            item = data[(data.demand_mult == flow) & (data.rack_price_mult == price)].iloc[0]
            symbol = "+" if item.ci95_low > 0 else ("−" if item.ci95_high < 0 else "?")
            ax.text(col, row, f"{symbol}${item['mean']/1000:.1f}k\nn={int(item['n'])}",
                    ha="center", va="center", fontsize=9, color="#111111")
    ax.set_xticks(range(len(prices)), [f"{p:g}×" for p in prices])
    ax.set_yticks(range(len(flows)), [f"{f:g}×" for f in flows])
    ax.set_xlabel("연환산 랙 투자비 배수")
    ax.set_ylabel("기준 유입량 배수")
    viz.titled(ax, "연환산비를 빼면 시험한 증설안은 대부분 현행 설비보다 낮았다",
               "칸의 값은 C1−현행 일 순이익(천 USD); 기호는 paired 95% CI의 부호를 나타냄")
    fig.colorbar(image, ax=ax, label="ΔNet (USD/day)")
    viz.source_note(fig, "P4+R2 고정; flow=1.0은 15-C 재사용; 새 조건은 5 paired 반복")
    _save(fig, "fig1_flow_price_policy_map")


def plot_flow_lines() -> None:
    data = pd.read_csv(OUT / "flow_price_paired_summary.csv")
    fig, ax = plt.subplots(figsize=(9.5, 5.5), constrained_layout=True)
    for flow, group in data.groupby("demand_mult"):
        group = group.sort_values("rack_price_mult")
        ax.errorbar(group.rack_price_mult, group["mean"],
                    yerr=[group["mean"] - group.ci95_low, group.ci95_high - group["mean"]],
                    marker="o", capsize=3, label=f"유입 {flow:g}×")
    ax.axhline(0, color=viz.TEXT_PRIMARY, linewidth=1.0)
    ax.set_xlabel("연환산 랙 투자비 배수")
    ax.set_ylabel("C1−현행 일 순이익 (USD/day)")
    ax.legend(ncol=3)
    viz.titled(ax, "유입량만으로 투자 전환점을 정할 수 없었다",
               "비용 기준은 연구상 연환산 $42,536/랙·년의 배수이며 실제 견적이 아님")
    viz.source_note(fig, "R-731–R-735; 기본 유입량은 기존 15-C 데이터 일부 재사용")
    _save(fig, "fig2_flow_price_sensitivity")


def plot_failure_storage() -> None:
    data = pd.read_csv(OUT / "robustness_paired_summary.csv")
    flows = sorted(data.p_fail.unique())
    storage = sorted(data.storage_mult.unique())
    values = data.pivot(index="p_fail", columns="storage_mult", values="mean").reindex(
        index=flows, columns=storage)
    fig, ax = plt.subplots(figsize=(8.5, 4.8), constrained_layout=True)
    image = ax.imshow(values.to_numpy(), cmap="RdBu", vmin=-15000, vmax=0, aspect="auto")
    for row, fail in enumerate(flows):
        for col, cap in enumerate(storage):
            item = data[(data.p_fail == fail) & (data.storage_mult == cap)].iloc[0]
            ax.text(col, row, f"−${abs(item['mean'])/1000:.1f}k\nn={int(item['n'])}",
                    ha="center", va="center", fontsize=9, color="#111111")
    ax.set_xticks(range(len(storage)), [f"{v:g}× S1" for v in storage])
    ax.set_yticks(range(len(flows)), [f"{100*v:g}%" for v in flows])
    ax.set_xlabel("보관용량")
    ax.set_ylabel("설비 고장률")
    viz.titled(ax, "보관 여유와 고장률을 바꿔도 기본가격 C1은 열세였다",
               "색과 값은 C1−현행 일 순이익; C1은 해당 보관한도에서 재최적화")
    fig.colorbar(image, ax=ax, label="ΔNet (USD/day)")
    viz.source_note(fig, "S1 합계 8,011칸을 기준으로 0.75×/1×/1.5×; 파일럿 5 paired 반복")
    _save(fig, "fig3_failure_storage_sensitivity")


def plot_7year_equipment() -> None:
    data = pd.read_csv(ROOT / "reports" / "exp7_main.csv")
    data = data[(data.case == "base") & (data.variant.fillna("") == "") &
                data.config.isin(["cur_P4R2", "des_P4R2"])]
    current = data[data.config == "cur_P4R2"]
    invest = data[data.config == "des_P4R2"]
    paired = paired_delta(current, invest, value="net_term_after_equip")
    groups = [current.net_term_after_equip, invest.net_term_after_equip]
    means = [float(x.mean()) for x in groups]
    errors = [1.96 * float(x.std(ddof=1)) / np.sqrt(len(x)) for x in groups]
    fig, ax = plt.subplots(figsize=(8.5, 5.0), constrained_layout=True)
    bars = ax.bar(["현행 설비", "C1 계획"], means, yerr=errors, capsize=4,
                  color=[viz.BASELINE_GRAY, viz.HIGHLIGHT[0]])
    ax.set_ylabel("7년 평균 일 순이익 (USD/day, C1 연환산비 차감·끝 가치 포함)")
    ax.ticklabel_format(axis="y", style="plain")
    ax.bar_label(bars, labels=[f"${x:,.0f}" for x in means], padding=4)
    viz.titled(ax, "기본 7년 운영에서 C1의 추가 순효과는 하루 약 $601이었다",
               f"paired Δ ${paired['mean']:,.0f}/일 [{paired['ci95_low']:,.0f}, {paired['ci95_high']:,.0f}], 30/30 승; 판정지연은 0.50→1.24일")
    viz.source_note(fig, "exp7_main.csv, seed 71, rep 0–29; 회계 phase 2 검토 범위 확인 필요")
    _save(fig, "fig4_7year_current_vs_c1")


def plot_7year_npv() -> None:
    data = pd.read_csv(ROOT / "reports" / "exp15c" / "longterm_npv_summary.csv")
    conditions = [(8, 0.03, 0.0, 0.02, "낮은 비용 가정"),
                  (5, 0.07, 0.1, 0.05, "기본 가정"),
                  (3, 0.12, 0.2, 0.1, "높은 비용 가정")]
    strategies = ["S1_original_C1", "S2_one_year_defer", "S3_half_step", "S4_reopt_price_1p5"]
    labels = ["기존 C1", "1년 연기", "절반 단계", "1.5× 재최적화"]
    fig, ax = plt.subplots(figsize=(10, 5.5), constrained_layout=True)
    x = np.arange(len(strategies)); width = 0.24
    for i, (life, discount, install, maintenance, label) in enumerate(conditions):
        selected = data[(data.life == life) & (data.discount == discount) &
                        (data.install_mult == install) & (data.maintenance_mult == maintenance)]
        means = [float(selected.loc[selected.strategy == strategy, "npv_mean"].iloc[0] / 1e6)
                 for strategy in strategies]
        low = [float(selected.loc[selected.strategy == strategy, "npv_ci95_low"].iloc[0] / 1e6)
               for strategy in strategies]
        high = [float(selected.loc[selected.strategy == strategy, "npv_ci95_high"].iloc[0] / 1e6)
                for strategy in strategies]
        ax.bar(x + (i - 1) * width, means, width, label=label,
               yerr=[np.array(means) - low, np.array(high) - means], capsize=2)
    ax.axhline(0, color=viz.TEXT_PRIMARY, linewidth=1.0)
    ax.set_xticks(x, labels)
    ax.set_ylabel("S0 대비 7년 NPV (million USD)")
    ax.legend()
    viz.titled(ax, "7년 투자 순위는 실제 견적이 아닌 비용 가정에 따라 달라졌다",
               "낮음·기본·높음은 수명·할인율·설치·유지보수의 묶음 시나리오")
    viz.source_note(fig, "15-C, 각 전략·비용 조합 10 paired 반복; NPV는 명시된 cash-flow proxy")
    _save(fig, "fig5_7year_npv_sensitivity")


def main() -> None:
    viz.setup()
    plot_flow_price()
    plot_flow_lines()
    plot_failure_storage()
    plot_7year_equipment()
    plot_7year_npv()
    print(f"Saved five study-3 figures under {OUT}")


if __name__ == "__main__":
    main()
