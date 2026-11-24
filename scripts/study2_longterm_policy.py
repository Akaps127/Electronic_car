"""Seven-year M9 follow-up for observed Study 2 policy cases.

Runs the two preselected cases where target recalibration produced the largest
negative and positive one-year paired changes. Existing predictors and P4/P0
logic are consumed without modifying the production modules.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import subprocess
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import t

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
PHASE4 = ROOT / "reports/research_reliability/phase4_p4_impact"
HANDOFF = ROOT / "reports/research_reliability/phase123_validation/phase123_p4_handoff_predictions.parquet"
FEATURES = ROOT / "data/derived/features.parquet"
DETAILS = ROOT / "reports/research_reliability/phase1_closeout/recalibration_split_details.csv"
OUT = ROOT / "reports/study2_ai_reliability_policy_selection"
YEARS = list(range(2027, 2034))
CASES = [("LMO_10Ah", 20), ("LMO_26Ah", 10)]
METHODS = {"A_lodo": ("legacy_row", 0), "B_recalibrated": ("new_target_group", None)}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def ci(values: pd.Series) -> tuple[float, float, float]:
    x = values.to_numpy(dtype=float)
    mean = float(np.mean(x))
    half = float(t.ppf(.975, len(x) - 1) * np.std(x, ddof=1) / math.sqrt(len(x))) if len(x) > 1 else float("nan")
    return mean, mean - half, mean + half


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--reps", type=int, default=30)
    parser.add_argument("--phase", choices=["pilot", "final"], default="final")
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)

    from battery_triage.m3_inflow.inflow import regional_daily_rate
    from battery_triage.m4_voi.voi import Economics
    from battery_triage.m9_twin.pool import build_pool
    from battery_triage.m9_twin.twin import Twin, TwinConfig, summarize
    from reports.research_reliability.phase4_p4_impact.paired_adapter import extract_paired_inputs, to_m9_pool_frame
    from scripts.exp4_twin import base_cfg, day_of, rate_periods

    handoff = pd.read_parquet(HANDOFF)
    features = pd.read_parquet(FEATURES, columns=["dataset", "group_id"])
    details = pd.read_csv(DETAILS)
    groups = {
        ds: sorted(ds + ":" + str(g) for g in features.loc[features.dataset.eq(ds), "group_id"].unique())
        for ds, _ in CASES
    }
    days = (date(2034, 1, 1) - date(2027, 1, 1)).days
    records: list[dict] = []
    yearly: list[dict] = []
    pool_cache: dict[tuple[str, str, int], dict] = {}

    for ds, ncal in CASES:
        available = set(details.loc[
            details.evaluation.eq("leave_one_dataset_out") & details.target_dataset.eq(ds), "n_cal"
        ].dropna().astype(int))
        if ncal not in available:
            raise ValueError(f"Calibration size {ncal} is not feasible for {ds}")
        split_repeat = 0  # Match the existing one-year M9 Study 2 experiment.
        ds_index = ["LFP_35Ah", "LMO_10Ah", "LMO_25Ah", "LMO_26Ah", "NMC_21Ah"].index(ds)

        for method_label, (method, n) in METHODS.items():
            use_n = ncal if n is None else n
            policy_frame, truth = extract_paired_inputs(handoff, ds, use_n, split_repeat, method, groups[ds])
            pool_seed = 42000 + ds_index * 100 + split_repeat
            pool_key = (ds, method_label, use_n)
            if pool_key not in pool_cache:
                pool_cache[pool_key] = build_pool(
                    to_m9_pool_frame(policy_frame, truth), datasets=[ds], n=600,
                    seed=pool_seed, eco=Economics(), K=400, n_outer=128,
                    crn_seed=pool_seed + 9000,
                )
            pool = pool_cache[pool_key]
            base = base_cfg("P4")
            base.update(
                start="2027-01-01", days=days, rate_periods=rate_periods(),
                chambers={0: 2},
            )
            for policy in ("P4", "P0"):
                cfg = dict(base, policy=policy)
                for rep in range(args.reps):
                    tw = Twin(TwinConfig(**cfg), pool, seed=42, rep=rep).run()
                    total, years = summarize(tw)
                    records.append({
                        "dataset": ds, "calibration_n": use_n if method_label == "B_recalibrated" else 0,
                        "method": method_label, "policy": policy, "split_repeat": split_repeat,
                        "rep": rep, "net_per_day": total["net_per_day"],
                        "over_rate": total["over_rate"], "under_rate": total["under_rate"],
                        "days_to_label": total["days_to_label"], "storage_max": total["storage_max"],
                        "refused": total["refused"], "arrivals": total["arrivals"],
                        "full_share": total["full_share"], "bms_share": total["bms_share"],
                        "pool_size": len(pool["soh"]),
                    })
                    for row in years:
                        yearly.append({
                            "dataset": ds, "calibration_n": use_n if method_label == "B_recalibrated" else 0,
                            "method": method_label, "policy": policy, "split_repeat": split_repeat,
                            "rep": rep, **row,
                        })
            print(f"finished {ds} n={use_n} {method_label}: {args.reps} paired seeds", flush=True)

    rep_df = pd.DataFrame(records)
    year_df = pd.DataFrame(yearly)
    prefix = "pilot" if args.phase == "pilot" else "final"
    rep_path = OUT / f"{prefix}_longterm_replicates.csv"
    year_path = OUT / f"{prefix}_longterm_yearly.csv"
    rep_df.to_csv(rep_path, index=False, encoding="utf-8-sig")
    year_df.to_csv(year_path, index=False, encoding="utf-8-sig")

    comparisons = []
    for ds, ncal in CASES:
        for left, right, label in [
            ("B_recalibrated", "A_lodo", "B_minus_A_P4"),
            ("B_recalibrated", "A_lodo", "B_minus_A_P0"),
            ("B_recalibrated", "B_recalibrated", "P4_minus_P0_B"),
            ("A_lodo", "A_lodo", "P4_minus_P0_A"),
        ]:
            policy_left, policy_right = ("P4", "P4") if "minus_A_P4" in label else ("P0", "P0") if "minus_A_P0" in label else ("P4", "P0")
            a = rep_df.loc[(rep_df.dataset.eq(ds)) & (rep_df.method.eq(left)) & (rep_df.policy.eq(policy_left))].set_index("rep")
            b = rep_df.loc[(rep_df.dataset.eq(ds)) & (rep_df.method.eq(right)) & (rep_df.policy.eq(policy_right))].set_index("rep")
            delta = a.net_per_day - b.net_per_day
            mean, lo, hi = ci(delta)
            comparisons.append({"dataset": ds, "calibration_n": ncal, "comparison": label,
                                "n_reps": len(delta), "difference_usd_day": mean, "ci95_lo": lo, "ci95_hi": hi})
    comp_path = OUT / f"{prefix}_longterm_paired_differences.csv"
    pd.DataFrame(comparisons).to_csv(comp_path, index=False, encoding="utf-8-sig")

    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, check=True, capture_output=True, text=True).stdout.strip()
    manifest = {
        "phase": args.phase, "reps": args.reps, "seed": "Twin(seed=42, rep=0..reps-1); common arrivals and pool sampling across P4/P0",
        "calibration_split_repeat": 0, "conditions": [{"dataset": ds, "n_cal": n} for ds, n in CASES],
        "policies": {"P4": "existing P4 unchanged", "P0": "existing P0 comparator unchanged"},
        "horizon": {"start": "2027-01-01", "end_exclusive": "2034-01-01", "days": days,
                    "rate_periods": "existing scripts.exp4_twin.rate_periods()", "chambers": {"day_0": 2},
                    "base_parameters": "scripts.exp4_twin.base_cfg('P4')"},
        "pool": {"size": 600, "posterior_samples": 400, "voi_samples": 128,
                 "seed": "42000 + dataset index*100 + calibration split repeat", "crn_seed": "pool seed + 9000"},
        "code_commit_at_run": commit,
        "source_sha256": {p.relative_to(ROOT).as_posix(): sha256(p) for p in [
            Path(__file__), PHASE4 / "run_metadata.json", PHASE4 / "p4_paired_comparison.csv",
            HANDOFF, DETAILS,
        ]},
        "outputs": [rep_path.relative_to(ROOT).as_posix(), year_path.relative_to(ROOT).as_posix(), comp_path.relative_to(ROOT).as_posix()],
        "limitations": ["calibration split uncertainty excluded (repeat 0 fixed)",
                        "calibration acquisition is preloaded; completion-gated activation and acquisition queue/cost are not modeled",
                        "virtual stream resamples 13-25 held-out PulseBat physical groups, not field packs"],
    }
    (OUT / f"{prefix}_longterm_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"wrote {rep_path}, {year_path}, {comp_path}")


if __name__ == "__main__":
    main()
