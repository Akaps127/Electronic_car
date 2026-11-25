"""Reproducible K sensitivity experiment for issue 17/18.

The same prefix of posterior and BMS outer random numbers is used at every K.
The operational replay builds one common pack pool per K and compares the 2030
and 2033 annual outcomes with the same 30 Twin replication seeds.

Run: uv run python scripts/review_voi_k.py [voi|twin|all]
"""
from __future__ import annotations

import datetime as dt
import itertools
import threading
import time
from pathlib import Path

import numpy as np
import pandas as pd
import psutil

from battery_triage.m3_inflow.inflow import PackFactory, regional_daily_rate
from battery_triage.m4_voi.voi import Economics, Posterior, decide_now, voi
from battery_triage.m9_twin.pool import build_pool, save_pool

ROOT = Path("reports/research_reliability/issue17_18")
POOL_DIR = ROOT / "pools"
KS = (400, 600, 1000, 2000, 5000)
N_OUTER = 200
N_VOI_CASES = 20
N_VOI_SEEDS = 12
N_TWIN_REPS = 30
POOL_N = 2000
N_OUTER_SENS = (200, 500, 1000, 2000)
N_OUTER_REPS = 12
SEED = 17018
FIELD5 = ["LMO_10Ah", "NMC_21Ah", "LFP_35Ah", "LMO_25Ah", "LMO_26Ah"]


def _crn_arrays(seed: int, k_max: int = max(KS), n_outer: int = N_OUTER):
    r = np.random.default_rng(seed)
    return r.random(k_max), r.standard_normal((k_max, 24)), r.random(n_outer), r.standard_normal(n_outer)


def _case_rows(preds: pd.DataFrame, eco: Economics, lam: float) -> pd.DataFrame:
    """Select actual out-of-fold prediction rows spanning easy and boundary decisions."""
    rng = np.random.default_rng(SEED)
    rows = preds.sort_values(["dataset", "battery_id", "SOC"]).drop_duplicates("battery_id").copy()
    rows["edge_dist"] = np.minimum(np.abs(rows.SOH - eco.theta_ru), np.abs(rows.SOH - eco.theta_rm))
    category = np.select(
        [rows.edge_dist >= 0.10,
         np.abs(rows.SOH - eco.theta_ru) <= 0.025,
         np.abs(rows.SOH - eco.theta_rm) <= 0.025],
        ["far", "near_060", "near_085"], default="other")
    rows["case"] = category
    selected = []
    for name in ("far", "near_060", "near_085"):
        group = rows[rows.case == name]
        if len(group):
            take = min(6, len(group))
            idx = rng.choice(group.index.to_numpy(), take, replace=False)
            selected.append(rows.loc[idx])

    # Near-zero P4 choice margin is selected using the code's K=600 decision
    # and the documented 2030 chamber-hour shadow price; it is a separate stratum.
    scored = []
    for _, row in rows.iterrows():
        q = row[["q05", "q25", "q50", "q75", "q95"]].to_numpy(float)
        r = np.random.default_rng([SEED, int(row.name) % 2**32])
        p = Posterior(q, r, K=600)
        gain = voi(eco, "NMC" if str(row.dataset).startswith("NMC") else
                   ("LFP" if str(row.dataset).startswith("LFP") else "LMO"), p, r)
        margin = max(gain["full"] - eco.c_full - lam * (8 / 0.667), gain["bms"] - eco.c_bms)
        scored.append((abs(margin), row.name))
    near_zero = rows.loc[[i for _, i in sorted(scored)[:6]]].copy()
    near_zero["case"] = "net_gain_near_zero"
    selected.append(near_zero)
    out = pd.concat(selected).drop_duplicates("battery_id").reset_index(drop=True)
    return out


