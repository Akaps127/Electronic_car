"""Issue 19: reuse the completed issue 17/18 K experiment and trace its effect into C1.

This script does not change the default VOI K or the default virtual-pack assumptions.
Run: uv run python scripts/exp19_voi_stability.py
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

from battery_triage.m10_network import network as net, saa

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "exp19_voi"
K_DIR = ROOT / "reports" / "research_reliability" / "issue17_18"
KS = (400, 600, 1000, 2000, 5000)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def commit() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    except Exception:
        return "unavailable"


def voi_regret() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Estimate action regret against the K=5,000 across-seed mean on 24 diagnostic batteries."""
    raw = pd.read_csv(K_DIR / "voi_k_cases.csv")
    ref = (raw[raw.k == 5000].groupby("battery_id")[["full_net", "bms_net"]]
           .mean().rename(columns={"full_net": "ref_full_net", "bms_net": "ref_bms_net"}))
    ref["ref_choice"] = np.where(ref.ref_full_net > np.maximum(0, ref.ref_bms_net), "full",
                                  np.where(ref.ref_bms_net > 0, "bms", "now"))
    ref["ref_value"] = np.maximum.reduce([np.zeros(len(ref)), ref.ref_full_net, ref.ref_bms_net])
    x = raw.join(ref, on="battery_id")
    # Regret is valued by the mean K=5,000 net gains over the 12 independent seeds.
    x["action_value_ref"] = np.select(
        [x.p4_choice.eq("full"), x.p4_choice.eq("bms")],
        [x.ref_full_net, x.ref_bms_net], default=0.0)
    x["regret_ref_usd"] = (x.ref_value - x.action_value_ref).clip(lower=0)
    x["same_as_ref"] = x.p4_choice.eq(x.ref_choice)
    per_battery = (x.groupby(["k", "battery_id", "case", "dataset", "soh"], as_index=False)
                   .agg(choice_agreement=("same_as_ref", "mean"), mean_regret_usd=("regret_ref_usd", "mean"),
                        p95_regret_usd=("regret_ref_usd", lambda z: float(z.quantile(.95))),
                        max_regret_usd=("regret_ref_usd", "max"),
                        mean_elapsed_ms=("elapsed_ms", "mean")))
    per_k = (x.groupby("k", as_index=False)
             .agg(decision_agreement=("same_as_ref", "mean"), mean_regret_usd=("regret_ref_usd", "mean"),
                  p95_regret_usd=("regret_ref_usd", lambda z: float(z.quantile(.95))),
                  high_regret_gt_1=("regret_ref_usd", lambda z: int((z > 1).sum())),
                  high_regret_gt_5=("regret_ref_usd", lambda z: int((z > 5).sum())),
                  high_regret_gt_10=("regret_ref_usd", lambda z: int((z > 10).sum())),
                  mean_elapsed_ms=("elapsed_ms", "mean")))
    per_battery.to_csv(OUT / "decision_regret_by_battery.csv", index=False)
    per_k.to_csv(OUT / "decision_regret_summary.csv", index=False)
    return per_battery, per_k


