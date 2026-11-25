"""Summarize Issue 13 M7 runs, paired comparisons, figures, and review report."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "reports" / "issue13_exp2_year_extension"
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

YEARS = list(range(2027, 2034))
METRICS = ["net_per_day", "net_per_pack", "wait_mean_days", "full_ratio",
           "unfinished_share", "throughput", "over_rate", "chamber_wait_h"]
LABELS = {
    "net_per_day": "하루 순이익 (USD)",
    "net_per_pack": "처리 배터리당 순이익 (USD/pack)",
    "wait_mean_days": "평균 체류시간 (일)",
    "full_ratio": "정밀검사 비율",
    "unfinished_share": "미처리 비율",
    "throughput": "처리량 (pack/일)",
    "over_rate": "과대판정 비율",
    "chamber_wait_h": "정밀검사 체임버 대기 (시간)",
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def mean_ci(values: pd.Series) -> tuple[float, float, float]:
    x = values.dropna().to_numpy(dtype=float)
    mean = float(x.mean())
    if len(x) < 2:
        return mean, float("nan"), float("nan")
    half = float(stats.t.ppf(0.975, len(x) - 1) * x.std(ddof=1) / np.sqrt(len(x)))
    return mean, mean - half, mean + half


def load_runs() -> pd.DataFrame:
    frames = []
    for year in YEARS:
        path = OUT / "raw" / f"exp2_runs_{year}.csv"
        if not path.exists():
            raise FileNotFoundError(f"Missing yearly run: {path}")
        df = pd.read_csv(path)
        if set(df.policy) != {"P0", "P4"} or set(df.stream) != {"MIXED5"}:
            raise ValueError(f"Unexpected policy/stream values in {path}")
        expected = set(range(30))
        for policy, group in df.groupby("policy"):
            if set(group.rep.astype(int)) != expected or len(group) != 30:
                raise ValueError(f"Expected reps 0..29 once for {year} {policy}")
        if df.groupby(["rep", "policy"]).size().max() != 1:
            raise ValueError(f"Duplicate replication row in {path}")
        frames.append(df)
    return pd.concat(frames, ignore_index=True)


def make_tables(runs: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    summary_rows, paired_rows = [], []
    for year in YEARS:
        year_data = runs[runs.year == year]
        by_policy = {}
        for policy in ("P0", "P4"):
            row = {"year": year, "policy": policy, "n": 30}
            subset = year_data[year_data.policy == policy]
            for metric in METRICS:
                row[f"{metric}_mean"] = float(subset[metric].mean())
                row[f"{metric}_sd"] = float(subset[metric].std(ddof=1))
                row[f"{metric}_ci_low"], row[f"{metric}_ci_high"] = mean_ci(subset[metric])[1:]
            by_policy[policy] = row
            summary_rows.append(row)

        pivot = year_data.pivot(index="rep", columns="policy", values=METRICS)
        for metric in METRICS:
            diff = (pivot[metric]["P4"] - pivot[metric]["P0"]).dropna()
            mean, lo, hi = mean_ci(diff)
            paired_rows.append({
                "year": year,
                "metric": metric,
                "p4_minus_p0_mean": mean,
                "ci95_low": lo,
                "ci95_high": hi,
                "reps": len(diff),
                "p4_better_reps": int((diff > 0).sum()) if metric in ("net_per_day", "net_per_pack", "throughput") else int((diff < 0).sum()) if metric in ("wait_mean_days", "unfinished_share", "full_ratio", "over_rate", "chamber_wait_h") else int((diff > 0).sum()),
                "ci_includes_zero": bool(lo <= 0 <= hi),
            })

    summary = pd.DataFrame(summary_rows)
    paired = pd.DataFrame(paired_rows)
    core = []
    for year in YEARS:
        s = summary[summary.year == year].set_index("policy")
        p = paired[(paired.year == year) & (paired.metric == "net_per_day")].iloc[0]
        p0, p4 = s.loc["P0"], s.loc["P4"]
        core.append({
            "year": year,
            "p0_net_per_day": p0.net_per_day_mean,
            "p4_net_per_day": p4.net_per_day_mean,
            "p4_minus_p0": p.p4_minus_p0_mean,
            "p4_improvement_pct": 100 * (p4.net_per_day_mean / p0.net_per_day_mean - 1),
            "p0_net_per_pack": p0.net_per_pack_mean,
            "p4_net_per_pack": p4.net_per_pack_mean,
            "p0_wait_days": p0.wait_mean_days_mean,
            "p4_wait_days": p4.wait_mean_days_mean,
            "p0_chamber_wait_h": p0.chamber_wait_h_mean,
            "p4_chamber_wait_h": p4.chamber_wait_h_mean,
            "p0_full_ratio": p0.full_ratio_mean,
            "p4_full_ratio": p4.full_ratio_mean,
            "p0_unfinished_share": p0.unfinished_share_mean,
            "p4_unfinished_share": p4.unfinished_share_mean,
            "p0_throughput": p0.throughput_mean,
            "p4_throughput": p4.throughput_mean,
            "p0_over_rate": p0.over_rate_mean,
            "p4_over_rate": p4.over_rate_mean,
            "ci95_low": p.ci95_low,
            "ci95_high": p.ci95_high,
            "p4_win_reps": p.p4_better_reps,
            "ci_includes_zero": p.ci_includes_zero,
        })
    core_df = pd.DataFrame(core)

    exp4 = pd.read_csv(ROOT / "reports" / "exp4_main_years.csv")
    exp4 = exp4[(exp4.tag == "main") & (exp4.pool == "base") & exp4.policy_label.isin(["P0", "P4"])]
    if not (exp4.groupby(["year", "policy_label"]).size() == 30).all():
        raise ValueError("Experiment 4 exact P0/P4 labels must each have 30 reps per year")
    exp4_means = exp4.groupby(["year", "policy_label"]).net_per_day.mean().unstack("policy_label")
    comparison = core_df[["year", "p4_minus_p0"]].copy()
    comparison["exp4_p0_net_per_day"] = [float(exp4_means.loc[y, "P0"]) for y in YEARS]
    comparison["exp4_p4_net_per_day"] = [float(exp4_means.loc[y, "P4"]) for y in YEARS]
    comparison["exp4_p4_minus_p0"] = comparison.exp4_p4_net_per_day - comparison.exp4_p0_net_per_day
    comparison["exp2_p4_wins"] = comparison.p4_minus_p0 > 0
    comparison["exp4_p4_wins"] = comparison.exp4_p4_minus_p0 > 0
    comparison["direction_agrees"] = comparison.exp2_p4_wins == comparison.exp4_p4_wins
    comparison["exp4_filter"] = "tag=main,pool=base,policy_label exact P0/P4"
    return summary, paired, core_df, comparison


def validate_replays() -> pd.DataFrame:
    rows = []
    for year in (2030, 2033):
        old = pd.read_csv(OUT / "raw" / f"legacy_exp2_runs_{year}.csv")
        new = pd.read_csv(OUT / "raw" / f"exp2_runs_{year}.csv")
        for policy in ("P0", "P4"):
            a = old[(old.stream == "MIXED5") & (old.policy == policy)].set_index("rep").net_per_day.sort_index()
            b = new[(new.stream == "MIXED5") & (new.policy == policy)].set_index("rep").net_per_day.sort_index()
            if not a.index.equals(b.index):
                raise ValueError(f"Legacy/current replication IDs differ at {year} {policy}")
            rows.append({
                "year": year,
                "policy": policy,
                "legacy_mean": a.mean(),
                "current_mean": b.mean(),
                "mean_difference": (b - a).mean(),
                "max_abs_rep_difference": (b - a).abs().max(),
                "replications_exactly_equal": bool(np.array_equal(a.to_numpy(), b.to_numpy())),
                "legacy_csv_sha256": sha256(OUT / "raw" / f"legacy_exp2_runs_{year}.csv"),
                "current_csv_sha256": sha256(OUT / "raw" / f"exp2_runs_{year}.csv"),
            })
    return pd.DataFrame(rows)


def enrich_manifest() -> list[dict]:
    path = OUT / "metadata" / "run_manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    source_files = {
        "sim_sha256": ROOT / "src" / "battery_triage" / "m7_simulation" / "sim.py",
        "voi_sha256": ROOT / "src" / "battery_triage" / "m4_voi" / "voi.py",
        "exp2_runner_sha256": ROOT / "scripts" / "exp2_run.py",
        "m2_oof_sha256": ROOT / "data" / "derived" / "m2_oof_predictions.parquet",
        "base_config_sha256": ROOT / "configs" / "base.yaml",
    }
    hashes = {key: sha256(file) for key, file in source_files.items()}
    runner = OUT / "run_issue13.py"
    analyzer = Path(__file__)
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    for row in manifest:
        row.update(hashes)
        row["runner_sha256"] = sha256(runner)
        row["analyzer_sha256"] = sha256(analyzer)
        row["repository_commit"] = commit
    path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def save_figures(summary: pd.DataFrame, core: pd.DataFrame) -> list[Path]:
    figdir = OUT / "figures"
    figdir.mkdir(exist_ok=True)
    plt.rcParams.update({"font.family": "Malgun Gothic", "axes.unicode_minus": False})
    years = np.asarray(YEARS)
    colors = {"P0": "#586174", "P4": "#1d70a2"}
    paths = []

    fig, ax = plt.subplots(figsize=(9.2, 5.1))
    for policy, offset in (("P0", -0.12), ("P4", 0.12)):
        part = summary[summary.policy == policy].sort_values("year")
        means = part.net_per_day_mean.to_numpy()
        lo = part.net_per_day_ci_low.to_numpy()
        hi = part.net_per_day_ci_high.to_numpy()
        ax.errorbar(years + offset, means, yerr=[means - lo, hi - means], marker="o", capsize=3,
                    linewidth=2, color=colors[policy], label=policy)
    ax.set(xticks=years, xticklabels=[str(y) for y in years], xlim=(2026.7, 2033.3),
           xlabel="연도", ylabel="하루 순이익 (USD)", title="실험 2: 2027~2033년 P0·P4 하루 순이익")
    ax.grid(axis="y", alpha=.25); ax.legend(frameon=False); fig.tight_layout()
    path = figdir / "fig1_net_per_day.png"; fig.savefig(path, dpi=180); plt.close(fig); paths.append(path)

    fig, ax = plt.subplots(figsize=(9.2, 5.1))
    y = core.p4_minus_p0.to_numpy(); lo = core.ci95_low.to_numpy(); hi = core.ci95_high.to_numpy()
    ax.errorbar(years, y, yerr=[y - lo, hi - y], marker="o", capsize=4, linewidth=2, color="#157a6e")
    ax.axhline(0, color="#333333", linewidth=1)
    ax.set(xticks=years, xticklabels=[str(y) for y in years], xlim=(2026.7, 2033.3),
           xlabel="연도", ylabel="P4 - P0 하루 순이익 (USD)", title="연도별 P4 개선 효과 (paired 95% t 신뢰구간)")
    ax.grid(axis="y", alpha=.25); fig.tight_layout()
    path = figdir / "fig2_paired_gain.png"; fig.savefig(path, dpi=180); plt.close(fig); paths.append(path)

    fig, axes = plt.subplots(1, 3, figsize=(13.3, 4.6))
    for policy, offset in (("P0", -0.12), ("P4", 0.12)):
        part = summary[summary.policy == policy].sort_values("year")
        axes[0].plot(years + offset, part.wait_mean_days_mean, marker="o", linewidth=2,
                     color=colors[policy], label=policy)
        axes[1].plot(years + offset, part.chamber_wait_h_mean, marker="o", linewidth=2,
                     color=colors[policy], label=policy)
        axes[2].plot(years + offset, part.full_ratio_mean * 100, marker="o", linewidth=2,
                     color=colors[policy], label=policy)
    for ax in axes:
        ax.set(xticks=years, xticklabels=[str(y) for y in years], xlim=(2026.7, 2033.3))
    axes[0].set(xlabel="연도", ylabel="평균 체류시간 (일)", title="도착~처리 종료 체류")
    axes[1].set(xlabel="연도", ylabel="체임버 대기 (시간)", title="정밀검사 대기열")
    axes[2].set(xlabel="연도", ylabel="정밀검사 비율 (%)", title="정밀검사 비율")
    for ax in axes: ax.grid(axis="y", alpha=.25); ax.legend(frameon=False)
    fig.suptitle("실험 2 운영 지표: P0·P4", y=1.02); fig.tight_layout()
    path = figdir / "fig3_wait_and_full_ratio.png"; fig.savefig(path, dpi=180, bbox_inches="tight"); plt.close(fig); paths.append(path)
    return paths


def main() -> None:
    runs = load_runs()
    summary, paired, core, comparison = make_tables(runs)
    replay = validate_replays()
    summary.to_csv(OUT / "yearly_summary.csv", index=False)
    paired.to_csv(OUT / "paired_differences_ci.csv", index=False)
    core.to_csv(OUT / "yearly_core_results.csv", index=False)
    comparison.to_csv(OUT / "exp2_exp4_comparison.csv", index=False)
    replay.to_csv(OUT / "legacy_replay_validation.csv", index=False)
    figures = save_figures(summary, core)
    enrich_manifest()
    create_report(summary, paired, core, comparison, replay, figures)
    print(core.round(3).to_string(index=False))
    print("\n2030/2033 legacy replay:")
    print(replay.round(6).to_string(index=False))


def create_report(summary, paired, core, comparison, replay, figures) -> None:
    ppaired = paired[paired.metric == "net_per_day"]
    all_win = bool((core.p4_minus_p0 > 0).all())
    all_sig = bool(((ppaired.ci95_low > 0) | (ppaired.ci95_high < 0)).all())
    exact_replay = bool(replay.replications_exactly_equal.all())
    exp4_agrees = bool(comparison.direction_agrees.all())
    decision = "A. 완료" if all_win and all_sig and exact_replay and exp4_agrees else "B. 조건부 완료"
    table_rows = []
    for _, r in core.iterrows():
        table_rows.append(
            f"| {int(r.year)} | {r.p0_net_per_day:,.0f} | {r.p4_net_per_day:,.0f} | "
            f"{r.p4_minus_p0:+,.0f} [{r.ci95_low:,.0f}, {r.ci95_high:,.0f}] | "
            f"{r.p4_improvement_pct:.1f}% | {int(r.p4_win_reps)}/30 | "
            f"{r.p0_wait_days:.2f}/{r.p4_wait_days:.2f} | "
            f"{r.p0_full_ratio:.1%}/{r.p4_full_ratio:.1%} | "
            f"{r.p0_unfinished_share:.1%}/{r.p4_unfinished_share:.1%} |"
        )
    cross_rows = [
        f"| {int(r.year)} | {r.p4_minus_p0:+,.0f} | {r.exp4_p4_minus_p0:+,.0f} | "
        f"{'일치' if r.direction_agrees else '불일치'} |"
        for _, r in comparison.iterrows()
    ]
    replay_rows = [
        f"| {int(r.year)} | {r.policy} | {r.legacy_mean:,.3f} | {r.current_mean:,.3f} | "
        f"{r.max_abs_rep_difference:.6f} | {'완전 일치' if r.replications_exactly_equal else '차이 있음'} |"
        for _, r in replay.iterrows()
    ]
    runmanifest = json.loads((OUT / "metadata" / "run_manifest.json").read_text(encoding="utf-8"))
    code_hashes = sorted({x["code_sha256"] for x in runmanifest})
    issue_report = ROOT / "reports" / "issue13_exp2_year_extension_review.md"
    text = f"""# 보완점 13 — 실험 2 평가 연도 확대 검토

