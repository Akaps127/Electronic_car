"""Paired Study 2 prediction pools in the M12 national network twin."""
from __future__ import annotations

import argparse
import copy
import dataclasses
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
HANDOFF = ROOT / "reports/research_reliability/phase123_validation/phase123_p4_handoff_predictions.parquet"
FEATURES = ROOT / "data/derived/features.parquet"
OUT = ROOT / "reports/study2_m12_ai_reliability"
POOL_IDENTITY_FIELDS = ("battery_id", "soc", "ds", "soh", "modules", "bms", "has_bms", "kwh")
CASES = (("LFP_35Ah", 10), ("LMO_10Ah", 20), ("LMO_26Ah", 10),
         ("NMC_21Ah", 10), ("LMO_25Ah", 60))
_WORKER = None


def assert_paired_pool_identity(legacy: dict, recalibrated: dict) -> None:
    """Require matching sampled batteries and realized inspection inputs."""
    for key in POOL_IDENTITY_FIELDS:
        if key not in legacy or key not in recalibrated:
            raise ValueError(f"paired pool metadata missing {key}")
        left, right = np.asarray(legacy[key]), np.asarray(recalibrated[key])
        if left.shape != right.shape or not np.array_equal(left, right):
            raise ValueError(f"paired pool {key} differs between prediction candidates")


def pool_draw_digest(indices: list[int], pool: dict) -> tuple[str, str]:
    index_bytes = np.asarray(indices, dtype=np.int64).tobytes()
    ids = np.asarray(pool["battery_id"])[indices].astype(str)
    id_bytes = "\0".join(ids.tolist()).encode("utf-8")
    return hashlib.sha256(index_bytes).hexdigest(), hashlib.sha256(id_bytes).hexdigest()


def policy_route_interaction(legacy_r0, recal_r0, legacy_r2, recal_r2) -> dict[str, np.ndarray]:
    arrays = [np.asarray(x, dtype=float) for x in (legacy_r0, recal_r0, legacy_r2, recal_r2)]
    if any(x.ndim != 1 or not np.isfinite(x).all() for x in arrays):
        raise ValueError("route interaction inputs must be finite 1-D paired arrays")
    if len({x.shape for x in arrays}) != 1:
        raise ValueError("route interaction inputs must have equal paired lengths")
    l0, c0, l2, c2 = arrays
    effect_r0, effect_r2 = c0 - l0, c2 - l2
    return {"recal_minus_legacy_r0": effect_r0,
            "recal_minus_legacy_r2": effect_r2,
            "interaction": effect_r2 - effect_r0}


def prediction_metrics(policy: pd.DataFrame, truth: pd.DataFrame) -> dict:
    frame = policy.merge(truth, on=["dataset", "battery_id", "physical_group_id"],
                         validate="one_to_one")
    return dict(q50_mae=float(np.mean(np.abs(frame.q50 - frame.SOH))),
                coverage90=float(((frame.q05 <= frame.SOH) & (frame.SOH <= frame.q95)).mean()),
                interval_width=float((frame.q95 - frame.q05).mean()),
                boundary_overlap=float(((frame.q05 < .85) & (frame.q95 > .85)).mean()),
                overclassification=float(((frame.q50 >= .85) & (frame.SOH < .85)).mean()),
                underclassification=float(((frame.q50 < .85) & (frame.SOH >= .85)).mean()),
                n_physical_groups=int(frame.physical_group_id.nunique()))


def candidate_pool_with_frozen_queues(recalibrated: dict, legacy: dict) -> dict:
    """Candidate rows lead; appended legacy copies preserve already chosen inspections."""
    assert_paired_pool_identity(legacy, recalibrated)
    count = len(np.asarray(recalibrated["soh"]))
    out = {}
    for key, value in recalibrated.items():
        if isinstance(value, np.ndarray) and value.ndim and len(value) == count:
            out[key] = np.concatenate([value, np.asarray(legacy[key])], axis=0)
        else:
            out[key] = value
    return out


def freeze_snapshot_queues(snap: dict, legacy_offset: int) -> dict:
    """Move queued and in-test packs to legacy copies; in-transit packs await a new decision."""
    frozen = copy.deepcopy(snap)
    for center in frozen["centers"].values():
        center["qF"] = [int(i) + legacy_offset for i in center["qF"]]
        center["qM"] = [int(i) + legacy_offset for i in center["qM"]]
        for item in center["in_progress"]:
            item["pool_idx"] = int(item["pool_idx"]) + legacy_offset
    return frozen