def _voi_sensitivity() -> pd.DataFrame:
    from battery_triage.m7_simulation.sim import CHEM

    preds = pd.read_parquet("data/derived/m2_oof_predictions.parquet")
    eco = Economics()
    curves = pd.read_csv("reports/exp3_value_curves.csv")
    lamrow = curves[(curves.year == 2030) & (curves.k == 2)].iloc[0]
    lam = float(lamrow.shadow_price)
    cases = _case_rows(preds, eco, lam)
    rows = []
    process = psutil.Process()
    for pack_id, row in cases.iterrows():
        q = row[["q05", "q25", "q50", "q75", "q95"]].to_numpy(float)
        chem = CHEM[row.dataset]
        for rep_seed in range(N_VOI_SEEDS):
            common_u, common_z, outer_u, outer_z = _crn_arrays(SEED + rep_seed * 1009 + pack_id)
            for k in KS:
                t0 = time.perf_counter()
                post = Posterior(q, np.random.default_rng(0), K=k, common_u=common_u[:k],
                                 common_module_z=common_z[:k])
                result = voi(eco, chem, post, np.random.default_rng(0), n_outer=N_OUTER,
                             common_outer_u=outer_u, common_outer_z=outer_z)
                route, _ = decide_now(eco, chem, post)
                p4_full_net = result["full"] - eco.c_full - lam * (8 / 0.667)
                p4_bms_net = result["bms"] - eco.c_bms
                choice = "full" if p4_full_net > max(0.0, p4_bms_net) else (
                    "bms" if p4_bms_net > 0 else "now")
                rows.append(dict(case=row.case, battery_id=row.battery_id, dataset=row.dataset,
                                 soh=float(row.SOH), k=k, seed=rep_seed,
                                 voi_full=result["full"], voi_bms=result["bms"],
                                 p4_choice=choice, route_now=route,
                                 full_net=p4_full_net, bms_net=p4_bms_net,
                                 elapsed_ms=(time.perf_counter() - t0) * 1000,
                                 rss_mb=process.memory_info().rss / 1024**2))
    output = pd.DataFrame(rows)
    ROOT.mkdir(parents=True, exist_ok=True)
    output.to_csv(ROOT / "voi_k_cases.csv", index=False)
    return output


def _pool_for_k(k: int, force_rebuild: bool = False) -> tuple[dict, float, float]:
    path = POOL_DIR / f"base_K{k}.npz"
    if path.exists() and not force_rebuild:
        from battery_triage.m9_twin.pool import load_pool
        p = load_pool(str(path))
        return p, 0.0, psutil.Process().memory_info().rss / 1024**2
    preds = pd.read_parquet("data/derived/m2_oof_predictions.parquet")
    process = psutil.Process()
    before = process.memory_info().rss
    peak = [before]
    stop = threading.Event()

    def sample_rss():
        while not stop.is_set():
            peak[0] = max(peak[0], process.memory_info().rss)
            stop.wait(0.002)

    monitor = threading.Thread(target=sample_rss, daemon=True)
    monitor.start()
    t0 = time.perf_counter()
    try:
        pool = build_pool(preds, datasets=FIELD5, n=POOL_N, seed=SEED, K=k, crn_seed=SEED,
                          n_outer=N_OUTER)
    finally:
        stop.set()
        monitor.join()
    elapsed = time.perf_counter() - t0
    peak[0] = max(peak[0], process.memory_info().rss)
    POOL_DIR.mkdir(parents=True, exist_ok=True)
    save_pool(pool, str(path))
    return pool, elapsed, max(0.0, (peak[0] - before) / 1024**2)


def _outer_sensitivity() -> pd.DataFrame:
    """Isolate BMS preposterior error by fixing the K=5000 posterior per battery."""
    from battery_triage.m7_simulation.sim import CHEM

    preds = pd.read_parquet("data/derived/m2_oof_predictions.parquet")
    eco = Economics()
    curves = pd.read_csv("reports/exp3_value_curves.csv")
    lam = float(curves[(curves.year == 2030) & (curves.k == 2)].iloc[0].shadow_price)
    cases = _case_rows(preds, eco, lam).groupby("case", group_keys=False).head(2)
    rows = []
    for case_id, row in cases.iterrows():
        q = row[["q05", "q25", "q50", "q75", "q95"]].to_numpy(float)
        chem = CHEM[row.dataset]
        prior_rng = np.random.default_rng([SEED, 5000, case_id])
        u = prior_rng.random(5000)
        z = prior_rng.standard_normal((5000, 24))
        post = Posterior(q, np.random.default_rng(0), K=5000, common_u=u, common_module_z=z)
        for rep in range(N_OUTER_REPS):
            outer_rng = np.random.default_rng([SEED, case_id, rep, 91])
            outer_u = outer_rng.random(max(N_OUTER_SENS))
            outer_z = outer_rng.standard_normal(max(N_OUTER_SENS))
            for n_outer in N_OUTER_SENS:
                t0 = time.perf_counter()
                result = voi(eco, chem, post, np.random.default_rng(0), n_outer=n_outer,
                             common_outer_u=outer_u[:n_outer], common_outer_z=outer_z[:n_outer])
                rows.append(dict(case=row.case, battery_id=row.battery_id, n_outer=n_outer, rep=rep,
                                 voi_bms=result["bms"], elapsed_ms=(time.perf_counter() - t0) * 1000))
    out = pd.DataFrame(rows)
    out.to_csv(ROOT / "n_outer_reps.csv", index=False)
    summary = (out.groupby(["case", "battery_id", "n_outer"]).voi_bms
               .agg(mean="mean", sd="std", se="sem").reset_index())
    summary.to_csv(ROOT / "n_outer_summary.csv", index=False)
    return out