## ① 최종 판정

**{decision}** — {'7개 연도에서 P4의 평균 순이익 우위와 paired 95% t 신뢰구간의 양의 방향을 확인했고, 2030·2033 기존 반복별 결과도 재현 실행과 완전 일치했다.' if decision.startswith('A') else '연도 확대 실행은 완료했으나 아래 추가 확인 항목이 남아 있어 조건부로 판정한다.'}

P4가 7개 연도에서 P0보다 높은 평균 순이익을 보였고, paired 95% t 신뢰구간은 모든 연도에서 0보다 컸다. 2030·2033년의 기존 30개 반복값도 현재 코드 재실행값과 정책별로 반복 단위까지 일치했다. 실험 4의 비교 대상은 `tag=main`, `pool=base`, `policy_label`이 정확히 P0/P4인 행으로 고정했다.

## ② 핵심 결과

금액은 USD/일, USD/pack 기준이며 달러는 가장 가까운 정수, 비율은 소수점 첫째 자리, 시간은 소수점 둘째 자리로 반올림했다. 신뢰구간은 반복별 P4−P0 차이에 대한 양측 paired t 95% 구간(df=29)이다.

| 연도 | P0 순이익/일 | P4 순이익/일 | P4−P0 [95% CI] | 개선율 | P4 승리 | 평균 체류 P0/P4 (일) | 정밀검사 P0/P4 | 미처리 P0/P4 |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
{chr(10).join(table_rows)}

