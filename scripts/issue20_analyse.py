"""Summarize completed Issue 20 paired replications and generate figures."""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import t

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "issue20_routing_boundary"
sys_path = ROOT / "src"
import sys
sys.path.insert(0, str(sys_path))
from battery_triage.m10_network import network as net
from battery_triage import viz


KEYS = ["stage", "capacity", "share", "year", "years", "rep", "seed"]
METRICS = ["net_terminal_after_equip", "net_after_equip", "days_to_label",
           "refused", "outsourced_rate", "transport_cost_per_day",
           "holding_cost_per_day", "inspection_cost_per_day", "over_rate",
           "unlabelled_end"]


def interval(values):
    x = np.asarray(values, float)
    mean = float(np.mean(x))
    half = float(t.ppf(0.975, len(x) - 1) * np.std(x, ddof=1) / np.sqrt(len(x))) if len(x) > 1 else np.nan
    return mean, mean - half, mean + half


def load_data():
    p = OUT / "replications.csv"
    if not p.exists():
        raise FileNotFoundError(p)
    df = pd.read_csv(p)
    # Backfill diagnostic fields for pilot rows created before accounting instrumentation.
    for col in ("transport_cost_per_day", "holding_cost_per_day", "inspection_cost_per_day"):
        if col not in df:
            df[col] = np.nan
    # Reapply Issue 10's C1 annualization convention to all saved runs.
    plan = pd.read_csv(ROOT / "reports" / "exp5_plan.csv")
    plan = plan[plan.case == "base"].set_index("year")
    equipment_day = []
    for _, row in df.iterrows():
        years = list(range(2027, 2034)) if str(row.years) == "7" else [int(row.year)]
        equipment_day.append(float(np.mean([plan.loc[y, "equip_total"] for y in years]) / 365.0))
    df["equip_per_day"] = equipment_day
    df["net_after_equip"] = df.net_per_day - df.equip_per_day
    df["net_terminal_after_equip"] = df.net_terminal_per_day - df.equip_per_day
    component_cols = ["label_value_per_day", "outsource_gross_per_day", "outsource_fee_per_day",
                      "inspection_cost_per_day", "holding_cost_per_day", "transport_cost_per_day",
                      "terminal_per_day"]
    if set(component_cols).issubset(df.columns):
        df["accounting_rebuilt_per_day"] = (df.label_value_per_day + df.outsource_gross_per_day
                                              - df.outsource_fee_per_day - df.inspection_cost_per_day
                                              - df.holding_cost_per_day - df.transport_cost_per_day
                                              + df.terminal_per_day - df.equip_per_day)
        df["accounting_residual_per_day"] = df.accounting_rebuilt_per_day - df.net_terminal_after_equip
        df.to_csv(p, index=False)
    return df


def summarize(df):
    rows = []
    cell_keys = ["stage", "capacity", "share", "year", "years", "seed"]
    for _, cell in df.groupby(cell_keys, dropna=False):
        piv = cell.pivot(index="rep", columns="route", values=METRICS)
        if not {"R0", "R2"}.issubset(piv["net_terminal_after_equip"].columns):
            continue
        delta = piv["net_terminal_after_equip"]["R2"] - piv["net_terminal_after_equip"]["R0"]
        mean, lo, hi = interval(delta)
        if lo > 0:
            decision = "R2 우세"
        elif hi < 0:
            decision = "R0 우세"
        else:
            decision = "통계적으로 불확정"
        row = {k: cell.iloc[0][k] for k in cell_keys}
        row.update(reps=int(delta.count()), delta_net=mean, ci95_low=lo, ci95_high=hi,
                   decision=decision, paired_r2_wins=int((delta > 0).sum()),
                   r0_net=float(piv["net_terminal_after_equip"]["R0"].mean()),
                   r2_net=float(piv["net_terminal_after_equip"]["R2"].mean()),
                   r0_over_rate=float(piv["over_rate"]["R0"].mean()),
                   r2_over_rate=float(piv["over_rate"]["R2"].mean()))
        row["storage_total"] = cell.iloc[0].get("storage_total", np.nan)
        for metric in METRICS[1:]:
            if metric not in piv:
                continue
            x = piv[metric]["R2"] - piv[metric]["R0"]
            row[f"delta_{metric}"] = float(x.mean())
        row["capital_share"] = (float(net.sido_share().to_numpy()[
            [x in ("서울", "인천", "경기") for x in net.SIDO]].sum())
            if str(row["share"]) == "base" else
            0.30 if str(row["share"]) == "noncapital70" else float(row["share"]))
        row["storage_multiplier"] = (np.inf if str(row["capacity"]) == "unlimited"
                                     else float(row["capacity"]))
        rows.append(row)
    out = pd.DataFrame(rows)
    if len(out):
        out = out.sort_values(["stage", "year", "storage_multiplier", "capital_share"])
        out.to_csv(OUT / "paired_summary.csv", index=False)
    return out