def _twin_sensitivity() -> tuple[pd.DataFrame, pd.DataFrame]:
    from battery_triage.m9_twin.twin import Twin, TwinConfig, summarize

    cv = pd.read_csv("reports/exp3_value_curves.csv")
    cap = pd.read_csv("reports/exp3_capacity_by_year.csv").set_index("year")
    lam_table = {(float(cap.loc[y, "rate"]), int(k)): float(s)
                 for y, k, s in zip(cv.year, cv.k, cv.shadow_price)}
    rate_periods = [(int((dt.date(y, 1, 1) - dt.date(2027, 1, 1)).days), regional_daily_rate(y))
                    for y in range(2027, 2034)]
    days = (dt.date(2034, 1, 1) - dt.date(2027, 1, 1)).days
    n0 = 539
    cfg = TwinConfig(policy="P4", start="2027-01-01", days=days, rate_periods=rate_periods,
                     chambers={0: 2}, shifts=1, batch_mean=4.0, sale_lead_days=28,
                     p_fail=0.05, mttr_h=24.0, storage=1097, c_out=450.0,
                     lam_table=lam_table, init_uneval=round(n0 * 0.80),
                     init_labelled=n0 - round(n0 * 0.80))
    totals, years = [], []
    for k in KS:
        pool, elapsed, rss_delta = _pool_for_k(k)
        for rep in range(N_TWIN_REPS):
            tw = Twin(cfg, pool, seed=42, rep=rep).run()
            total, annual = summarize(tw)
            totals.append(dict(k=k, rep=rep, net_per_day=total["net_per_day"],
                               over_rate=total["over_rate"], full_share=total["full_share"],
                               arrivals=total["arrivals"], pool_n=len(pool["soh"]),
                               pool_build_seconds=elapsed, pool_build_rss_delta_mb=rss_delta))
            for r in annual:
                if r["year"] in (2030, 2033):
                    years.append(dict(k=k, rep=rep, **r, pool_build_seconds=elapsed,
                                      pool_build_rss_delta_mb=rss_delta))
        pd.DataFrame(totals).to_csv(ROOT / "twin_k_reps.csv", index=False)
        pd.DataFrame(years).to_csv(ROOT / "twin_k_years_reps.csv", index=False)
        print(f"K={k} complete: pool build {elapsed:.1f}s, RSS delta {rss_delta:.1f} MiB", flush=True)
    return pd.DataFrame(totals), pd.DataFrame(years)