def paired_network_twin(base, pool, seed: int, rep: int, profile: np.ndarray,
                        draw_pool_n: int | None = None):
    """Use dedicated pool-draw randomness so arm-specific service events cannot desync samples."""
    from battery_triage.m10_network import network as net
    from battery_triage.m9_twin.network_twin import NetTwin

    class PairedTwin(NetTwin):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            # Reset after base initialization to isolate the exogenous arrival stream.
            self.rng_t = np.random.default_rng([seed, rep, 22])
            self.pool_rng = np.random.default_rng([seed, rep, 2301])
            self.pool_draws: list[int] = []
            if draw_pool_n is not None:
                self.bms_idx = self.bms_idx[self.bms_idx < draw_pool_n]
                self.nob_idx = self.nob_idx[self.nob_idx < draw_pool_n]

        def daily_rate(self, t):
            if self.cfg.rate_sido is not None:
                return np.asarray(self.cfg.rate_sido, dtype=float)
            return (net.national_demand(self.year(t), self.cfg.case)
                    * (1 - self.cfg.direct) * self.cfg.volume / 365.0 * profile)

        def draw(self, t):
            p = net.bms_share_path(self.year(t), self.cfg.bms_case) if self.cfg.tier1 else 0.0
            source = self.bms_idx if self.pool_rng.random() < p else self.nob_idx
            index = int(source[self.pool_rng.integers(len(source))])
            self.pool_draws.append(index)
            if self.cfg.tier1:
                category, amount = (("tier1_bms", 18.2) if self.P["has_bms"][index]
                                    else ("tier1_pulse", 3.0))
                self.record_cost(t, category, amount)
            return index

    return PairedTwin(base, pool, seed=seed, rep=rep)


def _build_pools(dataset: str, calibration_n: int, repeat: int = 0):
    from battery_triage.m4_voi.voi import Economics
    from battery_triage.m9_twin.pool import build_pool
    from reports.research_reliability.phase4_p4_impact.paired_adapter import (
        extract_paired_inputs, to_m9_pool_frame,
    )

    handoff = pd.read_parquet(HANDOFF)
    groups_frame = pd.read_parquet(FEATURES, columns=["dataset", "group_id"])
    groups = sorted(dataset + ":" + str(g) for g in groups_frame.loc[
        groups_frame.dataset.eq(dataset), "group_id"].unique())
    legacy_policy, legacy_truth = extract_paired_inputs(
        handoff, dataset, 0, repeat, "legacy_row", groups)
    recal_policy, recal_truth = extract_paired_inputs(
        handoff, dataset, calibration_n, repeat, "new_target_group", groups)
    legacy_keys = set(zip(legacy_policy.battery_id, legacy_policy.SOC))
    recal_keys = set(zip(recal_policy.battery_id, recal_policy.SOC))
    if legacy_keys != recal_keys:
        raise ValueError("legacy and recalibration test batteries/SOC differ")
    if not np.array_equal(legacy_truth.SOH.to_numpy(), recal_truth.SOH.to_numpy()):
        raise ValueError("legacy and recalibration test SOH truth differs")
    ds_index = ("LFP_35Ah", "LMO_10Ah", "LMO_25Ah", "LMO_26Ah", "NMC_21Ah").index(dataset)
    seed = 42000 + ds_index * 100 + repeat
    kwargs = dict(datasets=[dataset], n=600, seed=seed, eco=Economics(), K=400,
                  n_outer=128, crn_seed=seed + 9000)
    legacy = build_pool(to_m9_pool_frame(legacy_policy, legacy_truth), **kwargs)
    recalibrated = build_pool(to_m9_pool_frame(recal_policy, recal_truth), **kwargs)
    assert_paired_pool_identity(legacy, recalibrated)
    return legacy, recalibrated, legacy_policy, recal_policy, legacy_truth


def write_input_audits(cases, suffix: str) -> None:
    from reports.research_reliability.phase4_p4_impact.paired_adapter import extract_paired_inputs

    handoff = pd.read_parquet(HANDOFF)
    groups_frame = pd.read_parquet(FEATURES, columns=["dataset", "group_id"])
    reliability_rows, costs = [], []
    for dataset, ncal in cases:
        groups = sorted(dataset + ":" + str(g) for g in groups_frame.loc[
            groups_frame.dataset.eq(dataset), "group_id"].unique())
        legacy, legacy_truth = extract_paired_inputs(handoff, dataset, 0, 0, "legacy_row", groups)
        recal, recal_truth = extract_paired_inputs(
            handoff, dataset, ncal, 0, "new_target_group", groups)
        legacy_pair = set(zip(legacy.battery_id, legacy.SOC))
        recal_pair = set(zip(recal.battery_id, recal.SOC))
        if legacy_pair != recal_pair or set(legacy.physical_group_id) != set(recal.physical_group_id) \
                or not np.array_equal(
                legacy_truth.SOH.to_numpy(), recal_truth.SOH.to_numpy()):
            raise ValueError(f"prediction test populations are not paired for {dataset}")
        for label, frame, size in (("P4-Legacy", legacy, 0), ("P4-Recal", recal, ncal)):
            reliability_rows.append(dict(dataset=dataset, calibration_n=size, arm=label,
                                         **prediction_metrics(frame, legacy_truth)))
        direct = ncal * 26.10
        for years in (1, 7):
            costs.append(dict(dataset=dataset, calibration_n=ncal,
                              acquisition_cost_usd=direct, amortization_years=years,
                              amortized_usd_per_day=direct / (365.25 * years),
                              inspection_hours=ncal * 8.0,
                              assumption="additional tests only if labels must be newly acquired; existing labels are sunk"))
    pd.DataFrame(reliability_rows).to_csv(OUT / f"{suffix}_prediction_metrics.csv",
                                          index=False, encoding="utf-8-sig")
    pd.DataFrame(costs).to_csv(OUT / f"{suffix}_calibration_acquisition_sensitivity.csv",
                               index=False, encoding="utf-8-sig")


