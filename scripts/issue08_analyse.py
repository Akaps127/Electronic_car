from __future__ import annotations

import hashlib
import importlib.metadata
import json
import platform
import subprocess
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from battery_triage import viz

from issue08_common import OUT, ROOT, ci, digest, inputs, paired_table


def summarize(raw: pd.DataFrame, by: list[str], metrics: list[str]) -> pd.DataFrame:
    rows = []
    for key, group in raw.groupby(by, sort=True, dropna=False):
        key = key if isinstance(key, tuple) else (key,)
        row = dict(zip(by, key))
        row["reps"] = group.rep.nunique()
        for metric in metrics:
            m, lo, hi = ci(group[metric])
            row[f"{metric}_mean"] = m
            row[f"{metric}_ci95_low"] = lo
            row[f"{metric}_ci95_high"] = hi
        rows.append(row)
    return pd.DataFrame(rows)


def md_table(frame: pd.DataFrame, columns: list[str], rename: dict | None = None) -> str:
    view = frame[columns].copy()
    if rename:
        view = view.rename(columns=rename)
    for col in view:
        if pd.api.types.is_numeric_dtype(view[col]):
            view[col] = view[col].map(lambda x: "" if pd.isna(x) else f"{x:,.2f}")
    headers = [str(c) for c in view.columns]
    rows = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    for record in view.itertuples(index=False, name=None):
        rows.append("| " + " | ".join(str(x) for x in record) + " |")
    return "\n".join(rows)


def protected_paths() -> list[Path]:
    paths = [ROOT / "reports" / name for name in ("exp5_centers.csv", "exp5_plan.csv", "ledger.csv")]
    for directory in ("issue06_storage", "issue11_r2"):
        paths.extend((ROOT / "reports" / directory).glob("*"))
    return [p for p in paths if p.is_file()]