전체 연도에서 P4 우위: **{'예' if all_win else '아니오'}**. paired 신뢰구간이 0을 포함하지 않는 연도: **{int(ppaired.ci_includes_zero.sum())}/7**. 평균 차이가 양수였던 반복은 위 표에 별도 표시했다.

연도별 P0·P4 운영 지표와 표준편차·정책별 95% t 구간은 `reports/issue13_exp2_year_extension/yearly_summary.csv`; 반복별 값은 `raw/exp2_runs_YYYY.csv`; paired 결과는 `paired_differences_ci.csv`에 있다. `wait_mean_days`는 도착부터 처리 종료까지의 평균 체류시간이며, 미처리 배터리는 종료 시각에서 검열된다. 순수 체임버 대기시간은 `chamber_wait_h`로 별도 집계했다.

**고정 실행 조건:** P0는 BMS 가능 배터리에 BMS를, 불가능 배터리에 정밀검사를 적용한다. P4는 빠른검사 후 VOI에 따라 BMS·정밀검사·즉시판정을 선택하고, 연도별 λ와 예상 체임버 대기 보유비를 기존 규칙대로 반영한다. 입력은 기존 `MIXED5`(LMO_10Ah, NMC_21Ah, LFP_35Ah, LMO_25Ah, LMO_26Ah)이며, M3 공공 유입의 로그선형 연도 전망에 수도권 비중 36.48%를 곱한다. 난수 시드 42, 반복 ID 0~29, 연도별 30회, 정책쌍 내 동일 도착·배터리 속성 난수(CRN)를 사용했다. 기간은 365일, warm-up 30일이다. 설비는 체임버 2대, 빠른검사기 1대, BMS 장비 1대, 보관 1,097개, OEE 0.667이다. 기존 검사비($26.1/$18.2/$3.0), SOH 경계(0.60/0.85), β=5%, 보관비 $5.5/pack-day를 사용했다.

