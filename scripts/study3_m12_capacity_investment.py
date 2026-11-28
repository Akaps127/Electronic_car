"""Study 3 × M12: paired capacity-investment forecasts and policy interactions.

All outputs are isolated under reports/study3_m12_capacity_investment/; existing
Study 3, 15-C, Study 2 and issue-20 artifacts remain read-only inputs.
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
OUT = ROOT / "reports" / "study3_m12_capacity_investment"
POOL_PATH = ROOT / "data" / "derived" / "twin_pools" / "net_base.npz"
S1_STORAGE = {"KECO_SH": 1253, "KECO_HS": 1253, "KECO_JE": 1253,
              "KECO_DS": 1252, "POHANG": 3000}
YEARS = tuple(range(2027, 2034))


def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def _commit() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT,
                                       text=True).strip()
    except Exception:
        return "unavailable"


def _planning_inputs(pool, year: int = 2030, price_mult: float = 1.0,
                     module_test_h: float = 8.0):
    from battery_triage.m10_network import network as net, saa

    centers = list(net.center_table(0).index)
    current = net.center_table(0).loc[centers, ["F0", "R0", "B0"]].to_numpy(float)
    plans = pd.read_csv(ROOT / "reports" / "exp5_centers.csv")
    cls = saa.pack_classes(pool)
    year_rows = plans[(plans.case == "base") & (plans.year == year)].set_index("center").loc[centers]
    target = year_rows[["pack_ch", "racks", "workers"]].to_numpy(float)
    assignment_c1 = np.zeros((len(net.SIDO), len(centers)))
    for j, cid in enumerate(centers):
        for sido in str(year_rows.loc[cid, "sido"]).split(", "):
            if sido in net.SIDO:
                assignment_c1[net.SIDO.index(sido), j] = 1.0
    lam_c1 = year_rows[["lam_F", "lam_M"]].to_numpy(float)

    current_instance = saa.make_instance(year, cls, N=50, seed=year, base=current,
                                         rack_cost_mult=price_mult, module_test_h=module_test_h)
    assignment_current = saa.nearest_assignment(current_instance)
    eval_current = saa.evaluate(current_instance, np.zeros_like(current), assignment_current,
                                duals=True)
    return dict(net=net, saa=saa, centers=centers, current=current, target=target,
                assignment_current=assignment_current, lam_current=eval_current["lam"],
                assignment_c1=assignment_c1, lam_c1=lam_c1,
                instance=current_instance)


def run_snapshot(reps: int = 30) -> pd.DataFrame:
    from battery_triage.m9_twin.network_twin import NetConfig, NetTwin
    from battery_triage.m9_twin.pool import load_pool
    from battery_triage.m12_ops import ops_twin as m12

    OUT.mkdir(parents=True, exist_ok=True)
    pool = load_pool(str(POOL_PATH))
    info = _planning_inputs(pool, year=2029)
    current_map = {cid: tuple(int(x) for x in info["current"][i])
                   for i, cid in enumerate(info["centers"])}
    current_assign = {2029: info["assignment_current"]}
    current_lam = {2029: {cid: tuple(float(x) for x in info["lam_current"][i])
                          for i, cid in enumerate(info["centers"])} }
    base = NetConfig(policy="P4", routing="R2", skip_full=True,
                     start="2029-01-01", days=365, case="base", volume=1.0,
                     equip={2029: current_map}, assign=current_assign, lam=current_lam,
                     storage=S1_STORAGE)
    live = NetTwin(base, pool, seed=71, rep=0).start()
    t_snapshot = (dt.date(2029, 7, 1) - dt.date(2029, 1, 1)).days * 24.0
    live.env.run(until=t_snapshot)
    snap = m12.snapshot(live)

    plan = pd.read_csv(ROOT / "reports" / "exp5_centers.csv")
    c1 = plan[(plan.case == "base") & (plan.year == 2029)].set_index("center").loc[info["centers"]]
    delta = {}
    half = {}
    for i, cid in enumerate(info["centers"]):
        target = np.array([c1.loc[cid, "pack_ch"], c1.loc[cid, "racks"],
                           c1.loc[cid, "workers"]], dtype=int)
        added = np.maximum(0, target - info["current"][i].astype(int))
        delta[cid] = {"F": int(added[0]), "R": int(added[1]), "B": int(added[2])}
        half_add = np.floor(added / 2).astype(int)
        half[cid] = {"F": int(half_add[0]), "R": int(half_add[1]), "B": int(half_add[2])}

    # Rack/chamber pricing is the existing scenario proxy, not a market quote.
    chamber_capex = 5 * float(info["net"].CHAMBER_USD_YEAR)
    rack_capex = 5 * float(info["net"].RACK_USD_YEAR)
    worker_wage = float(info["net"].WORKER_USD_YEAR)
    counts = {kind: sum(values[kind] for values in delta.values()) for kind in ("F", "R", "B")}
    half_counts = {kind: sum(values[kind] for values in half.values()) for kind in ("F", "R", "B")}
    capital = counts["F"] * chamber_capex + counts["R"] * rack_capex
    half_capital = half_counts["F"] * chamber_capex + half_counts["R"] * rack_capex
    maintenance = capital * 0.05 / 365.0
    half_maintenance = half_capital * 0.05 / 365.0
    labor = counts["B"] * worker_wage / 365.0
    half_labor = half_counts["B"] * worker_wage / 365.0
    candidates = {
        "I0_hold": {"capacity_delta": {}, "capex": 0.0},
        "I1_C1_immediate": {"capacity_delta": delta, "install_after_days": 0.0,
                      "capex": capital * 1.10, "maintenance_per_day": maintenance,
                      "worker_per_day": labor},
        "I1_C1_7d_install": {"capacity_delta": delta, "install_after_days": 7.0,
                      "capex": capital * 1.10, "maintenance_per_day": maintenance,
                      "worker_per_day": labor},
        "I1_C1_30d_install": {"capacity_delta": delta, "install_after_days": 30.0,
                       "capex": capital * 1.10, "maintenance_per_day": maintenance,
                       "worker_per_day": labor},
        "I2_defer_180d": {"capacity_delta": delta, "install_after_days": 180.0,
                          "capex": capital * 1.10, "maintenance_per_day": maintenance,
                          "worker_per_day": labor},
        "I3_half_7d_install": {"capacity_delta": half, "install_after_days": 7.0,
                        "capex": half_capital * 1.10, "maintenance_per_day": half_maintenance,
                        "worker_per_day": half_labor},
    }
    rows = m12.compare_investment_candidates(base, snap, pool, candidates, reps, seed=8101,
                                             days=m12.HORIZON)
    raw = pd.DataFrame(rows)
    raw["snapshot_date"] = str(snap["date"])
    raw["forecast_days"] = m12.HORIZON
    raw["seed"] = 8101
    raw["source_pool_sha256"] = _sha(POOL_PATH)
    raw["commit"] = _commit()
    raw.to_csv(OUT / "m12_snapshot_candidate_replications.csv", index=False)
    summary = _paired_summary(raw, "forecast_net_after_investment_opex")
    summary.to_csv(OUT / "m12_snapshot_candidate_summary.csv", index=False)
    _write_manifest("m12_snapshot", reps, rows=len(raw), snapshot_date=str(snap["date"]),
                     candidate_count=len(candidates), horizon_days=m12.HORIZON,
                     capex_proxy="5 × existing annualized unit cost × 1.10 installation factor; scenario only",
                     note="M12 look-ahead operating value is 21 days; CAPEX is separate and no multiyear choice is inferred from it.")
    return summary


def _paired_summary(raw: pd.DataFrame, value: str) -> pd.DataFrame:
    from scipy.stats import t

    rows = []
    if "candidate" in raw:
        key, names = "candidate", list(raw.candidate.unique())
    elif "arm" in raw:
        key, names = "arm", list(raw.arm.unique())
    else:
        raise ValueError("raw rows need a candidate or arm field")
    wide = raw.pivot(index="rep", columns=key, values=value)
    ref = names[0]
    for name in names:
        if name == ref:
            continue
        d = (wide[name] - wide[ref]).dropna().to_numpy(float)
        n = len(d)
        half = float(t.ppf(.975, n - 1) * d.std(ddof=1) / np.sqrt(n)) if n > 1 else np.nan
        rows.append(dict(reference=ref, comparison=name, n=n, mean=float(d.mean()),
                         ci95_low=float(d.mean() - half), ci95_high=float(d.mean() + half),
                         wins=int((d > 0).sum()), decision=("advantage" if d.mean() - half > 0 else
                         ("disadvantage" if d.mean() + half < 0 else "uncertain"))))
    return pd.DataFrame(rows)


def _payback_year(cashflow: pd.DataFrame) -> int | None:
    invested = cashflow[cashflow.capex > 0]
    if invested.empty:
        return None
    first_year = int(invested.year.min())
    after = cashflow[cashflow.year >= first_year].sort_values("year")
    paid = after.loc[after.discounted_cashflow.cumsum() >= 0, "year"]
    return int(paid.iloc[0]) if not paid.empty else None


def run_routing_interaction(reps: int = 30) -> tuple[pd.DataFrame, pd.DataFrame]:
    from battery_triage.m9_twin.network_twin import NetConfig, summarize
    from battery_triage.m9_twin.pool import load_pool
    from battery_triage.m12_ops.routing_selection import summarize_paired
    from battery_triage.study3_capacity_investment import validate_paired_draws
    sys.path.insert(0, str(ROOT / "scripts"))
    from study2_m12_ai_reliability import paired_network_twin

    pool = load_pool(str(POOL_PATH))
    info = _planning_inputs(pool, year=2030)
    sys.path.insert(0, str(ROOT / "scripts"))
    import issue20_routing_boundary as issue20
    province_profile = issue20._share_profile("base")
    equip = {
        "I0_current": {cid: tuple(int(x) for x in info["current"][j])
                       for j, cid in enumerate(info["centers"])},
        "I1_C1": {cid: tuple(int(x) for x in info["target"][j])
                   for j, cid in enumerate(info["centers"])},
    }
    assignments = {"I0_current": info["assignment_current"], "I1_C1": info["assignment_c1"]}
    lambdas = {"I0_current": info["lam_current"], "I1_C1": info["lam_c1"]}
    rows = []
    path = OUT / "routing_investment_replications.csv"
    existing = pd.read_csv(path).to_dict("records") if path.exists() else []
    have = {(int(r["rep"]), r["arm"]) for r in existing}
    rows = list(existing)
    for rep in range(reps):
        for route in ("R0", "R2"):
            for investment in ("I0_current", "I1_C1"):
                arm = f"{route}_{investment}"
                if (rep, arm) in have:
                    continue
                assignment = {2030: assignments[investment]}
                lam = {2030: {cid: tuple(float(x) for x in lambdas[investment][j])
                              for j, cid in enumerate(info["centers"])} }
                cfg = NetConfig(policy="P4", routing=route, skip_full=True,
                                start="2030-01-01", days=365, case="base", volume=1.0,
                                equip={2030: equip[investment]}, assign=assignment, lam=lam,
                                storage=S1_STORAGE)
                t0 = time.perf_counter()
                twin = paired_network_twin(cfg, pool, 710, rep, province_profile).run()
                total, annual = summarize(twin)
                rows.append(dict(arm=arm, route=route, investment=investment, rep=rep,
                                 operating_net=total["net_per_day"],
                                 terminal_inventory_per_day=total["terminal_per_day"],
                                 terminal_net=total["net_terminal_per_day"],
                                 delay_days=total["days_to_label"], refused=total["refused"],
                                 util_F=annual[0]["util_F"], util_R=annual[0]["util_R"],
                                 seed=710, pool_draws=len(twin.pool_draws),
                                 pool_draw_sha256=hashlib.sha256(np.asarray(twin.pool_draws, dtype=np.int64).tobytes()).hexdigest(),
                                 wall_seconds=time.perf_counter() - t0,
                                 source_pool_sha256=_sha(POOL_PATH), commit=_commit()))
                pd.DataFrame(rows).drop_duplicates(["arm", "rep"], keep="last").to_csv(path, index=False)
                print(f"routing interaction {arm}, rep={rep + 1}/{reps}", flush=True)

    raw = pd.DataFrame(rows).drop_duplicates(["arm", "rep"], keep="last")
    raw.to_csv(path, index=False)
    paired_groups = validate_paired_draws(raw, ["rep"], "pool_draw_sha256")
    metric_summaries = []
    for value in ("operating_net", "terminal_net"):
        wide = raw.pivot(index="rep", columns="arm", values=value)
        delta0 = wide["R0_I1_C1"] - wide["R0_I0_current"]
        delta2 = wide["R2_I1_C1"] - wide["R2_I0_current"]
        interaction = delta2 - delta0
        for name, data in (("I1_minus_I0_at_R0", delta0), ("I1_minus_I0_at_R2", delta2),
                           ("routing_investment_interaction", interaction)):
            metric_summaries.append(dict(metric=value, contrast=name,
                                         **summarize_paired(data.to_numpy(float))))
    summary = pd.DataFrame(metric_summaries)
    summary.to_csv(OUT / "routing_investment_effects.csv", index=False)
    _write_manifest("routing_interaction", reps, rows=len(raw), year=2030,
                     policies=["P4", "R0/R2", "skip_full=True"],
                     design="2x2 routing × current/C1; C1 design and lambda reoptimized by arm",
                     pairing="same seed and province arrival RNG; validated common pool draw digest per rep",
                     validated_pair_groups=paired_groups)
    return raw, summary


def run_ai_interaction(reps: int = 30) -> tuple[pd.DataFrame, pd.DataFrame]:
    from battery_triage.m9_twin.network_twin import NetConfig, summarize
    from battery_triage.m12_ops.routing_selection import summarize_paired
    from battery_triage.study3_capacity_investment import validate_paired_draws
    from battery_triage.m9_twin.pool import load_pool
    sys.path.insert(0, str(ROOT / "scripts"))
    import study2_m12_ai_reliability as study2
    import issue20_routing_boundary as issue20

    base_pool = load_pool(str(POOL_PATH))
    info = _planning_inputs(base_pool, year=2033)
    profile = issue20._share_profile("base")
    equip = {"I0_current": {cid: tuple(int(x) for x in info["current"][j])
                             for j, cid in enumerate(info["centers"])},
             "I1_C1": {cid: tuple(int(x) for x in info["target"][j])
                       for j, cid in enumerate(info["centers"])}}
    assignments = {"I0_current": info["assignment_current"], "I1_C1": info["assignment_c1"]}
    lambdas = {"I0_current": info["lam_current"], "I1_C1": info["lam_c1"]}
    cases = (("LMO_10Ah", 20), ("LMO_26Ah", 10))
    path = OUT / "ai_investment_replications.csv"
    rows = pd.read_csv(path).to_dict("records") if path.exists() else []
    have = {(r["dataset"], int(r["rep"]), r["arm"]) for r in rows}
    summaries = []
    for dataset, calibration_n in cases:
        legacy, recal, *_ = study2._build_pools(dataset, calibration_n)
        pool_pair = {"P4-Legacy": legacy, "P4-Recal": recal}
        for rep in range(reps):
            for ai_policy, pool in pool_pair.items():
                for investment in ("I0_current", "I1_C1"):
                    arm = f"{ai_policy}_{investment}"
                    if (dataset, rep, arm) in have:
                        continue
                    lam = {2033: {cid: tuple(float(x) for x in lambdas[investment][j])
                                  for j, cid in enumerate(info["centers"])} }
                    cfg = NetConfig(policy="P4", routing="R2", skip_full=True,
                                    start="2033-01-01", days=365, case="base", volume=1.0,
                                    equip={2033: equip[investment]},
                                    assign={2033: assignments[investment]}, lam=lam,
                                    storage=S1_STORAGE)
                    t0 = time.perf_counter()
                    twin = study2.paired_network_twin(cfg, pool, 911, rep, profile,
                                                      draw_pool_n=len(legacy["soh"])).run()
                    total, annual = summarize(twin)
                    rows.append(dict(dataset=dataset, calibration_n=calibration_n, arm=arm,
                                     ai_policy=ai_policy, investment=investment, rep=rep,
                                     net_terminal=total["net_terminal_per_day"],
                                     operating_net=total["net_per_day"],
                                     terminal_inventory_per_day=total["terminal_per_day"],
                                     delay_days=total["days_to_label"], refused=total["refused"],
                                     arrivals=total["arrivals"], util_F=annual[0]["util_F"],
                                     util_R=annual[0]["util_R"], seed=911,
                                     pool_draws=len(twin.pool_draws),
                                     pool_draw_sha256=hashlib.sha256(np.asarray(twin.pool_draws, dtype=np.int64).tobytes()).hexdigest(),
                                     wall_seconds=time.perf_counter() - t0,
                                     source_pool_sha256=_sha(POOL_PATH), commit=_commit()))
                    pd.DataFrame(rows).drop_duplicates(["dataset", "rep", "arm"], keep="last").to_csv(path, index=False)
                    print(f"AI interaction {dataset} {arm}, rep={rep + 1}/{reps}", flush=True)
        rows_df = pd.DataFrame(rows)
        subset = rows_df[rows_df.dataset.eq(dataset)]
        metric_rows = []
        for metric in ("operating_net", "net_terminal"):
            wide = subset.pivot(index="rep", columns="arm", values=metric)
            legacy_current = wide["P4-Legacy_I0_current"]
            recal_current = wide["P4-Recal_I0_current"]
            legacy_c1 = wide["P4-Legacy_I1_C1"]
            recal_c1 = wide["P4-Recal_I1_C1"]
            c0 = recal_current - legacy_current
            c1 = recal_c1 - legacy_c1
            capex_current = legacy_c1 - legacy_current
            capex_recal = recal_c1 - recal_current
            for name, delta in (("recal_minus_legacy_at_I0", c0),
                                ("recal_minus_legacy_at_I1", c1),
                                ("investment_ai_interaction", c1 - c0),
                                ("C1_minus_current_at_legacy", capex_current),
                                ("C1_minus_current_at_recal", capex_recal)):
                metric_rows.append(dict(dataset=dataset, metric=metric, contrast=name,
                                        **summarize_paired(delta.to_numpy(float))))
        summaries.extend(metric_rows)
    raw = pd.DataFrame(rows).drop_duplicates(["dataset", "rep", "arm"], keep="last")
    paired_groups = validate_paired_draws(raw, ["dataset", "rep"], "pool_draw_sha256")
    raw.to_csv(path, index=False)
    summary = pd.DataFrame(summaries)
    summary.to_csv(OUT / "ai_investment_effects.csv", index=False)
    _write_manifest("ai_interaction", reps, rows=len(raw), year=2033,
                     domains=["LMO_10Ah", "LMO_26Ah"], policies=["P4-Legacy", "P4-Recal", "R2", "skip_full=True"],
                     prediction_pool_build={"n": 600, "K": 400, "repeats": 0,
                                            "datasets": {"LMO_10Ah": {"calibration_n": 20, "seed": 42100},
                                                         "LMO_26Ah": {"calibration_n": 10, "seed": 42200}},
                                            "crn_seed_offset": 9000},
                     pairing="Study 2 held-out paired prediction pools and dedicated common pool-draw RNG; no domain population weighting",
                     validated_pair_groups=paired_groups)
    return raw, summary


def run_longterm_pair(reps: int = 30) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Run the 7-year current-vs-original-C1 pair with explicit investment ledger."""
    from battery_triage.m9_twin.network_twin import NetConfig, summarize
    from battery_triage.m9_twin.pool import load_pool
    from battery_triage.m10_network import network as net
    from battery_triage.study3_capacity_investment import investment_cashflow
    from battery_triage.study3_capacity_investment import validate_paired_draws

    sys.path.insert(0, str(ROOT / "scripts"))
    import issue20_routing_boundary as issue20
    import study2_m12_ai_reliability as study2

    pool = load_pool(str(POOL_PATH))
    profile = issue20._share_profile("base")
    equipment, assignment, prices, _ = issue20._inputs()
    centers = list(net.center_table(0).index)
    current_tuple = net.center_table(0).loc[centers, ["F0", "R0", "B0"]]
    current_year = {cid: tuple(int(x) for x in current_tuple.loc[cid]) for cid in centers}
    current_equip = {year: dict(current_year) for year in YEARS}
    current_prices = {}
    for year in YEARS:
        rows = pd.read_csv(ROOT / "reports" / "exp5_centers.csv")
        rows = rows[(rows.case == "base") & (rows.year == year)].set_index("center").loc[centers]
        current_prices[year] = {cid: (float(rows.loc[cid, "lam_F_current"]),
                                      float(rows.loc[cid, "lam_M_current"])) for cid in centers}
    schedules = {"I0_current": current_equip, "I1_original_C1": equipment}
    configs = {
        "I0_current": dict(equip=current_equip, assign=assignment, lam=current_prices),
        "I1_original_C1": dict(equip=equipment, assign=assignment, lam=prices),
    }
    path = OUT / "longterm_7year_replications.csv"
    year_path = OUT / "longterm_7year_annual.csv"
    raw_rows = pd.read_csv(path).to_dict("records") if path.exists() else []
    annual_rows = pd.read_csv(year_path).to_dict("records") if year_path.exists() else []
    have = {(int(r["rep"]), r["investment"]) for r in raw_rows}
    for rep in range(reps):
        for investment in ("I0_current", "I1_original_C1"):
            if (rep, investment) in have:
                continue
            c = configs[investment]
            cfg = NetConfig(policy="P4", routing="R2", skip_full=True,
                            start="2027-01-01", days=2556, case="base", volume=1.0,
                            equip=c["equip"], assign=c["assign"], lam=c["lam"],
                            storage=S1_STORAGE)
            t0 = time.perf_counter()
            twin = study2.paired_network_twin(cfg, pool, 1231, rep, profile).run()
            total, annual = summarize(twin)
            raw_rows.append(dict(investment=investment, rep=rep,
                                 net_per_day=total["net_per_day"],
                                 terminal_inventory_per_day=total["terminal_per_day"],
                                 net_terminal_per_day=total["net_terminal_per_day"],
                                 delay_days=total["days_to_label"], refused=total["refused"],
                                 unlabelled_end=total["unlabelled_end"], arrivals=total["arrivals"],
                                 seed=1231, pool_draws=len(twin.pool_draws),
                                 pool_draw_sha256=hashlib.sha256(np.asarray(twin.pool_draws, dtype=np.int64).tobytes()).hexdigest(),
                                 wall_seconds=time.perf_counter() - t0,
                                 source_pool_sha256=_sha(POOL_PATH), commit=_commit()))
            for year_row in annual:
                annual_rows.append(dict(investment=investment, rep=rep, **year_row))
            pd.DataFrame(raw_rows).drop_duplicates(["investment", "rep"], keep="last").to_csv(path, index=False)
            pd.DataFrame(annual_rows).drop_duplicates(["investment", "rep", "year"], keep="last").to_csv(year_path, index=False)
            print(f"7-year investment {investment}, rep={rep + 1}/{reps}", flush=True)

    raw = pd.DataFrame(raw_rows).drop_duplicates(["investment", "rep"], keep="last")
    paired_groups = validate_paired_draws(raw, ["rep"], "pool_draw_sha256")
    annual = pd.DataFrame(annual_rows).drop_duplicates(["investment", "rep", "year"], keep="last")
    raw.to_csv(path, index=False); annual.to_csv(year_path, index=False)
    wide_op = raw.pivot(index="rep", columns="investment", values="net_per_day")
    wide_terminal = raw.pivot(index="rep", columns="investment", values="net_terminal_per_day")
    effects = []
    from battery_triage.study3_capacity_investment import paired_delta
    for metric, wide in (("operating_net_per_day", wide_op), ("net_terminal_per_day", wide_terminal)):
        delta = wide["I1_original_C1"] - wide["I0_current"]
        summary_row = paired_delta(
            pd.DataFrame({"rep": wide.index, "net": wide["I0_current"].values}),
            pd.DataFrame({"rep": wide.index, "net": wide["I1_original_C1"].values}),
        )
        effects.append(dict(metric=metric, **summary_row))
    effect_summary = pd.DataFrame(effects)
    effect_summary.to_csv(OUT / "longterm_7year_operating_effect.csv", index=False)

    initial = {cid: tuple(int(x) for x in current_tuple.loc[cid]) for cid in centers}
    c1_schedule = {year: {cid: tuple(int(x) for x in equipment[year][cid]) for cid in centers}
                   for year in YEARS}
    op_wide = annual.pivot(index=["rep", "year"], columns="investment", values="net")
    terminal_by_rep = raw.set_index(["rep", "investment"])["terminal_inventory_per_day"] * 2556
    scenario_rows, flows = [], []
    for rep in sorted(set(raw.rep.astype(int))):
        operation = {year: float(op_wide.loc[(rep, year), "I1_original_C1"] -
                                 op_wide.loc[(rep, year), "I0_current"]) for year in YEARS}
        terminal_delta = float(terminal_by_rep.loc[(rep, "I1_original_C1")] -
                               terminal_by_rep.loc[(rep, "I0_current")])
        assumptions = dict(unit_capex=(5 * net.CHAMBER_USD_YEAR, 5 * net.RACK_USD_YEAR),
                           worker_annual_cost=net.WORKER_USD_YEAR, life_years=5,
                           discount_rate=0.07, installation_rate=0.10, maintenance_rate=0.05)
        for term_on, salvage_on, label in ((True, True, "both_terminal_values"),
                                           (False, True, "exclude_battery_terminal"),
                                           (True, False, "exclude_equipment_salvage"),
                                           (False, False, "exclude_both_terminal_values")):
            cf = investment_cashflow(c1_schedule, initial, operation, **assumptions,
                                     terminal_battery_value=terminal_delta,
                                     include_terminal_battery=term_on,
                                     include_equipment_salvage=salvage_on)
            cf.insert(0, "valuation", label); cf.insert(1, "rep", rep)
            flows.append(cf)
            scenario_rows.append(dict(rep=rep, valuation=label,
                                      npv=float(cf.discounted_cashflow.sum()),
                                      operating_delta_pv=float((cf.operating_delta / cf.discount_factor).sum()),
                                      capex=float(cf.capex.sum()), maintenance=float(cf.maintenance.sum()),
                                      worker_cost=float(cf.worker_cost.sum()),
                                      terminal_battery_value=float(cf.terminal_battery_value.sum()),
                                      equipment_salvage=float(cf.equipment_salvage.sum()),
                                      affordable_capex_pv=float((cf.cash_available_before_capex /
                                                                 cf.discount_factor).sum()),
                                      scenario_capex_pv=float((cf.capex / cf.discount_factor).sum()),
                                      payback_year=_payback_year(cf)))
    cashflows = pd.concat(flows, ignore_index=True)
    cashflows.to_csv(OUT / "longterm_7year_cashflows.csv", index=False)
    npv_raw = pd.DataFrame(scenario_rows)
    npv_raw.to_csv(OUT / "longterm_7year_npv_replications.csv", index=False)
    from scipy.stats import t
    npv_summary = []
    for label, group in npv_raw.groupby("valuation"):
        vals = group.npv.to_numpy(float); n = len(vals)
        half = float(t.ppf(.975, n - 1) * vals.std(ddof=1) / np.sqrt(n))
        npv_summary.append(dict(valuation=label, n=n, npv_mean=float(vals.mean()),
                                ci95_low=float(vals.mean() - half), ci95_high=float(vals.mean() + half),
                                wins_vs_zero=int((vals > 0).sum()),
                                affordable_capex_pv_mean=float(group.affordable_capex_pv.mean()),
                                scenario_capex_pv_mean=float(group.scenario_capex_pv.mean()),
                                median_payback_year=float(group.payback_year.dropna().median())
                                if group.payback_year.notna().any() else np.nan,
                                paybacks_in_horizon=int(group.payback_year.notna().sum())))
    npv_summary = pd.DataFrame(npv_summary)
    npv_summary.to_csv(OUT / "longterm_7year_npv_summary.csv", index=False)
    _write_manifest("longterm_7year", reps, rows=len(raw), years=list(YEARS),
                    policies=["P4", "R2", "skip_full=True", "finite S1 storage"],
                    investments=["I0 current", "I1 original C1"],
                    pairing="common provincial arrival and held-out pool-draw streams by rep",
                    validated_pair_groups=paired_groups,
                    cashflow_assumptions={"life_years": 5, "discount_rate": 0.07,
                                          "installation_rate": 0.10, "maintenance_rate": 0.05,
                                          "equipment_unit_cost": "5 × existing annualized chamber/rack cost; scenario proxy, not quote",
                                          "worker_cost": "incremental workers × existing annual wage assumption"},
                    terminal_values="battery inventory value and equipment salvage are separate and each excluded in sensitivity")
    return raw, effect_summary


