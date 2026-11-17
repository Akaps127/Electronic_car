"""Rerun only exp8's current P4+R2 arm with ex-ante current-network duals.

The original DOE artifacts are immutable. Rebuilt point pools live under
reports/issue11_r2/exp8_corrected_pools. A smoke replay established exact
reproduction of the point-0 original arms before this larger run.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import multiprocessing as mp
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import t

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "issue11_r2"
POOL_DIR = OUT / "exp8_corrected_pools"
DESIGN_PATH = ROOT / "reports" / "exp8_doe_design.csv"
OLD_PATH = ROOT / "reports" / "exp8_doe.csv"
START, DAYS, REPS, SEED = "2030-01-01", (dt.date(2032, 1, 1) - dt.date(2030, 1, 1)).days, 5, 81
BMS = ("low", "mid", "high")
_POOLS = {}
_LAM = {}
PRICE_PATH = OUT / "exp8_lambda_current_prices.json"


def _price(ko: int):
    if ko not in _LAM:
        if not PRICE_PATH.exists():
            raise FileNotFoundError(f"Precomputed ex-ante prices not prepared: {PRICE_PATH}")
        raw = json.loads(PRICE_PATH.read_text(encoding="utf-8"))
        _LAM.update({int(k): {int(y): {c: tuple(v) for c, v in cs.items()}
                              for y, cs in years.items()} for k, years in raw.items()})
    return _LAM[ko]


def _prepare_prices():
    """Prepare each distinct price vector once, outside the simulation workers."""
    if PRICE_PATH.exists():
        return
    import numpy as np
    from exp5_network_design import classes
    from battery_triage.m10_network import saa
    centers = pd.read_csv(ROOT / "reports" / "exp5_centers.csv")
    out = {}
    for ko, case in ((0, "base"), (2, "base_other2")):
        out[ko] = {}
        for year in (2030, 2031):
            rows = centers[(centers.case == case) & (centers.year == year)]
            if rows.empty:
                raise ValueError(f"Missing exp5 current duals for {case}, {year}")
            out[ko][year] = {r.center: [float(r.lam_F_current), float(r.lam_M_current)]
                             for r in rows.itertuples()}
    out[1] = {}
    for year in (2030, 2031):
        inst = saa.make_instance(year, classes(), N=50, seed=year,
                                 case="base", keco_other_F=1)
        result = saa.evaluate(inst, np.zeros((len(inst.centers), 3)),
                              saa.nearest_assignment(inst))
        out[1][year] = {center: [float(result["lam"][j, 0]), float(result["lam"][j, 1])]
                        for j, center in enumerate(inst.centers)}
    PRICE_PATH.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"Prepared ex-ante prices once: {PRICE_PATH}", flush=True)


def _task(args):
    from battery_triage.m9_twin.pool import load_pool
    from battery_triage.m9_twin.network_twin import NetConfig, NetTwin, summarize
    from battery_triage.m10_network import network as net
    r, rep = args
    point, ko = int(r["point"]), int(r["keco_other"])
    if point not in _POOLS:
        _POOLS[point] = load_pool(str(POOL_DIR / f"ndoe_{point}.npz"))
    prices = _price(ko)
    cur_eq = {2030: {c: (ko, 0, 0) for c in ("KECO_HS", "KECO_JE", "KECO_DS")}}
    cfg = NetConfig(policy="P4", routing="R2", case="base", start=START, days=DAYS,
                    bms_case=BMS[int(r["bms_case"])], volume=float(r["vol_mult"]),
                    p_fail=float(r["p_fail"]), hold_day=5.5 * float(r["hold_mult"]),
                    direct=float(r["direct"]), transport_mult=float(r["transport_krw"]) / 95.0,
                    module_test_h=float(r["module_h"]), equip=cur_eq, lam=prices)
    total, _ = summarize(NetTwin(cfg, _POOLS[point], seed=SEED, rep=rep).run())
    return dict(point=point, config="cur_P4R2_lambda_corrected", rep=rep, seed=SEED,
                net=total["net_terminal_per_day"], net_no_end=total["net_per_day"], equip_per_day=0.0,
                over_rate=total["over_rate"], days_to_label=total["days_to_label"],
                arrivals=total["arrivals"], unlabelled_end=total["unlabelled_end"],
                lambda_source="ex-ante N=50 SAA current-equipment duals; case=base, seed=year",
                lambda_by_year=json.dumps(prices, sort_keys=True),
                git_hash="60e5779895f5a79d192625cff17a7bbcbffaf659")


def _build(args):
    from battery_triage.m4_voi.voi import Economics
    from battery_triage.m9_twin.pool import build_pool, save_pool
    point, miscal, v_ru_mult, penalty_mult = args
    path = POOL_DIR / f"ndoe_{point}.npz"
    if path.exists():
        return point
    oof = pd.read_parquet(ROOT / "data" / "derived" / "m2_oof_predictions.parquet")
    eco = Economics(v_ru=19.4 / 2 * v_ru_mult, penalty_mult=penalty_mult)
    pool = build_pool(oof, n=2000, seed=300 + point, p_bms=0.5,
                      miscal=miscal, eco=eco, K=400)
    save_pool(pool, str(path))
    return point


def run(workers=8):
    OUT.mkdir(parents=True, exist_ok=True)
    POOL_DIR.mkdir(parents=True, exist_ok=True)
    outputs = [OUT / "exp8_lambda_corrected_replications.csv",
               OUT / "exp8_lambda_corrected_comparison.csv",
               OUT / "exp8_lambda_corrected_summary.csv"]
    chunk_dir = OUT / "exp8_lambda_corrected_chunks"
    chunk_dir.mkdir(parents=True, exist_ok=True)
    if any(p.exists() for p in outputs):
        raise FileExistsError("Refusing to overwrite exp8 corrected lambda outputs")
    design = pd.read_csv(DESIGN_PATH)
    old = pd.read_csv(OLD_PATH)
    if len(design) != 200 or len(old) != 3000:
        raise ValueError(f"Unexpected exp8 source dimensions: design={len(design)}, results={len(old)}")
    _prepare_prices()
    with mp.Pool(workers) as pool:
        pool.map(_build, [(int(r.point), float(r.miscal), float(r.v_ru_mult), float(r.penalty_mult))
                          for r in design.itertuples()])
    rows = []
    design_records = design.to_dict("records")
    for first in range(0, len(design_records), 10):
        last = min(first + 9, len(design_records))
        chunk_path = chunk_dir / f"points_{first:03d}_{last:03d}.csv"
        if chunk_path.exists():
            rows.extend(pd.read_csv(chunk_path).to_dict("records"))
            print(f"Reused completed points {first}-{last}", flush=True)
            continue
        jobs = [(design_records[p], rep) for p in range(first, last + 1) for rep in range(REPS)]
        chunk = []
        with mp.Pool(workers) as pool:
            for i, row in enumerate(pool.imap_unordered(_task, jobs, chunksize=2), 1):
                chunk.append(row)
                if i % 10 == 0 or i == len(jobs):
                    print(f"Completed points {first}-{last}: {i}/{len(jobs)}", flush=True)
        chunk_df = pd.DataFrame(chunk).sort_values(["point", "rep"])
        if len(chunk_df) != len(jobs):
            raise AssertionError(f"Incomplete DOE chunk {first}-{last}: {len(chunk_df)} of {len(jobs)}")
        chunk_df.to_csv(chunk_path, index=False)
        rows.extend(chunk_df.to_dict("records"))
    actual = pd.DataFrame(rows).sort_values(["point", "rep"])
    if len(actual) != 1000 or actual.duplicated(["point", "rep"]).any():
        raise AssertionError(f"Expected 1000 unique corrected DOE rows, got {len(actual)}")
    actual.to_csv(outputs[0], index=False)
    baseline = old[old.config == "cur_P0"][["point", "rep", "net", "net_no_end", "over_rate", "days_to_label", "unlabelled_end"]]
    old_current = old[old.config == "cur_P4R2"][["point", "rep", "net", "net_no_end", "over_rate", "days_to_label", "unlabelled_end"]]
    design_arm = old[old.config == "des_P4R2"][["point", "rep", "net", "net_no_end", "over_rate", "days_to_label", "unlabelled_end"]]
    merged = actual.merge(old_current, on=["point", "rep"], suffixes=("_corrected", "_old_zero_lambda"))
    merged = merged.merge(baseline, on=["point", "rep"], suffixes=("", "_baseline"))
    merged = merged.merge(design_arm, on=["point", "rep"], suffixes=("", "_design"))
    merged.to_csv(outputs[1], index=False)
    summary = []
    for metric in ("net", "net_no_end", "over_rate", "days_to_label", "unlabelled_end"):
        comparisons = (
            ("corrected_current_vs_old_current", f"{metric}_corrected", f"{metric}_old_zero_lambda"),
            ("corrected_current_vs_cur_P0", f"{metric}_corrected", metric),
            ("des_P4R2_vs_corrected_current", f"{metric}_design", f"{metric}_corrected"),
            ("old_current_vs_cur_P0", f"{metric}_old_zero_lambda", metric),
            ("des_P4R2_vs_cur_P0_original", f"{metric}_design", metric),
        )
        for label, left, right in comparisons:
            d = merged[left] - merged[right]
            by_point = d.groupby(merged.point).mean()
            half = float(t.ppf(.975, len(by_point) - 1) * by_point.std(ddof=1) / np.sqrt(len(by_point)))
            summary.append(dict(comparison=label, metric=metric, pairs=len(d), points=len(by_point),
                                mean=float(d.mean()), ci95_low=float(by_point.mean() - half),
                                ci95_high=float(by_point.mean() + half), median=float(d.median()),
                                min=float(d.min()), max=float(d.max()),
                                positive=int((d > 0).sum()), nonpositive=int((d <= 0).sum())))
    pd.DataFrame(summary).to_csv(outputs[2], index=False)
    manifest = {
        "git_hash": "60e5779895f5a79d192625cff17a7bbcbffaf659",
        "source_design_sha256": hashlib.sha256(DESIGN_PATH.read_bytes()).hexdigest(),
        "source_results_sha256": hashlib.sha256(OLD_PATH.read_bytes()).hexdigest(),
        "replications": len(actual), "points": int(actual.point.nunique()), "seed": SEED,
        "reps_per_point": REPS, "pool_rng_seed": "300 + point", "pool_n": 2000,
        "workers": workers, "checkpoint_size_points": 10, "policy": "P4+R2",
        "scope": "only corrected current-equipment DOE arm",
        "shadow_price": "ex-ante N=50 SAA current equipment duals; no future observed outcomes",
        "price_table_sha256": hashlib.sha256(PRICE_PATH.read_bytes()).hexdigest(),
        "outputs_sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in outputs},
        "chunk_sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                          for p in sorted(chunk_dir.glob("points_*.csv"))},
    }
    (OUT / "exp8_lambda_corrected_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(pd.DataFrame(summary).to_string(index=False))


if __name__ == "__main__":
    run()