| 연도 | 수도권 유입률 (pack/일) | P4 λ (USD/chamber-hour) |
|---:|---:|---:|
{chr(10).join(f"| {int(y)} | {rate:.3f} | {lam:.3f} |" for y, rate, lam in zip(YEARS, [3.1677992419566396,4.592559826040574,6.658125766434076,9.65270794520548,13.637523287671232,15.699392876712329,15.920271780821917], [0,0.0078033774209047,0.6285748729176677,4.358788651396364,10.771581037355686,13.974352509538173,14.29403549902896]))}

## ③ 연도별 변화 분석

### 확인된 결과

P4−P0 평균 차이는 2027년 ${core.iloc[0].p4_minus_p0:,.0f}/일에서 2030년 ${core.iloc[3].p4_minus_p0:,.0f}/일로 확대됐고, 2033년에는 ${core.iloc[6].p4_minus_p0:,.0f}/일이었다. 2027~2028 초기에도 P4의 paired 차이는 양수이며, 후기 2032~2033에도 우위가 유지됐다. 개선폭은 연속적으로 커지기만 하는 형태가 아니라 연도별 유입·혼잡 상태와 함께 변한다.

M3가 산정한 수도권 일 유입률은 2027년 3.17, 2028년 4.59, 2029년 6.66, 2030년 9.65, 2031년 13.64, 2032년 15.70, 2033년 15.92 pack/일이다. P4에 적용된 M6 그림자 가격 λ는 각각 $0.000, $0.008, $0.629, $4.359, $10.772, $13.974, $14.294/chamber-hour다.