def c1_k_sensitivity() -> pd.DataFrame:
    """Re-solve 2030 C1 from each K-specific pool; retain common SAA seeds and sample size."""
    from battery_triage.m9_twin.pool import load_pool

    prior = pd.read_csv(ROOT / "reports" / "exp5_centers.csv")
    base_row = prior[(prior.case == "base") & (prior.year == 2029)].set_index("center")
    base_row = base_row.loc[net.center_table(0).index]
    base = base_row[["pack_ch", "racks", "workers"]].to_numpy(float)
    initial = net.center_table(0).loc[base_row.index, ["F0", "R0", "B0"]].to_numpy(float)
    rows, centers = [], []
    for k in KS:
        pool_path = K_DIR / "pools" / f"base_K{k}.npz"
        if not pool_path.exists():
            raise FileNotFoundError(pool_path)
        pool = load_pool(str(pool_path))
        cls = saa.pack_classes(pool)
        t0 = time.perf_counter()
        ins = saa.make_instance(2030, cls, N=50, seed=2030, base=base)
        design = saa.solve(ins, time_limit=900, gap=5e-3, duals=True)
        ev = saa.make_instance(2030, cls, N=300, seed=17030, base=base)
        oos = saa.evaluate(ev, design.add, design.a, duals=True)
        total = saa.carry_forward_equipment(base, design.add)
        old = prior[(prior.case == "base") & (prior.year == 2030)].set_index("center")
        old = old.loc[ins.centers, ["pack_ch", "racks", "workers"]].to_numpy(float)
        old_add = saa.equipment_additions(base, old)
        old_assign = np.zeros_like(design.a)
        for j, cid in enumerate(ins.centers):
            for sido in str(prior[(prior.case == "base") & (prior.year == 2030) &
                                  (prior.center == cid)].iloc[0].sido).split(", "):
                if sido in ins.sido:
                    old_assign[ins.sido.index(sido), j] = 1
        old_eval = saa.evaluate(ev, old_add, old_assign, duals=True)
        initial_cost = ins.cost
        rows.append(dict(k=k, pool_n=len(pool["soh"]),
                         add_racks=int(design.add[:, 1].sum()), racks_total=int(total[:, 1].sum()),
                         add_workers=int(design.add[:, 2].sum()), workers_total=int(total[:, 2].sum()),
                         add_pack_channels=int(design.add[:, 0].sum()),
                         annualized_cumulative_cost=saa.annualized_equipment_cost(total, initial, initial_cost),
                         legacy_racks=int(old[:, 1].sum()), legacy_workers=int(old[:, 2].sum()),
                         oos_value=oos["value"], legacy_oos_value=old_eval["value"],
                         oos_delta=oos["value"] - old_eval["value"],
                         lambda_F_mean=float(np.mean(oos["lam"][:, 0])),
                         lambda_M_mean=float(np.mean(oos["lam"][:, 1])),
                         lambda_F_max=float(np.max(oos["lam"][:, 0])),
                         lambda_M_max=float(np.max(oos["lam"][:, 1])),
                         mip_gap=design.gap, solve_seconds=design.sec,
                         elapsed_seconds=time.perf_counter() - t0, train_seed=2030,
                         oos_seed=17030, train_N=50, oos_N=300, commit=commit()))
        table = saa.design_table(ins, design).reset_index(names="center")
        old_lam = old_eval["lam"]
        table["k"] = k
        table["oos_lam_F"] = oos["lam"][:, 0]
        table["oos_lam_M"] = oos["lam"][:, 1]
        table["legacy_lam_F"] = old_lam[:, 0]
        table["legacy_lam_M"] = old_lam[:, 1]
        centers.append(table)
        print(f"K={k}: racks={rows[-1]['racks_total']}, workers={rows[-1]['workers_total']}, "
              f"OOS Δ={rows[-1]['oos_delta']:.1f}, λF={rows[-1]['lambda_F_mean']:.2f}, "
              f"λM={rows[-1]['lambda_M_mean']:.2f}", flush=True)
    out = pd.DataFrame(rows)
    out.to_csv(OUT / "c1_k_reoptimization.csv", index=False)
    pd.concat(centers, ignore_index=True).to_csv(OUT / "c1_k_centers.csv", index=False)
    return out


