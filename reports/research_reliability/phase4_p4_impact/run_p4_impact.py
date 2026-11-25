"""Run paired M9 impact simulations from the Phase 1-3 LODO handoff."""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import t

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from paired_adapter import extract_paired_inputs, to_m9_pool_frame

HANDOFF = ROOT / "reports/research_reliability/phase123_validation/phase123_p4_handoff_predictions.parquet"
FEATURES = ROOT / "data/derived/features.parquet"
PHASE1 = ROOT / "reports/research_reliability/phase1_closeout/recalibration_split_details.csv"
OUT = HERE
DATASETS = ["LFP_35Ah", "LMO_10Ah", "LMO_25Ah", "LMO_26Ah", "NMC_21Ah"]
PRED_METHODS = {"A_lodo": "legacy_row", "B_group": "independent_group", "C_target": "new_target_group"}
_INPUT_CACHE = None
_FEATURE_GROUPS = None
_POOL_CACHE = {}


def mean_ci(values):
    x = np.asarray(values, float)
    x = x[np.isfinite(x)]
    if not len(x):
        return (float("nan"), float("nan"), float("nan"))
    mean = float(x.mean())
    if len(x) < 2:
        return mean, float("nan"), float("nan")
    half = float(t.ppf(.975, len(x) - 1) * x.std(ddof=1) / math.sqrt(len(x)))
    return mean, mean - half, mean + half


class InstrumentedTwin:
    """Added M9 observation only: records chamber resource wait without changing Twin policy."""
    @staticmethod
    def subclass(base):
        class _ObservedTwin(base):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self.chamber_waits = []

            def full_test(self, rng):
                cfg = self.cfg
                requested_at = self.env.now
                with self.chamber.request() as req:
                    yield req
                    self.chamber_waits.append(self.env.now - requested_at)
                    while True:
                        yield self.env.timeout(self.next_on(self.env.now) - self.env.now)
                        yield self.env.timeout(cfg.t_full / cfg.oee if cfg.simple else cfg.t_full)
                        if not cfg.simple and rng.random() < cfg.p_fail:
                            yield self.env.timeout(cfg.mttr_h)
                            continue
                        break
                    yield self.env.timeout(self.next_on(self.env.now) - self.env.now)
        return _ObservedTwin


def prediction_metrics(policy: pd.DataFrame, truth: pd.DataFrame):
    f = policy.merge(truth, on=["dataset", "battery_id", "physical_group_id"], validate="one_to_one")
    return dict(
        prediction_coverage=float(((f.q05 <= f.SOH) & (f.SOH <= f.q95)).mean()),
        interval_width=float((f.q95 - f.q05).mean()),
        straddle_085=float(((f.q05 < .85) & (f.q95 > .85)).mean()),
        q50_overgrade=float(((f.q50 >= .85) & (f.SOH < .85)).mean()),
        q50_undergrade=float(((f.q50 < .85) & (f.SOH >= .85)).mean()),
        q50_mae=float(np.abs(f.q50 - f.SOH).mean()),
        n_test_groups=int(f.physical_group_id.nunique()),
    )


