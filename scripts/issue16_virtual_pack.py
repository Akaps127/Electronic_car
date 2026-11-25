"""Issue 16 virtual-pack robustness: aligned P0/P4 seven-year replications."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import multiprocessing as mp
import time
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import t as student_t
import yaml

ROOT = Path(__file__).resolve().parents[1]
POOL_DIR = ROOT / "reports" / "issue16_virtual_pack_run_20261116_v2" / "pools"
OUT_DIR = POOL_DIR.parent
CFG = yaml.safe_load((ROOT / "configs" / "base.yaml").read_text(encoding="utf-8"))
TWIN = CFG["twin"]
FIELD5 = ["LMO_10Ah", "NMC_21Ah", "LFP_35Ah", "LMO_25Ah", "LMO_26Ah"]
START = "2027-01-01"
DAYS = (dt.date(2034, 1, 1) - dt.date(2027, 1, 1)).days
REPS = 30
BASE = dict(n_modules=24, sigma_mod=0.023, soh_method="min")
SCENARIOS = [
    {"scenario": "S1", "n_modules": 18, "sigma_mod": 0.010, "soh_method": "min", "group": "16AB"},
    {"scenario": "S2", "n_modules": 18, "sigma_mod": 0.023, "soh_method": "min", "group": "16AB"},
    {"scenario": "S3", "n_modules": 18, "sigma_mod": 0.040, "soh_method": "min", "group": "16AB"},
    {"scenario": "S4", "n_modules": 24, "sigma_mod": 0.010, "soh_method": "min", "group": "16AB"},
    {"scenario": "S5", "n_modules": 24, "sigma_mod": 0.023, "soh_method": "min", "group": "16AB+16C-baseline"},
    {"scenario": "S6", "n_modules": 24, "sigma_mod": 0.040, "soh_method": "min", "group": "16AB"},
    {"scenario": "C2", "n_modules": 24, "sigma_mod": 0.023, "soh_method": "p10", "group": "16C"},
    {"scenario": "C3", "n_modules": 24, "sigma_mod": 0.023, "soh_method": "mean", "group": "16C"},
]
_POOLS: dict[str, dict] = {}
WORKERS = min(4, max(1, (mp.cpu_count() or 2) - 2))
LAM_DF = pd.read_csv(ROOT / "reports" / "exp3_value_curves.csv")
CAP_DF = pd.read_csv(ROOT / "reports" / "exp3_capacity_by_year.csv").set_index("year")
LAM = {(float(CAP_DF.loc[y, "rate"]), int(k)): float(value)
       for y, k, value in zip(LAM_DF.year, LAM_DF.k, LAM_DF.shadow_price)}


def daily_rate(year: int) -> float:
    from battery_triage.m3_inflow.inflow import regional_daily_rate
    return regional_daily_rate(year)


def _build_pool(args):
    from battery_triage.m9_twin.pool import build_pool, save_pool
    scenario, settings = args
    out = POOL_DIR / f"{scenario}.npz"
    if out.exists():
        return scenario
    # 8,000 packs matches the existing Exp. 4 base pool size. Model and generator settings match.
    pool = build_pool(pd.read_parquet(ROOT / "data/derived/m2_oof_predictions.parquet"),
                      datasets=FIELD5, n=8000, seed=0, n_modules=settings["n_modules"],
                      sigma_mod=settings["sigma_mod"], soh_method=settings["soh_method"],
                      K=600, n_outer=200, crn_seed=42)
    save_pool(pool, str(out))
    return scenario


def _policy_task(args):
    from battery_triage.m9_twin.twin import Twin, TwinConfig, summarize
    scenario, settings, policy, rep = args
    pool = _POOLS.get(scenario)
    if pool is None:
        from battery_triage.m9_twin.pool import load_pool
        pool = load_pool(str(POOL_DIR / f"{scenario}.npz"))
        _POOLS[scenario] = pool
    kw = dict(policy=policy, start=START, days=DAYS,
              rate_periods=[((dt.date(y, 1, 1) - dt.date(2027, 1, 1)).days, daily_rate(y))
                            for y in range(2027, 2034)],
              chambers={0: 2}, shifts=TWIN["shifts"], batch_mean=TWIN["batch_mean"],
              sale_lead_days=TWIN["sale_lead_days"], p_fail=TWIN["p_fail"], mttr_h=TWIN["mttr_h"],
              c_out=TWIN["c_out_usd"], storage=CFG["sim"]["storage_cap"],
              init_uneval=round(TWIN["init_stock_2027"] * TWIN["init_uneval_share"]),
              init_labelled=TWIN["init_stock_2027"] - round(TWIN["init_stock_2027"] * TWIN["init_uneval_share"]),
              lam_table=LAM)
    tw = Twin(TwinConfig(**kw), pool, seed=42, rep=rep).run()
    total, _ = summarize(tw)
    group = next(s["group"] for s in SCENARIOS if s["scenario"] == scenario)
    return dict(scenario=scenario, group=group, n_modules=settings["n_modules"], sigma_mod=settings["sigma_mod"],
                soh_method=settings["soh_method"], **total)


def _mean_ci(x: np.ndarray) -> tuple[float, float, float]:
    x = np.asarray(x, float)
    mean = float(np.mean(x))
    if len(x) < 2:
        return mean, float("nan"), float("nan")
    half = float(student_t.ppf(0.975, len(x) - 1) * np.std(x, ddof=1) / np.sqrt(len(x)))
    return mean, mean - half, mean + half


def summarize_runs(reps: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for scenario, frame in reps.groupby("scenario", sort=False):
        wide = frame.pivot(index="rep", columns="policy", values="net_per_day").dropna()
        diff = (wide["P4"] - wide["P0"]).to_numpy()
        mean, lo, hi = _mean_ci(diff)
        p0, p0lo, p0hi = _mean_ci(wide["P0"].to_numpy())
        p4, p4lo, p4hi = _mean_ci(wide["P4"].to_numpy())
        meta = frame.iloc[0]
        rows.append(dict(scenario=scenario, group=meta.group, n_modules=meta.n_modules,
                         sigma_mod=meta.sigma_mod, soh_method=meta.soh_method, reps=len(wide),
                         p0_net_day=p0, p0_ci_low=p0lo, p0_ci_high=p0hi,
                         p4_net_day=p4, p4_ci_low=p4lo, p4_ci_high=p4hi,
                         paired_p4_minus_p0=mean, paired_ci_low=lo, paired_ci_high=hi,
                         p4_wins=int((diff > 0).sum()), relative_improvement_pct=100 * mean / abs(p0) if p0 else float("nan"),
                         p0_full_share=float(frame[frame.policy == "P0"].full_share.mean()),
                         p4_full_share=float(frame[frame.policy == "P4"].full_share.mean()),
                         p0_bms_share=float(frame[frame.policy == "P0"].bms_share.mean()),
                         p4_bms_share=float(frame[frame.policy == "P4"].bms_share.mean()),
                         p0_over_rate=float(frame[frame.policy == "P0"].over_rate.mean()),
                         p4_over_rate=float(frame[frame.policy == "P4"].over_rate.mean()),
                         p0_days_to_label=float(frame[frame.policy == "P0"].days_to_label.mean()),
                         p4_days_to_label=float(frame[frame.policy == "P4"].days_to_label.mean())))
    return pd.DataFrame(rows)


def summarize_pools() -> pd.DataFrame:
    from battery_triage.m9_twin.pool import load_pool
    rows = []
    for scenario, s in [(x["scenario"], x) for x in SCENARIOS]:
        p = load_pool(str(POOL_DIR / f"{scenario}.npz"))
        grades = np.asarray(p["grade"])
        n = len(grades)
        rows.append(dict(scenario=scenario, n_modules=s["n_modules"], sigma_mod=s["sigma_mod"],
                         soh_method=s["soh_method"], n_packs=n, mean_pack_soh=float(np.mean(p["soh"])),
                         mean_source_soh=float(np.mean(p["mu"])), mean_soh_drop=float(np.mean(p["mu"] - p["soh"])),
                         sd_pack_soh=float(np.std(p["soh"], ddof=1)), mean_module_sd=float(np.mean(p["module_sd"])),
                         remanufacture_share=float(np.mean(grades == 2)), reuse_share=float(np.mean(grades == 1)),
                         recycle_share=float(np.mean(grades == 0)), mean_kwh=float(np.mean(p["kwh"]))))
    return pd.DataFrame(rows)


def make_figures(dist: pd.DataFrame, summary: pd.DataFrame) -> None:
    import matplotlib.pyplot as plt
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(9, 4.8))
    ab = dist[dist.scenario.isin(["S1", "S2", "S3", "S4", "S5", "S6"])]
    for n, marker in [(18, "o"), (24, "s")]:
        d = ab[ab.n_modules == n].sort_values("sigma_mod")
        ax.plot(d.sigma_mod, d.mean_pack_soh, marker=marker, label=f"{n} modules")
    ax.axhline(dist.loc[dist.scenario == "S5", "mean_source_soh"].iloc[0], color="gray", ls="--", label="mean source SOH")
    ax.set(xlabel="Module SOH standard deviation", ylabel="Mean generated pack SOH", title="Virtual pack SOH under module count and dispersion")
    ax.legend(); fig.tight_layout(); fig.savefig(OUT_DIR / "fig1_pack_soh.png", dpi=170); plt.close(fig)

    order = ["S1", "S2", "S3", "S4", "S5", "S6", "C2", "C3"]
    d = summary.set_index("scenario").loc[order].reset_index()
    fig, ax = plt.subplots(figsize=(10, 5))
    x = np.arange(len(d))
    y = d.paired_p4_minus_p0.to_numpy()
    err = np.vstack([y - d.paired_ci_low.to_numpy(), d.paired_ci_high.to_numpy() - y])
    ax.errorbar(x, y, yerr=err, fmt="o", capsize=4)
    ax.axhline(4000, color="gray", lw=1, ls="--"); ax.set_xticks(x, order)
    ax.set_ylim(3700, 4250)
    ax.set(xlabel="Pack scenario", ylabel="P4 − P0 net profit (USD/day)",
           title="Paired policy difference (95% t CI; axis starts at $3,700/day)")
    fig.tight_layout(); fig.savefig(OUT_DIR / "fig2_policy_difference.png", dpi=170); plt.close(fig)

    d = dist.set_index("scenario").loc[["S5", "C2", "C3"]].reset_index()
    fig, ax = plt.subplots(figsize=(7, 4.5))
    x = np.arange(3)
    ax.bar(x, d.recycle_share * 100, label="Recycling")
    ax.bar(x, d.reuse_share * 100, bottom=d.recycle_share * 100, label="Reuse")
    ax.bar(x, d.remanufacture_share * 100, bottom=(d.recycle_share + d.reuse_share) * 100,
           label="Remanufacturing")
    ax.set_xticks(x, ["C1 min", "C2 p10", "C3 mean"])
    ax.set(ylabel="Share of generated packs (%)", xlabel="SOH aggregation scenario",
           title="Generated grade composition under each pack SOH definition")
    ax.legend(); fig.tight_layout(); fig.savefig(OUT_DIR / "fig3_grade_composition.png", dpi=170); plt.close(fig)


def main() -> None:
    published = ["issue16_policy_replications.csv", "issue16_pack_distribution.csv",
                 "issue16_policy_comparison.csv", "manifest.json"]
    if any((OUT_DIR / name).exists() for name in published):
        raise SystemExit(f"Refusing to overwrite existing issue16 outputs: {OUT_DIR}")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    POOL_DIR.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    jobs = [(s["scenario"], {**BASE, **s}) for s in SCENARIOS]
    with mp.Pool(min(2, WORKERS)) as workers:
        for done, scenario in enumerate(workers.imap_unordered(_build_pool, jobs), 1):
            print(f"Built pool {done}/{len(jobs)}: {scenario}", flush=True)
    tasks = [(s["scenario"], {**BASE, **s}, policy, rep)
             for s in SCENARIOS for policy in ("P0", "P4") for rep in range(REPS)]
    rows = []
    with mp.Pool(WORKERS) as workers:
        for i, result in enumerate(workers.imap_unordered(_policy_task, tasks, chunksize=1), 1):
            rows.append(result)
            if i % 12 == 0 or i == len(tasks):
                print(f"Ran {i}/{len(tasks)} policy replications", flush=True)
    reps = pd.DataFrame(rows).sort_values(["scenario", "rep", "policy"])
    dist = summarize_pools()
    summary = summarize_runs(reps)
    reps.to_csv(OUT_DIR / "issue16_policy_replications.csv", index=False)
    dist.to_csv(OUT_DIR / "issue16_pack_distribution.csv", index=False)
    summary.to_csv(OUT_DIR / "issue16_policy_comparison.csv", index=False)
    make_figures(dist, summary)
    files = [ROOT / p for p in ["src/battery_triage/m3_inflow/inflow.py", "src/battery_triage/m4_voi/voi.py",
                                "src/battery_triage/m9_twin/pool.py", "scripts/issue16_virtual_pack.py"]]
    digest = hashlib.sha256(b"".join(p.read_bytes() for p in files)).hexdigest()
    (OUT_DIR / "manifest.json").write_text(json.dumps(dict(commit=__import__("subprocess").check_output(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(), code_sha256=digest, reps=REPS,
        days=DAYS, policy_pairing="same scenario pool, same Twin seed and replication index",
        rng_notes="P0 and P4 share arrivals and pack sampling within each scenario. Scenario pools use the same base seed; differing module counts change subsequent normal draws, so cross-scenario comparisons are unpaired.",
        runtime_seconds=round(time.time() - t0, 1), settings=SCENARIOS), ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Outputs: {OUT_DIR}", flush=True)


if __name__ == "__main__":
    main()