def _write_manifest(mode: str, reps: int, **extra) -> None:
    source_script = Path(__file__)
    m12_source = ROOT / "src" / "battery_triage" / "m12_ops" / "ops_twin.py"
    study2_script = ROOT / "scripts" / "study2_m12_ai_reliability.py"
    handoff = ROOT / "reports" / "research_reliability" / "phase123_validation" / "phase123_p4_handoff_predictions.parquet"
    features = ROOT / "data" / "derived" / "features.parquet"
    ai_inputs = {str(path.relative_to(ROOT)): _sha(path) for path in (study2_script, handoff, features)
                 if path.exists()}
    manifest = dict(mode=mode, created_at=dt.datetime.now().isoformat(timespec="seconds"),
                    commit=_commit(), seed=71, requested_reps=reps,
                    pool_path=str(POOL_PATH.relative_to(ROOT)), pool_sha256=_sha(POOL_PATH),
                    script_sha256=_sha(source_script), m12_source_sha256=_sha(m12_source),
                    study2_prediction_input_hashes=ai_inputs,
                    input_exp5_sha256=_sha(ROOT / "reports" / "exp5_centers.csv"),
                    source_15c_manifest_sha256=_sha(ROOT / "reports" / "exp15c" / "manifest.json"),
                    finite_storage=S1_STORAGE, costs="operations from M9 ledger; λ excluded from cash flow",
                    **extra)
    (OUT / f"{mode}_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("snapshot", "routing", "ai", "longterm"), required=True)
    parser.add_argument("--reps", type=int, default=5)
    args = parser.parse_args()
    if args.reps < 2:
        parser.error("--reps must be at least 2")
    OUT.mkdir(parents=True, exist_ok=True)
    if args.mode == "snapshot":
        print(run_snapshot(args.reps).to_string(index=False))
    elif args.mode == "routing":
        _, summary = run_routing_interaction(args.reps)
        print(summary.to_string(index=False))
    elif args.mode == "longterm":
        raw, summary = run_longterm_pair(args.reps)
        print(summary.to_string(index=False))
    else:
        _, summary = run_ai_interaction(args.reps)
        print(summary.to_string(index=False))


if __name__ == "__main__":
    main()
