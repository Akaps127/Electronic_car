from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from battery_triage.m4_voi.voi import (
    Economics,
    Posterior,
    decide_now,
    realized_value,
    voi,
)
from battery_triage.m12_ops.online_recalibration import (
    CompletedSOHInspection,
    OnlineCQRCalibrator,
)

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports/m12_adaptive_policy_research/online_recalibration_active_voi"
PRED = ROOT / "reports/research_reliability/phase1_closeout/recalibration_comparison.csv"
ROLES = OUT / "planned_group_roles.csv"
DOMAINS = ["LMO_10Ah", "LMO_26Ah", "LFP_35Ah"]
POLICIES = ["P4-Legacy", "P4-Recal", "P4-Passive", "P4-Random", "P4-Active"]
C_FULL = 26.1
HOLD_DAY = 5.5
K = 256
N_OUTER = 40
INITIAL_CAL_COST_PER_GROUP = C_FULL


def qhat(scores: list[float], alpha: float = 0.10) -> float:
    n = len(scores)
    if n == 0:
        return 0.0
    level = min(1.0, math.ceil((n + 1) * (1 - alpha)) / n)
    return float(np.quantile(np.asarray(scores), level, method="higher"))


def action_stats(row: pd.Series, h: float, seed: int, qh: float, legacy: bool = False) -> tuple[float, float, int, np.ndarray]:
    lo = row.legacy_raw_q05 if legacy else row.raw_q05
    q25 = row.legacy_q25 if legacy else row.q25
    q50 = row.legacy_q50 if legacy else row.q50
    q75 = row.legacy_q75 if legacy else row.q75
    hi = row.legacy_raw_q95 if legacy else row.raw_q95
    q = np.array([lo - qh, q25, q50, q75, hi + qh], dtype=float)
    q[0] = min(q[0], q[1]); q[4] = max(q[4], q[3])
    eco = Economics(kwh=64.0)
    rng = np.random.default_rng(seed)
    post = Posterior(q, rng, K=K, n_modules=1, sigma_mod=0.0, soh_method="mean")
    chem = "LFP" if str(row.domain).startswith("LFP") else "LMO"
    route, now = decide_now(eco, chem, post, beta=0.05)
    info = voi(eco, chem, post, rng, n_outer=N_OUTER, beta=0.05)
    net_test = float(info["full"] - C_FULL - HOLD_DAY * h)
    return net_test, float(now), int(route), q


def prepare_domain(domain: str) -> tuple[pd.DataFrame, dict[str, list[str]]]:
    raw = pd.read_csv(PRED)
    raw = raw[(raw.target_dataset == domain) & (raw.method == "independent_group") & (raw.n_cal == 0)]
    raw = raw.sort_values(["replicate", "group_id"]).drop_duplicates("group_id").copy()
    raw["physical_group_id"] = raw.group_id.astype(str)
    raw["domain"] = domain
    raw["low_soc"] = raw.SOC.le(20)
    raw["raw_q05"] = raw.q05 + raw.qhat_low
    raw["raw_q95"] = raw.q95 - raw.qhat_high
    legacy = pd.read_csv(PRED)
    legacy = legacy[(legacy.target_dataset == domain) & (legacy.method == "legacy_row") & (legacy.n_cal == 0)]
    legacy = legacy.sort_values(["replicate", "group_id"]).drop_duplicates("group_id")
    legacy = legacy[["group_id", "q25", "q50", "q75", "qhat_low", "qhat_high", "q05", "q95"]].rename(
        columns={"q25": "legacy_q25", "q50": "legacy_q50", "q75": "legacy_q75",
                 "qhat_low": "legacy_qhat_low", "qhat_high": "legacy_qhat_high",
                 "q05": "legacy_q05", "q95": "legacy_q95"})
    raw = raw.merge(legacy, on="group_id", how="inner", validate="one_to_one")
    raw["legacy_raw_q05"] = raw.legacy_q05 + raw.legacy_qhat_low
    raw["legacy_raw_q95"] = raw.legacy_q95 - raw.legacy_qhat_high
    role = pd.read_csv(ROLES)
    role = role[role.domain == domain]
    out = raw.merge(role[["physical_group_id", "planned_role"]], on="physical_group_id", how="inner", validate="one_to_one")
    if out.physical_group_id.nunique() != len(role):
        raise RuntimeError(f"role/prediction group join mismatch for {domain}")
    sets = {name: out.loc[out.planned_role.eq(name), "physical_group_id"].tolist() for name in out.planned_role.unique()}
    if sum(map(len, sets.values())) != out.physical_group_id.nunique():
        raise RuntimeError("physical groups overlap across roles")
    return out.set_index("physical_group_id", drop=False), sets