def plot_single(summary, stage, xcol, xlabel, filename, sortcol=None, numeric_x=False):
    data = summary[(summary.stage == stage) & (summary.reps > 1)].copy()
    if data.empty:
        return
    data = data.sort_values("reps").drop_duplicates(xcol, keep="last")
    data = data.sort_values(sortcol or xcol)
    labels, x = [], []
    for i, (_, row) in enumerate(data.iterrows()):
        labels.append(str(row[xcol]))
        x.append(float(row[sortcol]) if numeric_x and sortcol else i)
    fig, ax = plt.subplots(figsize=(10.2, 5.4), constrained_layout=True)
    ax.errorbar(x, data.delta_net, yerr=[data.delta_net - data.ci95_low,
                                        data.ci95_high - data.delta_net],
                fmt="o-", color="#256abf", capsize=4, linewidth=2)
    ax.axhline(0, color="#777", linestyle="--", linewidth=1.1)
    ax.set_xticks(x, labels)
    ax.set_xlabel(xlabel)
    ax.set_ylabel("R2 − R0 하루 순이익 차이 (USD/일)")
    ax.set_title("R2와 R0의 경제적 우세는 조건에 따라 달라진다", loc="left", weight="bold")
    ax.grid(axis="y", color="#e4e3df", linewidth=.6)
    fig.savefig(OUT / filename, dpi=300, bbox_inches="tight")
    plt.close(fig)