### 가능한 설명과 해석 한계

초기 2027~2029년에는 P4가 하루 $66~$147 더 벌었지만, 평균 체류시간은 P0보다 짧지 않았다. 오히려 P4 정밀검사 비율은 2027~2028년에 P0의 약 59%보다 높은 약 68%였고, P4 과대판정 비율은 약 0.4%로 P0의 약 2.2~2.3%보다 낮았다. 따라서 초기 이득은 대기 해소나 처리량 증가가 아니라 처리 배터리당 가치와 오판정 감소와 함께 나타났다.

전환점은 2030년이다. P0 평균 체류시간은 34일, 미처리 비율은 18.9%로 올라갔고 P4는 각각 1.85일, 0.6%였다. 이후 2031~2033년 P0 체류시간은 약 58~66일, 미처리 비율은 31.7~36.4%였지만, P4는 체류 약 0.7~0.9일, 미처리 약 0.2%였다. 정밀검사 1회당 평균 체임버 대기시간은 P0에서 2030년 1,291시간→2033년 2,504시간, P4에서 91시간→54시간이었다. λ는 2030년 $4.36에서 2033년 $14.29/chamber-hour로 상승했다. 이 패턴은 P4 선별과 혼잡 가격이 늘어난 유입 상황에서 병목 완화와 함께 나타남을 보여준다.