def source_qhats(rows: pd.DataFrame) -> dict[bool, float]:
    out = {}
    for low in (True, False):
        band = rows.low_soc.eq(low)
        col = "legacy_qhat_low" if low else "legacy_qhat_high"
        out[low] = float(rows.loc[band, col].median())
    return out


def score(row: pd.Series) -> float:
    return max(float(row.raw_q05) - float(row.SOH), float(row.SOH) - float(row.raw_q95))


def target_qhats(rows: pd.DataFrame, groups: list[str]) -> dict[bool, float]:
    selected = rows.loc[groups]
    return {low: qhat([score(r) for _, r in selected[selected.low_soc.eq(low)].iterrows()]) for low in (True, False)}


def estimate_future_value(rows: pd.DataFrame, initial_scores: dict[bool, list[float]],
                          dev_groups: list[str], n_future: int = 12) -> dict[bool, float]:
    """Develop only from VOI-development groups; future labels are not policy inputs."""
    dev = rows.loc[dev_groups]
    result = {}
    for low in (True, False):
        bank = dev[dev.low_soc.eq(low)]
        ordered = bank.sort_index()
        bank = ordered.iloc[:max(2, len(ordered) // 2)]
        future = ordered.iloc[len(bank):].copy()
        if len(bank) < 2 or future.empty:
            result[low] = 0.0
            continue
        before = qhat(initial_scores[low])
        residuals = [score(r) for _, r in bank.iterrows()]
        deltas = []
        for k, residual in enumerate(residuals):
            after = qhat(initial_scores[low] + [residual])
            vals = []
            for gid, r in future.iterrows():
                b_net, _, _, _ = action_stats(r, 0.0, 71 + k, before)
                a_net, _, _, _ = action_stats(r, 0.0, 71 + k, after)
                vals.append(max(0.0, a_net) - max(0.0, b_net))
            deltas.append(float(np.mean(vals)))
        result[low] = float(np.mean(deltas) * n_future)
    return result


def run_one(rows: pd.DataFrame, groups: dict[str, list[str]], policy: str,
            congestion: str, seed: int, initial_q: dict[bool, float],
            future_value: dict[bool, float]) -> tuple[list[dict], list[dict], dict]:
    rng = np.random.default_rng(seed)
    online = OnlineCQRCalibrator(min_groups=10)
    cal_groups = groups["initial_calibration"]
    # In this single-center scenario, use pooled calibration to make the small role split viable.
    # Same initial qhat state is shared by Passive/Random/Active and fixed Recal.
    initial_qhats = {low: qhat([score(r) for _, r in rows.loc[cal_groups].query("low_soc == @low").iterrows()])
                     for low in (True, False)}
    eval_groups = groups["final_evaluation"]
    online.add_evaluation_groups(set(eval_groups))
    for k, gid in enumerate(cal_groups):
        row = rows.loc[gid]
        online.complete(CompletedSOHInspection(domain=policy, physical_group_id=gid,
            actual_soh=float(row.SOH), raw_q05=float(row.raw_q05), raw_q95=float(row.raw_q95),
            completed_at=float(k), origin="active_recalibration", soc=float(row.SOC)))
    # Preselect a fixed-budget Random schedule before seeing outcomes.
    n_stream = len(groups["online_acquisition_pool"])
    extra_budget = min(5, n_stream)
    random_extra = set(rng.choice(groups["online_acquisition_pool"], size=extra_budget, replace=False).tolist())
    stream_step_h = 12.0 if congestion == "low" else 6.0
    order_rng = np.random.default_rng(20261130)
    acquisition_order = list(groups["online_acquisition_pool"])
    evaluation_order = list(eval_groups)
    order_rng.shuffle(acquisition_order)
    order_rng.shuffle(evaluation_order)
    stream = acquisition_order + evaluation_order
    event_rows, decision_rows, qhat_rows = [], [], []
    server_free = 20.0
    pending: list[tuple[float, str, str, float]] = []  # completion, group, origin, service start
    arrival_times = {gid: 20.0 + i * stream_step_h for i, gid in enumerate(stream)}
    qhats = source_qhats(rows) if policy == "P4-Legacy" else dict(initial_qhats)
    recal_updates = 0
    extra_used = 0

    def complete_until(now: float):
        nonlocal recal_updates
        due = sorted([x for x in pending if x[0] <= now])
        for item in due:
            pending.remove(item)
            done, gid, origin, start = item
            if policy in ("P4-Passive", "P4-Random", "P4-Active") and gid in groups["online_acquisition_pool"]:
                row_done = rows.loc[gid]
                online.complete(CompletedSOHInspection(domain=policy, physical_group_id=f"stream:{gid}",
                    actual_soh=float(row_done.SOH), raw_q05=float(row_done.raw_q05), raw_q95=float(row_done.raw_q95),
                    completed_at=done, origin="passive_p4" if origin == "passive_p4" else "active_recalibration",
                    soc=float(row_done.SOC)))
                qh = online.qhat_at(policy, done, soc=float(row_done.SOC))
                if qh is not None:
                    qhats[bool(row_done.low_soc)] = qh
                    recal_updates += 1
            event_rows.append({"policy": policy, "domain": rows.domain.iloc[0], "congestion": congestion, "group_id": gid,
                    "arrival_h": arrival_times[gid], "test_start_h": start, "completion_h": done,
                "origin": origin, "actual_soh": float(rows.loc[gid].SOH),
                "queue_wait_h": start - arrival_times[gid], "inspection_h": 8.0})
            if policy in ("P4-Passive", "P4-Random", "P4-Active") and gid in groups["online_acquisition_pool"]:
                row_done = rows.loc[gid]
                new_qhat = online.qhat_at(policy, done, soc=float(row_done.SOC))
                if new_qhat is not None:
                    qhat_rows.append({"policy": policy, "domain": rows.domain.iloc[0], "congestion": congestion,
                        "physical_group_id": gid, "completion_h": done,
                        "soc_band": "soc<=20" if row_done.low_soc else "soc>20",
                        "independent_groups_in_band": sum(1 for e in online.events[policy].values()
                                                           if e.soc is not None and (e.soc <= 20) == bool(row_done.low_soc)),
                        "qhat": float(new_qhat)})

    for k, gid in enumerate(stream):
        t = arrival_times[gid]
        complete_until(t)
        row = rows.loc[gid]
        low = bool(row.low_soc)
        qh = float(qhats[low])
        queue_wait = max(0.0, server_free - t)
        p4_net, _now_value, route, q = action_stats(row, queue_wait / 24.0, seed + k, qh, legacy=(policy == "P4-Legacy"))
        p4_test = p4_net > 0
        extra = False
        extra_val = None
        if not p4_test and gid in groups["online_acquisition_pool"] and extra_used < extra_budget:
            if policy == "P4-Random":
                extra = gid in random_extra
                extra_val = p4_net
            elif policy == "P4-Active":
                extra_val = p4_net + float(future_value[low])
                extra = extra_val > 0
            if extra:
                extra_used += 1
        inspected = p4_test or extra
        decision_rows.append({"policy": policy, "congestion": congestion, "domain": rows.domain.iloc[0],
            "group_id": gid, "phase": "acquisition" if gid in groups["online_acquisition_pool"] else "evaluation",
            "arrival_h": t, "soc": float(row.SOC), "qhat_used": qh, "q05": float(q[0]), "q50": float(q[2]),
            "q95": float(q[4]), "p4_expected_test_net": p4_net, "p4_route": route,
            "p4_test": p4_test, "extra_test": extra, "future_voi_estimate": future_value[low] if policy == "P4-Active" else 0.0,
            "future_value_based_net": extra_val, "inspected": inspected, "queue_wait_h": queue_wait})
        if inspected:
            start = max(t, server_free)
            done = start + 8.0
            server_free = done
            origin = "passive_p4" if p4_test else "active_recalibration"
            pending.append((done, gid, origin, start))
        else:
            event_rows.append({"policy": policy, "congestion": congestion, "group_id": gid,
                "arrival_h": t, "test_start_h": np.nan, "completion_h": np.nan,
                "origin": "none", "queue_wait_h": 0.0, "inspection_h": 0.0})
    complete_until(float("inf"))

    # Held-out evaluation is scored prequentially at arrival, but labels in this role are never
    # added to the calibration state; the evaluation cohort remains physically disjoint.
    eval_decisions = [r for r in decision_rows if r["phase"] == "evaluation"]
    results = []
    for d in eval_decisions:
        row = rows.loc[d["group_id"]]
        truth = float(row.SOH)
        qhat_used = float(d["qhat_used"])
        raw_lo = float(row.legacy_raw_q05) if policy == "P4-Legacy" else float(row.raw_q05)
        raw_hi = float(row.legacy_raw_q95) if policy == "P4-Legacy" else float(row.raw_q95)
        q05 = raw_lo - qhat_used
        q95 = raw_hi + qhat_used
        tested = bool(d["inspected"])
        route = int(d["p4_route"])
        if tested:
            route = int(Economics(kwh=64.0).grade(np.array([truth]))[0])
        chem = "LFP" if str(row.domain).startswith("LFP") else "LMO"
        gross = realized_value(Economics(kwh=64.0), chem, route, truth)
        # Evaluation is on the locked cohort; only actual 8h tests are charged.
        wait_h = float(d["queue_wait_h"])
        inspection_cost = C_FULL if tested else 0.0
        holding_cost = HOLD_DAY * (wait_h + 8.0) / 24.0 if tested else 0.0
        total = gross - inspection_cost - holding_cost
        results.append({"policy": policy, "domain": rows.domain.iloc[0], "congestion": congestion,
            "group_id": d["group_id"], "truth_soh": truth, "coverage90": q05 <= truth <= q95,
            "interval_width": q95 - q05, "overgrade": route > int(Economics(kwh=64.0).grade(np.array([truth]))[0]),
            "undergrade": route < int(Economics(kwh=64.0).grade(np.array([truth]))[0]),
            "inspected": tested, "gross_value_usd": gross, "inspection_cost_usd": C_FULL if tested else 0.0,
            "holding_cost_usd": holding_cost, "net_value_usd": total,
            "mean_queue_wait_h": wait_h if tested else 0.0})
    event_by_group = {e["group_id"]: e for e in event_rows
                      if "completion_h" in e and pd.notna(e["completion_h"])}
    acquisition_decisions = [d for d in decision_rows if d["phase"] == "acquisition"]
    acquisition_values = []
    acquisition_gross = acquisition_cost = acquisition_hold = 0.0
    for d in acquisition_decisions:
        r = rows.loc[d["group_id"]]
        truth = float(r.SOH)
        tested = bool(d["inspected"])
        route_i = int(Economics(kwh=64.0).grade(np.array([truth]))[0]) if tested else int(d["p4_route"])
        chem = "LFP" if str(r.domain).startswith("LFP") else "LMO"
        gross = realized_value(Economics(kwh=64.0), chem, route_i, truth)
        completion = event_by_group.get(d["group_id"])
        wait_cost = HOLD_DAY * (float(completion["queue_wait_h"]) + 8.0) / 24.0 if completion else 0.0
        acquisition_gross += gross
        acquisition_cost += C_FULL if tested else 0.0
        acquisition_hold += wait_cost
        acquisition_values.append(gross - (C_FULL if tested else 0.0) - wait_cost)
    initial_cal_cost = len(cal_groups) * INITIAL_CAL_COST_PER_GROUP if policy != "P4-Legacy" else 0.0
    evaluation_total = float(sum(r["net_value_usd"] for r in results))
    acquisition_total = float(np.sum(acquisition_values))
    summary = {"policy": policy, "domain": rows.domain.iloc[0], "congestion": congestion,
        "n_evaluation_groups": len(results), "independent_eval_groups": len({r["group_id"] for r in results}),
        "coverage90": float(np.mean([r["coverage90"] for r in results])),
        "mean_interval_width": float(np.mean([r["interval_width"] for r in results])),
        "overgrade_rate": float(np.mean([r["overgrade"] for r in results])),
        "undergrade_rate": float(np.mean([r["undergrade"] for r in results])),
        "evaluation_inspection_rate": float(np.mean([r["inspected"] for r in results])),
        "evaluation_net_value_usd_per_group": evaluation_total / max(1, len(results)),
        "acquisition_net_value_usd": acquisition_total,
        "acquisition_gross_value_usd": acquisition_gross,
        "acquisition_inspection_cost_usd": acquisition_cost,
        "acquisition_holding_cost_usd": acquisition_hold,
        "precalibration_cost_usd": initial_cal_cost,
        "total_net_value_usd_cost_inclusive": acquisition_total + evaluation_total - initial_cal_cost,
        "evaluation_gross_value_usd": float(sum(r["gross_value_usd"] for r in results)),
        "evaluation_inspection_cost_usd": float(sum(r["inspection_cost_usd"] for r in results)),
        "evaluation_holding_cost_usd": float(sum(r["holding_cost_usd"] for r in results)),
        "acquisition_passive_tests": sum(bool(d["p4_test"]) for d in acquisition_decisions),
        "acquisition_extra_tests": extra_used, "online_qhat_updates": recal_updates,
        "max_queue_wait_h": max([e["queue_wait_h"] for e in event_rows if e["queue_wait_h"] >= 0] or [0]),
        "server_utilization": float(sum(e["inspection_h"] for e in event_rows) / max(1.0, server_free)),
        "future_voi_low_usd": future_value[True], "future_voi_high_usd": future_value[False],
        "future_arrivals_forecast": 12,
    }
    return results, decision_rows + event_rows, summary, qhat_rows


def main():
    role_frame = pd.read_csv(ROLES)
    all_results, all_events, summaries, all_qhat, all_voi = [], [], [], [], []
    for domain in DOMAINS:
        rows, groups = prepare_domain(domain)
        if set(groups) < {"initial_calibration", "voi_development", "online_acquisition_pool", "final_evaluation"}:
            raise RuntimeError(f"incomplete role allocation for {domain}")
        initial_scores = {low: [score(r) for _, r in rows.loc[groups["initial_calibration"]].query("low_soc == @low").iterrows()]
                          for low in (True, False)}
        if min(len(initial_scores[True]), len(initial_scores[False])) < 10:
            raise RuntimeError(f"need 10 initial calibration groups per SOC band for {domain}")
        future = estimate_future_value(rows, initial_scores, groups["voi_development"])
        all_voi.extend({"domain": domain, "soc_band": "soc<=20" if low else "soc>20",
                        "expected_future_arrivals": 12, "estimated_future_value_usd": float(value),
                        "development_group_count": len(groups["voi_development"]),
                        "method": "development-only residual bootstrap and P4 full-vs-now expected action value"}
                       for low, value in future.items())
        for congestion in ("low", "high"):
            for policy in POLICIES:
                result, events, summary, qhat_log = run_one(rows, groups, policy, congestion, 20261130,
                    {low: qhat(initial_scores[low]) for low in (True, False)}, future)
                all_results.extend(result); all_events.extend(events); summaries.append(summary); all_qhat.extend(qhat_log)
    pd.DataFrame(all_results).to_csv(OUT / "pilot_evaluation_raw.csv", index=False)
    events = pd.DataFrame(all_events)
    events.to_csv(OUT / "pilot_event_log.csv", index=False)
    pd.DataFrame(summaries).to_csv(OUT / "pilot_policy_summary.csv", index=False)
    pd.DataFrame(all_qhat).to_csv(OUT / "qhat_update_log.csv", index=False)
    completion_frame = pd.DataFrame([r for r in all_events if "completion_h" in r])
    if not completion_frame.empty:
        completion_frame = completion_frame[completion_frame.completion_h.notna()]
    completion_frame.to_csv(OUT / "inspection_completion_log.csv", index=False)
    pd.DataFrame([r for r in all_events if "phase" in r]).to_csv(OUT / "inspection_decision_log.csv", index=False)
    contrasts = []
    result_frame = pd.DataFrame(all_results)
    for (domain, congestion), cell in result_frame.groupby(["domain", "congestion"]):
        for left, right in (("P4-Passive", "P4-Recal"), ("P4-Random", "P4-Passive"),
                            ("P4-Active", "P4-Random"), ("P4-Active", "P4-Passive"),
                            ("P4-Active", "P4-Legacy")):
            a = cell[cell.policy.eq(left)].set_index("group_id")
            b = cell[cell.policy.eq(right)].set_index("group_id")
            common = a.index.intersection(b.index)
            diff = a.loc[common, "net_value_usd"].to_numpy() - b.loc[common, "net_value_usd"].to_numpy()
            rng = np.random.default_rng(9000 + len(contrasts))
            boot = np.mean(diff[rng.integers(0, len(diff), size=(5000, len(diff)))], axis=1)
            contrasts.append({"domain": domain, "congestion": congestion, "contrast": f"{left}-{right}",
                "n_paired_physical_groups": len(common), "mean_difference_usd_per_evaluation_group": float(diff.mean()),
                "ci95_low": float(np.quantile(boot, .025)), "ci95_high": float(np.quantile(boot, .975)),
                "positive_group_fraction": float(np.mean(diff > 0)),
                "ci_method": "paired bootstrap over unique physical evaluation groups; no run-seed variance estimate"})
    pd.DataFrame(contrasts).to_csv(OUT / "paired_policy_contrasts.csv", index=False)
    pd.DataFrame(all_voi).to_csv(OUT / "future_voi_log.csv", index=False)
    summary_frame = pd.DataFrame(summaries)
    pd.DataFrame(contrasts).to_csv(OUT / "paired_policy_contrasts.csv", index=False)
    qhat_frame = pd.DataFrame(all_qhat)
    role_frame = pd.read_csv(ROLES)
    role_frame["executed"] = True
    role_frame.to_csv(ROLES, index=False)
    inventory = pd.read_csv(OUT / "data_inventory.csv")
    inventory["status"] = (
        "roles used in small virtual single-center pilot; no timestamped field pack data"
    )
    inventory.to_csv(OUT / "data_inventory.csv", index=False)
    summary_frame[["domain", "congestion", "policy", "independent_eval_groups", "acquisition_extra_tests"]].assign(
        status="executed; one deterministic schedule, exploratory").to_csv(OUT / "policy_run_matrix.csv", index=False)
    (OUT / "experiment_config.json").write_text(json.dumps({
        "study": "M12 online recalibration and future information value concept pilot",
        "engine": "single-center, single-F-server event-driven research proxy; not the full NetTwin/M12 reality engine",
        "domains": DOMAINS,
        "policies": POLICIES,
        "schedule_seed": 20261130,
        "scenario_count": 6,
        "policy_runs": 30,
        "replications_per_policy_scenario": 1,
        "physical_group_roles": {d: {r: int((role_frame.domain == d).mul(role_frame.planned_role == r).sum())
                                     for r in role_frame.loc[role_frame.domain == d, "planned_role"].unique()}
                                 for d in DOMAINS},
        "arrival_spacing_hours": {"low": 12, "high": 6},
        "pack_test_hours": 8,
        "module_test_hours": 8,
        "module_test_path_used": False,
        "expected_future_arrivals_for_voi": 12,
        "random_active_extra_test_cap": 5,
        "energy_value_assumption": "64 kWh virtual pack; measured PulseBat group SOH used as pack-SOH proxy; not field-pack truth",
        "inspection_accuracy_assumption": "full pack F test reveals group SOH at completion; no added measurement noise",
        "initial_calibration_cost_usd_per_group": INITIAL_CAL_COST_PER_GROUP,
        "cost_inclusive_initial_calibration": True,
        "transport_storage_outsource_capex_and_module_costs": "excluded in single-center proxy",
        "official_results_modified": False,
        "scale_up": False,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    import hashlib
    import subprocess
    def sha256(path):
        h = hashlib.sha256()
        with Path(path).open("rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        return h.hexdigest()
    git_head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    input_paths = [PRED, ROLES, ROOT / "data/derived/features.parquet"]
    code_paths = [ROOT / "scripts/run_online_recalibration_active_voi_pilot.py",
                  ROOT / "src/battery_triage/m12_ops/online_recalibration.py",
                  ROOT / "src/battery_triage/m12_ops/ops_twin.py",
                  ROOT / "src/battery_triage/m4_voi/voi.py"]
    (OUT / "pilot_run_manifest.json").write_text(json.dumps({
        "type": "small virtual single-center event pilot",
        "branch": subprocess.check_output(["git", "branch", "--show-current"], cwd=ROOT, text=True).strip(),
        "head_at_run": git_head,
        "command": ".venv\\Scripts\\python.exe scripts/run_online_recalibration_active_voi_pilot.py",
        "input_hashes_sha256": {str(x.relative_to(ROOT)): sha256(x) for x in input_paths},
        "code_hashes_sha256": {str(x.relative_to(ROOT)): sha256(x) for x in code_paths},
        "policy_scenarios": len(summaries),
        "unique_locked_evaluation_groups": int(sum(summary_frame.groupby("domain").independent_eval_groups.first())),
        "operational_seed_replications": 1,
        "bootstrap_ci_unit": "physical evaluation groups; does not represent event-order/seed uncertainty",
        "M12_NetTwin_connected": False,
        "official_result_overwrite": False,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    import matplotlib.pyplot as plt
    order = POLICIES
    fig, axes = plt.subplots(len(DOMAINS), 2, figsize=(13, 11), constrained_layout=True)
    for i, domain in enumerate(DOMAINS):
        for j, congestion in enumerate(("low", "high")):
            ax = axes[i, j]
            sub = summary_frame[(summary_frame.domain == domain) & (summary_frame.congestion == congestion)].set_index("policy").loc[order]
            ax.bar(np.arange(len(order)) - .18, sub.coverage90, width=.36, label="Coverage90")
            ax2 = ax.twinx()
            ax2.bar(np.arange(len(order)) + .18, sub.mean_interval_width, width=.36, color="orange", label="Mean width")
            ax.set_xticks(range(len(order)), ["Legacy", "Recal", "Passive", "Random", "Active"], rotation=25)
            ax.set_ylim(0, 1.05); ax.set_ylabel("Coverage")
            ax2.set_ylabel("SOH interval width")
            ax.set_title(f"{domain} / {congestion} congestion (n={int(sub.independent_eval_groups.iloc[0])} physical groups)")
    fig.suptitle("Locked evaluation: coverage and interval width; one virtual schedule")
    fig.savefig(OUT / "pilot_coverage_width.png", dpi=160)
    plt.close(fig)
    fig, axes = plt.subplots(len(DOMAINS), 2, figsize=(13, 11), constrained_layout=True)
    for i, domain in enumerate(DOMAINS):
        for j, congestion in enumerate(("low", "high")):
            ax = axes[i, j]
            sub = summary_frame[(summary_frame.domain == domain) & (summary_frame.congestion == congestion)].set_index("policy").loc[order]
            ax.bar(np.arange(len(order)), sub.total_net_value_usd_cost_inclusive)
            ax.set_xticks(range(len(order)), ["Legacy", "Recal", "Passive", "Random", "Active"], rotation=25)
            ax.set_ylabel("USD; acquisition + evaluation − initial calibration")
            ax.set_title(f"{domain} / {congestion}; single deterministic event schedule")
    fig.suptitle("Exploratory proxy net value (not national/M12 operating economics)")
    fig.savefig(OUT / "pilot_net_value.png", dpi=160)
    plt.close(fig)
    if not qhat_frame.empty:
        fig, ax = plt.subplots(figsize=(10, 5), constrained_layout=True)
        for (domain, congestion, policy, band), group in qhat_frame.groupby(["domain", "congestion", "policy", "soc_band"]):
            ax.plot(group.completion_h, group.qhat, marker=".", alpha=.65, label=f"{domain}/{congestion}/{policy}/{band}")
        ax.set_xlabel("Generated operation time (hours)"); ax.set_ylabel("qhat (SOH fraction)")
        ax.set_title("Online qhat updates after inspection completion; one schedule per cell")
        ax.legend(fontsize=6, ncol=2)
        fig.savefig(OUT / "qhat_trajectory.png", dpi=160)
        plt.close(fig)
    flow = """```mermaid\nflowchart LR\n A[Arrival and domain] --> B[Use current qhat interval] --> C[P4 full-test value vs now]\n C -->|P4 selects F| D[8h FCFS server]\n C -->|P4 selects now| E{Online arm?}\n E -->|Passive| F[No extra test]\n E -->|Random| G[Random budget check]\n E -->|Active| H[Past-only future VOI and incremental net value]\n G -->|selected| D\n H -->|positive and budget| D\n G -->|not selected| I[Now decision]\n H -->|not selected| I\n D --> J[Completion reveals SOH] --> K[Update domain qhat] --> B\n```\n\nPilot simplification: single-center F-only proxy. The M route, full NetTwin/M12 state loop, routing, storage and transport are not simulated.\n"""
    (OUT / "decision_flow.md").write_text(flow, encoding="utf-8")
    (OUT / "pilot_verification.txt").write_text(
        "One deterministic generated order per policy/domain/congestion; each run uses unique physical IDs within role; "
        "same order shared across five arms; evaluation groups never update calibrator; F=8h; M=8h setting retained but M path unused; "
        "30 policy-scenario runs; no 7-year run. Bootstrap resamples physical evaluation groups only.\n",
        encoding="utf-8")
    print(summary_frame.to_string(index=False))


if __name__ == "__main__":
    main()