def run_one(ds, scenario_n, method_label, method, repeat, sim_rep, days, n_pool, K, n_outer):
    from battery_triage.m3_inflow.inflow import regional_daily_rate
    from battery_triage.m9_twin.pool import build_pool
    from battery_triage.m9_twin.twin import Twin, TwinConfig, summarize
    from battery_triage.m4_voi.voi import Economics
    from scripts.exp4_twin import base_cfg, LAM

    global _INPUT_CACHE, _FEATURE_GROUPS
    if _INPUT_CACHE is None:
        _INPUT_CACHE = pd.read_parquet(HANDOFF)
    if _FEATURE_GROUPS is None:
        features = pd.read_parquet(FEATURES, columns=["dataset", "group_id"])
        _FEATURE_GROUPS = {name: sorted(name + ":" + str(g) for g in features.loc[features.dataset.eq(name), "group_id"].unique())
                           for name in DATASETS}
    prediction_cal_n = scenario_n if method == "new_target_group" else 0
    pool_key = (ds, prediction_cal_n, method, repeat, n_pool, K, n_outer)
    if pool_key not in _POOL_CACHE:
        policy, truth = extract_paired_inputs(_INPUT_CACHE, ds, prediction_cal_n, repeat, method, _FEATURE_GROUPS[ds])
        pool_frame = to_m9_pool_frame(policy, truth)
        seed = 42000 + DATASETS.index(ds) * 100 + repeat
        _POOL_CACHE[pool_key] = (build_pool(pool_frame, datasets=[ds], n=n_pool, seed=seed,
                                            eco=Economics(), K=K, n_outer=n_outer,
                                            crn_seed=seed + 9000), policy, truth)
    pool, policy, truth = _POOL_CACHE[pool_key]
    cfg = base_cfg("P4")
    cfg.update(start="2030-01-01", days=days, rate_periods=[(0, regional_daily_rate(2030))],
               chambers={0: 2}, init_uneval=0, init_labelled=0)
    TwinObs = InstrumentedTwin.subclass(Twin)
    p4 = TwinObs(TwinConfig(**cfg), pool, seed=42, rep=sim_rep).run()
    p4_tot, _ = summarize(p4)
    result = _operating_row(p4, p4_tot, "P4", ds, scenario_n, method_label, repeat, sim_rep, days)

    # P0 uses the exact same sampled truth, BMS outcomes, module realizations and arrivals.
    cfg_p0 = dict(cfg, policy="P0")
    p0 = TwinObs(TwinConfig(**cfg_p0), pool, seed=42, rep=sim_rep).run()
    p0_tot, _ = summarize(p0)
    result0 = _operating_row(p0, p0_tot, "P0", ds, scenario_n, method_label, repeat, sim_rep, days)
    diag = prediction_metrics(policy, truth)
    result.update(diag)
    result0.update(diag)
    result["p0_net_per_day"] = result0["net_per_day"]
    result["p0_net_diff"] = result["net_per_day"] - result0["net_per_day"]
    result0["p0_net_per_day"] = result0["net_per_day"]
    result0["p0_net_diff"] = 0.0
    return [result, result0]


