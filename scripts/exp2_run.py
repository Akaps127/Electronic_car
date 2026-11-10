"""Experiment 2: policy comparison in 2030 (Seoul metro public stream), common random numbers.

Run: uv run python scripts/exp2_run.py [--reps 30] [--year 2030]
Out: reports/exp2_runs.csv (one row per stream x policy x rep), reports/runs/<stamp>_exp2/run.json
"""
import argparse
import datetime as dt
import hashlib
import json
import multiprocessing as mp
from pathlib import Path

import pandas as pd
import yaml

STREAMS = {"MIXED5": ["LMO_10Ah", "NMC_21Ah", "LFP_35Ah", "LMO_25Ah", "LMO_26Ah"],
           "NMC_21Ah": ["NMC_21Ah"], "LFP_35Ah": ["LFP_35Ah"], "LMO_10Ah": ["LMO_10Ah"],
           "LMO_25Ah": ["LMO_25Ah"], "LMO_26Ah": ["LMO_26Ah"]}
_F = {}


def _init():
    from battery_triage.m3_inflow.inflow import PackFactory
    oof = pd.read_parquet("data/derived/m2_oof_predictions.parquet")
    for k, ds in STREAMS.items():
        _F[k] = PackFactory(oof, ds)


def _task(args):
    from battery_triage.m7_simulation.sim import SimConfig, Center, summarize_run
    stream, policy, rep, year, extra = args
    cfg = SimConfig(policy=policy, year=year, **extra)
    s = summarize_run(Center(cfg, _F[stream], seed=42, rep=rep).run())
    s.update(stream=stream, year=year, **{f"cfg_{k}": v for k, v in extra.items()})
    return s


def run(policies, reps, year, extra=None, streams=None, out="reports/exp2_runs.csv", tag="exp2"):
    extra = extra or {}
    streams = streams or list(STREAMS)
    tasks = [(st, p, r, year, extra) for st in streams for p in policies for r in range(reps)]
    with mp.Pool(max(1, mp.cpu_count() - 2), initializer=_init) as pool:
        rows = pool.map(_task, tasks, chunksize=1)
    df = pd.DataFrame(rows)
    df.to_csv(out, index=False)
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M")
    run_dir = Path(f"reports/runs/{stamp}_{tag}"); run_dir.mkdir(parents=True, exist_ok=True)
    code = b"".join(Path(p).read_bytes() for p in ["src/battery_triage/m7_simulation/sim.py",
                                                    "src/battery_triage/m4_voi/voi.py", __file__])
    json.dump({"policies": policies, "reps": reps, "year": year, "extra": extra, "streams": streams,
               "config": yaml.safe_load(open("configs/base.yaml", encoding="utf-8")),
               "code_sha256": hashlib.sha256(code).hexdigest()}, open(run_dir / "run.json", "w", encoding="utf-8"),
              ensure_ascii=False, indent=1, default=str)
    df.to_csv(run_dir / "runs.csv", index=False)
    return df


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--reps", type=int, default=30)
    ap.add_argument("--year", type=int, default=2030)
    a = ap.parse_args()
    cap = pd.read_csv("reports/exp3_capacity_by_year.csv").set_index("year")
    lam = float(cap.loc[a.year, "shadow_k2"]) if a.year in cap.index else 0.0      # M6 dual (R-302)
    df = run(["UB", "P0", "P1", "P2", "P3", "P4"], a.reps, a.year, extra={"lambda_full": lam},
             out=f"reports/exp2_runs_{a.year}.csv", tag=f"exp2_{a.year}")
    print(df.groupby(["stream", "policy"])[["throughput", "unfinished_share", "wait_mean_days", "full_ratio",
                                              "over_rate", "under_rate", "net_per_pack", "net_per_day"]].mean().round(3))