def write_acquisition_effect_sensitivity(suffix: str, raw: pd.DataFrame) -> pd.DataFrame:
    from battery_triage.m12_ops.routing_selection import summarize_paired

    rows = []
    for (dataset, ncal), group in raw.groupby(["dataset", "calibration_n"]):
        wide = group.pivot(index="rep", columns="arm", values="net_after_equip_per_day")
        for comparator in ("P0", "P4-Legacy"):
            delta = wide["P4-Recal"] - wide[comparator]
            for amortization_years in (1, 7):
                cost_per_day = ncal * 26.10 / (365.25 * amortization_years)
                adjusted = delta - cost_per_day
                rows.append(dict(dataset=dataset, calibration_n=ncal,
                                 comparison=f"P4-Recal_minus_{comparator}",
                                 calibration_available="already acquired",
                                 amortization_years=0, acquisition_cost_per_day=0.0,
                                 **{f"available_{k}": v for k, v in summarize_paired(delta.to_numpy()).items()}))
                rows.append(dict(dataset=dataset, calibration_n=ncal,
                                 comparison=f"P4-Recal_minus_{comparator}",
                                 calibration_available="newly acquired", amortization_years=amortization_years,
                                 acquisition_cost_per_day=cost_per_day,
                                 **{f"net_{k}": v for k, v in summarize_paired(adjusted.to_numpy()).items()}))
    result = pd.DataFrame(rows)
    result.to_csv(OUT / f"{suffix}_acquisition_adjusted_effects.csv", index=False, encoding="utf-8-sig")
    return result


def _network_inputs():
    import issue20_routing_boundary as issue20
    equipment, assignment, prices, costs = issue20._inputs()
    return equipment, assignment, prices, costs


def _run_arm(dataset, ncal, arm, pool, profile, inputs, years, rep, seed,
             route="R2", skip_full=True, capacity="1", volume=1.0):
    from battery_triage.m9_twin.network_twin import NetConfig, summarize

    import issue20_routing_boundary as issue20
    equipment, assignment, prices, costs = inputs
    year_keys = tuple(range(2027, 2034)) if years == 7 else (2033,)
    start, days = ("2027-01-01", 2557) if years == 7 else ("2033-01-01", 365)
    cfg = NetConfig(policy="P0" if arm == "P0" else "P4", routing=route,
                    skip_full=skip_full, start=start, days=days, volume=volume,
                    equip={y: equipment[y] for y in year_keys},
                    assign={y: assignment[y] for y in year_keys},
                    lam={y: prices[y] for y in year_keys}, storage=issue20._capacity(capacity))
    tw = paired_network_twin(cfg, pool, seed, rep, profile).run()
    totals, annual = summarize(tw)
    occupancies = np.asarray([sum(day[1:]) for day in tw.daily], dtype=float)
    equip_per_day = float(np.mean([costs[y] for y in year_keys]) / 365.0)
    digests = pool_draw_digest(tw.pool_draws, pool)
    horizon = days * 24.0
    label_value = sum(float(item[6]) for item in tw.rec)
    outsource_margin = sum(float(item[2]) for item in tw.refused)
    inspection_cost = sum(sum(by_type.values()) for by_type in tw.cost_by_year.values())
    holding_cost = cfg.hold_day / 24.0 * (
        sum(max(0.0, min(float(item[4]), horizon) - float(item[2])) for item in tw.rec)
        + sum(max(0.0, horizon - float(item[1])) for item in tw.unlab.values()))
    transport_cost = (sum(float(item[8]) for item in tw.rec)
                      + sum(float(item[2]) for item in tw.unlab.values())
                      + sum(float(item[3]) for item in tw.refused))
    terminal_value = totals["terminal_per_day"] * days
    rebuilt = label_value + outsource_margin - inspection_cost - holding_cost - transport_cost \
        + terminal_value - equip_per_day * days
    accounting_residual = rebuilt / days - (totals["net_terminal_per_day"] - equip_per_day)
    if abs(accounting_residual) > 1e-6:
        raise RuntimeError(f"accounting reconciliation residual {accounting_residual:.9g}")
    completed = len(tw.rec)
    how = [item[5] for item in tw.rec]
    row = dict(dataset=dataset, calibration_n=ncal, arm=arm, route=route,
               skip_full=skip_full, capacity=capacity, volume=volume,
               years=years, rep=rep, seed=seed, arrivals=totals["arrivals"],
               refused=totals["refused"], net_per_day=totals["net_per_day"],
               net_terminal_per_day=totals["net_terminal_per_day"],
               net_after_equip_per_day=totals["net_terminal_per_day"] - equip_per_day,
               days_to_label=totals["days_to_label"], over_rate=totals["over_rate"],
               unlabelled_end=totals["unlabelled_end"], storage_end=totals["storage_end"],
               outsourced_share=totals["refused"] / max(1, totals["arrivals"]),
               mean_occupancy=float(occupancies.mean()) if len(occupancies) else 0.0,
               max_occupancy=float(occupancies.max()) if len(occupancies) else 0.0,
               completed_labelled=completed,
               full_inspection_share=float(sum(x == "F" for x in how) / max(1, completed)),
               module_inspection_share=float(sum(x == "M" for x in how) / max(1, completed)),
               immediate_decision_share=float(sum(x == "now" for x in how) / max(1, completed)),
               label_value_per_day=label_value / days, outsource_margin_per_day=outsource_margin / days,
               inspection_cost_per_day=inspection_cost / days, holding_cost_per_day=holding_cost / days,
               transport_cost_per_day=transport_cost / days, terminal_value_per_day=terminal_value / days,
               accounting_residual_per_day=accounting_residual,
               equip_per_day=equip_per_day, draw_index_sha256=digests[0],
               draw_battery_id_sha256=digests[1])
    for item in annual:
        item["equipment_per_day"] = float(costs[int(item["year"])] / 365.0)
        item["net_after_equip_per_day"] = float(item["net_per_day"] - item["equipment_per_day"])
    return row, annual


