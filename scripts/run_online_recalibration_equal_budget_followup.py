from __future__ import annotations

import hashlib
import importlib.util
import json
import zlib
from pathlib import Path

import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "scripts/run_online_recalibration_active_voi_pilot.py"
OUT = ROOT / "reports/m12_adaptive_policy_research/online_recalibration_equal_budget_followup"
OUT.mkdir(parents=True, exist_ok=True)

spec = importlib.util.spec_from_file_location("base_pilot", SOURCE)
base = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(base)

DOMAINS = base.DOMAINS
POLICIES = ["Legacy", "Recal", "Passive", "RandomMatched", "Active"]
N_ORDER_SEEDS = 20
MAX_EXTRA_TESTS = 5
SHADOW_QUANTILE = 0.60
SEED_BASE = 20261202
# Lower Monte Carlo effort than the feasibility run; common random numbers are
# used across policy arms and each result is explicitly exploratory.
base.K = 96
base.N_OUTER = 12


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def qhat_by_band(rows: pd.DataFrame, gids: list[str]) -> dict[bool, float]:
    return {
        low: base.qhat([base.score(r) for _, r in rows.loc[gids].query("low_soc == @low").iterrows()])
        for low in (True, False)
    }


def initial_calibrator(rows: pd.DataFrame, groups: dict[str, list[str]], eval_ids: list[str]):
    online = base.OnlineCQRCalibrator(min_groups=10)
    online.add_evaluation_groups(set(eval_ids))
    for ix, gid in enumerate(groups["initial_calibration"]):
        row = rows.loc[gid]
        online.complete(base.CompletedSOHInspection(
            domain="followup", physical_group_id=f"cal:{gid}", actual_soh=float(row.SOH),
            raw_q05=float(row.raw_q05), raw_q95=float(row.raw_q95), completed_at=float(ix),
            origin="active_recalibration", soc=float(row.SOC),
        ))
    return online


def dev_shadow_price(rows: pd.DataFrame, groups: dict[str, list[str]], initial_q: dict[bool, float]) -> tuple[float, list[dict]]:
    values = []
    details = []
    for ix, gid in enumerate(groups["voi_development"]):
        row = rows.loc[gid]
        low = bool(row.low_soc)
        p4_net, *_ = base.action_stats(row, 0.0, SEED_BASE + ix, initial_q[low])
        values.append(p4_net)
        details.append({"group_id": gid, "p4_expected_net_before_shadow_usd": p4_net})
    price = float(np.quantile(values, SHADOW_QUANTILE, method="linear"))
    for row in details:
        row["shadow_price_usd"] = price
        row["split_role"] = "voi_development"
    return price, details


def build_candidate_frame(rows: pd.DataFrame, groups: dict[str, list[str]], initial_q: dict[bool, float],
                          future_value: dict[bool, float], shadow: float) -> pd.DataFrame:
    records = []
    for ix, gid in enumerate(groups["online_acquisition_pool"]):
        row = rows.loc[gid]
        low = bool(row.low_soc)
        p4_net, _, route, _ = base.action_stats(row, 0.0, SEED_BASE + 10_000 + ix, initial_q[low])
        decision_net = p4_net - shadow
        records.append({
            "group_id": gid, "soc_band": "low" if low else "high", "p4_expected_net_usd": p4_net,
            "shadow_price_usd": shadow, "p4_decision_net_usd": decision_net,
            "future_recalibration_value_usd": future_value[low],
            "active_priority_score_usd": decision_net + future_value[low],
            "p4_expected_route": route, "eligible_refusal": decision_net <= 0,
        })
    return pd.DataFrame(records)


def choose_extra_sets(candidates: pd.DataFrame, seed: int) -> tuple[set[str], set[str], int]:
    refused = candidates[candidates.eligible_refusal].sort_values("group_id")
    if refused.empty:
        return set(), set(), 0
    ranking = refused.sort_values(["active_priority_score_usd", "group_id"], ascending=[False, True])
    active_positive = ranking[ranking.active_priority_score_usd > 0]
    budget = min(MAX_EXTRA_TESTS, len(active_positive))
    if budget == 0:
        return set(), set(), 0
    active = set(active_positive.head(budget).group_id)
    rng = np.random.default_rng(seed + 700_000)
    random = set(rng.choice(refused.group_id.to_numpy(), size=budget, replace=False).tolist())
    return active, random, budget