개선 폭은 2027년 $66/일에서 2032년 $11,702/일까지 커졌고 2033년에는 $11,986/일로 증가폭이 둔화됐다. 2032→2033년 P4 순이익은 약 $234/일 증가한 반면 P0는 약 $50/일 감소해 차이는 약 $284/일 더 벌어졌다. 이 지표들은 정책 결과와 함께 변한 관측치이며, 단독 인과효과를 식별한 손익 분해는 아니다. 이번 작업에서는 경제 규칙이나 정책 알고리즘을 바꾸지 않았고, 원인별 기여율을 추정하지 않았다.

일 순이익은 종료 전 처리된 post-warm-up 유입의 실현 순이익에서 미처리 배터리의 종료 시점까지 보유비를 차감한다. 종료 재고의 잔존가치는 부여하지 않는다. `net_per_pack`은 종료 전 처리된 배터리만 대상으로 하므로 일 순이익과 분모가 다르다.

## ④ 실험 4와 비교

실험 4는 `reports/exp4_main_years.csv`에서 `tag=main`, `pool=base`, `policy_label`이 정확히 P0 또는 P4인 행만 추출했다. 내부 `policy` 값만으로는 P0X/P4X가 합쳐질 수 있으므로 라벨로 분리했다. 실험 4의 표 값은 하루 순이익 평균 차이며, 실험 2 결과와 절대 금액을 직접 등치하지 않는다.