def _init_worker(context):
    global _WORKER
    _WORKER = context


def _paired_rep_task(task):
    dataset, ncal, rep, seed, years = task
    pools, profile, inputs = _WORKER
    legacy, recal, legacy_policy, recal_policy, truth = pools[(dataset, ncal)]
    rows, annual_rows = [], []
    for arm, pool in (("P0", legacy), ("P4-Legacy", legacy), ("P4-Recal", recal)):
        row, annual = _run_arm(dataset, ncal, arm, pool, profile, inputs, years, rep, seed)
        rows.append(row)
        annual_rows.extend(dict(dataset=dataset, calibration_n=ncal, arm=arm, rep=rep, **item)
                           for item in annual)
    hashes = {(row["arrivals"], row["draw_index_sha256"], row["draw_battery_id_sha256"])
              for row in rows}
    if len(hashes) != 1:
        raise RuntimeError(f"paired exogenous input mismatch in {dataset}, rep {rep}")
    paired = rows[0]
    pairing = dict(dataset=dataset, calibration_n=ncal, rep=rep,
                   arrivals=paired["arrivals"], draw_index_sha256=paired["draw_index_sha256"],
                   draw_battery_id_sha256=paired["draw_battery_id_sha256"],
                   test_group_n=len(truth), legacy_rows=len(legacy_policy), recal_rows=len(recal_policy))
    return rows, annual_rows, pairing


def _routing_rep_task(task):
    dataset, ncal, rep, seed, years = task
    pools, profile, inputs = _WORKER
    legacy, recal, *_ = pools[(dataset, ncal)]
    rows = []
    for route, label, pool in (("R0", "Legacy_R0", legacy), ("R0", "Recal_R0", recal),
                               ("R2", "Legacy_R2", legacy), ("R2", "Recal_R2", recal)):
        row, _ = _run_arm(dataset, ncal, label, pool, profile, inputs, years, rep, seed,
                          route=route, skip_full=True)
        rows.append(row)
    if len({(r["arrivals"], r["draw_index_sha256"], r["draw_battery_id_sha256"])
            for r in rows}) != 1:
        raise RuntimeError(f"routing interaction pairing failed for {dataset}, rep {rep}")
    return rows


def _skip_full_rep_task(task):
    dataset, ncal, rep, seed, years = task
    pools, profile, inputs = _WORKER
    legacy, recal, *_ = pools[(dataset, ncal)]
    rows = []
    for skip_full, suffix, pool in ((True, "Legacy_on", legacy), (True, "Recal_on", recal),
                                    (False, "Legacy_off", legacy), (False, "Recal_off", recal)):
        row, _ = _run_arm(dataset, ncal, suffix, pool, profile, inputs, years, rep, seed,
                          route="R2", skip_full=skip_full)
        rows.append(row)
    if len({(r["arrivals"], r["draw_index_sha256"], r["draw_battery_id_sha256"])
            for r in rows}) != 1:
        raise RuntimeError(f"skip_full interaction pairing failed for {dataset}, rep {rep}")
    return rows


def _load_rep_task(task):
    dataset, ncal, rep, seed, years = task
    pools, profile, inputs = _WORKER
    legacy, recal, *_ = pools[(dataset, ncal)]
    rows = []
    for volume, label, pool in ((0.7, "Legacy_low", legacy), (0.7, "Recal_low", recal),
                                (1.3, "Legacy_high", legacy), (1.3, "Recal_high", recal)):
        row, _ = _run_arm(dataset, ncal, label, pool, profile, inputs, years, rep, seed,
                          route="R2", skip_full=True, volume=volume)
        rows.append(row)
    if len({(r["arrivals"], r["draw_index_sha256"], r["draw_battery_id_sha256"])
            for volume in (0.7, 1.3) for r in rows if r["volume"] == volume}) != 2:
        raise RuntimeError(f"within-load pairing failed for {dataset}, rep {rep}")
    return rows


