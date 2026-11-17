"""Issue 15-C: price x module-test-time break-even screen and 7-year cash-flow study.

The default run evaluates the requested 2030 price-time grid using paired P4+R2
network-twin replications. It reuses the four already completed 15-B anchors.
Run: uv run python scripts/exp15c_investment.py [grid|longterm|all] [replications]
"""
from __future__ import annotations

import datetime as dt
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
REPORTS = ROOT / "reports"
OUT = REPORTS / "exp15c"
POOL = ROOT / "data" / "derived" / "twin_pools" / "net_base.npz"
GRID = [(pm, h) for h in (4.0, 6.0, 8.0) for pm in (0.5, 1.0, 1.5, 2.0)]
ANCHORS = {("base", 1.0, 8.0), ("rack_2p0", 2.0, 8.0), ("test_4h", 1.0, 4.0),
           ("rack_2p0_test_4h", 2.0, 4.0)}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda: f.read(1024 * 1024), b""):
            h.update(b)
    return h.hexdigest()


def commit() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    except Exception:
        return "unavailable"


def _assignment(frame: pd.DataFrame, inst: saa.Instance) -> np.ndarray:
    a = np.zeros((len(inst.sido), len(inst.centers)))
    for j, cid in enumerate(inst.centers):
        for s in str(frame.loc[cid, "sido"]).split(", "):
            if s in inst.sido:
                a[inst.sido.index(s), j] = 1
    return a


def _setup(pool: dict, price_mult: float, hours: float):
    prior = pd.read_csv(REPORTS / "exp5_centers.csv")
    centers = list(net.center_table(0).index)
    initial = net.center_table(0).loc[centers, ["F0", "R0", "B0"]].to_numpy(float)
    p29 = prior[(prior.case == "base") & (prior.year == 2029)].set_index("center").loc[centers]
    base = p29[["pack_ch", "racks", "workers"]].to_numpy(float)
    legacy = prior[(prior.case == "base") & (prior.year == 2030)].set_index("center").loc[centers]
    legacy_total = legacy[["pack_ch", "racks", "workers"]].to_numpy(float)
    cls = saa.pack_classes(pool)
    ins = saa.make_instance(2030, cls, N=50, seed=2030, base=base,
                            rack_cost_mult=price_mult, module_test_h=hours)
    old_add = saa.equipment_additions(base, legacy_total)
    old_assign = _assignment(legacy, ins)
    old_eval = saa.evaluate(ins, old_add, old_assign, duals=True)
    current = saa.make_instance(2030, cls, N=50, seed=2030, base=initial,
                                rack_cost_mult=price_mult, module_test_h=hours)
    current_eval = saa.evaluate(current, np.zeros_like(initial), saa.nearest_assignment(current), duals=True)
    design = saa.solve(ins, time_limit=900, gap=5e-3, duals=True)
    new_total = saa.carry_forward_equipment(base, design.add)
    new_eval = saa.evaluate(ins, design.add, design.a, duals=True)
    equip = {
        "A_current_P4R2": initial,
        "B_legacy_C1_P4R2": legacy_total,
        "C_reoptimized_C1_P4R2": new_total,
    }
    assignments = {
        "A_current_P4R2": saa.nearest_assignment(current),
        "B_legacy_C1_P4R2": old_assign,
        "C_reoptimized_C1_P4R2": design.a,
    }
    lambdas = {
        "A_current_P4R2": current_eval["lam"],
        "B_legacy_C1_P4R2": old_eval["lam"],
        "C_reoptimized_C1_P4R2": new_eval["lam"],
    }
    costs = {
        "A_current_P4R2": 0.0,
        "B_legacy_C1_P4R2": saa.annualized_equipment_cost(legacy_total, initial, ins.cost),
        "C_reoptimized_C1_P4R2": saa.annualized_equipment_cost(new_total, initial, ins.cost),
    }
    return ins, design, equip, assignments, lambdas, costs


