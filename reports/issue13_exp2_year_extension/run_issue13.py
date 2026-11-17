"""Run the approved Issue 13 M7 policy comparison without overwriting legacy CSVs."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "reports" / "issue13_exp2_year_extension"
YEARS = tuple(range(2027, 2034))
sys.path.insert(0, str(ROOT))

import scripts.exp2_run as exp2_run


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    os.chdir(ROOT)
    parser = argparse.ArgumentParser()
    parser.add_argument("--reps", type=int, default=30)
    parser.add_argument("--years", type=int, nargs="+", default=list(YEARS))
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--out-dir", type=Path, default=OUT,
                        help="Output directory; use a fresh directory to reproduce without overwriting")
    args = parser.parse_args()
    if args.reps < 30:
        raise SystemExit("Issue 13 requires at least 30 replications per year")
    if args.workers < 1:
        raise SystemExit("workers must be at least one")
    if any(year not in YEARS for year in args.years):
        raise SystemExit(f"Years must be in {YEARS[0]}..{YEARS[-1]}")
    out_root = args.out_dir if args.out_dir.is_absolute() else ROOT / args.out_dir

    capacity = pd.read_csv(ROOT / "reports" / "exp3_capacity_by_year.csv").set_index("year")
    run_root = ROOT / "reports" / "runs"
    exp2_run.mp.cpu_count = lambda: args.workers + 2
    metadata_root = out_root / "metadata"
    raw_root = out_root / "raw"
    metadata_root.mkdir(parents=True, exist_ok=True)
    raw_root.mkdir(parents=True, exist_ok=True)

    for year in args.years:
        before = set(run_root.glob(f"*issue13_exp2_{year}"))
        lam = float(capacity.loc[year, "shadow_k2"])
        target = raw_root / f"exp2_runs_{year}.csv"
        meta_dir = metadata_root / f"run_{year}"
        if target.exists() or meta_dir.exists():
            raise SystemExit(f"Refusing to overwrite existing Issue 13 output for {year}")
        df = exp2_run.run(
            ["P0", "P4"],
            args.reps,
            year,
            extra={"lambda_full": lam},
            streams=["MIXED5"],
            out=str(target.relative_to(ROOT)),
            tag=f"issue13_exp2_{year}",
        )
        if len(df) != args.reps * 2 or set(df.policy) != {"P0", "P4"}:
            raise RuntimeError(f"Unexpected output shape for {year}: {len(df)} rows")
        expected_reps = set(range(args.reps))
        for policy, group in df.groupby("policy"):
            if set(group.rep.astype(int)) != expected_reps:
                raise RuntimeError(f"Replication IDs are incomplete for {year} {policy}")
        if set(df.cfg_lambda_full.round(12)) != {round(lam, 12)}:
            raise RuntimeError(f"Wrong shadow price recorded for {year}")

        created = set(run_root.glob(f"*issue13_exp2_{year}")) - before
        if len(created) != 1:
            raise RuntimeError(f"Expected one run metadata directory for {year}; got {len(created)}")
        shutil.move(str(next(iter(created))), str(meta_dir))
        print(f"completed {year}: {len(df)} rows; lambda={lam:.12g}; sha256={sha256(target)}", flush=True)

    manifest = []
    for year in YEARS:
        target = raw_root / f"exp2_runs_{year}.csv"
        meta_dir = metadata_root / f"run_{year}"
        if not target.exists() or not (meta_dir / "run.json").exists():
            continue
        run_json = json.loads((meta_dir / "run.json").read_text(encoding="utf-8"))
        manifest.append({
            "year": year,
            "reps": run_json["reps"],
            "policies": run_json["policies"],
            "streams": run_json["streams"],
            "seed": 42,
            "lambda_full": run_json["extra"]["lambda_full"],
            "raw_csv": str(target.relative_to(ROOT)),
            "raw_sha256": sha256(target),
            "run_json": str((meta_dir / "run.json").relative_to(ROOT)),
            "run_json_sha256": sha256(meta_dir / "run.json"),
            "code_sha256": run_json["code_sha256"],
        })
    manifest_path = metadata_root / "run_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"manifest: {manifest_path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
