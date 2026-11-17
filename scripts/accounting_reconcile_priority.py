"""Replay priority NetTwin comparisons with event-time accounting.

Outputs are isolated under reports/accounting_reconciliation/ and existing
experiment files are read-only inputs.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import multiprocessing as mp
import os
import sys
from pathlib import Path

import pandas as pd
from scipy.stats import t

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "accounting_reconciliation"
sys.path.insert(0, str(ROOT / "scripts"))


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def ci(values):
    x = pd.Series(values, dtype=float).dropna()
    m = float(x.mean())
    half = float(t.ppf(.975, len(x) - 1) * x.std(ddof=1) / len(x) ** .5) if len(x) > 1 else float("nan")
    return m, m - half, m + half


def replay_exp7(workers: int):
    import exp7_network_twin as exp7

    jobs = [(name, "base", "", rep)
            for name in ("cur_P0", "cur_P4R2") for rep in range(30)]
    rows, yearly = [], []
    with mp.get_context("spawn").Pool(workers) as pool:
        for n, result in enumerate(pool.imap_unordered(exp7.task, jobs, chunksize=1), 1):
            rows.append(result[0])
            yearly.extend(result[1])
            if n % 10 == 0 or n == len(jobs):
                print(f"Experiment 7 replay {n}/{len(jobs)}", flush=True)
    current = pd.DataFrame(rows).sort_values(["config", "rep"])
    annual = pd.DataFrame(yearly).sort_values(["config", "rep", "year"])
    current.to_csv(OUT / "exp7_corrected_replay.csv", index=False)
    annual.to_csv(OUT / "exp7_corrected_replay_yearly.csv", index=False)
    return current


def replay_issue6_p0(workers: int):
    import exp9_storage_capacity as exp6

    jobs = [("S1_current", "P0_R1", rep, False) for rep in range(30)]
    rows, annual, center = [], [], []
    with mp.get_context("spawn").Pool(workers) as pool:
        for n, result in enumerate(pool.imap_unordered(exp6._run_one, jobs, chunksize=1), 1):
            rows.append(result[0])
            annual.extend(result[1])
            center.extend(result[2])
            if n % 10 == 0 or n == len(jobs):
                print(f"Issue 6 replay {n}/{len(jobs)}", flush=True)
    current = pd.DataFrame(rows).sort_values("rep")
    current.to_csv(OUT / "issue06_s1_p0_corrected_replay.csv", index=False)
    pd.DataFrame(annual).to_csv(OUT / "issue06_s1_p0_corrected_replay_yearly.csv", index=False)
    pd.DataFrame(center).to_csv(OUT / "issue06_s1_p0_corrected_replay_centers.csv", index=False)
    return current


def main():
    os.chdir(ROOT)
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--skip-exp7", action="store_true")
    ap.add_argument("--skip-issue06", action="store_true")
    ap.add_argument("--probe", action="store_true", help="Run one P0 experiment-7 replication to verify worker setup")
    args = ap.parse_args()
    if args.workers < 1:
        raise SystemExit("workers must be at least one")
    if args.probe:
        from exp7_network_twin import task
        with mp.get_context("spawn").Pool(args.workers) as pool:
            print(pool.map(task, [("cur_P0", "base", "", 0)]), flush=True)
        return
    OUT.mkdir(parents=True, exist_ok=True)
    targets = [OUT / "exp7_corrected_replay.csv", OUT / "exp7_corrected_replay_yearly.csv",
               OUT / "issue06_s1_p0_corrected_replay.csv",
               OUT / "issue06_s1_p0_corrected_replay_yearly.csv",
               OUT / "issue06_s1_p0_corrected_replay_centers.csv"]
    if any(p.exists() for p in targets):
        raise SystemExit("Refusing to overwrite accounting reconciliation output")

    if not args.skip_exp7:
        print("Replaying Experiment 7 current-equipment P0/R1 and P4/R2, 30 paired runs", flush=True)
        replay_exp7(args.workers)
    if not args.skip_issue06:
        print("Replaying Issue 6 S1 P0/R1, 30 runs", flush=True)
        replay_issue6_p0(args.workers)

    manifest = {
        "git_head": os.popen("git rev-parse HEAD").read().strip(),
        "git_branch": os.popen("git branch --show-current").read().strip(),
        "purpose": "Targeted event-time accounting replay for Experiment 7 and Issue 6 S1",
        "seed": 71,
        "reps": 30,
        "workers": args.workers,
        "accounting_code_sha256": sha(ROOT / "src/battery_triage/m9_twin/network_twin.py"),
        "inputs": {},
        "outputs": {},
        "existing_files_modified": False,
    }
    for rel in ("data/derived/twin_pools/net_base.npz", "reports/exp5_centers.csv",
                "reports/exp5_plan.csv", "reports/issue06_storage/replications.csv",
                "reports/exp7_main.csv", "reports/issue08_p4_cost_lambda/issue08d_accounting/before_after_replications.csv"):
        path = ROOT / rel
        manifest["inputs"][rel] = sha(path) if path.exists() else None
    for path in OUT.glob("*.csv"):
        manifest["outputs"][path.name] = sha(path)
    (OUT / "priority_replay_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Saved replay outputs under {OUT}", flush=True)


if __name__ == "__main__":
    main()