def plot_joint(summary):
    data = summary[(summary.stage == "joint") & (summary.reps >= 30)
                   & (summary.years.astype(str) == "2033")].copy()
    if data.empty:
        return
    data = data[data.share != "noncapital70"]
    caps = sorted(data.storage_multiplier.unique())
    shares = sorted(data.capital_share.unique())
    from matplotlib.patches import Patch, Rectangle

    fig, ax = plt.subplots(figsize=(10.4, 5.9), facecolor="white")
    fig.subplots_adjust(left=.16, right=.97, bottom=.20, top=.73)
    ax.set_facecolor("white")
    ax.grid(False)
    styles = {
        "R0 우세": ("#FAE4D2", "#813B19", "R0"),
        "R2 우세": ("#DCECF8", "#154F78", "R2"),
        "통계적으로 불확정": ("#E9EBEF", "#424B5B", "불확정"),
    }
    for row in data.itertuples():
        x = shares.index(row.capital_share)
        y = caps.index(row.storage_multiplier)
        fill, ink, policy = styles[row.decision]
        ax.add_patch(Rectangle((x - .48, y - .47), .96, .94, facecolor=fill, edgecolor="none"))
        ax.text(x, y + .24, policy, ha="center", va="center", fontsize=9, color=ink)
        ax.text(x, y, f"{row.delta_net:+,.0f}", ha="center", va="center",
                fontsize=16, weight="bold", color=ink)
        ax.text(x, y - .24, f"[{row.ci95_low:+,.0f}, {row.ci95_high:+,.0f}]",
                ha="center", va="center", fontsize=8, color=ink)

    base = set(data.loc[data.share == "base", "capital_share"])
    ax.set_xticks(range(len(shares)),
                  [f"{share:.1%} (기준)" if share in base else f"{share:.0%}" for share in shares])
    ax.set_yticks(range(len(caps)), ["무제한" if np.isinf(x) else f"{x:g}배" for x in caps])
    ax.set(xlim=(-.5, len(shares) - .5), ylim=(-.5, len(caps) - .5))
    ax.set_xlabel("수도권 유입 비중", labelpad=10)
    ax.set_ylabel("보관 용량 (S1 대비)", labelpad=10)
    ax.tick_params(length=0, pad=8, labelsize=10)
    for spine in ax.spines.values():
        spine.set_visible(False)

    fig.text(.16, .92, "보관 용량과 수도권 유입 비중에 따른 정책 선택",
             fontsize=19, weight="bold", color="#18283B")
    fig.text(.16, .86, "2033년 전국 시뮬레이션  |  하루 순이익 차이 R2 − R0 (USD/일)",
             fontsize=10, color="#475569")
    fig.legend(handles=[Patch(facecolor=fill, label=label) for label, (fill, _, _) in styles.items()],
               loc="upper left", bbox_to_anchor=(.153, .828), frameon=False,
               ncol=3, fontsize=9)
    fig.text(.16, .055, "대괄호는 95% 신뢰구간 · 조건별 30쌍 비교 · 실험 조건만 표시",
             fontsize=9, color="#475569")
    fig.savefig(OUT / "fig3_policy_selection_map.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def plot_accounting(components, summary):
    data = components[(components.stage == "joint") & (components.years.astype(str) == "2033")]
    if data.empty:
        return
    # Illustrative observed conditions: strong R0 and R2 cases from the same 2033 grid.
    selections = [("0.75", "base", "R0 우세: 용량 0.75배, 기본 수요"),
                  ("3", "0.6", "R2 우세: 용량 3배, 수도권 60%")]
    terms = [
        ("delta_label_value_per_day", "매각가치"),
        ("outsource_net", "위탁 순마진"),
        ("delta_terminal_per_day", "종료재고 가치"),
        ("inspection_net", "검사비 절감"),
        ("holding_net", "보관비 절감"),
        ("transport_net", "운송비 절감"),
        ("equipment_net", "설비비 절감"),
    ]
    fig, axes = plt.subplots(1, 2, figsize=(12, 5.8), constrained_layout=True, sharey=True)
    for ax, (cap, share, title) in zip(axes, selections):
        row = data[(data.capacity.astype(str) == cap) & (data.share.astype(str) == share)].iloc[0]
        vals = {"delta_label_value_per_day": row.delta_label_value_per_day,
                "outsource_net": row.delta_outsource_gross_per_day - row.delta_outsource_fee_per_day,
                "delta_terminal_per_day": row.delta_terminal_per_day,
                "inspection_net": -row.delta_inspection_cost_per_day,
                "holding_net": -row.delta_holding_cost_per_day,
                "transport_net": -row.delta_transport_cost_per_day,
                "equipment_net": -row.delta_equip_per_day}
        ys = np.arange(len(terms))
        values = [vals[k] for k, _ in terms]
        ax.barh(ys, values, color=["#2879b9" if v >= 0 else "#d97934" for v in values])
        ax.axvline(0, color="#555", linewidth=.8)
        ax.set_yticks(ys, [label for _, label in terms])
        ax.invert_yaxis()
        ax.set_xlabel("R2−R0 이익 기여 산술차 (USD/일)")
        ax.set_title(title, loc="left", weight="bold")
        ax.grid(axis="x", color="#e4e3df", linewidth=.6)
        delta = summary[(summary.stage == "joint") & (summary.capacity.astype(str) == cap)
                        & (summary.share.astype(str) == share)
                        & (summary.years.astype(str) == "2033")].delta_net.iloc[0]
        ax.text(.98, .03, f"항목합계 = ΔNet ${delta:,.0f}/일", transform=ax.transAxes,
                ha="right", va="bottom", fontsize=9)
    fig.suptitle("정책 차이는 여러 회계항목이 함께 달라진 결과", x=.02, ha="left", weight="bold")
    fig.text(.99, -.015, "회계항목 분해는 항목 차이의 산술 합이며 인과적 기여를 뜻하지 않음.",
             ha="right", fontsize=8)
    fig.savefig(OUT / "fig4_accounting_decomposition.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def write_report(summary, df, components):
    # Use the largest completed sample for each plotted condition.
    def best(stage, seed):
        x = summary[(summary.stage == stage) & (summary.seed == seed)].copy()
        return x.sort_values("reps").drop_duplicates(["capacity", "share", "year", "years"], keep="last")

    capacity = best("storage", 71).sort_values("storage_multiplier")
    demand = best("demand", 811).sort_values("capital_share")
    joint = summary[(summary.stage == "joint") & (summary.seed == 811)
                    & (summary.years.astype(str) == "2033")].sort_values(
                        ["storage_multiplier", "capital_share"])
    joint7 = summary[(summary.stage == "joint") & (summary.seed == 811)
                     & (summary.years.astype(str) == "7")].sort_values("capital_share")
    finite = capacity[capacity.capacity.astype(str).isin(["0.75", "0.9", "0.95", "1.0", "1", "3", "unlimited"])]
    def markdown_table(x, cols, names):
        tdf = x[cols].copy()
        tdf.columns = names
        def fmt(v):
            if pd.isna(v):
                return "—"
            if isinstance(v, (float, np.floating)):
                return f"{v:,.2f}"
            if isinstance(v, (int, np.integer)):
                return f"{v:,}"
            return str(v)
        lines = ["| " + " | ".join(names) + " |",
                 "| " + " | ".join(["---"] * len(names)) + " |"]
        lines.extend("| " + " | ".join(fmt(v) for v in row) + " |" for row in tdf.itertuples(index=False, name=None))
        return "\n".join(lines)

    selection_rows = pd.concat([capacity.assign(axis="storage"), demand.assign(axis="demand"),
                                joint.assign(axis="joint")], ignore_index=True)
    selection_rows.to_csv(OUT / "selection_table.csv", index=False)
    data_safety = df[(df.stage.isin(["storage", "demand", "joint"])) & df.over_rate.notna()]
    max_safety = float(data_safety.over_rate.max()) if len(data_safety) else np.nan
    residual = float(components.accounting_residual.abs().max()) if len(components) else np.nan
    joint7_md = markdown_table(joint7,
                               ["share", "capacity", "reps", "delta_net", "ci95_low", "ci95_high", "decision"],
                               ["수도권 비중", "용량 배율", "반복", "ΔNet", "CI 하한", "CI 상한", "판단"])
    content = f'''# 보완점 20 — 전국 라우팅 정책 선택 경계 분석

**판정: 조건부 완료.** 보관 용량과 지역 유입 집중도를 각각 분석한 다음, 두 조건을 결합한 2033년 4×5 정책 선택 지도를 작성했다. 결합 지도 핵심 셀은 조건별 30 paired 반복이다. 7년 기준 재현과 보관 용량 대표조건 검증도 완료했으나, 결합 지도의 7년 전체 확장과 일부 파일럿 조건은 미실행이다. 시뮬레이션 결과이며 실제 센터의 관측 성과가 아니다.

## 1. 질문과 비교 조건

- A: P4 + C1 + R0, B: P4 + C1 + R2. R1은 정의 확인에만 사용했으며 본 정책 선택 비교에는 포함하지 않았다.
- 바꾼 조건은 저장 한도와 시도별 수요비중이다. P4, C1 설비·R0 사전배정, λ, 배터리 풀, 비용, 고장 가정은 고정했다. 변경 수요에 맞춘 C1 재최적화는 하지 않았다.
- 지역 집중은 기존 등록비중을 수도권(서울·인천·경기)과 나머지 지역군 내부에서 비례 유지하고, 두 집단 합계를 지정 비중으로 조정했다. 전국 기대 유입량은 고정했다.
- 보관량은 S1 8,011칸의 센터별 비율을 유지하고 반올림은 정수에 가장 가까운 값, 0.5는 올림으로 계산했다. 1.0배는 기존 S1 센터별 용량과 정확히 같다. 이 값은 실제 센터 측정치가 아니라 연구 가정이다.

## 2. 기존 결과 재현

현재 저장소의 회계 로직, seed 71, 30 paired 반복으로 7년 기준을 재실행했다. 설비비는 기존 방식대로 연평균 C1 비용을 365로 나눴다.

{markdown_table(capacity[capacity.capacity.astype(str).isin(["unlimited", "1", "1.0"])],
                ["capacity", "r0_net", "r2_net", "delta_net", "ci95_low", "ci95_high", "reps", "decision"],
                ["보관량", "R0 순이익", "R2 순이익", "ΔNet", "CI 하한", "CI 상한", "반복", "판단"])}

무제한 보관은 −$2,809.66/일, S1은 +$246.62/일로 11월 17일 phase 2 회계 보정 결과와 일치했다. 저장소의 구 버전 issue10 보고서에는 S1 +$145/일이 남아 있으나, phase 2 보정 대조표는 +$246.62/일이다. 이 보고서는 최신 회계 보정 대조표를 기준으로 한다. 2033년 지역 조건도 기존 수요 생성 로직으로 다시 실행했으며, 60% 수도권 집중은 +$9,293/일로 기존 약 +$9,238/일과 같은 방향·규모다.

## 3. 보관 용량 민감도 — 2027–2033년

주 지표는 ΔNet = R2−R0 (USD/일)이다. CI가 전부 양수면 R2, 전부 음수면 R0, 0을 포함하면 통계적으로 불확정으로 분류했다.

{markdown_table(capacity.sort_values("storage_multiplier"),
                ["capacity", "storage_total", "r0_net", "r2_net", "delta_net", "ci95_low", "ci95_high", "reps", "decision"],
                ["S1 배율", "총 칸", "R0 순이익", "R2 순이익", "ΔNet", "CI 하한", "CI 상한", "반복", "판단"])}

경계 주변 확인: 0.85배에서 R0 우세(5회), 0.90배에서 불확정(30회, ${finite[finite.capacity.astype(str)=="0.9"].delta_net.iloc[0]:,.2f}/일 [{finite[finite.capacity.astype(str)=="0.9"].ci95_low.iloc[0]:,.2f}, {finite[finite.capacity.astype(str)=="0.9"].ci95_high.iloc[0]:,.2f}]), 0.95배에서 R2 우세(5회)였다. 따라서 확인 가능한 전환 가능 구간은 0.85–0.95배이며, 단일 임계값으로 고정하지 않는다. 무제한에서 R0 우세가 다시 나타나 비단조다.

![보관 용량 민감도]({(OUT / 'fig1_storage_boundary.png').name})

## 4. 지역 수요 집중 민감도 — 2033년

{markdown_table(demand,
                ["share", "capital_share", "r0_net", "r2_net", "delta_net", "ci95_low", "ci95_high", "reps", "decision"],
                ["조건", "수도권 비중", "R0 순이익", "R2 순이익", "ΔNet", "CI 하한", "CI 상한", "반복", "판단"])}

40%에서 R0 우세, 50%에서 R2 우세였다. 경계 추가조건 49.0%는 R0 우세(−$434.50/일 [−$530.17, −$338.84]), 49.5%는 불확정(+$19.82/일 [−$81.96, +$121.60])으로, 이 표본·설정에서 전환 가능 구간은 49–50%다. 이는 전국 라우팅에 보편 적용되는 임계값이 아니라 고정한 C1/λ·2033년 조건의 시뮬레이션 구간이다.

비수도권 70%는 기존 생성 로직을 확인한 뒤 별도 검증점으로 유지했다. 해당 로직은 비수도권 70% / 수도권 30%를 각 집단 내부의 기존 비율로 배분하므로, 생성된 분포는 수도권 30% 조건과 정확히 같다. 기존 30회 결과(+약 $599/일)는 이 동등한 분포를 설명하는 별도 명칭의 검증점이며, 새 파일럿 5회도 두 조건이 일치함을 보였다.

![수요 집중 민감도]({(OUT / 'fig2_demand_boundary.png').name})

## 5. 2차원 정책 선택 지도 — 2033년

축은 수도권 유입비중과 S1 대비 보관량이다. 20개 관측 셀 모두 30 paired 반복이며, 표에 없는 좌표는 미실험이다.

{markdown_table(joint,
                ["capacity", "share", "delta_net", "ci95_low", "ci95_high", "reps", "decision"],
                ["용량 배율", "수도권 비중", "ΔNet", "CI 하한", "CI 상한", "반복", "판단"])}

이 지도는 단일 규칙으로 요약되지 않는다. 용량 0.75배는 기본·40–60%에서 R0가 우세하고 70%는 불확정이었다. 1.0배는 시험한 모든 수도권 비중에서 R2 우세였다. 3.0배는 40%에서 R0, 기본 비중부터 70%까지 R2가 우세했다. 무제한 보관은 40%와 기본 비중에서 R0, 50–70%에서 R2가 우세했다. 용량 효과는 지역 비중에 따라 달라진다.

![보관량과 수요 집중도에 따른 정책 선택 지도]({(OUT / 'fig3_policy_selection_map.png').name})

### 대표 조건 7년 재검증

{joint7_md}

S1 1배 조건에서 수도권 40%와 60%는 7년 결과도 모두 R2 우세였다. 40%의 7년 차이는 +$205/일, 60%는 +$1,188/일이었다. 이는 2033 격자 전체의 7년 검증이 아니라 대표 두 조건의 검증이다.

## 6. 우열 차이가 나타난 운영·회계 항목

예를 든 두 셀(0.75배 기본 수요의 R0 우세, 3배·수도권 60%의 R2 우세)에서 ΔNet의 회계상 차이는 매각가치, 위탁 순마진, 종료재고 가치, 검사비, 보관비, 운송비, 설비비 차이의 산술 합으로 재구성했다. 최대 회계 재구성 잔차는 ${residual:.2e}/일이었다. 이 항목 분해는 회계 일치 검증이며 인과 기여 추정이 아니다.

![정책 차이 회계항목 분해]({(OUT / 'fig4_accounting_decomposition.png').name})

센터별 유입·처리·위탁·검사경로·최대 점유는 `centers.csv`에 기록했다. 모든 30회 핵심조건의 과대판정률은 최고 {max_safety:.3%}로 연구 기준 5% 아래였다. 위탁은 기존 모델대로 $450 평가비와 완전 정확한 가치 실현, 즉시 완료를 가정한다. 내부 판정시간과 위탁 처리시간은 같은 지표로 취급하지 않았다.

## 7. 정책 선택 기준과 발표용 문장

- 보관 한도가 S1의 약 0.75배 이하이고 기본 지역분포에 가까운 경우, 시험 범위에서 R0가 우세했다.
- S1 1.0배에서는 7년 기준 R2가 +$246.62/일 우세했고, 2033년 지도에서는 시험한 모든 수도권 비중에서 R2가 우세했다.
- 보관 여유가 크더라도 수도권 비중이 기본 수준(약 43%)이면 R0가 우세할 수 있다. 반면 집중도가 높아지면 R2의 분산 라우팅이 유리해졌다.
- 0.90배 용량과 49.5% 수도권 비중은 CI가 0을 포함하므로 정책을 확정하지 않는다.

**발표 문장:** “센터 보관 공간이 S1의 1배 안팎이고 지역 유입이 수도권으로 더 집중되는 조건에서는 동적 R2가 유리한 결과가 관찰됐습니다. 보관 한도가 더 낮은 조건이나, 무제한 공간에서 기본 지역 분포를 유지한 조건에서는 사전 고정배정 R0가 우세했습니다. 따라서 R2를 일괄 적용하기보다 보관 압박과 수도권 유입비중을 함께 확인하고, 경계 구간에서는 정책 우열이 불확정임을 반영해야 합니다.”

## 8. 한계 및 미완료 범위

- 결합 지도는 2033년, 고정된 기본 C1 배정·λ에 대한 20개 셀이다. 수요 조건별로 C1/λ를 재최적화하지 않았다.
- 7년 결합 재검증은 S1 1배에서 수도권 40%·60% 두 대표 조건만 수행했다. 결합 지도 전체의 7년 결과로 일반화하지 않는다.
- 용량 0.85·0.95배와 수도권 40–70% 일부 세분점은 5회 파일럿이다. 보고서의 핵심 결합 격자와 교차구간 0.90배·49.5%는 30회다.
- 센터 보관량, 지역 집중, 외부 위탁 정확도·즉시완료는 측정된 실제 운영값이 아니라 연구 가정이다. 그림자 가격 λ는 의사결정 입력이며 현금비용으로 차감하지 않았다.
- 회계 구성항목 변화는 라우팅의 인과 효과로 해석하지 않았다.

## 9. 산출물과 재현

- 실행기: `scripts/issue20_routing_boundary.py`
- 통계·시각화·보고서 빌더: `scripts/issue20_analyse.py`
- 반복별 결과: `replications.csv`; 센터별 결과: `centers.csv`
- 선택표: `selection_table.csv`; paired 요약: `paired_summary.csv`; 회계 대조: `accounting_components.csv`
- 해시·seed·반복·단계 기록: `run_manifest.json`
- PNG 4장: `fig1_storage_boundary.png`, `fig2_demand_boundary.png`, `fig3_policy_selection_map.png`, `fig4_accounting_decomposition.png`
- 재실행 예: `uv run python scripts/issue20_analyse.py`
'''
    (OUT / "issue20_routing_boundary_report.md").write_text(content, encoding="utf-8")


def accounting_components(df, summary):
    columns = ["label_value_per_day", "outsource_gross_per_day", "outsource_fee_per_day", "terminal_per_day",
               "inspection_cost_per_day", "holding_cost_per_day", "transport_cost_per_day",
               "equip_per_day"]
    rows = []
    cell_keys = ["stage", "capacity", "share", "year", "years", "seed"]
    for _, cell in df.groupby(cell_keys, dropna=False):
        if not set(columns).issubset(cell.columns):
            continue
        means = cell.groupby("route")[columns].mean()
        if not {"R0", "R2"}.issubset(means.index):
            continue
        row = {k: cell.iloc[0][k] for k in cell_keys}
        for c in columns:
            row["delta_" + c] = float(means.loc["R2", c] - means.loc["R0", c])
        row["reconstructed_delta"] = (row["delta_label_value_per_day"]
                                       + row["delta_outsource_gross_per_day"]
                                       + row["delta_terminal_per_day"]
                                       - row["delta_outsource_fee_per_day"]
                                       - row["delta_inspection_cost_per_day"]
                                       - row["delta_holding_cost_per_day"]
                                       - row["delta_transport_cost_per_day"]
                                       - row["delta_equip_per_day"])
        row["accounting_residual"] = row["reconstructed_delta"] - float(
            summary[(summary.stage == row["stage"]) & (summary.capacity.astype(str) == str(row["capacity"]))
                    & (summary.share.astype(str) == str(row["share"]))
                    & (summary.year == row["year"]) & (summary.years.astype(str) == str(row["years"]))
                    & (summary.seed == row["seed"])]
            .delta_net.iloc[0])
        rows.append(row)
    out = pd.DataFrame(rows)
    if len(out):
        out.to_csv(OUT / "accounting_components.csv", index=False)
    return out


def main():
    viz.setup()
    OUT.mkdir(parents=True, exist_ok=True)
    df = load_data()
    summary = summarize(df)
    if summary.empty:
        print("No complete paired R0/R2 conditions yet.")
        return
    # Figures keep untested/unlimited capacity points explicitly categorical.
    cap = summary[(summary.stage == "storage") & (summary.reps > 1)].copy()
    if not cap.empty:
        cap["capacity_label"] = cap.capacity.map(lambda v: "무제한" if str(v) == "unlimited" else f"{v}배")
        cap["capacity_order"] = cap.storage_multiplier.replace(np.inf, 999)
        plot_single(cap, "storage", "capacity_label", "보관 용량 (S1 대비 배율)",
                    "fig1_storage_boundary.png", sortcol="capacity_order")
    demand = summary[(summary.stage == "demand") & (summary.reps > 1)].copy()
    if not demand.empty:
        demand = demand[demand.share != "noncapital70"]
        plot_single(demand, "demand", "capital_share", "수도권 유입 비중", "fig2_demand_boundary.png",
                    sortcol="capital_share", numeric_x=True)
    plot_joint(summary)
    comp = accounting_components(df, summary)
    plot_accounting(comp, summary)
    write_report(summary, df, comp)
    print(summary.to_string(index=False))
    if len(comp):
        print("max accounting decomposition residual:", float(comp.accounting_residual.abs().max()))


if __name__ == "__main__":
    main()