def run(args):
    from battery_triage.m10_network import network as net
    from battery_triage.m12_ops.routing_selection import summarize_paired

    OUT.mkdir(parents=True, exist_ok=True)
    inputs = _network_inputs()
    import issue20_routing_boundary as issue20
    rows, annual_rows, pairing_rows = [], [], []
    cases = CASES if not args.case else tuple((ds, n) for ds, n in CASES if f"{ds}:{n}" in args.case)
    if not cases:
        raise ValueError("no selected representative condition")
    profile = issue20._share_profile("base")
    suffix = args.tag or ("pilot" if args.reps == 5 else f"{args.years}year")
    pools = {(dataset, ncal): _build_pools(dataset, ncal) for dataset, ncal in cases}
    reliability_rows = []
    for (dataset, ncal), (_, _, legacy_policy, recal_policy, truth) in pools.items():
        for label, frame, size in (("P4-Legacy", legacy_policy, 0),
                                   ("P4-Recal", recal_policy, ncal)):
            reliability_rows.append(dict(dataset=dataset, calibration_n=size, arm=label,
                                         **prediction_metrics(frame, truth)))
    reliability = pd.DataFrame(reliability_rows)
    reliability.to_csv(OUT / f"{suffix}_prediction_metrics.csv", index=False, encoding="utf-8-sig")
    calibration_cost_rows = []
    for dataset, ncal in cases:
        gross = ncal * 26.10
        for years in (1, 7):
            calibration_cost_rows.append(dict(dataset=dataset, calibration_n=ncal,
                                              acquisition_cost_usd=gross, amortization_years=years,
                                              amortized_usd_per_day=gross / (365.25 * years),
                                              inspection_hours=ncal * 8.0,
                                              assumption="only if calibration labels must be newly acquired; existing labels are sunk"))
    pd.DataFrame(calibration_cost_rows).to_csv(
        OUT / f"{suffix}_calibration_acquisition_sensitivity.csv", index=False, encoding="utf-8-sig")
    context = (pools, profile, inputs)
    tasks = [(dataset, ncal, rep, args.seed, args.years)
             for dataset, ncal in cases for rep in range(args.reps)]
    if args.workers > 1 and len(tasks) > 1:
        import multiprocessing as mp
        with mp.get_context("spawn").Pool(args.workers, initializer=_init_worker,
                                           initargs=(context,)) as workers:
            outputs = workers.map(_paired_rep_task, tasks)
    else:
        _init_worker(context)
        outputs = [_paired_rep_task(task) for task in tasks]
    for result_rows, result_annual, pairing in outputs:
        rows.extend(result_rows)
        annual_rows.extend(result_annual)
        pairing_rows.append(pairing)

    raw = pd.DataFrame(rows)
    annual = pd.DataFrame(annual_rows)
    pairing = pd.DataFrame(pairing_rows)
    raw.to_csv(OUT / f"{suffix}_replicates.csv", index=False, encoding="utf-8-sig")
    annual.to_csv(OUT / f"{suffix}_annual.csv", index=False, encoding="utf-8-sig")
    pairing.to_csv(OUT / f"{suffix}_pairing.csv", index=False, encoding="utf-8-sig")
    summary_rows = []
    for (dataset, ncal), group in raw.groupby(["dataset", "calibration_n"]):
        pivot = group.pivot(index="rep", columns="arm", values="net_after_equip_per_day")
        for label, delta in (("P4-Legacy_minus_P0", pivot["P4-Legacy"] - pivot["P0"]),
                             ("P4-Recal_minus_P0", pivot["P4-Recal"] - pivot["P0"]),
                             ("P4-Recal_minus_P4-Legacy", pivot["P4-Recal"] - pivot["P4-Legacy"])):
            summary_rows.append(dict(dataset=dataset, calibration_n=ncal, contrast=label,
                                     **summarize_paired(delta.to_numpy())))
    pd.DataFrame(summary_rows).to_csv(OUT / f"{suffix}_paired_effects.csv", index=False, encoding="utf-8-sig")
    manifest = dict(experiment_id=f"study2_m12_{suffix}", source_commit=subprocess.run(
                        ["git", "rev-parse", "HEAD"], cwd=ROOT, check=True,
                        capture_output=True, text=True).stdout.strip(),
                    reps=args.reps, years=args.years,
                    cases=[{"dataset": d, "calibration_n": n} for d, n in cases],
                    policies={"P0": "legacy pool comparator", "P4-Legacy": "existing P4, LODO pool",
                              "P4-Recal": "existing P4, target qhat recalibrated pool"},
                    operating={"equipment": "C1", "lambda": "C1", "routing": "R2", "skip_full": True,
                               "storage": "finite S1", "accounting": "current M9 terminal accounting"},
                    pairing="same battery_id, SOC, SOH, module realization, BMS state and per-rep pool-index trace; separate demand and pool RNG streams",
                    limitations=["P4 metrics condition on fixed calibration split 0",
                                 "network pool resamples held-out PulseBat groups, not field packs"])
    (OUT / f"{suffix}_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")