def run_grid(reps: int = 5) -> tuple[pd.DataFrame, pd.DataFrame]:
    from battery_triage.m9_twin.network_twin import NetConfig, NetTwin, summarize
    from battery_triage.m9_twin.pool import load_pool

    OUT.mkdir(parents=True, exist_ok=True)
    pool = load_pool(str(POOL))
    old = pd.read_csv(REPORTS / "exp15_investment_comparison.csv")
    rows, design_rows = [], []
    for price_mult, hours in GRID:
        cond = ("base" if price_mult == 1 and hours == 8 else
                "rack_2p0" if price_mult == 2 and hours == 8 else
                "test_4h" if price_mult == 1 and hours == 4 else
                "rack_2p0_test_4h" if price_mult == 2 and hours == 4 else
                f"rack_{price_mult:g}x_test_{hours:g}h")
        ins, design, equip, assignments, lambdas, costs = _setup(pool, price_mult, hours)
        design_rows.append(dict(condition=cond, rack_cost_mult=price_mult, module_test_h=hours,
                                racks_total=int(equip["C_reoptimized_C1_P4R2"][:, 1].sum()),
                                workers_total=int(equip["C_reoptimized_C1_P4R2"][:, 2].sum()),
                                annualized_cost=costs["C_reoptimized_C1_P4R2"],
                                mip_gap=design.gap, solve_seconds=design.sec,
                                train_seed=2030, train_N=50, commit=commit()))
        if (cond, price_mult, hours) in ANCHORS:
            sub = old[(old.condition == cond) & (old.rack_cost_mult == price_mult) &
                      (old.module_test_h == hours)].copy()
            for _, r in sub.iterrows():
                rows.append(dict(condition=cond, rack_cost_mult=price_mult, module_test_h=hours,
                                 config=r.config, rep=int(r.rep), net_after_equipment=r.net_after_equipment,
                                 net_terminal_per_day=r.net_terminal_per_day,
                                 annualized_equipment_cost=r.annualized_equipment_cost,
                                 days_to_label=r.days_to_label, util_F=r.util_F, util_R=r.util_R,
                                 storage_max=r.storage_max, refused=r.refused,
                                 evidence_source="reused_issue15_5rep_anchor", seed=71,
                                 rep_seed=int(r.rep_seed), commit=r.commit))
        else:
            for config, values in equip.items():
                eq = {2030: {cid: tuple(int(v) for v in values[j]) for j, cid in enumerate(ins.centers)}}
                prices = {2030: {cid: (float(lambdas[config][j, 0]), float(lambdas[config][j, 1]))
                                 for j, cid in enumerate(ins.centers)}}
                for rep in range(reps):
                    t0 = time.perf_counter()
                    tw = NetTwin(NetConfig(policy="P4", routing="R2", start="2030-01-01", days=365,
                                           case="base", equip=eq, assign={2030: assignments[config]},
                                           lam=prices, module_test_h=hours), pool, seed=71, rep=rep).run()
                    total, annual = summarize(tw)
                    y = annual[0]
                    rows.append(dict(condition=cond, rack_cost_mult=price_mult, module_test_h=hours,
                                     config=config, rep=rep,
                                     net_after_equipment=total["net_terminal_per_day"] - costs[config] / 365,
                                     net_terminal_per_day=total["net_terminal_per_day"],
                                     annualized_equipment_cost=costs[config], days_to_label=total["days_to_label"],
                                     util_F=y["util_F"], util_R=y["util_R"], storage_max=y["storage_max"],
                                     refused=total["refused"], evidence_source="new_issue15c_screen",
                                     seed=71, rep_seed=rep, commit=commit(), wall_seconds=time.perf_counter()-t0))
        print(f"{cond}: optimized racks={design_rows[-1]['racks_total']}, "
              f"workers={design_rows[-1]['workers_total']}; observations={len(rows)}", flush=True)
    raw = pd.DataFrame(rows)
    raw.to_csv(OUT / "break_even_replications.csv", index=False)
    pd.DataFrame(design_rows).to_csv(OUT / "break_even_designs.csv", index=False)
    summary = summarize_grid(raw)
    summary.to_csv(OUT / "break_even_summary.csv", index=False)
    return raw, summary