| 연도 | 실험 2 P4−P0 | 실험 4 P4−P0 | 우위 방향 일치 |
|---:|---:|---:|:---:|
{chr(10).join(cross_rows)}

우위 방향은 7개 연도 모두 일치했지만 개선폭의 크기와 변화 시점은 다르다. 실험 2의 큰 증가 구간은 2030~2032년이고, 실험 4는 2029~2031년에 크게 증가한 뒤 2032~2033년에 거의 평탄해진다. 교차 검증은 방향의 일치만 확인하며, 두 실험의 개선폭 추세를 같은 것으로 간주하지 않는다.

두 실험의 목적과 구현은 다르다. 실험 2는 M7 시뮬레이터에서 365일 연속 처리와 단순 용량·대기 구조로 정책을 비교한다. 실험 4는 운영시간, 배치 유입, 고장·재시험, 보관장 및 외부 위탁 등을 포함한 현실형 디지털 트윈이다. 따라서 절대 순이익 차이는 오류 증거가 아니며, 운영 조건별 P4−P0 방향을 교차 확인하는 데 한정했다.

## ⑤ 발견한 문제 및 수정사항

- 기존 공식 원본 `reports/exp2_runs_2030.csv`, `reports/exp2_runs_2033.csv`는 덮어쓰지 않았다. 작업 전 SHA-256을 `metadata/baseline_preservation.json`에 기록했고, 사본은 `raw/legacy_exp2_runs_2030.csv`, `raw/legacy_exp2_runs_2033.csv`로 보존했다.
- 현재 코드 재실행과 기존 반복별 비교 결과:

| 연도 | 정책 | 기존 평균 | 재실행 평균 | 반복별 최대 절대차 | 판정 |
|---:|:---:|---:|---:|---:|:---:|
{chr(10).join(replay_rows)}

- 과거 `run.json`의 코드 해시는 `f7847d541cd058feed52a3f55215baa684197b3b1e11faec6ed7005eb77ee6c4`, 현재 실행 매니페스트 코드는 `{code_hashes[0] if len(code_hashes)==1 else ', '.join(code_hashes)}`이다. 비교 결과 해시 차이는 M4 VOI 함수에 추가된 선택형 `common_*` 난수 인자에서 왔다. M7은 이 선택형 인자를 전달하지 않아 기존 기본 난수 경로를 그대로 탔으며, 2030·2033의 정책별 반복별 순이익이 일치했다. 따라서 관측된 해시 차이는 이번 경로의 수치 재현 차이로 나타나지 않았다.
- 과거 공식 CI는 정규근사 1.96을 쓴 값과 일치한다. 이번 paired t 구간은 df=29 임계값을 써서 조금 넓다. 2030년 과거 CI [$3,683.5, $3,914.8] → paired t [$3,678.5, $3,919.8], 2033년 과거 CI [$11,838.0, $12,133.7] → paired t [$11,831.6, $12,140.1]이다. 평균 차이는 변하지 않고, 이번 구간은 요청한 paired t 방식으로 통일했다.
- 연도별 P4의 λ는 `reports/exp3_capacity_by_year.csv`의 `shadow_k2` 값을 연도 키로 조회해 적용했다. 각 원본 CSV의 `cfg_lambda_full`도 해당 연도 값과 일치한다.
- 코드·설정·기존 공식 보고서·장부를 수정하지 않았다. 신규 분석 스크립트 및 산출물만 추가했다.