def run_routing_interaction(args):
    """Compare recalibration effects under R0/R2 with C1 and skip_full held fixed ON."""
    from battery_triage.m12_ops.routing_selection import summarize_paired

    cases = (("LMO_10Ah", 20), ("LMO_26Ah", 10))
    inputs = _network_inputs()
    import issue20_routing_boundary as issue20
    profile = issue20._share_profile("base")
    pools = {(dataset, ncal): _build_pools(dataset, ncal) for dataset, ncal in cases}
    context = (pools, profile, inputs)
    tasks = [(dataset, ncal, rep, args.seed, args.years) for dataset, ncal in cases
             for rep in range(args.reps)]

    _init_worker(context)
    if args.workers > 1 and len(tasks) > 1:
        import multiprocessing as mp
        with mp.get_context("spawn").Pool(args.workers, initializer=_init_worker,
                                           initargs=(context,)) as workers:
            results = workers.map(_routing_rep_task, tasks)
    else:
        results = [_routing_rep_task(task) for task in tasks]
    rows = pd.DataFrame([row for block in results for row in block])
    suffix = args.tag or "routing_interaction"
    rows.to_csv(OUT / f"{suffix}_replicates.csv", index=False, encoding="utf-8-sig")
    summaries = []
    for (dataset, ncal), group in rows.groupby(["dataset", "calibration_n"]):
        wide = group.pivot(index="rep", columns="arm", values="net_after_equip_per_day")
        effects = policy_route_interaction(wide.Legacy_R0, wide.Recal_R0,
                                           wide.Legacy_R2, wide.Recal_R2)
        for name, difference in effects.items():
            summaries.append(dict(dataset=dataset, calibration_n=ncal, contrast=name,
                                  **summarize_paired(difference)))
    pd.DataFrame(summaries).to_csv(OUT / f"{suffix}_effects.csv", index=False, encoding="utf-8-sig")
    (OUT / f"{suffix}_manifest.json").write_text(json.dumps({
        "experiment_id": suffix, "source_commit": subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, check=True,
            capture_output=True, text=True).stdout.strip(),
        "reps": args.reps, "years": args.years,
        "conditions": [{"dataset": d, "calibration_n": n} for d, n in cases],
        "factorial": "P4 Legacy/Recal × R0/R2; skip_full fixed ON; C1 and lambda fixed",
        "paired_streams": "same province arrivals and battery identity draw trace; service failure draws endogenous",
        "outputs": [f"{suffix}_replicates.csv", f"{suffix}_effects.csv"]
    }, indent=2), encoding="utf-8")


def run_congestion_interaction(args):
    """Vary national inflow around the fixed C1 design to test crowding moderation."""
    from battery_triage.m12_ops.routing_selection import summarize_paired
    import issue20_routing_boundary as issue20

    cases = (("LMO_10Ah", 20), ("LMO_26Ah", 10))
    equipment, assignment, prices, costs = _network_inputs()
    profile = issue20._share_profile("base")
    pools = {(dataset, ncal): _build_pools(dataset, ncal) for dataset, ncal in cases}
    context = (pools, profile, (equipment, assignment, prices, costs))
    tasks = [(dataset, ncal, rep, args.seed, args.years)
             for dataset, ncal in cases for rep in range(args.reps)]
    _init_worker(context)
    if args.workers > 1 and len(tasks) > 1:
        import multiprocessing as mp
        with mp.get_context("spawn").Pool(args.workers, initializer=_init_worker,
                                           initargs=(context,)) as workers:
            result_rows = workers.map(_load_rep_task, tasks)
    else:
        result_rows = [_load_rep_task(task) for task in tasks]
    raw = pd.DataFrame([row for group in result_rows for row in group])
    suffix = args.tag or "congestion_interaction"
    raw.to_csv(OUT / f"{suffix}_replicates.csv", index=False, encoding="utf-8-sig")
    summaries = []
    for (dataset, ncal), group in raw.groupby(["dataset", "calibration_n"]):
        wide = group.pivot(index="rep", columns="arm", values="net_after_equip_per_day")
        effects = {"recal_minus_legacy_low": wide.Recal_low - wide.Legacy_low,
                   "recal_minus_legacy_high": wide.Recal_high - wide.Legacy_high}
        effects["congestion_interaction"] = effects["recal_minus_legacy_high"] - effects["recal_minus_legacy_low"]
        for name, delta in effects.items():
            summaries.append(dict(dataset=dataset, calibration_n=ncal, contrast=name,
                                  **summarize_paired(delta.to_numpy())))
    pd.DataFrame(summaries).to_csv(OUT / f"{suffix}_effects.csv", index=False, encoding="utf-8-sig")
    (OUT / f"{suffix}_manifest.json").write_text(json.dumps({
        "experiment_id": suffix, "source_commit": subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, check=True,
            capture_output=True, text=True).stdout.strip(),
        "reps": args.reps, "years": args.years,
        "conditions": [{"dataset": d, "calibration_n": n} for d, n in cases],
        "factorial": "P4 Legacy/Recal × volume 0.7/1.3; C1, lambda, finite S1, R2, skip_full ON fixed",
        "paired_streams": "identical demand counts and battery-ID draw trace within each volume and rep; the two volume arms have different demand rates",
        "outputs": [f"{suffix}_replicates.csv", f"{suffix}_effects.csv"]
    }, indent=2), encoding="utf-8")