def _summarize(totals: pd.DataFrame, years: pd.DataFrame, voi: pd.DataFrame) -> None:
    ref = totals[totals.k == max(KS)].set_index("rep")
    out = []
    for k, group in totals.groupby("k"):
        d = group.set_index("rep")["net_per_day"] - ref["net_per_day"]
        out.append(dict(scope="all_7_years", year="2027-2033", k=k,
                        net_per_day_mean=group.net_per_day.mean(),
                        over_rate_mean=group.over_rate.mean(), full_share_mean=group.full_share.mean(),
                        net_diff_vs_K5000=float(d.mean()), net_diff_ci95_low=float(d.mean() - 1.96*d.sem()),
                        net_diff_ci95_high=float(d.mean() + 1.96*d.sem()),
                        pool_build_seconds=float(group.pool_build_seconds.iloc[0]),
                        pool_build_rss_delta_mb=float(group.pool_build_rss_delta_mb.iloc[0])))
    for (k, year), group in years.groupby(["k", "year"]):
        r = years[(years.k == max(KS)) & (years.year == year)].set_index("rep")
        d = group.set_index("rep").net_per_day - r.net_per_day
        out.append(dict(scope="annual", year=year, k=k, net_per_day_mean=group.net_per_day.mean(),
                        over_rate_mean=group.over_rate.mean(), full_tests_per_day_mean=group.full_per_day.mean(),
                        net_diff_vs_K5000=float(d.mean()), net_diff_ci95_low=float(d.mean() - 1.96*d.sem()),
                        net_diff_ci95_high=float(d.mean() + 1.96*d.sem()),
                        pool_build_seconds=float(group.pool_build_seconds.iloc[0]),
                        pool_build_rss_delta_mb=float(group.pool_build_rss_delta_mb.iloc[0])))
    pd.DataFrame(out).to_csv(ROOT / "kpi_by_k.csv", index=False)

    # Replicate standard error by case/K; fixed outer sample size is 200 here.
    by_battery = (voi.groupby(["case", "battery_id", "k"])
                  .agg(full_mean=("voi_full", "mean"), full_mc_se=("voi_full", "sem"),
                       bms_mean=("voi_bms", "mean"), bms_mc_se=("voi_bms", "sem"),
                       p4_full_share=("p4_choice", lambda s: (s == "full").mean()))
                  .reset_index())
    by_battery.to_csv(ROOT / "voi_k_se_by_battery.csv", index=False)
    summary = (by_battery.groupby(["case", "k"])
               .agg(n_batteries=("battery_id", "nunique"), full_mean=("full_mean", "mean"),
                    full_mc_se_mean=("full_mc_se", "mean"), full_mc_se_max=("full_mc_se", "max"),
                    bms_mean=("bms_mean", "mean"), bms_mc_se_mean=("bms_mc_se", "mean"),
                    bms_mc_se_max=("bms_mc_se", "max"), p4_full_share=("p4_full_share", "mean"))
               .reset_index())
    # K=5000 is a high-K numerical reference only; compare route and P4 action agreement.
    ref_cases = voi[voi.k == max(KS)].set_index(["case", "battery_id", "seed"])
    agreement = []
    for k in KS:
        cur = voi[voi.k == k].set_index(["case", "battery_id", "seed"])
        shared = cur.index.intersection(ref_cases.index)
        agreement.append(dict(k=k, n=len(shared), choice_agreement=float(
            (cur.loc[shared, "p4_choice"].to_numpy() == ref_cases.loc[shared, "p4_choice"].to_numpy()).mean()),
            route_agreement=float((cur.loc[shared, "route_now"].to_numpy() ==
                                   ref_cases.loc[shared, "route_now"].to_numpy()).mean())))
    summary.to_csv(ROOT / "voi_k_summary.csv", index=False)
    pd.DataFrame(agreement).to_csv(ROOT / "voi_k_agreement.csv", index=False)


def _write_report_tables():
    outer = _outer_sensitivity()
    grouped = (outer.groupby(["case", "n_outer"])
               .agg(n_batteries=("battery_id", "nunique"), mean_bms_voi=("voi_bms", "mean"),
                    se_across_runs=("voi_bms", "sem"), time_ms=("elapsed_ms", "mean"))
               .reset_index())
    grouped.to_csv(ROOT / "n_outer_by_case.csv", index=False)


def _benchmark_pools():
    rows = []
    for k in KS:
        _, elapsed, peak_mb = _pool_for_k(k, force_rebuild=True)
        rows.append(dict(k=k, pool_n=POOL_N, n_outer=N_OUTER, elapsed_seconds=elapsed,
                         peak_rss_increase_mb=peak_mb))
        print(f"K={k}: {elapsed:.1f}s, peak RSS increase {peak_mb:.1f} MiB", flush=True)
    pd.DataFrame(rows).to_csv(ROOT / "pool_k_benchmark.csv", index=False)


def main(stage: str = "all") -> None:
    ROOT.mkdir(parents=True, exist_ok=True)
    if stage == "voi":
        _voi_sensitivity()
        print("Wrote VOI K tables to", ROOT, flush=True)
        return
    if stage == "poolbench":
        _benchmark_pools()
        return
    if stage == "twin":
        voi = pd.read_csv(ROOT / "voi_k_cases.csv")
        totals, years = _twin_sensitivity()
    elif stage == "all":
        voi = _voi_sensitivity()
        totals, years = _twin_sensitivity()
    else:
        raise ValueError("stage must be one of: voi, twin, all")
    _summarize(totals, years, voi)
    _write_report_tables()
    print("Wrote K sensitivity tables to", ROOT, flush=True)


if __name__ == "__main__":
    import sys
    main(sys.argv[1] if len(sys.argv) > 1 else "all")