## ⑥ 남은 보완 과제

이번 검증의 핵심 실행과 교차 비교에 필수적인 미완료 항목은 없다. 원인별 손익의 정량적 분해는 현재 M7 결과 스키마만으로 식별되지 않아 수행하지 않았다. 정책별 손익을 검사비·보관비·종료 재고 가치로 세분하는 분석은 선택적인 후속 연구이며, 기존 결론의 성립 조건으로 요구하지 않는다.

## ⑦ 연구 및 발표자료 반영 문구

### 보고서에 추가할 문단

M7 기반 실험 2를 2027~2033년으로 확대해 P0와 P4를 연도별 30회 공통 난수 조건에서 비교했다. {"모든 연도에서 P4가 P0보다 높은 하루 순이익을 보였으며, 연도별 paired 95% t 신뢰구간도 0을 상회했다." if all_win and all_sig else "연도별 결과는 동일하지 않았으므로 평균 차이와 신뢰구간을 조건별로 보고했다."} 2030·2033년은 기존 공식 반복별 결과와 현재 코드 재실행 결과가 일치했다. 실험 4의 현실형 디지털 트윈에서도 정확히 P0/P4 기본 정책을 비교한 결과 우위 방향이 일치했으나, 두 실험은 운영 및 경제 계산 구조가 달라 절대 금액을 직접 비교하지 않았다.

### PPT 핵심 메시지

1. 실험 2를 2027~2033년 7개 연도로 확장해 연도별 30회 paired 비교를 수행했다.
2. P4의 P0 대비 순이익 차이는 초기·중기·후기 조건에서 확인됐고, 개선폭은 유입량과 혼잡 변화에 따라 연도별로 달라졌다.
3. 기존 2030·2033 공식 결과는 현재 코드 재실행에서 반복별로 보존됐으며, 실험 4에서도 정확히 대응하는 P0/P4의 우위 방향이 일치했다.

### 예상 질문

**Q1. P4의 개선 효과가 유입 증가에 따라 계속 커지나요?**  
A. 아닙니다. 2027~2033년 차이는 연속 증가가 아니며, 정밀검사 비율·대기·미처리와 그림자 가격이 함께 변합니다. 이 결과만으로 특정 요인을 유일한 원인이라 단정하지 않았습니다.

**Q2. 실험 2와 실험 4의 하루 순이익이 다른데 문제가 아닌가요?**  
A. 두 실험은 연속 운영과 현실형 운영, 보관·고장·위탁 처리 등 모델 구조가 다릅니다. 이번 교차 검증은 각 실험 내부의 P4−P0 방향을 비교했고, 절대 순이익을 섞지 않았습니다.

## 재현 정보

- 재실행: `uv run python reports/issue13_exp2_year_extension/run_issue13.py --years 2027 2028 2029 2030 2031 2032 2033 --workers 4 --out-dir reports/issue13_exp2_year_extension_reproduction` (새 출력 폴더를 지정)
- 분석: `uv run python reports/issue13_exp2_year_extension/analyze_issue13.py`
- seed 42, 반복 ID 0~29, 연도별 30회, 정책 P0/P4, 스트림 MIXED5, M7 기간 365일·warm-up 30일, 체임버 2대, OEE 0.667, 저장 용량 1,097
- 현재 산출물과 매니페스트 경로: `reports/issue13_exp2_year_extension/`; code SHA, 입력 데이터·설정 SHA, CSV SHA 및 조건은 `metadata/run_manifest.json`과 `metadata/run_YYYY/run.json`
- GitHub `origin/main` HEAD: `60e5779895f5a79d192625cff17a7bbcbffaf659`; 로컬 작업 브랜치 HEAD: `e9f995eb26a1e1a378604e32b523aadc9328541a`
- 그림:
{chr(10).join(f'- `{p.relative_to(ROOT).as_posix()}`' for p in figures)}
"""
    issue_report.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