def simulate_arm(rows: pd.DataFrame, groups: dict[str, list[str]], candidates: pd.DataFrame,
                 initial_q: dict[bool, float], policy: str, congestion: str, seed: int,
                 selected: set[str], source_q: dict[bool, float], shadow: float) -> tuple[dict, list[dict]]:
    eval_ids = groups["final_evaluation"]
    online = initial_calibrator(rows, groups, eval_ids)
    step = 12.0 if congestion == "low" else 6.0
    order_rng = np.random.default_rng(seed)
    acquisition_order = list(groups["online_acquisition_pool"])
    evaluation_order = list(eval_ids)
    order_rng.shuffle(acquisition_order)
    order_rng.shuffle(evaluation_order)
    can_update = policy in ("Passive", "RandomMatched", "Active")
    p4_q = source_q if policy == "Legacy" else initial_q.copy()
    candidate_lookup = candidates.set_index("group_id")
    service_free = 20.0
    inspected = set()
    actual_extra_count = 0
    acquired_rows = []
    event_rows = []

    # The acquisition candidate set is frozen from the pre-pilot snapshot.
    # qhat changes after completed tests but does not retroactively alter eligibility.
    for pos, gid in enumerate(acquisition_order):
        row = rows.loc[gid]
        low = bool(row.low_soc)
        accepted_by_p4 = not bool(candidate_lookup.loc[gid, "eligible_refusal"])
        extra = (not accepted_by_p4) and gid in selected
        tested = accepted_by_p4 or extra
        actual_extra_count += int(extra)
        arrival = 20.0 + pos * step
        start = max(arrival, service_free) if tested else np.nan
        completion = start + 8.0 if tested else np.nan
        if tested:
            service_free = completion
            inspected.add(gid)
            if can_update:
                online.complete(base.CompletedSOHInspection(
                    domain="followup", physical_group_id=f"acq:{gid}", actual_soh=float(row.SOH),
                    raw_q05=float(row.raw_q05), raw_q95=float(row.raw_q95), completed_at=float(completion),
                    origin="passive_p4" if accepted_by_p4 else "active_recalibration", soc=float(row.SOC),
                ))
        event_rows.append({"domain": rows.domain.iloc[0], "congestion": congestion, "seed": seed,
                           "policy": policy, "group_id": gid, "phase": "acquisition", "arrival_h": arrival,
                           "test_start_h": start, "completion_h": completion, "p4_accepted": accepted_by_p4,
                           "extra_test": extra, "queue_wait_h": start - arrival if tested else 0.0})

    if can_update:
        q_for_eval = {low: float(online.qhat_at("followup", float("inf"), soc=15 if low else 50)
                                 if online.qhat_at("followup", float("inf"), soc=15 if low else 50) is not None
                                 else initial_q[low]) for low in (True, False)}
    else:
        q_for_eval = p4_q.copy()

    eval_rows = []
    queue_free = service_free
    for pos, gid in enumerate(evaluation_order):
        row = rows.loc[gid]
        low = bool(row.low_soc)
        qh = q_for_eval[low]
        mc_seed = SEED_BASE + zlib.crc32(gid.encode("utf-8")) + seed
        p4_net, _, route, adjusted = base.action_stats(row, 0.0, mc_seed, qh, legacy=(policy == "Legacy"))
        tested = p4_net - shadow > 0
        wait = 0.0
        if tested:
            arrival = service_free + pos * step
            start = max(arrival, queue_free)
            wait = start - arrival
            queue_free = start + 8.0
        truth = float(row.SOH)
        true_route = int(base.Economics(kwh=64.0).grade(np.array([truth]))[0])
        chosen_route = true_route if tested else int(route)
        chem = "LFP" if str(row.domain).startswith("LFP") else "LMO"
        gross = float(base.realized_value(base.Economics(kwh=64.0), chem, chosen_route, truth))
        inspection_cost = base.C_FULL if tested else 0.0
        holding_cost = base.HOLD_DAY * (wait + 8.0) / 24.0 if tested else 0.0
        lo, hi = float(adjusted[0]), float(adjusted[4])
        eval_rows.append({"domain": rows.domain.iloc[0], "congestion": congestion, "seed": seed,
            "phase": "evaluation",
            "policy": policy, "group_id": gid, "coverage90": lo <= truth <= hi,
            "interval_width": hi - lo, "overgrade": chosen_route > true_route,
            "inspected": tested, "net_value_usd": gross - inspection_cost - holding_cost,
            "gross_value_usd": gross, "inspection_cost_usd": inspection_cost,
            "holding_cost_usd": holding_cost, "queue_wait_h": wait})
    eval_frame = pd.DataFrame(eval_rows)
    summary = {"domain": rows.domain.iloc[0], "congestion": congestion, "seed": seed, "policy": policy,
        "n_locked_groups": int(eval_frame.group_id.nunique()), "n_refused_candidates": int(candidates.eligible_refusal.sum()),
        "n_extra_tests": actual_extra_count, "coverage90": float(eval_frame.coverage90.mean()),
        "mean_interval_width": float(eval_frame.interval_width.mean()),
        "overgrade_rate": float(eval_frame.overgrade.mean()),
        "evaluation_inspection_rate": float(eval_frame.inspected.mean()),
        "evaluation_net_value_usd_per_group": float(eval_frame.net_value_usd.mean()),
        "evaluation_mean_queue_wait_h": float(eval_frame.queue_wait_h.mean()),
        "evaluation_inspection_cost_usd": float(eval_frame.inspection_cost_usd.sum()),
        "evaluation_holding_cost_usd": float(eval_frame.holding_cost_usd.sum()),
        "acquisition_test_count": int(len(inspected)), "shadow_price_usd_decision_only": shadow,
        "initial_calibration_cost_usd": len(groups["initial_calibration"]) * base.INITIAL_CAL_COST_PER_GROUP
            if policy != "Legacy" else 0.0}
    return summary, event_rows + eval_rows