def summarize_grid(raw: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for cond, g in raw.groupby("condition"):
        by = {n: d.set_index("rep") for n, d in g.groupby("config")}
        a = by["A_current_P4R2"]["net_after_equipment"]
        for arm in ("B_legacy_C1_P4R2", "C_reoptimized_C1_P4R2"):
            d = by[arm]["net_after_equipment"] - a
            n = len(d); sd = float(d.std(ddof=1)) if n > 1 else float("nan")
            half = 2.776 * sd / np.sqrt(n) if n == 5 else (2.045 * sd / np.sqrt(n) if n == 30 else 1.96 * sd / np.sqrt(n))
            rows.append(dict(condition=cond, config=arm,
                             rack_cost_mult=float(g.rack_cost_mult.iloc[0]),
                             module_test_h=float(g.module_test_h.iloc[0]),
                             current_mean=float(a.mean()), investment_mean=float(by[arm].net_after_equipment.mean()),
                             investment_minus_current=float(d.mean()), ci95_low=float(d.mean()-half),
                             ci95_high=float(d.mean()+half), repetitions=n,
                             mean_delay_days=float(by[arm].days_to_label.mean()),
                             mean_util_R=float(by[arm].util_R.mean()),
                             mean_storage_max=float(by[arm].storage_max.mean()),
                             mean_refused=float(by[arm].refused.mean())))
    return pd.DataFrame(rows)


def run_refine(reps: int = 30) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Refine the investment boundary around the 5-replication grid crossings."""
    from battery_triage.m9_twin.network_twin import NetConfig, NetTwin, summarize
    from battery_triage.m9_twin.pool import load_pool

    OUT.mkdir(parents=True, exist_ok=True)
    pool = load_pool(str(POOL))
    screen_path = OUT / "break_even_replications.csv"
    screen = pd.read_csv(screen_path) if screen_path.exists() else pd.DataFrame()
    old_refine_path = OUT / "break_even_refine_replications.csv"
    old_refine = pd.read_csv(old_refine_path) if old_refine_path.exists() else pd.DataFrame()
    rows = old_refine.to_dict("records")
    # Prices bracket the screen's sign changes for 4h, 6h, and 8h.
    boundary = [(2.0, 4.0), (1.25, 6.0), (1.35, 6.0), (0.9, 8.0), (1.0, 8.0)]
    if len(screen):
        boundary_names = {"base" if p == 1 and h == 8 else
                          "rack_2p0_test_4h" if p == 2 and h == 4 else
                          f"rack_{p:g}x_test_{h:g}h" for p, h in boundary}
        rows.extend(screen[screen.condition.isin(boundary_names) &
                           screen.config.isin(["A_current_P4R2", "C_reoptimized_C1_P4R2"])]
                    .to_dict("records"))
    for price_mult, hours in boundary:
        cond = ("base" if price_mult == 1 and hours == 8 else
                "rack_2p0_test_4h" if price_mult == 2 and hours == 4 else
                f"rack_{price_mult:g}x_test_{hours:g}h")
        existing_all = pd.concat([
            screen[(screen.condition == cond) & screen.config.isin(["A_current_P4R2", "C_reoptimized_C1_P4R2"])]
            if len(screen) else pd.DataFrame(),
            old_refine[(old_refine.condition == cond) & old_refine.config.isin(["A_current_P4R2", "C_reoptimized_C1_P4R2"])]
            if len(old_refine) else pd.DataFrame(),
        ], ignore_index=True)
        complete = all(len(set(existing_all.loc[existing_all.config == arm, "rep"].astype(int))) >= reps
                       for arm in ("A_current_P4R2", "C_reoptimized_C1_P4R2"))
        if complete:
            print(f"refined {cond}: already complete", flush=True)
            continue
        ins, design, equip, assignments, lambdas, costs = _setup(pool, price_mult, hours)
        for config in ("A_current_P4R2", "C_reoptimized_C1_P4R2"):
            existing = pd.concat([
                screen[(screen.condition == cond) & (screen.config == config)] if len(screen) else pd.DataFrame(),
                old_refine[(old_refine.condition == cond) & (old_refine.config == config)]
                if len(old_refine) else pd.DataFrame(),
            ], ignore_index=True)
            have = set(existing.rep.astype(int)) if len(existing) else set()
            eq = {2030: {cid: tuple(int(v) for v in equip[config][j]) for j, cid in enumerate(ins.centers)}}
            price = {2030: {cid: (float(lambdas[config][j, 0]), float(lambdas[config][j, 1]))
                            for j, cid in enumerate(ins.centers)}}
            for rep in range(reps):
                if rep in have:
                    continue
                t0 = time.perf_counter()
                tw = NetTwin(NetConfig(policy="P4", routing="R2", start="2030-01-01", days=365,
                                       case="base", equip=eq, assign={2030: assignments[config]},
                                       lam=price, module_test_h=hours), pool, seed=71, rep=rep).run()
                total, annual = summarize(tw)
                rows.append(dict(condition=cond, rack_cost_mult=price_mult, module_test_h=hours,
                                 config=config, rep=rep,
                                 net_after_equipment=total["net_terminal_per_day"] - costs[config] / 365,
                                 net_terminal_per_day=total["net_terminal_per_day"],
                                 annualized_equipment_cost=costs[config],
                                 days_to_label=total["days_to_label"], util_F=annual[0]["util_F"],
                                 util_R=annual[0]["util_R"], storage_max=annual[0]["storage_max"],
                                 refused=total["refused"], evidence_source="new_issue15c_boundary_refinement",
                                 seed=71, rep_seed=rep, commit=commit(), wall_seconds=time.perf_counter()-t0))
                pd.DataFrame(rows).drop_duplicates(["condition", "config", "rep"], keep="last").to_csv(
                    old_refine_path, index=False)
            print(f"refined {cond}/{config}: {len(have | set(range(reps)))} paired rep IDs", flush=True)
    raw = pd.DataFrame(rows).drop_duplicates(["condition", "config", "rep"], keep="last")
    raw.to_csv(old_refine_path, index=False)
    selected = raw[(raw.config.isin(["A_current_P4R2", "C_reoptimized_C1_P4R2"]))]
    summaries = []
    for cond, g in selected.groupby("condition"):
        a = g[g.config == "A_current_P4R2"].set_index("rep").net_after_equipment
        c = g[g.config == "C_reoptimized_C1_P4R2"].set_index("rep").net_after_equipment
        d = c - a; n = len(d); half = 2.045 * d.std(ddof=1) / np.sqrt(n) if n == 30 else 1.96 * d.std(ddof=1) / np.sqrt(n)
        summaries.append(dict(condition=cond, price_mult=float(g.rack_cost_mult.iloc[0]),
                              module_test_h=float(g.module_test_h.iloc[0]), repetitions=n,
                              c_minus_current=float(d.mean()), ci95_low=float(d.mean()-half),
                              ci95_high=float(d.mean()+half)))
    summary = pd.DataFrame(summaries)
    summary.to_csv(OUT / "break_even_refinement_summary.csv", index=False)
    return raw, summary


def finalize_grid() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Combine screen and boundary repetitions and render the signed price-time map."""
    import matplotlib.pyplot as plt

    screen = pd.read_csv(OUT / "break_even_replications.csv")
    refine_path = OUT / "break_even_refine_replications.csv"
    refine = pd.read_csv(refine_path) if refine_path.exists() else pd.DataFrame()
    raw = pd.concat([screen, refine], ignore_index=True).drop_duplicates(
        ["condition", "config", "rep"], keep="last")
    raw.to_csv(OUT / "break_even_combined_replications.csv", index=False)
    rows = []
    for (cond, price_mult, hours), g in raw.groupby(["condition", "rack_cost_mult", "module_test_h"]):
        a = g[g.config == "A_current_P4R2"].set_index("rep").net_after_equipment
        if not len(a):
            continue
        for arm in ("B_legacy_C1_P4R2", "C_reoptimized_C1_P4R2"):
            arm_values = g[g.config == arm].set_index("rep").net_after_equipment
            if not len(arm_values):
                continue
            paired = pd.concat([a.rename("current"), arm_values.rename("investment")], axis=1).dropna()
            d = paired.investment - paired.current
            n = len(d); tcrit = 2.045 if n == 30 else (2.776 if n == 5 else 1.96)
            half = tcrit * d.std(ddof=1) / np.sqrt(n) if n > 1 else np.nan
            rows.append(dict(condition=cond, config=arm, rack_cost_mult=price_mult,
                             module_test_h=hours, repetitions=n,
                             investment_minus_current=float(d.mean()), ci95_low=float(d.mean()-half),
                             ci95_high=float(d.mean()+half),
                             mean_delay_days=float(g[g.config == arm].days_to_label.mean())))
    summary = pd.DataFrame(rows)
    summary.to_csv(OUT / "break_even_paired_summary.csv", index=False)
    c = summary[summary.config == "C_reoptimized_C1_P4R2"].copy()
    fig, ax = plt.subplots(figsize=(9.6, 5.4), constrained_layout=True)
    vals = np.zeros((len((0.5, 1.0, 1.5, 2.0)), 3)); labels = {}
    times = (4.0, 6.0, 8.0); prices = (0.5, 1.0, 1.5, 2.0)
    for i, p in enumerate(prices):
        for j, h in enumerate(times):
            hit = c[(c.rack_cost_mult == p) & (c.module_test_h == h)]
            if not len(hit):
                continue
            r = hit.iloc[0]; v = float(r.investment_minus_current); vals[i, j] = v
            sign = "+" if r.ci95_low > 0 else ("−" if r.ci95_high < 0 else "±")
            labels[(i, j)] = f"${v/1000:+.1f}k/day\n{sign} 95% CI; n={int(r.repetitions)}"
    lim = max(abs(vals.min()), abs(vals.max()))
    im = ax.imshow(vals/1000, cmap="RdYlGn", vmin=-lim/1000, vmax=lim/1000, aspect="auto")
    ax.set_xticks(range(3), ["4 hours", "6 hours", "8 hours"])
    ax.set_yticks(range(4), ["0.5×", "1.0×", "1.5×", "2.0×"])
    ax.set_xlabel("Module test time")
    ax.set_ylabel("Rack price (relative to study assumption)")
    ax.set_title("C1 reoptimized investment minus current equipment\n2030 P4+R2 operating twin")
    for (i, j), label in labels.items():
        ax.text(j, i, label, ha="center", va="center", fontsize=9,
                color="black", fontweight="bold")
    fig.colorbar(im, ax=ax, label="USD/day")
    fig.savefig(OUT / "break_even_map.svg")
    fig.savefig(OUT / "break_even_map.png", dpi=180)
    plt.close(fig)
    return raw, summary


def _cashflow(schedule: pd.DataFrame, capex_per_rack: float, install_mult: float,
              maintenance_mult: float, discount: float, life: int, annual_operating: pd.Series,
              years=range(2027, 2034)) -> pd.DataFrame:
    """Scenario cash flow; no salvage for assets past their modeled life at horizon end."""
    annual_racks = schedule.set_index("year").racks.to_dict()
    workers = schedule.set_index("year").workers.to_dict()
    # Incremental racks are bought as gross project cash outflows; replacements enter at expiry.
    assets = []
    rows = []
    for year in years:
        target = int(annual_racks.get(year, annual_racks.get(min(annual_racks), 0)))
        prev = int(annual_racks.get(year - 1, 0))
        add = max(0, target - prev)
        # Expired assets are replaced only to preserve that year's target capacity.
        replacement = sum(a["qty"] for a in assets if a["year"] + life == year)
        if replacement:
            assets = [a for a in assets if a["year"] + life != year]
            add += replacement
        if add:
            assets.append({"year": year, "qty": add})
        capex = add * capex_per_rack * (1 + install_mult)
        maintenance = maintenance_mult * sum(a["qty"] * capex_per_rack for a in assets)
        wage = float(workers.get(year, 0)) * net.WORKER_USD_YEAR
        operation = float(annual_operating.get(year, 0.0))
        net_cf = operation - capex - maintenance - wage
        age_weights = sum(a["qty"] * max(0, life - (year - a["year"])) / life for a in assets)
        salvage = age_weights * capex_per_rack if year == max(years) else 0.0
        npv_cf = net_cf + salvage
        rows.append(dict(year=year, racks=target, workers=int(workers.get(year, 0)),
                         new_racks=add, capex_install=capex, maintenance=maintenance,
                         worker_cost=wage, operating_net=operation, salvage=salvage,
                         net_cashflow=npv_cf, discount_factor=1/(1+discount)**(year-min(years)),
                         discounted_cashflow=npv_cf/(1+discount)**(year-min(years))))
    return pd.DataFrame(rows)


def _payback_after_first_investment(cf: pd.DataFrame) -> int | None:
    """First year cumulative discounted cash flow turns nonnegative after first CapEx."""
    invested = cf[cf.capex_install > 0]
    if invested.empty:
        return None
    first_year = int(invested.year.min())
    after = cf[cf.year >= first_year].sort_values("year")
    recovered = after.loc[after.discounted_cashflow.cumsum() >= 0, "year"]
    return int(recovered.iloc[0]) if len(recovered) else None


def run_longterm() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Compare seven-year operating strategies and explicit cash-flow assumptions."""
    from battery_triage.m9_twin.network_twin import NetConfig, NetTwin, summarize as sum_net
    from battery_triage.m9_twin.pool import load_pool

    OUT.mkdir(parents=True, exist_ok=True)
    years = list(range(2027, 2034)); days = 2556
    center_ids = list(net.center_table(0).index)
    initial = net.center_table(0).loc[center_ids, ["F0", "R0", "B0"]].to_numpy(float)
    plans = pd.read_csv(REPORTS / "exp5_centers.csv")
    pool = load_pool(str(POOL)); cls = saa.pack_classes(pool)
    scenarios = {}

    # S0: current in-use equipment, with current-network shadow prices.
    s0eq, s0lam = {}, {}
    for y in years:
        f = plans[(plans.case == "base") & (plans.year == y)].set_index("center").loc[center_ids]
        s0eq[y] = {cid: tuple(int(v) for v in net.center_table(0).loc[cid, ["F0", "R0", "B0"]]) for cid in center_ids}
        s0lam[y] = {cid: (float(f.loc[cid, "lam_F_current"]), float(f.loc[cid, "lam_M_current"])) for cid in center_ids}
    scenarios["S0_current_equipment"] = (s0eq, s0lam, 1.0, 8.0)

    # S1: original cumulative C1 plan and its documented shadow prices.
    s1eq, s1lam = {}, {}
    for y in years:
        f = plans[(plans.case == "base") & (plans.year == y)].set_index("center").loc[center_ids]
        s1eq[y] = {cid: (int(f.loc[cid, "pack_ch"]), int(f.loc[cid, "racks"]), int(f.loc[cid, "workers"])) for cid in center_ids}
        s1lam[y] = {cid: (float(f.loc[cid, "lam_F"]), float(f.loc[cid, "lam_M"])) for cid in center_ids}
    scenarios["S1_original_C1"] = (s1eq, s1lam, 1.0, 8.0)

    # Additions are center-specific; shift each year's C1 increment by one year (S2)
    # or release half now and half one year later (S3). The rule uses current-year plans only.
    base_totals = {y: np.array([[s1eq[y][c][k] for k in range(3)] for c in center_ids], float) for y in years}
    init = initial.copy()
    incs = {y: np.maximum(base_totals[y] - (init if y == years[0] else base_totals[y-1]), 0) for y in years}
    for name in ("S2_one_year_defer", "S3_half_step"):
        eqs, lams, prev = {}, {}, init.copy()
        carry = np.zeros_like(init)
        for y in years:
            if name == "S2_one_year_defer":
                add = incs[y-1] if y > years[0] else np.zeros_like(init)
            else:
                half_now = np.floor(incs[y] / 2)
                add = half_now + carry
                carry = incs[y] - half_now
            total = prev + add
            eqs[y] = {c: tuple(int(v) for v in total[j]) for j, c in enumerate(center_ids)}
            ins = saa.make_instance(y, cls, N=50, seed=y, base=prev)
            alloc = saa.nearest_assignment(ins)
            ev = saa.evaluate(ins, add, alloc, duals=True)
            lams[y] = {c: (float(ev["lam"][j, 0]), float(ev["lam"][j, 1])) for j, c in enumerate(center_ids)}
            prev = total
        scenarios[name] = (eqs, lams, 1.0, 8.0)

    # S4 reoptimizes each year using only that year's forecast and a known 1.5x rack
    # price scenario; it does not use future realized demand.
    eqs, lams, prev = {}, {}, init.copy()
    for y in years:
        ins = saa.make_instance(y, cls, N=50, seed=y, base=prev, rack_cost_mult=1.5, module_test_h=8.0)
        d = saa.solve(ins, time_limit=900, gap=5e-3, duals=True)
        total = saa.carry_forward_equipment(prev, d.add)
        eqs[y] = {c: tuple(int(v) for v in total[j]) for j, c in enumerate(center_ids)}
        lams[y] = {c: (float(d.lam[j, 0]), float(d.lam[j, 1])) for j, c in enumerate(center_ids)}
        prev = total
    scenarios["S4_reopt_price_1p5"] = (eqs, lams, 1.5, 8.0)

    rep_rows, annual_rows = [], []
    for name, (equip, lam, price_mult, hours) in scenarios.items():
        for rep in range(10):
            t0 = time.perf_counter()
            tw = NetTwin(NetConfig(policy="P4", routing="R2", start="2027-01-01", days=days,
                                   case="base", equip=equip, lam=lam, module_test_h=hours),
                         pool, seed=71, rep=rep).run()
            total, annual = sum_net(tw)
            rep_rows.append(dict(strategy=name, rep=rep, net_per_day=total["net_per_day"],
                                 net_terminal_per_day=total["net_terminal_per_day"],
                                 terminal_per_day=total["terminal_per_day"],
                                 days_to_label=total["days_to_label"], unlabelled_end=total["unlabelled_end"],
                                 wall_seconds=time.perf_counter()-t0, seed=71, price_mult=price_mult,
                                 module_test_h=hours))
            for y in annual:
                annual_rows.append(dict(strategy=name, rep=rep, **y))
            print(f"{name} rep={rep+1}/10 complete", flush=True)
    totals = pd.DataFrame(rep_rows); annual = pd.DataFrame(annual_rows)
    totals.to_csv(OUT / "longterm_twin_replications.csv", index=False)
    annual.to_csv(OUT / "longterm_twin_years.csv", index=False)

    # Build cash flows as incremental operating value over S0, less project capex,
    # installation, maintenance and wages. Existing equipment is sunk; no annualized
    # charge is subtracted here, avoiding a duplicate capital charge.
    annualized = net.RACK_USD_YEAR
    assumptions = [(life, disc, install, maint) for life in (3, 5, 8)
                   for disc, install, maint in ((.03, 0.0, .02), (.07, .10, .05), (.12, .20, .10))]
    cf_rows, sum_rows = [], []
    s0 = annual[annual.strategy == "S0_current_equipment"].set_index(["rep", "year"])
    for name, (equip, lam, price_mult, hours) in scenarios.items():
        if name == "S0_current_equipment":
            continue
        schedule = pd.DataFrame([dict(year=y,
                                      racks=sum(equip[y][c][1] for c in center_ids),
                                      workers=sum(equip[y][c][2] for c in center_ids)) for y in years])
        annual_rows_one = annual[annual.strategy == name]
        for life, disc, install, maint in assumptions:
            npvs = []
            for rep in range(10):
                yop = {}
                for y in years:
                    op = float(annual_rows_one[(annual_rows_one.rep == rep) & (annual_rows_one.year == y)].net.iloc[0])
                    baseop = float(s0.loc[(rep, y), "net"])
                    if y == years[-1]:
                        term = float(totals[(totals.strategy == name) & (totals.rep == rep)].terminal_per_day.iloc[0] * days)
                        base_term = float(totals[(totals.strategy == "S0_current_equipment") &
                                                 (totals.rep == rep)].terminal_per_day.iloc[0] * days)
                        op += term; baseop += base_term
                    yop[y] = op - baseop
                schedule_cf = schedule.copy()
                cf = _cashflow(schedule_cf, annualized * 5 * price_mult, install, maint, disc, life,
                               pd.Series(yop), years)
                cf.insert(0, "strategy", name); cf["rep"] = rep; cf["life"] = life; cf["discount"] = disc
                cf["install_mult"] = install; cf["maintenance_mult"] = maint
                cf["incremental_operating_net"] = cf.operating_net
                cf_rows.append(cf)
                npvs.append(float(cf.discounted_cashflow.sum()))
            arr = np.array(npvs)
            half = 2.262 * arr.std(ddof=1) / np.sqrt(len(arr))
            sum_rows.append(dict(strategy=name, life=life, discount=disc, install_mult=install,
                                 maintenance_mult=maint, reps=len(arr), npv_mean=float(arr.mean()),
                                 npv_ci95_low=float(arr.mean()-half), npv_ci95_high=float(arr.mean()+half),
                                 capex_install_mean=float(cf.capex_install.sum()),
                                 maintenance_mean=float(cf.maintenance.sum()), worker_cost_mean=float(cf.worker_cost.sum()),
                                 salvage_mean=float(cf.salvage.sum()),
                                 payback_year=_payback_after_first_investment(cf),
                                 price_mult=price_mult, module_test_h=hours))
    flows = pd.concat(cf_rows, ignore_index=True) if cf_rows else pd.DataFrame()
    summary = pd.DataFrame(sum_rows)
    flows.to_csv(OUT / "longterm_cashflows.csv", index=False)
    summary.to_csv(OUT / "longterm_npv_summary.csv", index=False)
    return flows, summary


def main() -> None:
    mode = sys.argv[1] if len(sys.argv) > 1 else "grid"
    reps = int(sys.argv[2]) if len(sys.argv) > 2 else 5
    OUT.mkdir(parents=True, exist_ok=True)
    if mode in ("grid", "all"):
        raw, summary = run_grid(reps)
        print("\nBreak-even screen:")
        print(summary.to_string(index=False))
    if mode == "refine":
        raw, summary = run_refine(reps if len(sys.argv) > 2 else 30)
        print("\nBreak-even refinement:")
        print(summary.to_string(index=False))
    if mode == "finalize":
        raw, summary = finalize_grid()
        print(summary[summary.config == "C_reoptimized_C1_P4R2"].to_string(index=False))
        return
    if mode in ("longterm", "all"):
        raw7, summary7 = run_longterm()
        print("\nLong-term NPV scenarios:")
        print(summary7.to_string(index=False))
    manifest = dict(commit=commit(), source_pool_sha256=sha256(POOL),
                    source_exp5_plan_sha256=sha256(REPORTS / "exp5_centers.csv"),
                    source_issue15_operational_sha256=sha256(REPORTS / "exp15_investment_comparison.csv"),
                    grid=[{"price_mult": p, "module_test_h": h} for p, h in GRID],
                    screen_reps=reps, seed=71, K=600, worker_cost_mult=1.0,
                    issue16_baseline="24 modules; sigma=0.023; minimum module; unchanged",
                    output_description="K=600 operational/finance screen; 15-B anchors reused; annualized investment separated from cash-flow sensitivities")
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