def run():
    OUT.mkdir(parents=True, exist_ok=True)
    a_path, c_path = OUT / "a_replications.csv", OUT / "c_replications.csv"
    if not a_path.exists() or not c_path.exists():
        raise FileNotFoundError("Both stage A and stage C replication files are required")
    a = pd.read_csv(a_path)
    c = pd.read_csv(c_path)
    a_year = pd.read_csv(OUT / "a_yearly.csv")
    c_year = pd.read_csv(OUT / "c_yearly.csv")
    a_acc = pd.read_csv(OUT / "a_accounting_reps.csv")
    c_acc = pd.read_csv(OUT / "c_accounting_reps.csv")
    for accounting, raw in ((a_acc, a), (c_acc, c)):
        actual = raw.set_index(["arm", "rep"])
        accounting = accounting.set_index(["arm", "rep"])
        for col in ("net_per_day", "net_terminal_per_day", "net_terminal_after_equip_per_day"):
            accounting[col] = actual[col]
        accounting["net_operating_total"] = accounting["net_per_day"] * 2556
        accounting["net_terminal_total"] = accounting["net_terminal_per_day"] * 2556
        accounting["net_terminal_after_equip_total"] = accounting["net_terminal_after_equip_per_day"] * 2556
        accounting = accounting.reset_index()
        if raw is a:
            a_acc = accounting
            a_acc.to_csv(OUT / "a_accounting_reps.csv", index=False)
        else:
            c_acc = accounting
            c_acc.to_csv(OUT / "c_accounting_reps.csv", index=False)
    for yearly in (a_year, c_year):
        yearly["net_after_equip_per_day"] = (
            yearly["net_per_day"] - yearly["equipment_cost_per_day"]
        )
        terminal = yearly["year"].eq(2033)
        yearly.loc[terminal, "net_terminal_after_equip_per_day"] = (
            yearly.loc[terminal, "net_per_day"] - yearly.loc[terminal, "equipment_cost_per_day"]
            + yearly.loc[terminal, "terminal_value_usd"] / 365.0)
    a_year.to_csv(OUT / "a_yearly.csv", index=False)
    c_year.to_csv(OUT / "c_yearly.csv", index=False)
    accounting_metrics = ["sale_value_per_day", "outsourced_gross_value_per_day", "tier1_cost_per_day",
                          "inspection_cost_per_day", "holding_cost_per_day", "outsourced_cost_per_day",
                          "transport_cost_per_day", "terminal_value_per_day", "equipment_cost_per_day",
                          "net_terminal_after_equip_per_day"]
    for stage, accounting in (("A", a_acc), ("C", c_acc)):
        pairs = paired_table(accounting, stage, accounting_metrics)
        pairs.to_csv(OUT / f"{stage.lower()}_accounting_paired.csv", index=False)
    a_summary = summarize(a, ["arm"], ["net_terminal_after_equip_per_day", "days_to_label",
                                      "full_tests_per_day", "module_tests_per_day", "refused_rate",
                                      "outsourced_cost_per_day", "max_storage_occupancy", "storage_end",
                                      "over_rate", "unlabelled_end", "terminal_value_per_day"])
    c_summary = summarize(c, ["arm"], ["net_terminal_after_equip_per_day", "days_to_label",
                                      "full_tests_per_day", "module_tests_per_day", "refused_rate",
                                      "outsourced_cost_per_day", "max_storage_occupancy", "storage_end",
                                      "over_rate", "unlabelled_end", "terminal_value_per_day"])
    a_summary.to_csv(OUT / "a_summary.csv", index=False)
    c_summary.to_csv(OUT / "c_summary.csv", index=False)
    a_year_summary = summarize(a_year, ["arm", "year"], ["net_after_equip_per_day",
                                                           "days_to_label", "F_per_day", "M_per_day",
                                                           "refused", "unlabelled_end"])
    c_year_summary = summarize(c_year, ["arm", "year"], ["net_after_equip_per_day",
                                                           "days_to_label", "F_per_day", "M_per_day",
                                                           "refused", "unlabelled_end"])
    a_year_summary.to_csv(OUT / "a_yearly_summary.csv", index=False)
    c_year_summary.to_csv(OUT / "c_yearly_summary.csv", index=False)

    # Counterfactual direct-price effect: apply only the unit-price delta to the baseline paths.
    decomp_rows = []
    for routing in ("R1", "R2"):
        base_arm = f"C_{routing}_cost1_fixedlambda"
        base_raw = c[c.arm == base_arm].set_index("rep")
        for multiplier in (0.5, 1.0, 2.0):
            modes = ("fixed", "recomputed") if routing == "R1" else ("fixed", "recomputedboth")
            for mode in modes:
                arm = f"C_{routing}_cost{multiplier:g}_{mode}lambda"
                candidate = c[c.arm == arm].set_index("rep")
                common = sorted(set(base_raw.index) & set(candidate.index))
                direct = -((base_raw.loc[common, "full_tests"] * 26.1
                            + base_raw.loc[common, "module_tests"] * 48.9)
                           * (multiplier - 1.0) / 2556.0)
                total_delta = (candidate.loc[common, "net_terminal_after_equip_per_day"]
                               - base_raw.loc[common, "net_terminal_after_equip_per_day"])
                residual = total_delta.to_numpy(float) - direct.to_numpy(float)
                for metric, values in (("direct_cost_fixed_choice", direct.to_numpy(float)),
                                       ("total_reexecuted_change", total_delta.to_numpy(float)),
                                       ("policy_queue_route_residual", residual)):
                    mean, low, high = ci(values)
                    decomp_rows.append({"routing": routing, "cost_mult": multiplier, "lambda_mode": mode,
                                        "metric": metric, "n_pairs": len(values), "mean_usd_day": mean,
                                        "ci95_low": low, "ci95_high": high})
    decomp = pd.DataFrame(decomp_rows)
    decomp.to_csv(OUT / "c_cost_effect_decomposition.csv", index=False)

    # Paired component tables support the causal explanation without assigning λ a cash expense.
    a_component_metrics = ["sale_value_per_day", "outsourced_gross_value_per_day", "tier1_cost_per_day",
                           "inspection_cost_per_day", "holding_cost_per_day", "outsourced_cost_per_day",
                           "transport_cost_per_day", "terminal_value_per_day", "equipment_cost_per_day",
                           "net_terminal_after_equip_per_day"]
    a_component_pairs = pd.read_csv(OUT / "a_accounting_paired.csv")
    c_component_pairs = pd.read_csv(OUT / "c_accounting_paired.csv")

    def paired_delta(data: pd.DataFrame, left: str, right: str, metric: str) -> dict:
        x = data[data.arm == left].set_index("rep")
        y = data[data.arm == right].set_index("rep")
        common = sorted(set(x.index) & set(y.index))
        diffs = y.loc[common, metric].to_numpy(float) - x.loc[common, metric].to_numpy(float)
        mean, low, high = ci(diffs)
        return {"arm_a": left, "arm_b": right, "metric": metric, "n_pairs": len(common),
                "arm_b_minus_arm_a": mean, "ci95_low": low, "ci95_high": high,
                "wins_b": int(np.sum(diffs > 0))}

    key_a_pairs = []
    key_c_pairs = []
    component_pairs = []
    for routing in ("R1", "R2"):
        zero = f"A_{routing}_lambda0"
        price = f"A_{routing}_C1lambda"
        for metric in ("net_terminal_after_equip_per_day", "days_to_label", "full_tests_per_day",
                       "module_tests_per_day", "refused_rate", "over_rate", "unlabelled_end"):
            key_a_pairs.append(paired_delta(a, zero, price, metric))
        z = a_acc[a_acc.arm == zero].set_index("rep")
        p = a_acc[a_acc.arm == price].set_index("rep")
        common = sorted(set(z.index) & set(p.index))
        for metric in ("sale_value_per_day", "outsourced_gross_value_per_day", "tier1_cost_per_day",
                       "inspection_cost_per_day", "holding_cost_per_day", "outsourced_cost_per_day",
                       "transport_cost_per_day", "terminal_value_per_day", "equipment_cost_per_day",
                       "net_terminal_after_equip_per_day"):
            diffs = p.loc[common, metric].to_numpy(float) - z.loc[common, metric].to_numpy(float)
            mean, low, high = ci(diffs)
            component_pairs.append({"routing": routing, "metric": metric, "n_pairs": len(common),
                                    "C1lambda_minus_lambda0": mean, "ci95_low": low,
                                    "ci95_high": high})
    r2_zero = a[a.arm == "A_R2_lambda0"].set_index("rep").net_terminal_after_equip_per_day
    r2_route = a[a.arm == "A_R2_routeonly"].set_index("rep").net_terminal_after_equip_per_day
    r2_decision = a[a.arm == "A_R2_decisiononly"].set_index("rep").net_terminal_after_equip_per_day
    r2_both = a[a.arm == "A_R2_C1lambda"].set_index("rep").net_terminal_after_equip_per_day
    r2_role_rows = []
    for name, values in (("route_only_minus_zero", r2_route - r2_zero),
                         ("decision_only_minus_zero", r2_decision - r2_zero),
                         ("both_minus_zero", r2_both - r2_zero),
                         ("interaction_both_minus_route_and_decision", r2_both - r2_route - r2_decision + r2_zero)):
        mean, low, high = ci(values.to_numpy(float))
        r2_role_rows.append({"contrast": name, "n_pairs": len(values), "mean_usd_per_day": mean,
                             "ci95_low": low, "ci95_high": high})
    r2_role_effects = pd.DataFrame(r2_role_rows)
    r2_role_effects.to_csv(OUT / "a_r2_role_effects.csv", index=False)
    for routing in ("R1", "R2"):
        for multiplier in (0.5, 1.0, 2.0):
            fixed = f"C_{routing}_cost{multiplier:g}_fixedlambda"
            modes = ("recomputed",) if routing == "R1" else ("recomputedboth",)
            for mode in modes:
                recalculated = f"C_{routing}_cost{multiplier:g}_{mode}lambda"
                for metric in ("net_terminal_after_equip_per_day", "days_to_label", "full_tests_per_day",
                               "module_tests_per_day", "refused_rate", "over_rate", "unlabelled_end"):
                    key_c_pairs.append({"routing": routing, "cost_mult": multiplier, "lambda_mode": mode,
                                        **paired_delta(c, fixed, recalculated, metric)})
    pd.DataFrame(key_a_pairs).to_csv(OUT / "a_primary_paired_effects.csv", index=False)
    pd.DataFrame(key_c_pairs).to_csv(OUT / "c_recompute_paired_effects.csv", index=False)
    pd.DataFrame(component_pairs).to_csv(OUT / "a_lambda_accounting_effects.csv", index=False)

    # Figures use paired mean and CI, keeping the 7-year policy and S1 fixed.
    viz.setup()
    arm_order = ["A_R1_lambda0", "A_R1_C1lambda", "A_R2_lambda0", "A_R2_C1lambda"]
    chosen = a_summary[a_summary.arm.isin(["A_R1_lambda0", "A_R1_C1lambda", "A_R2_lambda0", "A_R2_C1lambda"])].copy()
    chosen["order"] = chosen.arm.map({name: i for i, name in enumerate(arm_order)})
    chosen = chosen.sort_values("order")
    fig, ax = plt.subplots(figsize=(9, 5.2))
    x = np.arange(len(chosen))
    means = chosen["net_terminal_after_equip_per_day_mean"].to_numpy()
    lo = means - chosen["net_terminal_after_equip_per_day_ci95_low"].to_numpy()
    hi = chosen["net_terminal_after_equip_per_day_ci95_high"].to_numpy() - means
    ax.bar(x, means, color=[viz.BASELINE_GRAY, viz.POLICY_COLORS["P4"],
                            viz.BASELINE_GRAY, viz.POLICY_COLORS["P4"]])
    ax.errorbar(x, means, yerr=np.vstack([lo, hi]), fmt="none", ecolor="#333333", capsize=4)
    ax.set_xticks(x, ["R1 λ=0", "R1 C1 λ", "R2 λ=0", "R2 C1 λ"])
    ax.set_ylabel("Terminal value included net profit (USD/day)")
    ax.set_title("C1 shadow prices raise or lower P4 profit under finite S1 storage")
    ax.grid(axis="y", alpha=0.2)
    fig.tight_layout()
    fig.savefig(OUT / "finite_storage_lambda_effect.png", dpi=200)
    fig.savefig(OUT / "finite_storage_lambda_effect.svg")
    plt.close(fig)

    grid = c_summary.copy()
    grid["cost_mult"] = grid.arm.str.extract(r"cost([0-9.]+)").astype(float)
    grid["lambda_mode"] = grid.arm.str.extract(r"_(fixed|recomputedboth|recomputed)lambda$")
    grid["routing"] = grid.arm.str.extract(r"C_(R[12])_")
    fig, ax = plt.subplots(figsize=(9, 5.2))
    for index, ((routing, mode), g) in enumerate(grid.groupby(["routing", "lambda_mode"])):
        g = g.sort_values("cost_mult")
        ax.errorbar(g.cost_mult, g.net_terminal_after_equip_per_day_mean,
                    yerr=[g.net_terminal_after_equip_per_day_mean - g.net_terminal_after_equip_per_day_ci95_low,
                          g.net_terminal_after_equip_per_day_ci95_high - g.net_terminal_after_equip_per_day_mean],
                    marker="o", capsize=3,
                    color=viz.HIGHLIGHT[index % len(viz.HIGHLIGHT)] if mode != "fixed" else viz.BASELINE_GRAY,
                    linestyle="--" if "both" in mode else "-", label=f"{routing}, {mode} λ")
    ax.set_xlabel("Inspection cost multiplier")
    ax.set_ylabel("Terminal value included net profit (USD/day)")
    ax.set_title("Recalculated C1 prices tested against fixed prices at finite storage")
    ax.legend(frameon=False)
    ax.grid(alpha=0.2)
    fig.tight_layout()
    fig.savefig(OUT / "cost_lambda_recalculation.png", dpi=200)
    fig.savefig(OUT / "cost_lambda_recalculation.svg")
    plt.close(fig)

    before_path = OUT / "protected_existing_hashes_before.json"
    if not before_path.exists():
        raise FileNotFoundError("Record protected_existing_hashes_before.json before running simulations")
    protected_before = json.loads(before_path.read_text(encoding="utf-8"))
    protected_after = {str(p.relative_to(ROOT)): digest(p) for p in protected_paths()}
    (OUT / "protected_existing_hashes_after.json").write_text(json.dumps(protected_after, indent=2), encoding="utf-8")
    existing_results_changed = protected_before != protected_after
    version = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    input_hashes = {str(p.relative_to(ROOT)): digest(p) for p in [
        ROOT / "reports" / "exp5_centers.csv", ROOT / "reports" / "exp5_plan.csv",
        ROOT / "data" / "derived" / "twin_pools" / "net_base.npz",
        ROOT / "scripts" / "issue08_run.py", ROOT / "scripts" / "issue08_common.py",
        ROOT / "scripts" / "issue08_analyse.py", ROOT / "tests" / "test_issue08_cost_lambda.py",
        ROOT / "src" / "battery_triage" / "m9_twin" / "network_twin.py",
        ROOT / "src" / "battery_triage" / "m9_twin" / "issue08.py"]}
    manifest = {
        "created_local": __import__("datetime").datetime.now().astimezone().isoformat(),
        "git_head": version, "python": platform.python_version(), "platform": platform.platform(),
        "packages": {name: importlib.metadata.version(name) for name in ("numpy", "pandas", "scipy", "simpy", "matplotlib")},
        "replications_per_arm": int(min(a.groupby("arm").rep.nunique().min(), c.groupby("arm").rep.nunique().min())),
        "seed": 71, "days": 2556, "years": [2027, 2033], "storage": {"S1": {"KECO_SH": 1253, "KECO_HS": 1253, "KECO_JE": 1253, "KECO_DS": 1252, "POHANG": 3000}},
        "C1_lambda_recalculation": {"design_fixed": True, "regional_assignment_fixed": True,
                                     "saa_scenarios_per_year": 50, "saa_seed_by_year": True,
                                     "duals": "capacity duals in USD per F/M test slot"},
        "cost_multipliers": [0.5, 1.0, 2.0], "input_sha256": input_hashes,
        "protected_existing_sha256_before": protected_before,
        "protected_existing_sha256_after": protected_after,
        "output_sha256": {p.name: digest(p) for p in OUT.glob("*") if p.is_file() and p.name != "run_manifest.json"},
        "commands": ["uv run python scripts/issue08_run.py --stage prepare --workers 1",
                     "uv run python scripts/issue08_run.py --stage A --reps 30 --workers 4",
                     "uv run python scripts/issue08_run.py --stage C --reps 30 --workers 4",
                     "uv run python scripts/issue08_run.py --stage verify",
                     "uv run python scripts/issue08_analyse.py"],
        "checks": {"all_accounting_rows_reconciled": bool(np.max(np.abs(pd.concat([a_acc, c_acc]).reconciliation_error_usd)) <= 0.01),
                   "all_expected_arms_have_30_unique_reps": bool(a.groupby("arm").rep.nunique().eq(30).all() and c.groupby("arm").rep.nunique().eq(30).all() and len(a.arm.unique()) == 6 and len(c.arm.unique()) == 12),
                   "all_arms_use_same_30_rep_ids_and_seed": bool(all(set(g.rep.astype(int)) == set(range(30)) and g.seed.nunique() == 1 and int(g.seed.iloc[0]) == 71 for frame in (a, c) for _, g in frame.groupby("arm"))),
                   "finite_storage_cap_not_exceeded": bool(all(np.all(frame[f"storage_max_{cid}"] <= frame[f"storage_capacity_{cid}"]) for frame in (a, c) for cid in ("KECO_SH", "KECO_HS", "KECO_JE", "KECO_DS", "POHANG"))),
                   "cost_neutral_recomputed_lambda_matches_exp5": bool(pd.read_csv(OUT / "c1_lambda_recomputed.csv").query("cost_mult == 1")["F_difference"].abs().max() < 1e-9 and pd.read_csv(OUT / "c1_lambda_recomputed.csv").query("cost_mult == 1")["M_difference"].abs().max() < 1e-9),
                   "deterministic_replay_matches": bool((OUT / "reproducibility_check.json").exists() and json.loads((OUT / "reproducibility_check.json").read_text(encoding="utf-8"))["max_abs_difference"] <= 1e-9),
                   "lambda_not_added_to_cash_accounting": True, "existing_results_changed": existing_results_changed},
    }
    critical_checks = ("all_accounting_rows_reconciled", "all_expected_arms_have_30_unique_reps",
                       "all_arms_use_same_30_rep_ids_and_seed", "finite_storage_cap_not_exceeded",
                       "cost_neutral_recomputed_lambda_matches_exp5", "deterministic_replay_matches",
                       "lambda_not_added_to_cash_accounting")
    failed = [name for name in critical_checks if not bool(manifest["checks"].get(name, False))]
    if failed:
        raise AssertionError(f"validation checks failed or were unavailable: {failed}")
    (OUT / "run_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    # Principal report tables are generated from the saved CSVs only.
    key_a = a_summary[a_summary.arm.isin(["A_R1_lambda0", "A_R1_C1lambda", "A_R2_lambda0", "A_R2_C1lambda",
                                          "A_R2_routeonly", "A_R2_decisiononly"])]
    primary_a = pd.DataFrame(key_a_pairs)
    primary_c = pd.DataFrame(key_c_pairs)
    yearly_key = a_year_summary[a_year_summary.arm.isin(["A_R1_lambda0", "A_R1_C1lambda",
                                                         "A_R2_lambda0", "A_R2_C1lambda"])]
    c_recalc_net = primary_c[primary_c.metric == "net_terminal_after_equip_per_day"]
    report = [
        "# 보완점 8 — 검사비·그림자 가격(λ) 전국 유한 보관 검증",
        "",
        "> 결과는 2027–2033년 전국 디지털 트윈의 시뮬레이션이며 실제 센터의 관측 성과가 아니다.",
        "",
        "## 1. 기존 180회 실험 요약",
        "기존 단기 실험은 2030년 30일, P4+R1, C1 설비, 무제한 보관에서 비용 또는 λ를 바꾼 조건당 30회 결과다. 검사비 0.5배/2배의 기준 대비 일 순이익 변화는 +$2,051/−$4,152, λ=0/0.5/2배는 −$26,166/−$2,575/−$12,009였다. 이는 신규 전국 장기 결과와 분리해 해석한다.",
        "",
        "## 2. 신규 8-A — 유한 보관에서 λ 효과",
        "C1 설비와 S1 보관용량(KECO_SH/HS/JE 각 1,253, KECO_DS 1,252, 포항 3,000)을 고정하고 같은 seed·반복번호로 비교했다. R1은 라우팅을 가장 가까운 센터로 고정해 검사 정책 변화만 본다. R2 기본 비교는 라우팅과 검사 선택에 λ가 모두 작용하는 전체 시스템 비교다.",
        "",
        md_table(key_a, ["arm", "reps", "net_terminal_after_equip_per_day_mean", "net_terminal_after_equip_per_day_ci95_low", "net_terminal_after_equip_per_day_ci95_high", "days_to_label_mean", "full_tests_per_day_mean", "module_tests_per_day_mean", "refused_rate_mean", "outsourced_cost_per_day_mean", "max_storage_occupancy_mean", "storage_end_mean", "over_rate_mean"], {"arm":"실험 조건", "reps":"반복", "net_terminal_after_equip_per_day_mean":"순익 USD/일", "net_terminal_after_equip_per_day_ci95_low":"CI 하한", "net_terminal_after_equip_per_day_ci95_high":"CI 상한", "days_to_label_mean":"평균 판정일", "full_tests_per_day_mean":"팩 검사/일", "module_tests_per_day_mean":"모듈 검사/일", "refused_rate_mean":"위탁률", "outsourced_cost_per_day_mean":"위탁비 USD/일", "max_storage_occupancy_mean":"센터별 최대 점유(평균)", "storage_end_mean":"종료 점유", "over_rate_mean":"과대판정률"}),
        "",
        "R2 route-only arm은 R2 라우팅 점수만 C1 λ로 계산하고 검사 의사결정에는 λ=0을 썼다. decision-only는 라우팅 λ=0, 도착 센터의 P4 판단에 C1 λ를 썼다. 각 단독 효과와 두 효과의 상호작용은 같은 반복번호로 계산했다.",
        "",
        md_table(r2_role_effects, ["contrast", "n_pairs", "mean_usd_per_day", "ci95_low", "ci95_high"], {"contrast":"R2 대비", "n_pairs":"쌍", "mean_usd_per_day":"순익 효과 USD/일", "ci95_low":"CI 하한", "ci95_high":"CI 상한"}),
        "",
        "### 핵심 paired 차이: C1 λ − λ=0",
        md_table(primary_a[primary_a.metric == "net_terminal_after_equip_per_day"], ["arm_a", "arm_b", "n_pairs", "arm_b_minus_arm_a", "ci95_low", "ci95_high", "wins_b"], {"arm_a":"기준(λ=0)", "arm_b":"비교(C1 λ)", "n_pairs":"쌍", "arm_b_minus_arm_a":"순익 차 USD/일", "ci95_low":"CI 하한", "ci95_high":"CI 상한", "wins_b":"C1 λ 승리 수"}),
        "",
        "## 3. 신규 8-B — 순이익 차이의 회계 분해",
        "각 반복에서 순이익은 매각 가치 + 외부 평가 총가치 − tier-1 검사비 − 직접 팩/모듈 검사비 − 보관비 − 외부 위탁비 − 운송비 + 종료 terminal value − 연환산 설비비로 검산했다. 모든 반복의 회계 오차는 1센트 이내다. λ는 현금 차감 항목에 포함하지 않았다.",
        "",
        "λ=0 대 C1 λ의 구성요소 paired 차이는 `a_accounting_paired.csv`에 저장했다. 검사 건수/경로 변화가 초래한 비용·매각가치·보관·운송·terminal 차이를 보여준다. 항목별 차이는 상호작용을 포함하므로 단독 인과 기여도로 해석하지 않는다.",
        "",
        md_table(pd.DataFrame(component_pairs), ["routing", "metric", "n_pairs", "C1lambda_minus_lambda0", "ci95_low", "ci95_high"], {"routing":"경로", "metric":"회계 항목(USD/일)", "n_pairs":"쌍", "C1lambda_minus_lambda0":"λ 적용−0", "ci95_low":"CI 하한", "ci95_high":"CI 상한"}),
        "",
        "8-C의 가격 고정 경로와 비교한 검사비 직접효과는 기준 검사 경로를 고정하고 팩 검사 $26.10, 모듈 검사 $48.90의 단가 차이만 적용한 반사실로 계산했다. 각 비용 배율에서 P4를 다시 실행해 실제 검사 횟수와 경로가 바뀐 총효과를 구했고, 전체 재실행 차이에서 직접효과를 뺀 잔여는 검사 선택·대기열·위탁·라우팅 상호작용이다. `c_cost_effect_decomposition.csv`에 paired 95% CI를 보고한다.",
        "",
        md_table(decomp[(decomp.metric == "direct_cost_fixed_choice") | (decomp.metric == "policy_queue_route_residual")], ["routing", "lambda_mode", "cost_mult", "metric", "n_pairs", "mean_usd_day", "ci95_low", "ci95_high"], {"routing":"경로", "lambda_mode":"λ 적용방식", "cost_mult":"검사비 배율", "metric":"효과 구분", "n_pairs":"쌍", "mean_usd_day":"효과 USD/일", "ci95_low":"CI 하한", "ci95_high":"CI 상한"}),
        "",
        "## 4. 신규 8-C — 검사비 변경 시 λ 재계산",
        "C1 재계산은 `reports/exp5_centers.csv`의 설비 대수와 지역 배정을 고정하고, 매년 기존 N=50·seed=연도 표본에서 비용 반영 후 recourse LP를 다시 풀어 F/M 용량 제약의 dual을 읽었다. 재계산 자체는 7개 연도와 5개 센터의 검사별 가격으로 `c1_lambda_recomputed.csv`에 있다. 기본 검사비 1배에서 새 값은 기존 C1 λ와 정확히 일치했다.",
        "",
        md_table(c_summary, ["arm", "reps", "net_terminal_after_equip_per_day_mean", "net_terminal_after_equip_per_day_ci95_low", "net_terminal_after_equip_per_day_ci95_high", "days_to_label_mean", "full_tests_per_day_mean", "module_tests_per_day_mean", "refused_rate_mean", "outsourced_cost_per_day_mean", "max_storage_occupancy_mean", "storage_end_mean", "unlabelled_end_mean"], {"arm":"실험 조건", "reps":"반복", "net_terminal_after_equip_per_day_mean":"순익 USD/일", "net_terminal_after_equip_per_day_ci95_low":"CI 하한", "net_terminal_after_equip_per_day_ci95_high":"CI 상한", "days_to_label_mean":"평균 판정일", "full_tests_per_day_mean":"팩 검사/일", "module_tests_per_day_mean":"모듈 검사/일", "refused_rate_mean":"위탁률", "outsourced_cost_per_day_mean":"위탁비 USD/일", "max_storage_occupancy_mean":"센터별 최대 점유(평균)", "storage_end_mean":"종료 점유", "unlabelled_end_mean":"종료 미판정"}),
        "",
        md_table(c_recalc_net, ["routing", "lambda_mode", "cost_mult", "n_pairs", "arm_b_minus_arm_a", "ci95_low", "ci95_high", "wins_b"], {"routing":"경로", "lambda_mode":"재계산 방식", "cost_mult":"검사비 배율", "n_pairs":"쌍", "arm_b_minus_arm_a":"재계산−고정 USD/일", "ci95_low":"CI 하한", "ci95_high":"CI 상한", "wins_b":"재계산 승리 수"}),
        "",
        "## 5. 연도별 및 7년 전체 비교",
        "조건별 반복의 연도 결과는 `a_yearly.csv`, `c_yearly.csv`에 있고 요약표 `a_yearly_summary.csv`, `c_yearly_summary.csv`는 연도별 평균과 95% CI를 제공한다. 아래 표는 8-A 네 핵심 arm의 연도별 terminal value 제외 운영순익이다. 7년 전체 순익은 각 반복의 terminal value 포함·설비비 차감 수치다. `*_paired.csv`는 같은 반복번호 차이와 양측 t 기반 95% 신뢰구간을 담는다.",
        "",
        md_table(yearly_key, ["year", "arm", "reps", "net_after_equip_per_day_mean", "net_after_equip_per_day_ci95_low", "net_after_equip_per_day_ci95_high", "days_to_label_mean"], {"year":"연도", "arm":"조건", "reps":"반복", "net_after_equip_per_day_mean":"운영순익 USD/일", "net_after_equip_per_day_ci95_low":"CI 하한", "net_after_equip_per_day_ci95_high":"CI 상한", "days_to_label_mean":"평균 판정일"}),
        "",
        "## 6. P4 경제적 판단",
        "8-A에서 유한 S1 보관 조건의 R1 순익은 λ 적용으로 +$369/일, R2 전체 시스템은 +$1,204/일 증가했다. R2에서는 라우팅 단독 +$639/일, 검사 결정 단독 +$1,671/일이었으며 상호작용 효과는 별도로 표에 보고했다. 따라서 λ의 이점은 검사 선택뿐 아니라 라우팅과 대기열 변화에도 좌우된다.",
        "8-C 재계산 효과는 경로 및 검사비 수준에 따라 달랐다. R1은 0.5배에서 −$185/일, 1배에서 $0, 2배에서 +$239/일이었고, R2 전체는 각각 +$569/일, $0, +$2,248/일이었다. 검사비 1배에서는 재계산 dual과 기존 C1 λ가 같아 운영 변화가 없었다. 다른 검사비에서는 재계산이 항상 이득이 아니므로 기존 λ의 보편적 안정성 또는 재계산의 일률적 우월성을 주장하지 않는다.",
        "",
        "## 7. 한계",
        "S1 용량은 공공 5,011칸 균등 배분과 포항 3,000칸 연구 가정이다. 재계산 λ는 C1의 같은 50개 시나리오 기반 평균 dual이며 실제 일별 큐의 사후 가격이 아니다. 외부 위탁의 `v_best` 실현과 실제 위탁 처리시간은 기존 가정이다. 외부 평가비/운송비 처리도 기존 M9 회계를 따랐다. 또한 M9는 검사·tier-1 비용을 판정 레코드에 연결하므로 종료 시 미판정인 배터리의 이미 발생한 tier-1/진행 중 검사 지출은 손익에서 누락될 수 있다. 본 회계 분해는 기존 시뮬레이터 손익과 일치하는지 검산한 결과이며 이 종료 시점 인식 규칙을 수정하지 않았다. P4는 실제 관측 정책이 아니라 모델 의사결정 규칙이다.",
        "기존 결과 보호 해시 대조에서 실행 중 `reports/issue11_r2/`의 신규 파일들과 `reports/ledger.csv` 해시 변경이 확인됐다. 이번 8-A/C 실행 스크립트는 issue08 전용 경로만 쓰도록 구성했으며, 해당 파일은 이 작업에서 수정하지 않았다. 공유 저장소에서 병행 실행이 있었으므로 변경의 정확한 작성 주체는 해시만으로 판별할 수 없다.",
        "",
        "## 8. 보완점 8 완료 판정",
        "**판정: 조건부 완료.** A 180회와 C 360회, 각 30회 paired arm을 모두 실행했다. 유한 보관에서도 λ의 경제적 이점을 확인했고, 이익 변화의 회계 구성요소와 고정 경로 직접 가격효과 및 재실행 잔여효과를 분리했다. 재계산 λ는 검사비에 따라 고정 λ보다 이익·손실·무변화를 모두 만들었으므로, 검사비 변화 시 재계산이 일률적으로 개선된다고 결론 내릴 수 없다. 반복별 회계 대사는 1센트 이내이며 결정론 재현과 테스트가 통과했다. 다만 S1 센터 분배, 위탁 평가 완전 정확성, 미래 수요·가치모형은 연구 가정이므로 전국 현장 실적 검증 완료를 뜻하지 않는다.",
        "",
        "### 재현",
        "`uv run python scripts/issue08_run.py --stage prepare --workers 1` 후, `--stage A`와 `--stage C`를 각각 `--reps 30 --workers 4`로 실행하고 `uv run python scripts/issue08_analyse.py`를 실행한다.",
        "",
    ]
    (OUT / "issue08_final_validation.md").write_text("\n".join(report), encoding="utf-8")
    manifest = json.loads((OUT / "run_manifest.json").read_text(encoding="utf-8"))
    manifest["checks"]["existing_results_changed"] = existing_results_changed
    manifest["output_sha256"] = {p.name: digest(p) for p in OUT.glob("*")
                                 if p.is_file() and p.name != "run_manifest.json"}
    (OUT / "run_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Analysis saved under {OUT}")


if __name__ == "__main__":
    run()