def two_way_bootstrap(arm_a: pd.DataFrame, arm_b: pd.DataFrame, metric: str, seed: int,
                      n_boot: int = 10000) -> dict:
    joined = arm_a.merge(arm_b, on=["domain", "congestion", "seed", "group_id"], suffixes=("_a", "_b"),
                         validate="one_to_one")
    groups = joined.group_id.unique()
    seeds = joined.seed.unique()
    matrix = joined.pivot(index="seed", columns="group_id", values=f"{metric}_a").astype(float)
    matrix_b = joined.pivot(index="seed", columns="group_id", values=f"{metric}_b").astype(float)
    diff = (matrix - matrix_b).to_numpy(dtype=float)
    point = float(diff.mean())
    rng = np.random.default_rng(seed)
    seed_indices = rng.integers(0, len(seeds), size=(n_boot, len(seeds)))
    group_indices = rng.integers(0, len(groups), size=(n_boot, len(groups)))
    boot = diff[seed_indices[:, :, None], group_indices[:, None, :]].mean(axis=(1, 2))
    return {"n_operation_orders": len(seeds), "n_unique_locked_groups": len(groups),
            "mean_paired_difference": point,
            "ci95_low": float(np.quantile(boot, .025)), "ci95_high": float(np.quantile(boot, .975)),
            "positive_fraction": float(np.mean(diff > 0)),
            "bootstrap": "two-way resample of operation-order seeds and locked physical groups"}