def c1_operational_effect(reps: int = 30) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Test whether the observed K=600 vs K=2,000 C1 plan change alters operations.

    Both candidate designs are evaluated with the same K=600 pool and the same
    out-of-sample SAA scenarios. This isolates the equipment-plan difference.
    """
    from battery_triage.m9_twin.network_twin import NetConfig, NetTwin, summarize
    from battery_triage.m9_twin.pool import load_pool

    OUT.mkdir(parents=True, exist_ok=True)
    pool_path = K_DIR / "pools" / "base_K600.npz"
    pool = load_pool(str(pool_path)); cls = saa.pack_classes(pool)
    centers_file = pd.read_csv(OUT / "c1_k_centers.csv")
    center_ids = list(net.center_table(0).index)
    legacy = pd.read_csv(ROOT / "reports" / "exp5_centers.csv")
    prev = legacy[(legacy.case == "base") & (legacy.year == 2029)].set_index("center").loc[center_ids]
    base = prev[["pack_ch", "racks", "workers"]].to_numpy(float)
    initial = net.center_table(0).loc[center_ids, ["F0", "R0", "B0"]].to_numpy(float)
    ev = saa.make_instance(2030, cls, N=300, seed=17030, base=base)
    results = []
    for k in (600, 2000):
        tab = centers_file[centers_file.k == k].set_index("center").loc[center_ids]
        total = tab[["pack_ch", "racks", "workers"]].to_numpy(float)
        add = saa.equipment_additions(base, total)
        assignment = np.zeros((len(ev.sido), len(ev.centers)))
        for j, cid in enumerate(center_ids):
            for sido in str(tab.loc[cid, "sido"]).split(", "):
                if sido in ev.sido:
                    assignment[ev.sido.index(sido), j] = 1
        lam = saa.evaluate(ev, add, assignment, duals=True)["lam"]
        annual_cost = saa.annualized_equipment_cost(total, initial, ev.cost)
        equip = {2030: {cid: tuple(int(v) for v in total[j]) for j, cid in enumerate(center_ids)}}
        prices = {2030: {cid: (float(lam[j, 0]), float(lam[j, 1])) for j, cid in enumerate(center_ids)}}
        for rep in range(reps):
            t0 = time.perf_counter()
            twin = NetTwin(NetConfig(policy="P4", routing="R2", start="2030-01-01", days=365,
                                     case="base", equip=equip, lam=prices, module_test_h=8.0),
                           pool, seed=71, rep=rep).run()
            total_kpi, yearly = summarize(twin)
            results.append(dict(k_design=k, rep=rep,
                                net_terminal_per_day=total_kpi["net_terminal_per_day"],
                                net_after_equipment=total_kpi["net_terminal_per_day"]-annual_cost/365,
                                annualized_equipment_cost=annual_cost,
                                racks=int(total[:, 1].sum()), workers=int(total[:, 2].sum()),
                                days_to_label=total_kpi["days_to_label"],
                                over_rate=total_kpi["over_rate"], refused=total_kpi["refused"],
                                storage_max=yearly[0]["storage_max"], utilization_F=yearly[0]["util_F"],
                                utilization_R=yearly[0]["util_R"], seed=71, rep_seed=rep,
                                pool_K=600, oos_N=300, oos_seed=17030,
                                wall_seconds=time.perf_counter()-t0, commit=commit()))
        print(f"C1 K={k} plan operational replay: {reps} reps complete", flush=True)
    raw = pd.DataFrame(results)
    raw.to_csv(OUT / "c1_k_operational_replications.csv", index=False)
    wide = raw.pivot(index="rep", columns="k_design", values="net_after_equipment")
    diff = wide[2000] - wide[600]
    n = len(diff); half = 2.045 * diff.std(ddof=1) / np.sqrt(n)
    summary = pd.DataFrame([dict(comparison="K2000_C1_minus_K600_C1_same_K600_pool",
                                 repetitions=n, mean_delta=float(diff.mean()),
                                 ci95_low=float(diff.mean()-half), ci95_high=float(diff.mean()+half),
                                 mean_rack_delta=int(raw[raw.k_design == 2000].racks.iloc[0] -
                                                     raw[raw.k_design == 600].racks.iloc[0]),
                                 mean_worker_delta=int(raw[raw.k_design == 2000].workers.iloc[0] -
                                                       raw[raw.k_design == 600].workers.iloc[0]))])
    summary.to_csv(OUT / "c1_k_operational_summary.csv", index=False)
    return raw, summary


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    if len(sys.argv) > 1 and sys.argv[1] == "ops":
        raw, summary = c1_operational_effect(int(sys.argv[2]) if len(sys.argv) > 2 else 30)
        print(summary.to_string(index=False))
        return
    battery, regret = voi_regret()
    c1 = c1_k_sensitivity()
    kpi = pd.read_csv(K_DIR / "kpi_by_k.csv")
    agreement = pd.read_csv(K_DIR / "voi_k_agreement.csv")
    manifest = {
        "commit": commit(),
        "issue16_baseline": "24 modules; sigma=0.023; minimum-module pack SOH; no default changes",
        "reused_experiment": str(K_DIR.relative_to(ROOT)),
        "reused_pool_ks": list(KS),
        "reused_voi_rows": int(pd.read_csv(K_DIR / "voi_k_cases.csv").shape[0]),
        "reused_twin_reps": int(pd.read_csv(K_DIR / "twin_k_reps.csv").shape[0]),
        "new_regret_rows": int(len(battery)),
        "new_c1_k_rows": int(len(c1)),
        "voi_source_sha256": sha256(K_DIR / "voi_k_cases.csv"),
        "twin_source_sha256": sha256(K_DIR / "twin_k_reps.csv"),
        "kpi_source_sha256": sha256(K_DIR / "kpi_by_k.csv"),
        "agreement_source_sha256": sha256(K_DIR / "voi_k_agreement.csv"),
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print("\nDecision regret (K=5,000 cross-seed mean proxy):")
    print(regret.to_string(index=False))
    print("\nC1 re-optimization by K:")
    print(c1.to_string(index=False))
    print("\nExisting operational KPI rows:", len(kpi), "; VOI agreement strata:", len(agreement))


if __name__ == "__main__":
    main()
