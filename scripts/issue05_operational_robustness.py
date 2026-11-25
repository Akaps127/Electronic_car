"""Issue 05 follow-up: capacity allocation and external outsourcing robustness.

All outputs are isolated under reports/review/issue05_operational_robustness/.
This script reuses the established 2027-2033 pool, C1 plan, and issue06 runner
helpers; it does not edit shared simulation or policy code.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import multiprocessing as mp
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import t

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import exp9_storage_capacity as issue06  # noqa: E402

OUT = ROOT / "reports" / "review" / "issue05_operational_robustness"
POOL_PATH = ROOT / "data" / "derived" / "twin_pools" / "net_base.npz"
YEARS = issue06.YEARS
DAYS = issue06.DAYS
POLICIES = issue06.POLICIES
BASE = {"KECO_SH": 1253, "KECO_HS": 1253, "KECO_JE": 1253, "KECO_DS": 1252, "POHANG": 3000}
HIST = {"KECO_SH": 1097, "KECO_HS": 636, "KECO_JE": 1320, "KECO_DS": 400}


def _scaled_capacity(values: dict[str, int], total: int) -> dict[str, int]:
    """Largest-remainder allocation, deterministic on ties, preserving total."""
    ids = list(values)
    weights = np.array([values[k] for k in ids], dtype=float)
    quotas = weights / weights.sum() * total
    result = np.floor(quotas).astype(int)
    order = sorted(range(len(ids)), key=lambda i: (-(quotas[i] - result[i]), ids[i]))
    for i in order[: total - int(result.sum())]:
        result[i] += 1
    return dict(zip(ids, result.tolist()))


def capacity_scenarios() -> dict[str, dict[str, int]]:
    # A3 is prespecified as +50% of disclosed KECO capacities; Pohang stays fixed.
    a1 = {**_scaled_capacity(HIST, 5011), "POHANG": 3000}
    a2 = {**HIST, "POHANG": 3000}
    a3 = {k: (3 * v + 1) // 2 for k, v in HIST.items()} | {"POHANG": 3000}
    return {"A0_equal_5011": BASE, "A1_weighted_5011": a1, "A2_disclosed_3453": a2, "A3_disclosed_plus50": a3}


_POOL = None
_INPUTS = None


def _run_one(job):
    global _POOL, _INPUTS
    if _POOL is None:
        from battery_triage.m9_twin.pool import load_pool
        _POOL = load_pool(str(POOL_PATH))
    if _INPUTS is None:
        _INPUTS = issue06._inputs()
    from battery_triage.m9_twin.network_twin import NetConfig, NetTwin, summarize

    scenario, policy_key, rep = job
    equipment, assignment, lam_des, _, costs = _INPUTS
    policy, routing = POLICIES[policy_key]
    caps = capacity_scenarios()[scenario]
    equip_cost = float(np.mean([costs[y] for y in YEARS]) / 365.0)
    kw = dict(policy=policy, routing=routing, case="base", start="2027-01-01", days=DAYS,
              equip=equipment, assign=assignment, lam=lam_des, storage=caps)
    started = time.time()
    tw = NetTwin(NetConfig(**kw), _POOL, seed=71, rep=rep).run()
    total, yearly = summarize(tw)
    T = DAYS * 24.0
    refused = tw.refused
    gross = np.array([float(r[2] + tw.cfg.c_out) for r in refused], dtype=float)
    times = np.array([float(r[0]) for r in refused], dtype=float)
    pending = {}
    for delay in (14, 30):
        # Existing monthly sale dispatch + 28-day lead is retained. External value
        # is recognized only when that dispatch falls inside the 7-year horizon.
        realized = np.array([tw.ship_time(x + delay * 24.0) <= T for x in times], dtype=bool)
        pending[delay] = {
            "count": int((~realized).sum()),
            "gross": float(gross[~realized].sum()),
            "realized_gross": float(gross[realized].sum()),
        }
    total.update({
        "scenario": scenario, "rep": rep, "policy_label": policy_key,
        "equip_cost_per_day": equip_cost,
        "net_after_equip": total["net_per_day"] - equip_cost,
        "net_terminal_after_equip": total["net_terminal_per_day"] - equip_cost,
        "outsourced_cost": len(refused) * tw.cfg.c_out,
        "outsourced_transport": float(sum(r[3] for r in refused)),
        "outsourced_value_before_cost": float(gross.sum()),
        "outsourced_net_margin": float(sum(r[2] for r in refused)),
        "outsourced_rate": len(refused) / max(1, total["arrivals"]),
        "pending_14_count": pending[14]["count"], "pending_14_gross": pending[14]["gross"],
        "pending_30_count": pending[30]["count"], "pending_30_gross": pending[30]["gross"],
        "realized_14_gross": pending[14]["realized_gross"],
        "realized_30_gross": pending[30]["realized_gross"],
        "wall_seconds": time.time() - started,
    })
    year_rows = []
    for row in yearly:
        year_rows.append({**row, "scenario": scenario, "rep": rep, "policy_label": policy_key,
                          "equip_cost_per_day": equip_cost,
                          "net_after_equip_per_day": row["net_per_day"] - equip_cost})
    center_rows = issue06._yearly_center_rows(tw, scenario, policy_key, rep, caps, yearly)
    return total, year_rows, center_rows


def _ci(values):
    x = np.asarray(values, dtype=float)
    mean = float(np.mean(x))
    half = float(t.ppf(0.975, len(x) - 1) * np.std(x, ddof=1) / np.sqrt(len(x))) if len(x) > 1 else np.nan
    return mean, mean - half, mean + half


def _sensitivity(totals: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for r in totals.to_dict("records"):
        base_terminal = r["net_terminal_after_equip"]
        base_no_terminal = r["net_after_equip"]
        gross = r["outsourced_value_before_cost"]
        count = r["refused"]
        rows.append({"scenario": r["scenario"], "policy_label": r["policy_label"], "rep": r["rep"],
                     "assumption": "baseline", "net_terminal_after_equip": base_terminal,
                     "net_after_equip": base_no_terminal, "outsourced_count": count,
                     "outsourced_gross_value": gross})
        for haircut in (0.05, 0.10, 0.20):
            rows.append({"scenario": r["scenario"], "policy_label": r["policy_label"], "rep": r["rep"],
                         "assumption": f"value_haircut_{int(haircut*100)}pct", "net_terminal_after_equip": base_terminal - haircut*gross/DAYS,
                         "net_after_equip": base_no_terminal - haircut*gross/DAYS,
                         "outsourced_count": count, "outsourced_gross_value": gross})
        for fee in (675, 900):
            delta = (fee - 450) * count / DAYS
            rows.append({"scenario": r["scenario"], "policy_label": r["policy_label"], "rep": r["rep"],
                         "assumption": f"fee_{fee}_usd", "net_terminal_after_equip": base_terminal - delta,
                         "net_after_equip": base_no_terminal - delta,
                         "outsourced_count": count, "outsourced_gross_value": gross})
        for delay in (14, 30):
            if pd.notna(r.get(f"pending_{delay}_gross", np.nan)):
                delta = r[f"pending_{delay}_gross"] / DAYS
                rows.append({"scenario": r["scenario"], "policy_label": r["policy_label"], "rep": r["rep"],
                             "assumption": f"delay_{delay}_days", "net_terminal_after_equip": base_terminal - delta,
                             "net_after_equip": base_no_terminal - delta,
                             "outsourced_count": count, "outsourced_gross_value": gross,
                             "pending_count": r[f"pending_{delay}_count"], "pending_gross_value": r[f"pending_{delay}_gross"]})
        if r["scenario"] == "A2_disclosed_3453":
            # Integrated stress: 20% haircut on value realized by the horizon,
            # no credit for externally pending value, $900 fee charged at referral.
            pending = r["pending_30_gross"]
            loss = (0.20 * (gross - pending) + pending + (900 - 450) * count) / DAYS
            rows.append({"scenario": r["scenario"], "policy_label": r["policy_label"], "rep": r["rep"],
                         "assumption": "integrated_20pct_900usd_30d", "net_terminal_after_equip": base_terminal - loss,
                         "net_after_equip": base_no_terminal - loss,
                         "outsourced_count": count, "outsourced_gross_value": gross,
                         "pending_count": r["pending_30_count"], "pending_gross_value": pending})
    return pd.DataFrame(rows)


def make_figures():
    import matplotlib.pyplot as plt
    from battery_triage import viz

    viz.setup()
    summary = pd.read_csv(OUT / "capacity_summary.csv")
    order = ["A0_equal_5011", "A1_weighted_5011", "A2_disclosed_3453", "A3_disclosed_plus50"]
    labels = ["A0 equal\n5,011 KECO", "A1 weighted\n5,011 KECO", "A2 disclosed\n3,453 KECO", "A3 +50%\n5,180 KECO"]
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.8), sharex=True)
    for ax, metric, title in [
        (axes[0], "net_terminal_after_equip", "종료 재고가치 포함 순이익"),
        (axes[1], "net_after_equip", "종료 재고가치 제외 순이익"),
    ]:
        for policy, offset, color, name in [("P0_R1", -0.18, viz.BASELINE_GRAY, "P0/R1"),
                                             ("P4_R2", 0.18, viz.CATEGORICAL[3], "P4+R2")]:
            g = summary[summary.policy_label == policy].set_index("scenario").loc[order]
            means = g[f"{metric}_mean"].to_numpy()
            lo = means - g[f"{metric}_ci95_low"].to_numpy()
            hi = g[f"{metric}_ci95_high"].to_numpy() - means
            x = np.arange(len(order)) + offset
            ax.bar(x, means, width=0.34, color=color, label=name, zorder=3)
            ax.errorbar(x, means, yerr=np.vstack([lo, hi]), fmt="none", ecolor="#222222", capsize=3, lw=1, zorder=4)
        ax.set_xticks(np.arange(len(order)), labels)
        ax.set_ylabel("USD / day")
        viz.titled(ax, title, "C1 연환산 설비비 차감 · 30회 평균과 95% t 구간")
        ax.axhline(0, color=viz.GRID, lw=0.8, zorder=1)
    axes[0].legend(loc="upper right")
    fig.tight_layout()
    viz.source_note(fig, "Issue 05 operational robustness; seed 71")
    viz.save(fig, "issue05_capacity_policy", OUT)
    plt.close(fig)

    sens = pd.read_csv(OUT / "outsourcing_sensitivity_summary.csv")
    sens = sens[sens.scenario == "A2_disclosed_3453"]
    order_s = ["baseline", "value_haircut_20pct", "fee_900_usd", "delay_30_days", "integrated_20pct_900usd_30d"]
    labels_s = ["기준", "위탁가치\n−20%", "위탁비\n$900", "평가지연\n30일", "통합 보수조건"]
    fig, ax = plt.subplots(figsize=(10, 5))
    for policy, color, name in [("P0_R1", viz.BASELINE_GRAY, "P0/R1"),
                                ("P4_R2", viz.CATEGORICAL[3], "P4+R2")]:
        g = sens[sens.policy_label == policy].set_index("assumption").loc[order_s]
        means = g["net_terminal_after_equip_mean"].to_numpy()
        lo = means - g["net_terminal_after_equip_ci95_low"].to_numpy()
        hi = g["net_terminal_after_equip_ci95_high"].to_numpy() - means
        x = np.arange(len(order_s)) + (-0.06 if policy == "P0_R1" else 0.06)
        ax.errorbar(x, means, yerr=np.vstack([lo, hi]), marker="o", capsize=3, color=color, label=name)
        for xi, yi in zip(x, means):
            ax.annotate(f"${yi/1000:.1f}k", (xi, yi), xytext=(0, 8), textcoords="offset points", ha="center", fontsize=8)
    ax.set_xticks(np.arange(len(order_s)), labels_s)
    ax.set_ylabel("종료 재고가치 포함 순이익 (USD/일)")
    viz.titled(ax, "위탁 가정을 보수화해도 P4+R2 우위 유지", "A2 공개용량 · C1 설비비 차감 · 30 paired 반복 · 평균과 95% t 구간")
    ax.legend(loc="upper left")
    fig.tight_layout()
    viz.source_note(fig, "위탁비는 의뢰 시점에 1회 부과")
    viz.save(fig, "issue05_outsourcing_sensitivity", OUT)
    plt.close(fig)


def _summarize_rows(frame: pd.DataFrame, keys: list[str], value_cols: list[str]) -> pd.DataFrame:
    out = []
    for key, group in frame.groupby(keys, dropna=False):
        key = key if isinstance(key, tuple) else (key,)
        row = dict(zip(keys, key))
        row["reps"] = len(group)
        for metric in value_cols:
            mean, lo, hi = _ci(group[metric])
            row[f"{metric}_mean"], row[f"{metric}_ci95_low"], row[f"{metric}_ci95_high"] = mean, lo, hi
        out.append(row)
    return pd.DataFrame(out)


def paired_summary(frame: pd.DataFrame, group_cols: list[str], metric: str) -> pd.DataFrame:
    rows = []
    group_cols = [c for c in group_cols if c in frame.columns]
    for key, group in frame.groupby(group_cols, dropna=False):
        key = key if isinstance(key, tuple) else (key,)
        ids = dict(zip(group_cols, key))
        pivot = group.pivot(index="rep", columns="policy_label", values=metric).dropna()
        diffs = pivot["P4_R2"] - pivot["P0_R1"]
        mean, lo, hi = _ci(diffs)
        rows.append({**ids, "metric": metric, "paired_reps": len(diffs), "P4_R2_minus_P0_R1_mean": mean,
                     "ci95_low": lo, "ci95_high": hi, "wins": int((diffs > 0).sum())})
    return pd.DataFrame(rows)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def rebuild_sensitivity_outputs():
    totals = pd.read_csv(OUT / "replications.csv")
    sens = _sensitivity(totals)
    sens.to_csv(OUT / "outsourcing_sensitivity_replications.csv", index=False)
    summary = _summarize_rows(sens, ["scenario", "assumption", "policy_label"],
                              ["net_terminal_after_equip", "net_after_equip"])
    summary.to_csv(OUT / "outsourcing_sensitivity_summary.csv", index=False)
    paired_summary(sens, ["scenario", "assumption"], "net_terminal_after_equip").to_csv(
        OUT / "outsourcing_policy_paired.csv", index=False)
    manifest_path = OUT / "run_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["script_sha256"] = sha256(Path(__file__))
    manifest["fresh_simulation_runs"] = 180
    manifest["reused_issue06_baseline_runs"] = 60
    manifest["simulation_elapsed_seconds_reported"] = 1391
    manifest["post_run_script_update"] = "Only sensitivity baseline rows, manifest hashes, and plotting/rebuild helpers were added after simulation; NetTwin simulation logic and raw replication rows were unchanged."
    manifest["shared_simulation_code_sha256"] = {
        "scripts/exp9_storage_capacity.py": sha256(ROOT / "scripts" / "exp9_storage_capacity.py"),
        "src/battery_triage/m9_twin/network_twin.py": sha256(ROOT / "src" / "battery_triage" / "m9_twin" / "network_twin.py"),
    }
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    make_figures()


def run(reps: int = 30, workers: int = 8):
    OUT.mkdir(parents=True, exist_ok=True)
    # A0 is the exact issue06 S1 baseline; reuse its complete 30 paired runs.
    # New simulations are only the three allocation/volume conditions.
    jobs = [(s, p, rep) for s in list(capacity_scenarios())[1:] for p in POLICIES for rep in range(reps)]
    started = time.time()
    results = []
    with mp.Pool(workers) as pool:
        for n, result in enumerate(pool.imap_unordered(_run_one, jobs), start=1):
            results.append(result)
            if n % 10 == 0 or n == len(jobs):
                print(f"[{n}/{len(jobs)}] {time.time()-started:.0f}s", flush=True)
    totals = pd.DataFrame([x[0] for x in results])
    baseline = pd.read_csv(ROOT / "reports" / "issue06_storage" / "replications.csv")
    baseline = baseline[baseline.scenario == "S1_current"].copy()
    baseline["scenario"] = "A0_equal_5011"
    baseline["outsourced_rate"] = baseline.refused / baseline.arrivals
    for c in ("pending_14_count", "pending_14_gross", "pending_30_count", "pending_30_gross", "realized_14_gross", "realized_30_gross"):
        baseline[c] = np.nan
    totals = pd.concat([baseline, totals], ignore_index=True).sort_values(["scenario", "policy_label", "rep"])
    yearly = pd.DataFrame([row for x in results for row in x[1]])
    old_yearly = pd.read_csv(ROOT / "reports" / "issue06_storage" / "yearly.csv")
    old_yearly = old_yearly[old_yearly.scenario == "S1_current"].copy()
    old_yearly["scenario"] = "A0_equal_5011"
    yearly = pd.concat([old_yearly, yearly], ignore_index=True).sort_values(["scenario", "policy_label", "rep", "year"])
    centers = pd.DataFrame([row for x in results for row in x[2]])
    old_centers = pd.read_csv(ROOT / "reports" / "issue06_storage" / "center_yearly.csv")
    old_centers = old_centers[old_centers.scenario == "S1_current"].copy()
    old_centers["scenario"] = "A0_equal_5011"
    centers = pd.concat([old_centers, centers], ignore_index=True).sort_values(["scenario", "policy_label", "rep", "year", "center"])
    sens = _sensitivity(totals)
    totals.to_csv(OUT / "replications.csv", index=False)
    yearly.to_csv(OUT / "yearly.csv", index=False)
    centers.to_csv(OUT / "center_yearly.csv", index=False)
    sens.to_csv(OUT / "outsourcing_sensitivity_replications.csv", index=False)
    _summarize_rows(totals, ["scenario", "policy_label"], ["net_after_equip", "net_terminal_after_equip", "refused", "outsourced_rate", "outsourced_cost", "outsourced_transport", "outsourced_value_before_cost", "days_to_label", "unlabelled_end", "storage_end"]).to_csv(OUT / "capacity_summary.csv", index=False)
    pair = pd.concat([paired_summary(totals, ["scenario"], "net_terminal_after_equip"),
                      paired_summary(totals, ["scenario"], "net_after_equip")], ignore_index=True)
    pair.to_csv(OUT / "capacity_policy_paired.csv", index=False)
    sens_summary = _summarize_rows(sens, ["scenario", "assumption", "policy_label"], ["net_terminal_after_equip", "net_after_equip"])
    sens_summary.to_csv(OUT / "outsourcing_sensitivity_summary.csv", index=False)
    paired_summary(sens, ["scenario", "assumption"], "net_terminal_after_equip").to_csv(OUT / "outsourcing_policy_paired.csv", index=False)

    base = totals[totals.scenario == "A0_equal_5011"].set_index(["policy_label", "rep"])
    capacity_deltas = totals[totals.scenario != "A0_equal_5011"].copy()
    for metric in ("net_terminal_after_equip", "net_after_equip", "refused", "days_to_label", "unlabelled_end"):
        capacity_deltas[f"delta_{metric}_vs_A0"] = [r[metric] - base.loc[(r.policy_label, r.rep), metric] for _, r in capacity_deltas.iterrows()]
    capacity_deltas.to_csv(OUT / "capacity_changes_vs_A0_replications.csv", index=False)
    _summarize_rows(capacity_deltas, ["scenario", "policy_label"], ["delta_net_terminal_after_equip_vs_A0", "delta_net_after_equip_vs_A0", "delta_refused_vs_A0", "delta_days_to_label_vs_A0", "delta_unlabelled_end_vs_A0"]).to_csv(OUT / "capacity_changes_vs_A0_summary.csv", index=False)

    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    manifest = {
        "created_utc": dt.datetime.now(dt.timezone.utc).isoformat(), "git_head": head,
        "worktree_dirty_at_run": True, "script_sha256": sha256(Path(__file__)),
        "inputs_sha256": {str(p.relative_to(ROOT)): sha256(p) for p in [POOL_PATH, ROOT / "reports/exp5_centers.csv", ROOT / "reports/exp5_plan.csv", ROOT / "reports/issue06_storage/replications.csv"]},
        "seed": 71, "replication_ids": list(range(reps)), "policies": POLICIES,
        "capacities": capacity_scenarios(), "days": DAYS,
        "shared_conditions": "base 2027-2033 demand, net_base.npz pool, C1 equipment and design duals, issue06 accounting",
        "outsourcing_accounting": "post-hoc; quality haircuts and fees do not affect routing; delay shifts revenue recognition to existing monthly sale dispatch after evaluation delay; referral fee and inbound transport charged at referral; no external terminal value for delayed sales after horizon",
    }
    (OUT / "run_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    make_figures()
    print(f"Saved {len(totals)} replications to {OUT}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--reps", type=int, default=30)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--plots-only", action="store_true")
    args = parser.parse_args()
    if args.plots_only:
        rebuild_sensitivity_outputs()
    else:
        run(args.reps, args.workers)
