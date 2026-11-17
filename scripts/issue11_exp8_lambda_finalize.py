"""Validate and finalize the completed 200-point exp8 lambda correction."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import t

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "issue11_r2"
ACTUAL = OUT / "exp8_lambda_corrected_replications.csv"
OLD_PATH = ROOT / "reports" / "exp8_doe.csv"
DESIGN_PATH = ROOT / "reports" / "exp8_doe_design.csv"
PRICE_PATH = OUT / "exp8_lambda_current_prices.json"
COMPARISON = OUT / "exp8_lambda_corrected_comparison.csv"
SUMMARY = OUT / "exp8_lambda_corrected_summary.csv"
MANIFEST = OUT / "exp8_lambda_corrected_manifest.json"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    actual = pd.read_csv(ACTUAL)
    old = pd.read_csv(OLD_PATH)
    design = pd.read_csv(DESIGN_PATH)
    if len(actual) != 1000 or actual.duplicated(["point", "rep"]).any():
        raise AssertionError(f"Expected 1000 unique corrected rows; got {len(actual)}")
    if actual.point.nunique() != 200 or set(actual.rep.unique()) != set(range(5)):
        raise AssertionError("Corrected DOE points or replication IDs are incomplete")
    if len(design) != 200 or len(old) != 3000:
        raise AssertionError("Original exp8 source dimensions changed")
    for point, group in actual.groupby("point"):
        if set(group.rep) != set(range(5)):
            raise AssertionError(f"Point {point} is missing replication IDs")

    keys = ["point", "rep"]
    metrics = ["net", "net_no_end", "over_rate", "days_to_label", "unlabelled_end"]
    arms = {
        "corrected": actual[[*keys, *metrics]],
        "old_zero_lambda": old[old.config == "cur_P4R2"][[*keys, *metrics]],
        "cur_P0": old[old.config == "cur_P0"][[*keys, *metrics]],
        "des_P4R2": old[old.config == "des_P4R2"][[*keys, *metrics]],
    }
    merged = arms["corrected"].rename(columns={m: f"{m}_corrected" for m in metrics})
    for arm in ("old_zero_lambda", "cur_P0", "des_P4R2"):
        renamed = arms[arm].rename(columns={m: f"{m}_{arm}" for m in metrics})
        merged = merged.merge(renamed, on=keys, validate="one_to_one")
    if len(merged) != 1000:
        raise AssertionError(f"Unmatched DOE arms: {len(merged)} of 1000")
    merged.to_csv(COMPARISON, index=False)

    relations = (
        ("corrected_current_vs_old_current", "corrected", "old_zero_lambda"),
        ("corrected_current_vs_cur_P0", "corrected", "cur_P0"),
        ("des_P4R2_vs_corrected_current", "des_P4R2", "corrected"),
        ("old_current_vs_cur_P0", "old_zero_lambda", "cur_P0"),
        ("des_P4R2_vs_cur_P0_original", "des_P4R2", "cur_P0"),
    )
    summary = []
    for metric in metrics:
        for label, left, right in relations:
            d = merged[f"{metric}_{left}"] - merged[f"{metric}_{right}"]
            by_point = d.groupby(merged.point).mean()
            half = float(t.ppf(0.975, len(by_point) - 1) * by_point.std(ddof=1) / np.sqrt(len(by_point)))
            summary.append(dict(comparison=label, metric=metric, pairs=len(d), points=len(by_point),
                                mean=float(d.mean()), ci95_low=float(by_point.mean() - half),
                                ci95_high=float(by_point.mean() + half), median=float(d.median()),
                                min=float(d.min()), max=float(d.max()),
                                positive=int((d > 0).sum()), nonpositive=int((d <= 0).sum())))
    summary_df = pd.DataFrame(summary)
    summary_df.to_csv(SUMMARY, index=False)
    chunk_dir = OUT / "exp8_lambda_corrected_chunks"
    chunks = sorted(chunk_dir.glob("points_*.csv"))
    if len(chunks) != 20:
        raise AssertionError(f"Expected 20 checkpoint CSVs, found {len(chunks)}")
    chunk_rows = sum(len(pd.read_csv(p)) for p in chunks)
    if chunk_rows != 1000:
        raise AssertionError(f"Checkpoint row total is {chunk_rows}, expected 1000")
    manifest = {
        "git_hash": "60e5779895f5a79d192625cff17a7bbcbffaf659",
        "source_design_sha256": sha(DESIGN_PATH), "source_results_sha256": sha(OLD_PATH),
        "price_table_sha256": sha(PRICE_PATH), "corrected_replications_sha256": sha(ACTUAL),
        "points": 200, "replications_per_point": 5, "rows": len(actual), "seed": 81,
        "pool_seed": "300 + point", "pool_n": 2000, "policy": "P4+R2 current equipment",
        "lambda_source": "exp5 current duals for ko=0,2; N=50 SAA seed=year for ko=1; ex-ante only",
        "checkpoint_size_points": 10, "checkpoint_files": len(chunks),
        "checkpoint_sha256": {p.name: sha(p) for p in chunks},
        "final_outputs_sha256": {p.name: sha(p) for p in (ACTUAL, COMPARISON, SUMMARY)},
        "ci_method": "two-sided t interval on 200 DOE point mean paired differences (df=199)",
    }
    MANIFEST.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(summary_df.to_string(index=False))
    print(f"Validated {len(actual)} rows, {len(chunks)} chunks, {chunk_rows} checkpoint rows")


if __name__ == "__main__":
    main()