def run_skip_full_interaction(args):
    """Compare recalibration effects with skip_full ON/OFF under fixed R2."""
    from battery_triage.m12_ops.routing_selection import summarize_paired
    import issue20_routing_boundary as issue20

    cases = (("LMO_10Ah", 20), ("LMO_26Ah", 10))
    inputs = _network_inputs()
    profile = issue20._share_profile("base")
    pools = {(dataset, ncal): _build_pools(dataset, ncal) for dataset, ncal in cases}
    context = (pools, profile, inputs)
    tasks = [(dataset, ncal, rep, args.seed, args.years)
             for dataset, ncal in cases for rep in range(args.reps)]
    _init_worker(context)
    if args.workers > 1 and len(tasks) > 1:
        import multiprocessing as mp
        with mp.get_context("spawn").Pool(args.workers, initializer=_init_worker,
                                           initargs=(context,)) as workers:
            result_rows = workers.map(_skip_full_rep_task, tasks)
    else:
        result_rows = [_skip_full_rep_task(task) for task in tasks]
    raw = pd.DataFrame([row for group in result_rows for row in group])
    suffix = args.tag or "skip_full_interaction"
    raw.to_csv(OUT / f"{suffix}_replicates.csv", index=False, encoding="utf-8-sig")
    summaries = []
    for (dataset, ncal), group in raw.groupby(["dataset", "calibration_n"]):
        wide = group.pivot(index="rep", columns="arm", values="net_after_equip_per_day")
        on = wide.Recal_on - wide.Legacy_on
        off = wide.Recal_off - wide.Legacy_off
        for name, effect in (("recal_minus_legacy_skip_on", on),
                             ("recal_minus_legacy_skip_off", off),
                             ("skip_full_interaction", on - off)):
            summaries.append(dict(dataset=dataset, calibration_n=ncal, contrast=name,
                                  **summarize_paired(effect.to_numpy())))
    pd.DataFrame(summaries).to_csv(OUT / f"{suffix}_effects.csv", index=False, encoding="utf-8-sig")
    (OUT / f"{suffix}_manifest.json").write_text(json.dumps({
        "experiment_id": suffix, "source_commit": subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, check=True,
            capture_output=True, text=True).stdout.strip(),
        "reps": args.reps, "years": args.years,
        "conditions": [{"dataset": d, "calibration_n": n} for d, n in cases],
        "factorial": "P4 Legacy/Recal × skip_full ON/OFF; R2, C1, lambda, finite S1 fixed",
        "paired_streams": "same arrivals and battery-ID draw trace across all four arms",
        "outputs": [f"{suffix}_replicates.csv", f"{suffix}_effects.csv"]
    }, indent=2), encoding="utf-8")