def _operating_row(tw, total, policy, ds, ncal, method, split_rep, sim_rep, days):
    rec = np.asarray(tw.rec, dtype=object)
    if rec.size:
        n_full = np.asarray([float(r[7]) for r in rec])
        n_bms = np.asarray([float(r[8]) for r in rec])
        vals = np.asarray([float(r[5]) for r in rec])
        costs = np.asarray([float(r[6]) for r in rec])
        over = np.asarray([bool(r[9]) for r in rec])
        under = np.asarray([bool(r[10]) for r in rec])
        delays = np.asarray([(float(r[2]) - float(r[1])) / 24 for r in rec])
        holding = np.asarray([tw.cfg.hold_day * (float(tw.leave.get(int(r[0]), tw.cfg.days * 24)) - float(r[1])) / 24 for r in rec])
    else:
        n_full = n_bms = vals = costs = over = under = delays = holding = np.array([])
    refused = len(tw.refused)
    arrivals = max(1, len(tw.arr_t) + refused)
    n_chamber = max(tw.cfg.chambers.values())
    full_total = int(n_full.sum()) if len(n_full) else 0
    return dict(
        dataset=ds, calibration_n=ncal, method=method, policy=policy,
        split_repeat=split_rep, sim_rep=sim_rep, n_test_groups=int(tw.P["soh"].size),
        net_per_day=float(total["net_per_day"]), over_rate=float(np.mean(over)) if len(over) else np.nan,
        under_rate=float(np.mean(under)) if len(under) else np.nan,
        full_inspection_rate=float(np.mean(n_full > 0)) if len(n_full) else 0.0,
        full_tests_per_day=full_total / days, bms_inspection_rate=float(np.mean(n_bms > 0)) if len(n_bms) else 0.0,
        average_decision_days=float(np.mean(delays)) if len(delays) else np.nan,
        mean_chamber_queue_hours=float(np.mean(tw.chamber_waits)) if tw.chamber_waits else 0.0,
        p95_chamber_queue_hours=float(np.quantile(tw.chamber_waits, .95)) if tw.chamber_waits else 0.0,
        chamber_utilization_lower_bound=min(1.0, full_total * tw.cfg.t_full / (days * 5 * 9 * n_chamber)),
        outsourced_share=refused / arrivals,
        refused=refused, direct_test_cost_per_day=float(costs.sum() / days) if len(costs) else 0.0,
        realized_value_per_day=float(vals.sum() / days) if len(vals) else 0.0,
        holding_cost_per_day=float(holding.sum() / days) if len(holding) else 0.0,
        chamber_wait_samples=len(tw.chamber_waits),
        existing_summary_net=float(total["net_per_day"]),
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--datasets", nargs="*", default=DATASETS)
    parser.add_argument("--calibration-sizes", nargs="*", type=int, default=[10, 20, 40, 60])
    parser.add_argument("--reps", type=int, default=30, help="common-random-number M9 replications at fixed calibration split 0")
    parser.add_argument("--days", type=int, default=365)
    parser.add_argument("--pool-size", type=int, default=600)
    parser.add_argument("--posterior-samples", type=int, default=400)
    parser.add_argument("--voi-samples", type=int, default=128)
    parser.add_argument("--limit-combos", type=int, default=0, help="debug only; 0 runs all feasible combinations")
    args = parser.parse_args()
    details = pd.read_csv(PHASE1)
    handoff = pd.read_parquet(HANDOFF)
    features = pd.read_parquet(FEATURES, columns=["dataset", "group_id"])
    records = []
    combos = []
    for ds in args.datasets:
        gcount = features.loc[features.dataset.eq(ds), "group_id"].nunique()
        detail_sizes = set(details.loc[(details.evaluation == "leave_one_dataset_out")
                                       & (details.target_dataset == ds), "n_cal"].dropna().astype(int))
        handoff_sizes = set(handoff.loc[(handoff.dataset == ds) & (handoff.method == "new_target_group"),
                                       "calibration_sample_n"].dropna().astype(int))
        for ncal in args.calibration_sizes:
            if ncal not in detail_sizes or ncal not in handoff_sizes:
                continue
            combos.append((ds, ncal, gcount))
    if args.limit_combos:
        combos = combos[:args.limit_combos]
    for ds, ncal, gcount in combos:
        for label, method in PRED_METHODS.items():
            for rep in range(args.reps):
                rows = run_one(ds, ncal, label, method, 0, rep,
                               args.days, args.pool_size, args.posterior_samples, args.voi_samples)
                records.extend(rows)
            print(f"completed dataset={ds} cal={ncal} method={label} test_groups={max(10, math.ceil(.25*gcount))} reps={args.reps}", flush=True)
            pd.DataFrame(records).to_csv(OUT / "p4_paired_comparison.csv", index=False)
    if not records:
        raise SystemExit("No feasible combinations with the requested data/files")
    raw = pd.DataFrame(records)
    raw.to_csv(OUT / "p4_paired_comparison.csv", index=False)
    summary_rows = []
    metrics = ["net_per_day", "p0_net_diff", "over_rate", "under_rate", "full_inspection_rate",
               "bms_inspection_rate", "average_decision_days", "mean_chamber_queue_hours",
               "p95_chamber_queue_hours", "chamber_utilization_lower_bound", "outsourced_share",
               "direct_test_cost_per_day", "realized_value_per_day", "holding_cost_per_day",
               "prediction_coverage", "interval_width", "straddle_085", "q50_overgrade", "q50_undergrade", "q50_mae"]
    for keys, frame in raw.groupby(["dataset", "calibration_n", "method", "policy"], dropna=False):
        row = dict(zip(["dataset", "calibration_n", "method", "policy"], keys),
                   n_sim=int(frame.sim_rep.nunique()), n_test_groups=int(frame.n_test_groups.iloc[0]))
        for col in metrics:
            mean, lo, hi = mean_ci(frame[col])
            row[f"{col}_mean"], row[f"{col}_ci95_lo"], row[f"{col}_ci95_hi"] = mean, lo, hi
        summary_rows.append(row)
    pd.DataFrame(summary_rows).to_csv(OUT / "p4_impact_summary.csv", index=False)
    _write_prediction_split_metrics(handoff, details, features, args.datasets)
    _write_cold_start_review(details, features)


def _write_cold_start_review(details, features):
    rows = []
    for ds in DATASETS:
        g = int(features.loc[features.dataset.eq(ds), "group_id"].nunique())
        possible = sorted(set(details.loc[(details.evaluation == "leave_one_dataset_out")
                                          & (details.target_dataset == ds), "n_cal"].dropna().astype(int)))
        for n in (10, 20, 40, 60):
            rows.append(dict(dataset=ds, physical_groups=g, calibration_n=n,
                             target_recalibration_feasible=n in possible,
                             direct_inspection_cost_usd=n * 26.10,
                             required_chamber_hours=n * 8.0,
                             one_chamber_days_at_9h=n * 8.0 / 9.0,
                             two_chamber_equivalent_days=n * 8.0 / 18.0,
                             direct_cost_includes_queue=False,
                             dynamic_completion_gated_recalibration="not implemented"))
    pd.DataFrame(rows).to_csv(OUT / "cold_start_acquisition_costs.csv", index=False)
    cold = """# Cold-start calibration review

## Existing 40-unit rule (R-607)

The original `scripts/exp4_twin.py::stage_cold()` compares `rule` (n=40, 20, 60), `naive`, and an idealized `oracle`. `Twin.flow()` increments `cold_seen` at arrival. For the first `n_cold` new-model arrivals, P4 forces a full inspection; the simulation charges $26.10 and runs the 8-hour chamber test including failure/retest and queue delay. This is not a completion-gated count: arrivals 1..40 are counted before their inspections complete. Once 40 arrivals have been counted, the code returns to the base OOF pool. It does not fit a new model or apply actual qhat recalibration. The `oracle` is an ideal forecast pool, not a recalibration trained on the measured 40.

## Direct acquisition burden from actual qhat options

`cold_start_acquisition_costs.csv` gives $26.10 × n and 8 chamber-hours × n. These are lower bounds on acquisition cost/time. Chamber queue and operating loss are not included in these arithmetic totals. Data feasibility follows the saved independent-group split details; LFP 35Ah has no n=60 condition, and NMC 21Ah has no n=40/60 condition. NMC 2.1Ah remains excluded because 67 IDs are only 12 physical cells.

## Experiment A vs B

Experiment A is the paired M9 evaluation of already available LODO/group/target-qhat predictions; it excludes the cost and delay of acquiring calibration labels. Experiment B, which would feed only completed calibration SOH into a time-varying model version and switch predictions after completion, is not implemented. The handoff contains test predictions and qhat outputs but not calibration group identities or the moment each inspection completed; reconstructing those identities is possible from the saved seed procedure, but an event-time model-update state machine and test-set transition are not part of the existing Twin. Therefore these results cannot establish that the 40-unit rule recovers its acquisition cost.
"""
    (OUT / "cold_start_recalibration_review.md").write_text(cold, encoding="utf-8")


def _write_prediction_split_metrics(handoff, details, features, datasets):
    rows = []
    methods = [("A_lodo", "legacy_row", 0), ("B_group", "independent_group", 0)]
    for ds in datasets:
        avail = sorted(set(details.loc[(details.evaluation == "leave_one_dataset_out")
                                       & details.target_dataset.eq(ds), "n_cal"].dropna().astype(int)))
        for n in [0, *avail]:
            candidates = methods if n == 0 else [("C_target", "new_target_group", n)]
            for label, name, size in candidates:
                split_ids = sorted(handoff.loc[(handoff.dataset == ds) & (handoff.evaluation == "leave_one_dataset_out")
                                               & handoff.method.eq(name) & handoff.calibration_sample_n.eq(size),
                                               "calibration_repeat"].dropna().astype(int).unique())
                for rep in split_ids:
                    f = handoff.loc[(handoff.dataset == ds) & (handoff.evaluation == "leave_one_dataset_out")
                                    & handoff.method.eq(name) & handoff.calibration_sample_n.eq(size)
                                    & handoff.calibration_repeat.eq(rep)].sort_values("physical_group_id")
                    if f.physical_group_id.duplicated().any():
                        f = f.drop_duplicates("physical_group_id")
                    covered = f.SOH.between(f.q05, f.q95, inclusive="both").to_numpy(float)
                    width = (f.q95 - f.q05).to_numpy(float)
                    straddle = ((f.q05 < .85) & (f.q95 > .85)).to_numpy(float)
                    over = ((f.q50 >= .85) & (f.SOH < .85)).to_numpy(float)
                    under = ((f.q50 < .85) & (f.SOH >= .85)).to_numpy(float)
                    row = dict(dataset=ds, method=label, calibration_n=n, split_repeat=rep,
                               test_groups=int(f.physical_group_id.nunique()), coverage90=float(covered.mean()),
                               mean_width=float(width.mean()), straddle_085=float(straddle.mean()),
                               q50_overgrade=float(over.mean()), q50_undergrade=float(under.mean()),
                               q50_mae=float(np.abs(f.q50 - f.SOH).mean()))
                    # Physical-group bootstrap on the fixed first split; repeated SOC rows are not units.
                    if rep == 0:
                        rng = np.random.default_rng(1800 + len(rows))
                        g = len(f)
                        for metric, values in [("coverage90", covered), ("mean_width", width),
                                               ("straddle_085", straddle), ("q50_overgrade", over),
                                               ("q50_undergrade", under)]:
                            draws = values[rng.integers(0, g, size=(2000, g))].mean(axis=1)
                            row[f"{metric}_group_ci95_lo"] = float(np.quantile(draws, .025))
                            row[f"{metric}_group_ci95_hi"] = float(np.quantile(draws, .975))
                    rows.append(row)
    pd.DataFrame(rows).to_csv(OUT / "p4_prediction_split_variation.csv", index=False)


if __name__ == "__main__":
    main()
