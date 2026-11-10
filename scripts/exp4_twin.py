"""Experiment 4: digital twin of the Seoul-metro center, 2027-2033, with V&V and a large designed experiment.

Stages (run in order, each writes reports/exp4_<stage>*.csv; progress in logs/exp4_progress.log):
  pools  : precompute pack pools (base, Korean, error variants, new-model LODO)          (M9 pool)
  vv     : V&V-1 capacity, V&V-2 predict 2026.8 storage from the 2025.8 state, V&V-3 equivalence with M7,
           V&V-4 extreme conditions
  main   : 7-year run, policies UB P0 P0X P1 P2 P3 P4 P4X, 30 reps (common random numbers)
  korea  : same on the Korean-distribution pool (synthetic 1)
  error  : prediction error x1..x5, overconfident and honest (synthetic 2)
  cold   : a new car model enters in 2027 (cold-start rule vs naive vs oracle)
  doe    : Latin hypercube, 200 points x 6 policies x 30 reps
Run: uv run python scripts/exp4_twin.py <stage> [<stage> ...]
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import multiprocessing as mp
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

POOL_DIR = Path("data/derived/twin_pools")
LOG = Path("logs/exp4_progress.log")
CFG = yaml.safe_load(open("configs/base.yaml", encoding="utf-8"))
TW = CFG["twin"]
FIELD5 = ["LMO_10Ah", "NMC_21Ah", "LFP_35Ah", "LMO_25Ah", "LMO_26Ah"]
YEARS = list(range(2027, 2034))
START = "2027-01-01"
DAYS = (dt.date(2034, 1, 1) - dt.date(2027, 1, 1)).days


def log(msg: str) -> None:
    LOG.parent.mkdir(exist_ok=True)
    line = f"{dt.datetime.now():%m-%d %H:%M:%S} {msg}"
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


# ---------------- shared inputs
def lam_table() -> dict:
    cv = pd.read_csv("reports/exp3_value_curves.csv")
    cap = pd.read_csv("reports/exp3_capacity_by_year.csv").set_index("year")
    return {(float(cap.loc[y, "rate"]), int(k)): float(s) for y, k, s in zip(cv.year, cv.k, cv.shadow_price)}


def day_of(y: int, m: int = 1, d: int = 1, start: str = START) -> int:
    return (dt.date(y, m, d) - dt.date.fromisoformat(start)).days


def rate_periods(vol: float = 1.0) -> list:
    from battery_triage.m3_inflow.inflow import regional_daily_rate
    return [(day_of(y), regional_daily_rate(y) * vol) for y in YEARS]


def sched_p0x() -> dict:
    cap = pd.read_csv("reports/exp3_capacity_by_year.csv").set_index("year")
    return {day_of(y): max(2, int(cap.loc[y, "chambers_p0"])) for y in YEARS}


SCHED = {"base": {0: 2}, "P4X": {0: 2, day_of(2031): 3}}


def base_cfg(policy: str, **kw) -> dict:
    n0 = int(TW["init_stock_2027"])
    c = dict(policy=policy, start=START, days=DAYS, rate_periods=rate_periods(), chambers=SCHED["base"],
             shifts=TW["shifts"], batch_mean=TW["batch_mean"], sale_lead_days=TW["sale_lead_days"],
             p_fail=TW["p_fail"], mttr_h=TW["mttr_h"], c_out=TW["c_out_usd"], storage=CFG["sim"]["storage_cap"],
             init_uneval=round(n0 * TW["init_uneval_share"]), init_labelled=n0 - round(n0 * TW["init_uneval_share"]),
             n_cold=TW["n_cold"], lam_table=LAM)
    if policy == "P0R":                               # observed practice: full test for every pack (V&V-2, F62)
        c.update(policy="P0_2023")
    if policy == "P0X":
        c.update(policy="P0", chambers=sched_p0x())
    if policy == "P4X":
        c.update(policy="P4", chambers=SCHED["P4X"])
    c.update(kw)
    return c


LAM = lam_table()

# ---------------- worker
_POOLS: dict = {}


def _pool(key: str):
    from battery_triage.m9_twin.pool import load_pool
    if key not in _POOLS:
        _POOLS[key] = load_pool(str(POOL_DIR / f"{key}.npz"))
    return _POOLS[key]


def task(args):
    from battery_triage.m9_twin.twin import TwinConfig, Twin, summarize, new_model_stats, m7_window_net
    tag, pool_key, cfg_kw, rep, lodo_key, meta = args
    cfg = TwinConfig(**cfg_kw)
    tw = Twin(cfg, _pool(pool_key), seed=42, rep=rep, lodo=_pool(lodo_key) if lodo_key else None).run()
    tot, rows = summarize(tw)
    T = cfg.days * 24.0
    tot.update(tag=tag, pool=pool_key, end_storage=int(tw.occ), shipped=len(tw.leave) +
               (cfg.init_labelled if tw.ship_time(0.0) < T else 0), monitor_mean=float(np.mean([x[1] for x in tw.daily])),
               net_m7window=m7_window_net(tw) if cfg.simple else float('nan'), **new_model_stats(tw), **meta)
    for r in rows:
        r.update(tag=tag, pool=pool_key, policy=tot["policy"], rep=rep, **meta)
    return tot, rows


def run_tasks(tasks, name: str, chunk: int = 1):
    t0 = time.time()
    tots, rows = [], []
    with mp.Pool(max(1, mp.cpu_count() - 2)) as pool:
        for j, (a, b) in enumerate(pool.imap_unordered(task, tasks, chunksize=chunk)):
            tots.append(a); rows.extend(b)
            if (j + 1) % max(1, len(tasks) // 20) == 0 or j + 1 == len(tasks):
                el = time.time() - t0
                log(f"[{name}] {j + 1}/{len(tasks)} runs, {el / 60:.1f} min, eta {(len(tasks) - j - 1) * el / (j + 1) / 60:.1f} min")
    tot, yr = pd.DataFrame(tots), pd.DataFrame(rows)
    tot.to_csv(f"reports/exp4_{name}.csv", index=False)
    yr.to_csv(f"reports/exp4_{name}_years.csv", index=False)
    return tot, yr


# ---------------- stages
def _build(args):
    from battery_triage.m9_twin.pool import build_pool, save_pool
    from battery_triage.m4_voi.voi import Economics
    key, src, kw = args
    path = POOL_DIR / f"{key}.npz"
    if path.exists():
        return key, "cached"
    preds = pd.read_parquet(src)
    eco_kw = kw.pop("eco_kw", {})
    t = time.time()
    p = build_pool(preds, eco=Economics(**eco_kw), **kw)
    save_pool(p, str(path))
    return key, f"{time.time() - t:.0f}s"


def stage_pools():
    POOL_DIR.mkdir(parents=True, exist_ok=True)
    oof, lodo = "data/derived/m2_oof_predictions.parquet", "data/derived/m2_lodo_predictions.parquet"
    k = pd.concat([pd.read_csv(f) for f in sorted(Path("data/external/keco_auction").glob("notice_[0-9]*.csv"))
                   if not f.name.endswith("_recycle.csv")])
    jobs = [("base", oof, dict(n=8000, seed=0)),
            ("korea", oof, dict(n=8000, seed=1, soh_target=(k.soh_pct / 100).to_numpy(), kwh_choices=k.kwh.to_numpy()))]
    for m in [1.5, 2, 3, 5]:
        jobs.append((f"miscal_{m}", oof, dict(n=3000, seed=2, miscal=m)))
        jobs.append((f"widen_{m}", oof, dict(n=3000, seed=2, widen=m)))
    jobs.append(("err_1", oof, dict(n=3000, seed=2)))
    for ds in FIELD5:
        jobs.append((f"lodo_{ds}", lodo, dict(datasets=[ds], n=1500, seed=3)))
    with mp.Pool(max(1, mp.cpu_count() - 2)) as pool:
        for key, msg in pool.imap_unordered(_build, jobs):
            log(f"[pools] {key} {msg}")


def stage_vv():
    from battery_triage.m3_inflow.inflow import regional_daily_rate
    tasks = []
    # V&V-1 capacity under the shift rule (2023 setting: full test for all), saturated arrivals
    for pf in [0.0, 0.05]:
        for rep in range(5):
            tasks.append(("vv1", "base", dict(policy="P0_2023", start="2023-01-02", days=126, rate_periods=[(0, 20.0)],
                                              chambers={0: 2}, storage=100000, sale=False, p_fail=pf, batch_mean=1.0,
                                              lam_table=LAM), rep, None, dict(p_fail_v=pf)))
    # V&V-2 predictive: national system from the 2025-08-31 state (F13) to 2026-08-31 (F53)
    n_days = (dt.date(2026, 8, 31) - dt.date(2025, 8, 31)).days
    nat = dict(start="2025-08-31", days=n_days, rate_periods=[(0, 1323 / 365), (day_of(2026, start="2025-08-31"), 778 / 243)],
               chambers={0: 2}, storage=5011, init_uneval=966, init_labelled=1205 - 966, batch_mean=TW["batch_mean"],
               sale_lead_days=TW["sale_lead_days"], mttr_h=TW["mttr_h"], lam_table=LAM)
    variants = {"base": {}, "no_fail": dict(p_fail=0.0), "fail_15": dict(p_fail=0.15), "two_shift": dict(shifts=2)}
    for pol in ["P0_2023", "P0"]:
        for vn, vkw in variants.items():
            for rep in range(30):
                kw = dict(policy=pol, p_fail=TW["p_fail"], shifts=TW["shifts"], **nat)
                kw.update(vkw)
                tasks.append(("vv2", "base", kw, rep, None, dict(variant=vn)))
    # V&V-3 equivalence with M7 (simple mode, 2030, 1 year, 30 days warm-up is not used by either summary)
    for pol in ["UB", "P0", "P1", "P2", "P3", "P4"]:
        for rep in range(30):
            tasks.append(("vv3", "base", dict(policy=pol, start="2030-01-01", days=365,
                                              rate_periods=[(0, regional_daily_rate(2030))], simple=True, lam_table=LAM),
                          rep, None, {}))
    # V&V-4 extreme conditions
    ext = {"no_arrivals": dict(rate_periods=[(0, 1e-9)]), "volume_x3": dict(rate_periods=rate_periods(3.0)),
           "chambers_20": dict(chambers={0: 20})}
    for en, ekw in ext.items():
        for pol in ["P0", "P4"]:
            for rep in range(3):
                tasks.append(("vv4", "base", base_cfg(pol, **ekw), rep, None, dict(extreme=en)))
    tot, yr = run_tasks(tasks, "vv")
    return tot


MAIN_POL = ["UB", "P0R", "P0", "P0X", "P1", "P2", "P3", "P4", "P4X"]


def stage_main(pool_key="base", name="main"):
    reps = int(TW["reps"])
    tasks = [(name, pool_key, base_cfg(p), r, None, dict(policy_label=p)) for p in MAIN_POL for r in range(reps)]
    run_tasks(tasks, name)


def stage_error():
    tasks = []
    for kind in ["miscal", "widen"]:
        for m in [1, 1.5, 2, 3, 5]:
            key = "err_1" if m == 1 else f"{kind}_{m}"
            for p in ["P0", "P1", "P3", "P4"]:
                for r in range(10):
                    tasks.append(("error", key, base_cfg(p), r, None, dict(kind=kind, mult=m, policy_label=p)))
    run_tasks(tasks, "error")


def stage_cold():
    tasks = []
    for ds in FIELD5:
        for mode, n_cold in [("rule", 40), ("rule", 20), ("rule", 60), ("naive", 40), ("oracle", 40)]:
            for r in range(10):
                tasks.append(("cold", "base", base_cfg("P4", new_model=ds, cold=mode, n_cold=n_cold), r, f"lodo_{ds}",
                              dict(new_model_ds=ds, cold_mode=mode, n_cold_v=n_cold)))
        for r in range(10):
            tasks.append(("cold", "base", base_cfg("P0", new_model=ds), r, None, dict(new_model_ds=ds, cold_mode="P0", n_cold_v=0)))
    run_tasks(tasks, "cold")


def stage_p0k():
    """How many chambers does the current rule need to match P4 with 2? (fair comparison incl. equipment cost)"""
    tasks = []
    for k in [2, 3, 4, 5, 6, 8, 10, 12]:
        for p in ["P0", "P0R", "P4"]:
            for r in range(10):
                tasks.append(("p0k", "base", base_cfg(p, chambers={0: k}), r, None, dict(k=k, policy_label=p)))
    run_tasks(tasks, "p0k")


DOE_FACTORS = {  # name: (low, high, kind)
    "vol_mult": (0.5, 2.0, "real"), "p_bms": (0.0, 0.8, "real"), "miscal": (1.0, 3.0, "real"),
    "chambers": (1, 4, "int"), "shifts": (1, 2, "int"), "p_fail": (0.0, 0.15, "real"),
    "batch_mean": (1.0, 10.0, "real"), "v_ru_mult": (1.0, 2.5, "real"), "hold_mult": (0.5, 1.5, "real"),
    "penalty_mult": (1.0, 5.0, "real")}


def doe_design(n=200, seed=7) -> pd.DataFrame:
    from scipy.stats import qmc
    u = qmc.LatinHypercube(d=len(DOE_FACTORS), seed=seed).random(n)
    X = {}
    for j, (f, (lo, hi, kind)) in enumerate(DOE_FACTORS.items()):
        x = lo + u[:, j] * (hi - lo + (1 if kind == "int" else 0))
        X[f] = np.floor(x).clip(lo, hi).astype(int) if kind == "int" else x
    d = pd.DataFrame(X)
    d.insert(0, "point", range(n))
    return d


def stage_doe(reps=30):
    POOL_DIR.mkdir(parents=True, exist_ok=True)
    d = doe_design()
    d.to_csv("reports/exp4_doe_design.csv", index=False)
    oof = "data/derived/m2_oof_predictions.parquet"
    v_ru0 = 19.4 / 2                                   # reserve price per usable kWh (decision #18): v_ru = mult x reserve
    jobs = [(f"doe_{int(r.point)}", oof, dict(n=3000, seed=100 + int(r.point), p_bms=float(r.p_bms), miscal=float(r.miscal),
                                               eco_kw=dict(v_ru=v_ru0 * float(r.v_ru_mult), penalty_mult=float(r.penalty_mult))))
            for r in d.itertuples()]
    t0 = time.time()
    with mp.Pool(max(1, mp.cpu_count() - 2)) as pool:
        for j, (key, msg) in enumerate(pool.imap_unordered(_build, jobs)):
            if (j + 1) % 20 == 0:
                log(f"[doe pools] {j + 1}/{len(jobs)} {(time.time() - t0) / 60:.1f} min")
    tasks = []
    for r in d.itertuples():
        kw = dict(rate_periods=rate_periods(float(r.vol_mult)), chambers={0: int(r.chambers)}, shifts=int(r.shifts),
                  p_fail=float(r.p_fail), batch_mean=float(r.batch_mean), hold_day=5.5 * float(r.hold_mult))
        for p in ["UB", "P0", "P1", "P2", "P3", "P4"]:
            for rep in range(reps):
                tasks.append(("doe", f"doe_{int(r.point)}", base_cfg(p, **kw), rep, None, dict(point=int(r.point))))
    run_tasks(tasks, "doe", chunk=4)


def save_run(stages):
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M")
    run_dir = Path(f"reports/runs/{stamp}_exp4"); run_dir.mkdir(parents=True, exist_ok=True)
    code = b"".join(Path(p).read_bytes() for p in ["src/battery_triage/m9_twin/twin.py", "src/battery_triage/m9_twin/pool.py",
                                                    "src/battery_triage/m4_voi/voi.py", __file__])
    json.dump({"stages": stages, "config": CFG, "code_sha256": hashlib.sha256(code).hexdigest(),
               "command": "uv run python scripts/exp4_twin.py " + " ".join(stages)},
              open(run_dir / "run.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)


if __name__ == "__main__":
    stages = sys.argv[1:] or ["pools", "vv", "main", "korea", "error", "cold", "doe"]
    for s in stages:
        log(f"=== stage {s} start")
        {"pools": stage_pools, "vv": stage_vv, "main": stage_main, "korea": lambda: stage_main("korea", "korea"),
         "error": stage_error, "cold": stage_cold, "doe": stage_doe, "p0k": stage_p0k}[s]()
        log(f"=== stage {s} done")
    save_run(stages)