def run_m12_what_if(args):
    """Use one M12 snapshot, then score forecast choice on independent future streams."""
    import datetime as dt
    from battery_triage.m12_ops import ops_twin
    from battery_triage.m12_ops.routing_selection import summarize_paired
    from battery_triage.m9_twin.network_twin import NetConfig, NetTwin, summarize
    from battery_triage.m10_network import network as net
    import issue20_routing_boundary as issue20

    dataset, ncal = ("LMO_10Ah", 20)
    equipment, assignment, prices, costs = _network_inputs()
    profile = issue20._share_profile("base")
    legacy, recal, *_ = _build_pools(dataset, ncal)
    hybrid = candidate_pool_with_frozen_queues(recal, legacy)
    year_keys = tuple(range(2027, 2034))
    snapshot_date = dt.date(2029, 7, 1)
    start_date = dt.date(2027, 1, 1)
    warmup_days = (snapshot_date - start_date).days
    base = NetConfig(policy="P4", routing="R2", skip_full=True,
                     start=start_date.isoformat(), days=warmup_days + 181,
                     equip={y: equipment[y] for y in year_keys},
                     assign={y: assignment[y] for y in year_keys},
                     lam={y: prices[y] for y in year_keys}, storage=issue20._capacity("1"))
    live = paired_network_twin(base, legacy, 8101, 0, profile).start()
    live.env.run(until=warmup_days * 24.0)
    snap = ops_twin.snapshot(live)
    if snap["date"] != snapshot_date:
        raise RuntimeError(f"M12 snapshot date mismatch: {snap['date']}")
    frozen_snap = freeze_snapshot_queues(snap, len(legacy["soh"]))

    def evaluate(states, days, seed, reps, hidden_events=False):
        values = {"Legacy": [], "Recal": []}
        trace = {"Legacy": [], "Recal": []}
        for arm, candidate, state in (("Legacy", legacy, states["Legacy"]),
                                      ("Recal", hybrid, states["Recal"])):
            for rep in range(reps):
                cfg = ops_twin.twin_config(base, state, days=days, routing="R2", skip_full=True)
                if hidden_events:
                    cfg = dataclasses.replace(cfg, shocks=[(30, 60, np.flatnonzero(
                        np.array([s in ("서울", "인천", "경기") for s in net.SIDO])).tolist(), 1.3)],
                        outages=[("POHANG", 90, 120, 0.5)])
                twin = paired_network_twin(cfg, candidate, seed, rep, profile,
                                           draw_pool_n=len(legacy["soh"])).run()
                totals, _ = summarize(twin)
                values[arm].append(float(totals["net_terminal_per_day"] * days))
                # Compare generated exogenous demand, not center arrivals: route travel
                # times can leave different numbers of already-dispatched packs in transit.
                dispatch_count = int(sum(int(np.asarray(n).sum()) for _, n in twin.disp))
                trace[arm].append((dispatch_count, pool_draw_digest(twin.pool_draws, candidate)))
        mismatches = [(i, trace["Legacy"][i], trace["Recal"][i])
                      for i in range(reps) if trace["Legacy"][i] != trace["Recal"][i]]
        if mismatches:
            raise RuntimeError(f"M12 same-snapshot pairing mismatch (first 3): {mismatches[:3]}")
        return {k: np.asarray(v) for k, v in values.items()}

    states = {"Legacy": snap, "Recal": frozen_snap}
    forecast = evaluate(states, 21, 10000, args.forecast_reps)
    choice = summarize_paired(forecast["Recal"] - forecast["Legacy"])
    choice["policy"] = ("Recal" if choice["ci_low"] > 0 else
                        "Legacy" if choice["ci_high"] < 0 else "uncertain")
    selected = choice["policy"] if choice["policy"] != "uncertain" else "Legacy"
    heldout_21 = evaluate(states, 21, 20000, args.validation_reps)
    heldout_180 = evaluate(states, 180, 30000, args.validation_reps, hidden_events=True)
    rows = []
    for horizon, values, seed in ((21, forecast, 10000), (21, heldout_21, 20000),
                                  (180, heldout_180, 30000)):
        for rep, (legacy_value, recal_value) in enumerate(zip(values["Legacy"], values["Recal"])):
            rows.extend((dict(horizon_days=horizon, sample="forecast" if seed == 10000 else "heldout",
                              stream_seed=seed, rep=rep, policy="Legacy", value=legacy_value),
                         dict(horizon_days=horizon, sample="forecast" if seed == 10000 else "heldout",
                              stream_seed=seed, rep=rep, policy="Recal", value=recal_value)))
    out = OUT / "m12_what_if"
    out.mkdir(parents=True, exist_ok=True)
    frame = pd.DataFrame(rows)
    frame.to_csv(out / "same_snapshot_values.csv", index=False, encoding="utf-8-sig")
    summary_rows = []
    for horizon, values, sample in ((21, forecast, "forecast"), (21, heldout_21, "heldout"),
                                    (180, heldout_180, "heldout")):
        delta = values["Recal"] - values["Legacy"]
        summary_rows.append(dict(horizon_days=horizon, sample=sample, forecast_choice=choice["policy"],
                                 applied_choice=selected, selected_value=float(values[selected].mean()),
                                 **{f"delta_{k}": v for k, v in summarize_paired(delta).items()}))
    pd.DataFrame(summary_rows).to_csv(out / "selection_validation.csv", index=False, encoding="utf-8-sig")
    (out / "manifest.json").write_text(json.dumps({
        "snapshot_date": str(snapshot_date), "snapshot_policy": "P4-Legacy live history; R2 + skip_full; finite S1",
        "candidate_scope": "future arrivals only; queued/in-progress inspections remapped to saved legacy pool rows",
        "forecast_horizon_days": 21, "forecast_reps": args.forecast_reps,
        "validation_reps": args.validation_reps, "forecast_seed": 10000,
        "heldout_21day_seed": 20000, "heldout_180day_seed": 30000,
        "hidden_validation_events": "capital-region inflow +30% days 30-60; Pohang capacity -50% days 90-120",
        "choice": choice, "fallback": "Legacy when paired forecast CI includes zero",
        "accounting": "same-state restoration via M12 ops_twin; terminal value uses current NetTwin accounting",
        "limitation": "simulation snapshot and PulseBat held-out pool; no field data"
    }, indent=2), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reps", type=int, default=30)
    parser.add_argument("--years", type=int, choices=(1, 7), default=1)
    parser.add_argument("--seed", type=int, default=941)
    parser.add_argument("--case", action="append", help="select Dataset:ncal, repeatable")
    parser.add_argument("--tag", help="isolated output name")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--routing-interaction", action="store_true")
    parser.add_argument("--congestion-interaction", action="store_true")
    parser.add_argument("--skip-full-interaction", action="store_true")
    parser.add_argument("--m12-what-if", action="store_true")
    parser.add_argument("--forecast-reps", type=int, default=10)
    parser.add_argument("--validation-reps", type=int, default=30)
    parser.add_argument("--input-audit-only", action="store_true")
    parser.add_argument("--audit-prefix", default="final_1year")
    parser.add_argument("--effect-sensitivity-only", action="store_true")
    args = parser.parse_args()
    if args.m12_what_if:
        run_m12_what_if(args)
    elif args.routing_interaction:
        run_routing_interaction(args)
    elif args.congestion_interaction:
        run_congestion_interaction(args)
    elif args.skip_full_interaction:
        run_skip_full_interaction(args)
    elif args.input_audit_only:
        OUT.mkdir(parents=True, exist_ok=True)
        selected_cases = CASES if not args.case else tuple(
            (ds, n) for ds, n in CASES if f"{ds}:{n}" in args.case)
        write_input_audits(selected_cases, args.audit_prefix)
    elif args.effect_sensitivity_only:
        OUT.mkdir(parents=True, exist_ok=True)
        raw = pd.read_csv(OUT / f"{args.audit_prefix}_replicates.csv")
        write_acquisition_effect_sensitivity(args.audit_prefix, raw)
    else:
        run(args)


if __name__ == "__main__":
    main()