def main() -> None:
    all_runs, all_events, candidate_frames, dev_frames, arm_rows = [], [], [], [], []
    for domain in DOMAINS:
        rows, groups = base.prepare_domain(domain)
        initial_q = qhat_by_band(rows, groups["initial_calibration"])
        source_q = base.source_qhats(rows)
        future = base.estimate_future_value(
            rows,
            {low: [base.score(r) for _, r in rows.loc[groups["initial_calibration"]]
                   .query("low_soc == @low").iterrows()] for low in (True, False)},
            groups["voi_development"],
        )
        shadow, dev_rows = dev_shadow_price(rows, groups, initial_q)
        dev_frames.extend([{**x, "domain": domain} for x in dev_rows])
        candidates = build_candidate_frame(rows, groups, initial_q, future, shadow)
        candidates.insert(0, "domain", domain)
        candidate_frames.append(candidates)
        refusal_count = int(candidates.eligible_refusal.sum())
        active_count = min(MAX_EXTRA_TESTS, int(((candidates.active_priority_score_usd > 0) & candidates.eligible_refusal).sum()))
        for congestion in ("low", "high"):
            for run_ix in range(N_ORDER_SEEDS):
                seed = SEED_BASE + run_ix
                active, random, budget = choose_extra_sets(candidates, seed)
                if budget != active_count:
                    raise RuntimeError("equal-budget arm allocation changed within fixed candidate scenario")
                selected_by_policy = {"Legacy": set(), "Recal": set(), "Passive": set(),
                                      "RandomMatched": random, "Active": active}
                for policy in POLICIES:
                    summary, events = simulate_arm(rows, groups, candidates.drop(columns="domain"), initial_q,
                        policy, congestion, seed, selected_by_policy[policy], source_q, shadow)
                    summary["random_active_equal_budget"] = budget if policy in ("RandomMatched", "Active") else 0
                    summary["active_positive_candidates"] = active_count
                    summary["development_shadow_quantile"] = SHADOW_QUANTILE
                    all_runs.append(summary)
                    all_events.extend(events)
                    if policy in ("Active", "RandomMatched", "Passive"):
                        frame = pd.DataFrame([x for x in events if x.get("phase") == "evaluation"])
                        arm_rows.extend(frame.to_dict("records"))

    run_frame = pd.DataFrame(all_runs)
    paired_counts = run_frame[run_frame.policy.isin(["Active", "RandomMatched"])].pivot(
        index=["domain", "congestion", "seed"], columns="policy", values="n_extra_tests")
    if not paired_counts.Active.equals(paired_counts.RandomMatched):
        raise RuntimeError("Active and RandomMatched did not execute the same additional-test count")
    cand_frame = pd.concat(candidate_frames, ignore_index=True)
    dev_frame = pd.DataFrame(dev_frames)
    event_frame = pd.DataFrame(all_events)
    run_frame.to_csv(OUT / "policy_run_summary.csv", index=False)
    cand_frame.to_csv(OUT / "frozen_refusal_candidates.csv", index=False)
    dev_frame.to_csv(OUT / "development_shadow_price_basis.csv", index=False)
    event_frame.to_csv(OUT / "followup_event_and_evaluation_log.csv", index=False)

    eval_frame = pd.DataFrame(arm_rows)
    contrasts = []
    for (domain, congestion), cell in eval_frame.groupby(["domain", "congestion"]):
        for left, right in (("Active", "RandomMatched"), ("RandomMatched", "Passive")):
            a = cell[cell.policy == left]
            b = cell[cell.policy == right]
            for metric in ("net_value_usd", "coverage90", "interval_width", "overgrade"):
                result = two_way_bootstrap(a, b, metric, SEED_BASE + len(contrasts))
                contrasts.append({"domain": domain, "congestion": congestion, "contrast": f"{left}-{right}",
                                 "metric": metric, "unit": "USD/group" if metric == "net_value_usd" else "proportion or SOH",
                                 **result})
    contrast_frame = pd.DataFrame(contrasts)
    contrast_frame.to_csv(OUT / "paired_two_way_bootstrap_contrasts.csv", index=False)

    config = {
        "study": "M12 online recalibration / equal-budget acquisition follow-up",
        "decision_snapshot": "initial calibration qhat; acquisition decision is frozen before outcomes",
        "domains": DOMAINS, "congestion_arrival_spacing_hours": {"low": 12, "high": 6},
        "order_seed_replications": N_ORDER_SEEDS, "max_extra_tests": MAX_EXTRA_TESTS,
        "shadow_price_rule": "60th percentile of P4 expected net inspection value among VOI-development groups; decision-only sensitivity, not measured C1 lambda or field cost",
        "active_rule": "among frozen P4-refusal candidates, acquire only positive predicted net (P4 value after shadow price + development-only future recalibration value), capped at 5",
        "random_control": "uniform sample without replacement from the same P4-refusal pool; exact same number as Active per domain/seed",
        "passive_control": "only tests accepted by P4 at the frozen snapshot; online qhat updates from completed tests",
        "evaluation": "locked physical groups; no evaluation labels update qhat; same group set across 20 operation-order seeds; two-way bootstrap over seeds and groups",
        "initial_calibration_and_development_roles": "disjoint from acquisition pool and locked evaluation according to planned_group_roles.csv",
        "hours": {"full_pack": 8, "module": 8}, "module_path_used": False,
        "monte_carlo": {"posterior_K": base.K, "outer_draws": base.N_OUTER, "common_random_seed_by_group_and_order": True},
        "queue_model": "single FCFS F server, acquisition phase followed by locked evaluation; holding cost charged on evaluation tests",
        "net_value_scope": "evaluation gross realization minus direct full-inspection and holding costs; shadow price is decision-only and not counted as cash expense",
        "limitations": ["PulseBat physical cell/group SOH is a virtual-pack proxy, not field pack truth", "one acquisition pool per domain reused across order seeds", "20 order seeds do not expand physical evaluation sample size", "shadow price is a development-only stress sensitivity", "not connected to full M12 NetTwin run_reality", "not a national or 7-year result"],
        "official_prior_results_overwritten": False,
        "physical_group_roles_file": str(base.ROLES.relative_to(ROOT)),
        "seed_base": SEED_BASE,
    }
    (OUT / "followup_protocol.json").write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")
    source_files = [SOURCE, ROOT / "scripts/run_online_recalibration_equal_budget_followup.py",
                    ROOT / "src/battery_triage/m12_ops/online_recalibration.py",
                    base.PRED, base.ROLES]
    manifest = {
        "branch": "yehoon", "head_at_run": __import__("subprocess").check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "run_command": ".venv\\Scripts\\python.exe scripts/run_online_recalibration_equal_budget_followup.py",
        "input_hashes_sha256": {str(path.relative_to(ROOT)): sha256(path) for path in source_files},
        "output_rows": {"policy_runs": len(run_frame), "candidate_groups": len(cand_frame),
                        "paired_contrasts": len(contrast_frame)},
        "official_results_overwritten": False,
    }
    (OUT / "followup_run_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [
        "# Equal-budget online recalibration follow-up pilot",
        "",
        "**판정: 조건부 탐색 파일럿.** 개발자료로 고정한 capacity-shadow-price 민감도에서 P4가 거절한 후보를 Active와 동일 예산 Random으로 비교했다. 이 값은 실제 센터의 C1 λ 또는 현장 검사비가 아니다.",
        "",
        f"- 도메인당 운영순서 seed: {N_ORDER_SEEDS}; 물리 평가군은 LMO 10/26Ah 각 24개, LFP 35Ah 10개.",
        f"- Active 추가검사는 예측 순증가치가 양수인 거절 후보 중 최대 {MAX_EXTRA_TESTS}개이며, Random은 매 seed 같은 수를 거절 풀에서 무작위 선택했다.",
        "- 평가 라벨은 재보정에 들어가지 않는다. 초기 보정·VOI 개발·획득 후보·평가군은 기존 물리 그룹 분할을 따른다.",
        "- net value는 평가군의 실현 총가치에서 직접 검사비와 대기 보관비를 차감한다. capacity shadow price는 정책 선택에만 쓰고 현금 비용으로 차감하지 않았다.",
        "",
        "## 후보 적격성 및 예산",
        "",
        "| Domain | Shadow price (USD/test) | P4-refusal candidates | Active budget per seed |",
        "|---|---:|---:|---:|",
    ]
    for domain in DOMAINS:
        c = cand_frame[cand_frame.domain == domain]
        lines.append(f"| {domain} | {c.shadow_price_usd.iloc[0]:.2f} | {int(c.eligible_refusal.sum())}/{len(c)} | {min(MAX_EXTRA_TESTS, int(((c.active_priority_score_usd > 0) & c.eligible_refusal).sum()))} |")
    lines += ["", "## 결과", "", "정책 차이는 도메인·혼잡별 대응 평가군에서 operation-order seed와 물리 평가군을 모두 재표집한 95% bootstrap 구간으로 요약한다.", ""]
    for metric, label in (("net_value_usd", "Active − Random 평가 순가치 (USD/평가군)"),
                          ("coverage90", "Active − Random coverage90"),
                          ("interval_width", "Active − Random 평균 구간 폭 (SOH)")):
        lines += [f"### {label}", "", "| Domain | 혼잡 | 평균 차이 | 95% CI |", "|---|---|---:|---:|"]
        subset = contrast_frame[(contrast_frame.contrast == "Active-RandomMatched") & (contrast_frame.metric == metric)]
        for _, row in subset.iterrows():
            lines.append(f"| {row.domain} | {row.congestion} | {row.mean_paired_difference:.4f} | [{row.ci95_low:.4f}, {row.ci95_high:.4f}] |")
        lines.append("")
    lines += ["## 해석과 중단 기준", "",
        "이 결과는 동일 후보와 동일 추가검사 수에서 Active가 무작위 표집보다 유리한지 보는 진단이다. 개발자료의 60분위 shadow price를 바꾸면 거절군·효과도 달라질 수 있어 운영 정책으로 일반화하지 않는다. 현장 독립 팩 자료, 실제 슬롯가격, M12 snapshot 복원·회계 연결이 없으므로 전국 또는 7년 실험은 계속 보류한다.",
        "",
        "## 재현 파일", "",
        "- 프로토콜: `followup_protocol.json`",
        "- 실행 manifest: `followup_run_manifest.json`",
        "- 후보와 frozen expected value: `frozen_refusal_candidates.csv`",
        "- 정책별 seed 결과: `policy_run_summary.csv`",
        "- 정책 대비: `paired_two_way_bootstrap_contrasts.csv`",
        "- 이벤트·locked 평가 원자료: `followup_event_and_evaluation_log.csv`",
        "- 실행기: `scripts/run_online_recalibration_equal_budget_followup.py`",
        "",
    ]
    (OUT / "equal_budget_followup_review.md").write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    main()
