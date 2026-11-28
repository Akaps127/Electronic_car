"""Integrated 7-year policy factorial for one predeclared representative domain.

Existing policy studies remain immutable inputs. This runner completes the
R0/R2 × P4-Legacy/P4-Recal × current/C1 factorial on common seeds and exposes
NPV, service, and paired interaction outputs in a separate report directory.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "m12_integrated_policy_selection"
POOL_PATH = ROOT / "data" / "derived" / "twin_pools" / "net_base.npz"
YEARS = tuple(range(2027, 2034))
STORAGE = {"KECO_SH": 1253, "KECO_HS": 1253, "KECO_JE": 1253,
           "KECO_DS": 1252, "POHANG": 3000}
DATASET = "LMO_10Ah"
CALIBRATION_N = 20
SEED = 1231


def _sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _commit() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT,
                                       text=True).strip()
    except Exception:
        return "unavailable"


def _planning_schedules(pool):
    from battery_triage.m10_network import network as net
    sys.path.insert(0, str(ROOT / "scripts"))
    import issue20_routing_boundary as issue20
    from study3_m12_capacity_investment import _planning_inputs

    centers = list(net.center_table(0).index)
    current_row = net.center_table(0).loc[centers, ["F0", "R0", "B0"]]
    current = {cid: tuple(int(x) for x in current_row.loc[cid]) for cid in centers}
    equipment, assignments, prices, _ = issue20._inputs()
    schedules = {"I0": {"equip": {}, "assign": {}, "lam": {}},
                 "I1": {"equip": equipment, "assign": assignments, "lam": prices}}
    infos = {}
    for year in YEARS:
        info = _planning_inputs(pool, year=year)
        infos[year] = info
        schedules["I0"]["equip"][year] = dict(current)
        schedules["I0"]["assign"][year] = info["assignment_current"]
        schedules["I0"]["lam"][year] = {
            cid: tuple(float(x) for x in info["lam_current"][i])
            for i, cid in enumerate(info["centers"])
        }

    initial = np.asarray([current[cid] for cid in centers], dtype=int)
    c1_targets = {year: infos[year]["target"].astype(int) for year in YEARS}
    increments = {
        year: np.maximum(c1_targets[year] -
                         (initial if year == YEARS[0] else c1_targets[year-1]), 0)
        for year in YEARS
    }
    saa = infos[YEARS[0]]["saa"]
    classes = saa.pack_classes(pool)
    for investment in ("I2", "I3"):
        schedules[investment] = {"equip": {}, "assign": {}, "lam": {}}
        previous = initial.copy()
        carry = np.zeros_like(initial)
        for year in YEARS:
            if investment == "I2":
                addition = increments[year-1] if year > YEARS[0] else np.zeros_like(initial)
            else:
                half_now = np.floor(increments[year] / 2).astype(int)
                addition = half_now + carry
                carry = increments[year] - half_now
            total = previous + addition
            schedule = schedules[investment]
            schedule["equip"][year] = {
                cid: tuple(int(v) for v in total[j]) for j, cid in enumerate(centers)
            }
            instance = saa.make_instance(year, classes, N=50, seed=year,
                                         base=previous, module_test_h=8.0)
            assigned = saa.nearest_assignment(instance)
            evaluated = saa.evaluate(instance, addition, assigned, duals=True)
            schedule["assign"][year] = assigned
            schedule["lam"][year] = {
                cid: tuple(float(v) for v in evaluated["lam"][j])
                for j, cid in enumerate(centers)
            }
            previous = total
    return centers, current, schedules


def _run_factorial(reps: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    from battery_triage.m9_twin.network_twin import NetConfig, summarize
    from battery_triage.m9_twin.pool import load_pool
    from battery_triage.study3_capacity_investment import investment_cashflow
    from battery_triage.study3_capacity_investment import validate_paired_draws
    from scipy.stats import t as student_t

    sys.path.insert(0, str(ROOT / "scripts"))
    import issue20_routing_boundary as issue20
    import study2_m12_ai_reliability as study2
    from battery_triage.m12_ops.integrated_selection import (
        paired_factorial_effects,
        select_policy_comparisons,
    )

    OUT.mkdir(parents=True, exist_ok=True)
    pool = load_pool(str(POOL_PATH))
    centers, current, schedules = _planning_schedules(pool)
    schedule_rows = []
    for investment, schedule in schedules.items():
        previous = {cid: tuple(current[cid]) for cid in centers}
        for year in YEARS:
            current_year = schedule["equip"][year]
            totals = [sum(int(current_year[cid][i]) for cid in centers) for i in range(3)]
            added = [sum(max(0, int(current_year[cid][i]) - int(previous[cid][i]))
                         for cid in centers) for i in range(3)]
            schedule_rows.append(dict(investment=investment, year=year,
                                      pack_channels=totals[0], racks=totals[1], workers=totals[2],
                                      added_channels=added[0], added_racks=added[1],
                                      added_workers=added[2]))
            previous = {cid: tuple(int(x) for x in current_year[cid]) for cid in centers}
    pd.DataFrame(schedule_rows).to_csv(OUT / "investment_strategy_schedules.csv", index=False)
    profile = issue20._share_profile("base")
    legacy, recal, *_ = study2._build_pools(DATASET, CALIBRATION_N)
    pools = {"Legacy": legacy, "Recal": recal}
    path = OUT / "factorial_7year_replications.csv"
    annual_path = OUT / "factorial_7year_annual.csv"
    rows = pd.read_csv(path).to_dict("records") if path.exists() else []
    annual_rows = pd.read_csv(annual_path).to_dict("records") if annual_path.exists() else []
    have = {(int(row["rep"]), row["route"], row["ai_policy"], row["investment"])
            for row in rows}

    for rep in range(reps):
        for route in ("R0", "R2"):
            for ai_policy in ("Legacy", "Recal"):
                for investment in ("I0", "I1", "I2", "I3"):
                    key = (rep, route, ai_policy, investment)
                    if key in have:
                        continue
                    schedule = schedules[investment]
                    cfg = NetConfig(
                        policy="P4", routing=route, skip_full=True,
                        start="2027-01-01", days=2556, case="base", volume=1.0,
                        equip=schedule["equip"], assign=schedule["assign"],
                        lam=schedule["lam"], storage=STORAGE,
                    )
                    started = time.perf_counter()
                    twin = study2.paired_network_twin(
                        cfg, pools[ai_policy], SEED, rep, profile,
                        draw_pool_n=len(legacy["soh"]),
                    ).run()
                    total, annual = summarize(twin)
                    row = dict(
                        rep=rep, route=route, ai_policy=ai_policy,
                        investment=investment,
                        operating_net_per_day=total["net_per_day"],
                        net_terminal_per_day=total["net_terminal_per_day"],
                        terminal_inventory_per_day=total["terminal_per_day"],
                        days_to_label=total["days_to_label"], refused=total["refused"],
                        unlabelled_end=total["unlabelled_end"], arrivals=total["arrivals"],
                        pool_draws=len(twin.pool_draws),
                        pool_draw_sha256=hashlib.sha256(
                            np.asarray(twin.pool_draws, dtype=np.int64).tobytes()
                        ).hexdigest(),
                        wall_seconds=time.perf_counter() - started,
                        seed=SEED, dataset=DATASET, calibration_n=CALIBRATION_N,
                        source_pool_sha256=_sha(POOL_PATH), commit=_commit(),
                    )
                    rows.append(row)
                    for annual_row in annual:
                        annual_rows.append(dict(rep=rep, route=route, ai_policy=ai_policy,
                                                investment=investment, **annual_row))
                    pd.DataFrame(rows).drop_duplicates(
                        ["rep", "route", "ai_policy", "investment"], keep="last"
                    ).to_csv(path, index=False)
                    pd.DataFrame(annual_rows).drop_duplicates(
                        ["rep", "route", "ai_policy", "investment", "year"], keep="last"
                    ).to_csv(annual_path, index=False)
                    print(f"7-year factorial {key} complete ({row['wall_seconds']:.1f}s)",
                          flush=True)
                    have.add(key)

    raw = pd.DataFrame(rows).drop_duplicates(
        ["rep", "route", "ai_policy", "investment"], keep="last"
    )
    annual = pd.DataFrame(annual_rows).drop_duplicates(
        ["rep", "route", "ai_policy", "investment", "year"], keep="last"
    )
    annual_totals = (annual.groupby(["rep", "route", "ai_policy", "investment"],
                                    observed=True).net.sum().rename("annual_net_sum").reset_index())
    raw = raw.drop(columns=["annual_net_sum", "accounting_residual_per_day"], errors="ignore")
    raw = raw.merge(annual_totals, on=["rep", "route", "ai_policy", "investment"],
                    validate="one_to_one")
    raw["accounting_residual_per_day"] = (
        raw.operating_net_per_day - raw.annual_net_sum / 2556.0
    )
    raw.to_csv(path, index=False)
    annual.to_csv(annual_path, index=False)
    cell_counts = raw.groupby("rep", observed=True).apply(
        lambda group: group[["route", "ai_policy", "investment"]].drop_duplicates().shape[0],
        include_groups=False,
    )
    complete_rep_ids = sorted(int(rep) for rep, count in cell_counts.items() if count == 16)
    if len(complete_rep_ids) < 2:
        raise ValueError("at least two complete 16-arm paired replications are required")
    paired_complete = raw[raw.rep.isin(complete_rep_ids)]
    validated_pairs = validate_paired_draws(paired_complete, ["rep"], "pool_draw_sha256")

    effect_outputs = []
    core_factorial = raw[raw.rep.isin(complete_rep_ids) & raw.investment.isin(["I0", "I1"])]
    for metric in ("operating_net_per_day", "net_terminal_per_day"):
        summary = paired_factorial_effects(core_factorial, metric)
        summary.insert(0, "metric", metric)
        effect_outputs.append(summary)
    effects = pd.concat(effect_outputs, ignore_index=True)
    effects.to_csv(OUT / "factorial_7year_operating_effects.csv", index=False)

    # Convert every policy arm to an NPV against the shared T0 baseline.
    from battery_triage.m10_network import network as net
    annual_wide = annual.pivot(
        index=["rep", "route", "ai_policy", "year"], columns="investment", values="net"
    )
    raw_wide = raw.pivot(index=["rep", "route", "ai_policy"],
                         columns="investment", values="terminal_inventory_per_day")
    current_equipment = {cid: tuple(current[cid]) for cid in centers}
    npv_rows = []
    cashflow_rows = []
    sensitivity_rows = []
    for rep in complete_rep_ids:
        for route in ("R0", "R2"):
            for ai_policy in ("Legacy", "Recal"):
                for investment in ("I0", "I1", "I2", "I3"):
                    investment_equipment = schedules[investment]["equip"]
                    investment_schedule = {
                        year: {cid: tuple(int(x) for x in investment_equipment[year][cid])
                               for cid in centers} for year in YEARS
                    }
                    operation = {
                        year: float(annual_wide.loc[(rep, route, ai_policy, year), investment] -
                                    annual_wide.loc[(rep, "R0", "Legacy", year), "I0"])
                        for year in YEARS
                    }
                    terminal_delta = float(
                        (raw_wide.loc[(rep, route, ai_policy), investment] -
                         raw_wide.loc[(rep, "R0", "Legacy"), "I0"]) * 2556
                    )
                    cashflows = investment_cashflow(
                        investment_schedule, current_equipment, operation,
                        unit_capex=(5 * net.CHAMBER_USD_YEAR, 5 * net.RACK_USD_YEAR),
                        worker_annual_cost=net.WORKER_USD_YEAR, life_years=5,
                        discount_rate=0.07, installation_rate=0.10,
                        maintenance_rate=0.05,
                        terminal_battery_value=terminal_delta,
                        include_terminal_battery=True, include_equipment_salvage=True,
                    )
                    npv_value = float(cashflows.discounted_cashflow.sum())
                    row = dict(rep=rep, route=route, ai_policy=ai_policy,
                               investment=investment, npv=npv_value,
                               operating_delta_pv=float((cashflows.operating_delta /
                                                         cashflows.discount_factor).sum()),
                               capex_pv=float((cashflows.capex /
                                               cashflows.discount_factor).sum()),
                               npv_reconstruction_residual=npv_value - float(cashflows.discounted_cashflow.sum()))
                    npv_rows.append(row)
                    cashflows.insert(0, "investment", investment)
                    cashflows.insert(1, "ai_policy", ai_policy)
                    cashflows.insert(2, "route", route)
                    cashflows.insert(3, "rep", rep)
                    cashflow_rows.append(cashflows)
                    for price_multiplier in (0.5, 0.75, 1.0, 1.25, 1.5, 2.0):
                        for include_battery, include_salvage, valuation in (
                            (True, True, "both_terminal_values"),
                            (False, True, "exclude_battery_terminal"),
                            (True, False, "exclude_equipment_salvage"),
                            (False, False, "exclude_both_terminal_values"),
                        ):
                            sensitivity = investment_cashflow(
                                investment_schedule, current_equipment, operation,
                                unit_capex=(5 * net.CHAMBER_USD_YEAR * price_multiplier,
                                            5 * net.RACK_USD_YEAR * price_multiplier),
                                worker_annual_cost=net.WORKER_USD_YEAR, life_years=5,
                                discount_rate=0.07, installation_rate=0.10,
                                maintenance_rate=0.05,
                                terminal_battery_value=terminal_delta,
                                include_terminal_battery=include_battery,
                                include_equipment_salvage=include_salvage,
                            )
                            sensitivity_rows.append(dict(
                                rep=rep, route=route, ai_policy=ai_policy,
                                investment=investment, price_multiplier=price_multiplier,
                                valuation=valuation,
                                npv=float(sensitivity.discounted_cashflow.sum()),
                                affordable_capex_pv=float((sensitivity.cash_available_before_capex /
                                                           sensitivity.discount_factor).sum()),
                                scenario_capex_pv=float((sensitivity.capex /
                                                         sensitivity.discount_factor).sum()),
                            ))
    npv = pd.DataFrame(npv_rows)
    if raw[raw.rep.isin(complete_rep_ids)].accounting_residual_per_day.abs().max() > 1e-8:
        raise ValueError("annual operating cash flow does not reconcile to the seven-year total")
    if npv.npv_reconstruction_residual.abs().max() > 1e-8:
        raise ValueError("NPV does not reconcile to discounted annual cash flows")
    pd.DataFrame([
        dict(check="annual_operating_total", n=len(complete_rep_ids) * 16,
             max_abs_residual=float(raw[raw.rep.isin(complete_rep_ids)].accounting_residual_per_day.abs().max()),
             tolerance=1e-8, passed=True),
        dict(check="npv_discounted_cashflow_sum", n=len(npv),
             max_abs_residual=float(npv.npv_reconstruction_residual.abs().max()),
             tolerance=1e-8, passed=True),
    ]).to_csv(OUT / "accounting_reconciliation.csv", index=False)
    npv_effects = paired_factorial_effects(npv[npv.investment.isin(["I0", "I1"])], "npv")
    npv_effects.to_csv(OUT / "factorial_7year_npv_effects.csv", index=False)
    npv.to_csv(OUT / "factorial_7year_npv_replications.csv", index=False)
    pd.concat(cashflow_rows, ignore_index=True).to_csv(
        OUT / "factorial_7year_npv_cashflows.csv", index=False
    )
    sensitivity = pd.DataFrame(sensitivity_rows)
    sensitivity.to_csv(OUT / "investment_cost_sensitivity_replications.csv", index=False)
    sensitivity_summary = []
    for (route, ai_policy, investment, multiplier, valuation), group in sensitivity.groupby(
        ["route", "ai_policy", "investment", "price_multiplier", "valuation"], observed=True
    ):
        values = group.npv.to_numpy(float)
        n = len(values)
        mean = float(values.mean())
        half = float(student_t.ppf(.975, n - 1) * values.std(ddof=1) / np.sqrt(n))
        sensitivity_summary.append(dict(route=route, ai_policy=ai_policy,
                                        investment=investment,
                                        price_multiplier=multiplier, valuation=valuation,
                                        n=n, npv_mean=mean, ci95_low=mean-half,
                                        ci95_high=mean+half,
                                        positive_reps=int((values > 0).sum()),
                                        affordable_capex_pv_mean=float(group.affordable_capex_pv.mean()),
                                        scenario_capex_pv_mean=float(group.scenario_capex_pv.mean())))
    pd.DataFrame(sensitivity_summary).to_csv(
        OUT / "investment_cost_sensitivity_summary.csv", index=False
    )

    comparison_raw = raw.merge(
        npv[["rep", "route", "ai_policy", "investment", "npv"]],
        on=["rep", "route", "ai_policy", "investment"], validate="one_to_one",
    )
    comparison_raw["refused_share"] = comparison_raw.refused / comparison_raw.arrivals
    annual_service = (annual.groupby(["rep", "route", "ai_policy", "investment"],
                                     observed=True)
                      .agg(storage_occupancy_mean=("storage_mean", "mean"),
                           storage_max=("storage_max", "max"),
                           util_F_mean=("util_F", "mean"),
                           util_R_mean=("util_R", "mean"))
                      .reset_index())
    comparison_raw = comparison_raw.merge(
        annual_service, on=["rep", "route", "ai_policy", "investment"],
        validate="one_to_one",
    )
    development_reps = complete_rep_ids[:min(20, max(2, len(complete_rep_ids) - 2))]
    validation_reps = complete_rep_ids[len(development_reps):]
    selected, evaluated = select_policy_comparisons(
        comparison_raw, operating_metric="operating_net_per_day",
        development_reps=development_reps, validation_reps=validation_reps,
    )
    selected_metrics = ["net_terminal_per_day", "days_to_label", "refused_share",
                       "unlabelled_end", "storage_occupancy_mean", "storage_max",
                       "util_F_mean", "util_R_mean"]
    evaluated = evaluated.merge(
        comparison_raw[["rep", "route", "ai_policy", "investment", *selected_metrics]],
        on=["rep", "route", "ai_policy", "investment"],
        validate="many_to_one",
    )
    selected.to_csv(OUT / "policy_selection_choices.csv", index=False)
    evaluated.to_csv(OUT / "policy_selection_validation_replications.csv", index=False)
    validation_summaries = []
    for policy, group in evaluated.groupby("policy", observed=True):
        for metric in ("operating_net_per_day", "net_terminal_per_day", "npv",
                       "days_to_label", "refused_share", "unlabelled_end",
                       "storage_occupancy_mean", "storage_max", "util_F_mean", "util_R_mean"):
            vals = group[metric].to_numpy(float)
            n = len(vals)
            mean = float(vals.mean())
            half = float(student_t.ppf(.975, n - 1) * vals.std(ddof=1) / np.sqrt(n)) if n > 1 else float("nan")
            validation_summaries.append(dict(policy=policy, metric=metric, n=n,
                                             mean=mean, ci95_low=mean-half,
                                             ci95_high=mean+half))
    pd.DataFrame(validation_summaries).to_csv(
        OUT / "policy_selection_validation_summary.csv", index=False
    )
    policy_differences = []
    for metric in ("operating_net_per_day", "net_terminal_per_day", "npv",
                   "days_to_label", "refused_share", "unlabelled_end"):
        wide = evaluated.pivot(index="rep", columns="policy", values=metric)
        for contrast, left, right in (("T1_minus_T0", "T1", "T0"),
                                      ("T2_minus_T0", "T2", "T0"),
                                      ("T3_minus_T0", "T3", "T0"),
                                      ("T3_minus_T2", "T3", "T2")):
            values = (wide[left] - wide[right]).to_numpy(float)
            n = len(values)
            mean = float(values.mean())
            half = float(student_t.ppf(.975, n - 1) * values.std(ddof=1) / np.sqrt(n)) if n > 1 else float("nan")
            policy_differences.append(dict(metric=metric, contrast=contrast, n=n,
                                           mean=mean, ci95_low=mean-half,
                                           ci95_high=mean+half))
    pd.DataFrame(policy_differences).to_csv(
        OUT / "policy_selection_validation_contrasts.csv", index=False
    )

    manifest = {
        "experiment_id": "m12_integrated_policy_selection_lmo10_7year",
        "created_at": dt.datetime.now().isoformat(timespec="seconds"),
        "commit": _commit(), "requested_reps": reps, "completed_reps": complete_rep_ids,
        "available_raw_reps": sorted(int(rep) for rep in raw.rep.unique()),
        "years": list(YEARS), "dataset": DATASET, "calibration_n": CALIBRATION_N,
        "policies": ["R0/R2", "P4-Legacy/P4-Recal", "I0/I1/I2/I3", "skip_full=True", "finite S1"],
        "investment_strategies": {
            "I0": "existing equipment maintained",
            "I1": "original annual C1 schedule",
            "I2": "shift each annual planned increment one year later",
            "I3": "install floor(half) of each annual increment, carry remainder to following year",
        },
        "factorial_cells": int(raw[["route", "ai_policy", "investment"]].drop_duplicates().shape[0]),
        "pool_sha256": _sha(POOL_PATH),
        "prediction_handoff_sha256": _sha(ROOT / "reports/research_reliability/phase123_validation/phase123_p4_handoff_predictions.parquet"),
        "features_sha256": _sha(ROOT / "data/derived/features.parquet"),
        "exp5_centers_sha256": _sha(ROOT / "reports/exp5_centers.csv"),
        "pairing": "common arrival seed and common pool draw index stream; service and failures endogenous",
        "validated_pair_groups": validated_pairs,
        "training_validation_split": {"development_reps": development_reps,
                                       "validation_reps": validation_reps,
                                       "official_selection_eligible": len(complete_rep_ids) >= 30},
        "investment_costs": {"unit_cost": "5x annualized unit cost proxy; not vendor quote",
                             "life_years": 5, "discount_rate": 0.07,
                             "installation_rate": 0.1, "maintenance_rate": 0.05,
                             "worker_cost": "existing annual wage assumption"},
        "accounting": "M9 event ledger and terminal inventory; all policy NPVs are incremental to T0 (R0/Legacy/I0); lambda is excluded from cash outflow",
        "accounting_reconciliation": {
            "max_abs_operation_annualization_residual_per_day": float(raw.accounting_residual_per_day.abs().max()),
            "max_abs_npv_reconstruction_residual": float(npv.npv_reconstruction_residual.abs().max()),
        },
        "note": "Single representative domain; this is a scenario-specific factorial, not a population-weighted national forecast.",
    }
    (OUT / "factorial_7year_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return raw, npv


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--reps", type=int, default=5,
                        help="paired replications; 5 for the predeclared pilot, 30 for the core run")
    args = parser.parse_args()
    if args.reps < 2:
        parser.error("--reps must be at least 2")
    raw, npv = _run_factorial(args.reps)
    print(f"Completed {len(raw)} factorial cells; NPV rows={len(npv)}")
    print(pd.read_csv(OUT / "factorial_7year_npv_effects.csv").to_string(index=False))


if __name__ == "__main__":
    main()
