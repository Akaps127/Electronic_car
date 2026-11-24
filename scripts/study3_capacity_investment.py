"""Study 3: scenario-specific capacity investment comparisons using M9 and C1.

Runs only additional flow-price and failure-storage cells; existing 15-C price/time
and 7-year cash-flow results remain immutable and are cited as prior evidence.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import subprocess
import time
from pathlib import Path

import numpy as np
import pandas as pd

from battery_triage.m10_network import network as net, saa
from battery_triage.study3_capacity_investment import (
    paired_delta,
    scale_instance_demand,
    select_mode_rows,
    standardize_reused_price_rows,
)

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "study3"
POOL_PATH = ROOT / "data" / "derived" / "twin_pools" / "net_base.npz"
YEARS_PLAN = ROOT / "reports" / "exp5_centers.csv"
S1_STORAGE = {"KECO_SH": 1253, "KECO_HS": 1253, "KECO_JE": 1253, "KECO_DS": 1252, "POHANG": 3000}


def _sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _commit() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    except Exception:
        return "unavailable"


def _assignment(frame: pd.DataFrame, instance: saa.Instance) -> np.ndarray:
    assignment = np.zeros((len(instance.sido), len(instance.centers)))
    for j, center in enumerate(instance.centers):
        for province in str(frame.loc[center, "sido"]).split(", "):
            if province in instance.sido:
                assignment[instance.sido.index(province), j] = 1.0
    return assignment


def _scenario_design(pool: dict, demand_mult: float, price_mult: float,
                     storage_mult: float = 1.0, module_test_h: float = 8.0):
    plan = pd.read_csv(YEARS_PLAN)
    centers = list(net.center_table(0).index)
    initial = net.center_table(0).loc[centers, ["F0", "R0", "B0"]].to_numpy(float)
    prior = plan[(plan.case == "base") & (plan.year == 2029)].set_index("center").loc[centers]
    base = prior[["pack_ch", "racks", "workers"]].to_numpy(float)
    classes = saa.pack_classes(pool)
    source = saa.make_instance(2030, classes, N=50, seed=2030, base=base,
                               rack_cost_mult=price_mult, module_test_h=module_test_h)
    instance = scale_instance_demand(source, demand_mult)
    instance.storage = np.array([S1_STORAGE[c] for c in centers], dtype=float) * storage_mult
    design = saa.solve(instance, time_limit=900, gap=5e-3, duals=True)
    total = saa.carry_forward_equipment(base, design.add)
    invest_eval = saa.evaluate(instance, design.add, design.a, duals=True)

    current = saa.make_instance(2030, classes, N=50, seed=2030,
                                base=initial, rack_cost_mult=price_mult, module_test_h=module_test_h)
    current = scale_instance_demand(current, demand_mult)
    current.storage = instance.storage.copy()
    current_assignment = saa.nearest_assignment(current)
    current_eval = saa.evaluate(current, np.zeros_like(initial), current_assignment, duals=True)
    arms = {
        "A_current_P4R2": dict(equip=initial, assignment=current_assignment,
                               lam=current_eval["lam"], annual_cost=0.0),
        "C_reoptimized_C1_P4R2": dict(equip=total, assignment=design.a,
                                      lam=invest_eval["lam"],
                                      annual_cost=saa.annualized_equipment_cost(total, initial, source.cost)),
    }
    return source, instance, design, arms


def _run_cell(pool: dict, *, mode: str, demand_mult: float, price_mult: float,
              fail: float, storage_mult: float, reps: int, existing: pd.DataFrame) -> pd.DataFrame:
    from battery_triage.m9_twin.network_twin import NetConfig, NetTwin, summarize

    source, instance, design, arms = _scenario_design(pool, demand_mult, price_mult, storage_mult)
    condition = (f"flow_{demand_mult:g}_price_{price_mult:g}" if mode == "flow_price" else
                 f"fail_{fail:g}_storage_{storage_mult:g}")
    rows = existing.to_dict("records")
    have = {(str(r["arm"]), int(r["rep"])) for r in rows if str(r.get("condition")) == condition}
    storage = {c: int(S1_STORAGE[c] * storage_mult) for c in instance.centers}
    equip_by_arm, assign_by_arm, lambda_by_arm = {}, {}, {}
    for arm, values in arms.items():
        equip_by_arm[arm] = {2030: {c: tuple(int(x) for x in values["equip"][j])
                                     for j, c in enumerate(instance.centers)}}
        assign_by_arm[arm] = {2030: values["assignment"]}
        lambda_by_arm[arm] = {2030: {c: tuple(float(x) for x in values["lam"][j])
                                      for j, c in enumerate(instance.centers)}}
    for rep in range(reps):
        for arm, values in arms.items():
            if (arm, rep) in have:
                continue
            start = time.perf_counter()
            twin = NetTwin(NetConfig(policy="P4", routing="R2", start="2030-01-01", days=365,
                                     case="base", volume=demand_mult, equip=equip_by_arm[arm],
                                     assign=assign_by_arm[arm], lam=lambda_by_arm[arm], p_fail=fail,
                                     storage=storage, module_test_h=8.0),
                           pool, seed=71, rep=rep).run()
            totals, annual = summarize(twin)
            net_after = float(totals["net_terminal_per_day"] - values["annual_cost"] / 365.0)
            rows.append(dict(mode=mode, condition=condition, demand_mult=demand_mult,
                             rack_price_mult=price_mult, p_fail=fail, storage_mult=storage_mult,
                             arm=arm, rep=rep, net_terminal_per_day=totals["net_terminal_per_day"],
                             annualized_equipment_cost=values["annual_cost"], net_after_equipment=net_after,
                             days_to_label=totals["days_to_label"], unlabelled_end=totals["unlabelled_end"],
                             refused=totals["refused"], util_F=annual[0]["util_F"], util_R=annual[0]["util_R"],
                             storage_max=annual[0]["storage_max"], seed=71, rep_seed=rep,
                             c1_mip_gap=design.gap, c1_solve_seconds=design.sec,
                             source_pool_sha256=_sha(POOL_PATH), commit=_commit(),
                             wall_seconds=time.perf_counter() - start,
                             evidence_source="new_study3_m9_paired"))
            pd.DataFrame(rows).drop_duplicates(["condition", "arm", "rep"], keep="last").to_csv(
                OUT / "replications.csv", index=False)
            print(f"{condition}: rep {rep + 1}/{reps}, {arm} complete", flush=True)
    return pd.DataFrame(rows).drop_duplicates(["condition", "arm", "rep"], keep="last")


def _summarize(raw: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for condition, group in raw.groupby("condition", sort=True):
        current = group[group.arm == "A_current_P4R2"]
        invest = group[group.arm == "C_reoptimized_C1_P4R2"]
        if current.empty or invest.empty:
            continue
        result = paired_delta(current, invest, value="net_after_equipment")
        rows.append(dict(condition=condition, demand_mult=group.demand_mult.iloc[0],
                         rack_price_mult=group.rack_price_mult.iloc[0], p_fail=group.p_fail.iloc[0],
                         storage_mult=group.storage_mult.iloc[0], current_mean=current.net_after_equipment.mean(),
                         investment_mean=invest.net_after_equipment.mean(), **result,
                         mean_delay_current=current.days_to_label.mean(),
                         mean_delay_investment=invest.days_to_label.mean(),
                         mean_refused_current=current.refused.mean(), mean_refused_investment=invest.refused.mean(),
                         annualized_cost_mean=invest.annualized_equipment_cost.mean()))
    return pd.DataFrame(rows)


def run(mode: str, reps: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    from battery_triage.m9_twin.pool import load_pool

    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / "replications.csv"
    raw = pd.read_csv(path) if path.exists() else pd.DataFrame()
    pool = load_pool(str(POOL_PATH))
    if mode == "flow_price":
        cells = [(flow, price, 0.05, 1.0) for flow in (0.75, 1.0, 1.25, 1.5, 2.0)
                 for price in (0.5, 1.0, 1.5, 2.0)]
    elif mode == "robustness":
        cells = [(1.0, 1.0, fail, storage) for fail in (0.0, 0.05, 0.10)
                 for storage in (0.75, 1.0, 1.5)]
    else:
        raise ValueError(f"unsupported mode: {mode}")
    for flow, price, fail, storage in cells:
        # Reuse the verified 15-C base-volume/8-hour price grid; add rows without changing source files.
        cond = f"flow_{flow:g}_price_{price:g}" if mode == "flow_price" else f"fail_{fail:g}_storage_{storage:g}"
        if mode == "flow_price" and flow == 1.0 and cond not in set(raw.get("condition", [])):
            source_path = ROOT / "reports" / "exp15c" / "break_even_combined_replications.csv"
            source = pd.read_csv(source_path)
            selected = source[(source.module_test_h == 8.0) & (source.rack_cost_mult == price) &
                              source.config.isin(["A_current_P4R2", "C_reoptimized_C1_P4R2"])]
            if not selected.empty:
                converted = standardize_reused_price_rows(selected.rename(columns={"config": "arm"}))
                converted["mode"] = mode; converted["demand_mult"] = flow; converted["p_fail"] = fail
                converted["storage_mult"] = storage
                converted["net_after_equipment"] = converted["net_after_equipment"]
                converted["evidence_source"] = "reused_issue15c_price_time"
                converted["condition"] = cond
                raw = pd.concat([raw, converted], ignore_index=True, sort=False)
                raw.drop_duplicates(["condition", "arm", "rep"], keep="last").to_csv(path, index=False)
                print(f"{cond}: reused {selected.rep.nunique()} paired 15-C runs", flush=True)
                continue
        raw = _run_cell(pool, mode=mode, demand_mult=flow, price_mult=price, fail=fail,
                        storage_mult=storage, reps=reps, existing=raw)
    summary = _summarize(select_mode_rows(raw, mode))
    summary.to_csv(OUT / f"{mode}_paired_summary.csv", index=False)
    manifest = {"mode": mode, "requested_reps": reps, "created_at": dt.datetime.now().isoformat(timespec="seconds"),
                "seed": 71, "years": [2030], "policy": "P4", "routing": "R2",
                "c1_train_N": 50, "pool_sha256": _sha(POOL_PATH), "commit": _commit(),
                "source_15c_manifest_sha256": _sha(ROOT / "reports" / "exp15c" / "manifest.json"),
                "annualized_cost_in_primary_net": True,
                "new_reoptimized_design_per_flow_price_storage_cell": True,
                "sampled_conditions": [(f, p, fail, storage) for f, p, fail, storage in cells]}
    (OUT / f"{mode}_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return raw, summary


def analyze_existing() -> None:
    """Rebuild paired summaries from checkpointed runs without rerunning the twin."""
    path = OUT / "replications.csv"
    raw = pd.read_csv(path)
    if "rack_cost_mult" in raw.columns:
        raw = standardize_reused_price_rows(raw)
        raw.to_csv(path, index=False)
    for mode in sorted(raw["mode"].dropna().unique()):
        selected = select_mode_rows(raw, mode)
        summary = _summarize(selected)
        summary.to_csv(OUT / f"{mode}_paired_summary.csv", index=False)
        manifest = {"mode": mode, "rebuild_only": True, "created_at": dt.datetime.now().isoformat(timespec="seconds"),
                    "seed": 71, "years": [2030], "pool_sha256": _sha(POOL_PATH),
                    "source_replications_sha256": _sha(path), "analysis_script_sha256": _sha(Path(__file__)),
                    "commit": _commit(), "rows": len(selected),
                    "repetitions_by_condition": selected.groupby("condition").rep.nunique().to_dict(),
                    "note": "Statistics rebuilt from checkpointed per-replication rows; no simulations rerun."}
        (OUT / f"{mode}_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("flow_price", "robustness", "analyze"), required=True)
    parser.add_argument("--reps", type=int, default=5)
    args = parser.parse_args()
    if args.mode == "analyze":
        analyze_existing()
        return
    if args.reps < 2:
        parser.error("--reps must be at least 2 for paired confidence intervals")
    _, summary = run(args.mode, args.reps)
    print(summary.to_string(index=False))


if __name__ == "__main__":
    main()
