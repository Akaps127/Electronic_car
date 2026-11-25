from __future__ import annotations

import datetime as dt
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import t

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "issue08_p4_cost_lambda"
POOL_PATH = ROOT / "data" / "derived" / "twin_pools" / "net_base.npz"
CENTERS_PATH = ROOT / "reports" / "exp5_centers.csv"
PLAN_PATH = ROOT / "reports" / "exp5_plan.csv"
YEARS = tuple(range(2027, 2034))
DAYS = (dt.date(2034, 1, 1) - dt.date(2027, 1, 1)).days
SEED = 71
S1_STORAGE = {"KECO_SH": 1253, "KECO_HS": 1253, "KECO_JE": 1253, "KECO_DS": 1252, "POHANG": 3000}


def inputs():
    from battery_triage.m10_network import network as net

    centers = pd.read_csv(CENTERS_PATH)
    plan = pd.read_csv(PLAN_PATH).set_index(["case", "year"])
    equipment, assign, lam, equip_day = {}, {}, {}, {}
    for year in YEARS:
        rows = centers[(centers.case == "base") & (centers.year == year)].set_index("center").loc[net.center_table().index]
        equipment[year] = {cid: (int(r.pack_ch), int(r.racks), int(r.workers)) for cid, r in rows.iterrows()}
        lam[year] = {cid: (float(r.lam_F), float(r.lam_M)) for cid, r in rows.iterrows()}
        a = np.zeros((len(net.SIDO), len(rows)))
        for j, (cid, row) in enumerate(rows.iterrows()):
            for sido in str(row.sido).split(", "):
                if sido in net.SIDO:
                    a[net.SIDO.index(sido), j] = 1.0
        if not np.all(a.sum(axis=1) == 1):
            raise ValueError(f"C1 assignment is incomplete or duplicated in {year}")
        assign[year] = a
        equip_day[year] = float(plan.loc[("base", year), "equip_total"]) / 365.0
    return equipment, assign, lam, equip_day, centers


def price_table(multiplier: float, centers: pd.DataFrame, pool: dict) -> tuple[dict, list[dict]]:
    """Re-evaluate C1 recourse duals at fixed exp5 equipment and assignments."""
    from battery_triage.m10_network import saa
    from battery_triage.m9_twin.network_twin import C_FULL, C_MOD

    cls = saa.pack_classes(pool, c_full=C_FULL * multiplier, c_mod=C_MOD * multiplier)
    base = None
    annual, price_rows = {}, []
    for year in YEARS:
        inst = saa.make_instance(year, cls, N=50, seed=year, base=base)
        rows = centers[(centers.case == "base") & (centers.year == year)].set_index("center").loc[inst.centers]
        total = rows[["pack_ch", "racks", "workers"]].to_numpy(float)
        add = total - inst.base
        if np.any(add < -1e-8):
            raise ValueError(f"fixed C1 equipment decreases in {year}")
        a = np.zeros((len(inst.sido), len(inst.centers)))
        for j, (cid, row) in enumerate(rows.iterrows()):
            for sido in str(row.sido).split(", "):
                if sido in inst.sido:
                    a[inst.sido.index(sido), j] = 1.0
        ev = saa.evaluate(inst, add, a, duals=True)
        annual[year] = {cid: (float(ev["lam"][j, 0]), float(ev["lam"][j, 1]))
                        for j, cid in enumerate(inst.centers)}
        for j, cid in enumerate(inst.centers):
            price_rows.append({"cost_mult": multiplier, "year": year, "center": cid,
                               "lambda_F_fixed": float(rows.loc[cid, "lam_F"]),
                               "lambda_M_fixed": float(rows.loc[cid, "lam_M"]),
                               "lambda_F_recomputed": float(ev["lam"][j, 0]),
                               "lambda_M_recomputed": float(ev["lam"][j, 1]),
                               "F_difference": float(ev["lam"][j, 0] - rows.loc[cid, "lam_F"]),
                               "M_difference": float(ev["lam"][j, 1] - rows.loc[cid, "lam_M"]),
                               "equipment_fixed": True, "assignment_fixed": True,
                               "N": 50, "saa_seed": year, "objective_cost_mult": multiplier})
        base = total
    return annual, price_rows


def ci(values) -> tuple[float, float, float]:
    x = np.asarray(values, dtype=float)
    x = x[np.isfinite(x)]
    if not len(x):
        return float("nan"), float("nan"), float("nan")
    mean = float(x.mean())
    if len(x) < 2:
        return mean, float("nan"), float("nan")
    half = float(t.ppf(0.975, len(x) - 1) * x.std(ddof=1) / np.sqrt(len(x)))
    return mean, mean - half, mean + half


def paired_table(raw: pd.DataFrame, stage: str, metrics: list[str]) -> pd.DataFrame:
    arms = sorted(raw.arm.unique())
    pairs = []
    for i, arm_a in enumerate(arms):
        a = raw[raw.arm == arm_a].set_index("rep")
        for arm_b in arms[i + 1:]:
            b = raw[raw.arm == arm_b].set_index("rep")
            common = sorted(set(a.index) & set(b.index))
            for metric in metrics:
                diffs = b.loc[common, metric].to_numpy(float) - a.loc[common, metric].to_numpy(float)
                mean, low, high = ci(diffs)
                pairs.append({"stage": stage, "arm_a": arm_a, "arm_b": arm_b, "metric": metric,
                              "n_pairs": len(common), "arm_b_minus_arm_a": mean,
                              "ci95_low": low, "ci95_high": high,
                              "wins_b": int(np.sum(diffs > 0)) if metric.startswith("net_") else np.nan})
    return pd.DataFrame(pairs)


def run_accounting(tw, total: dict, equipment_per_day: float, cost_mult: float) -> dict:
    from battery_triage.m9_twin.network_twin import C_FULL, C_MOD, C_BMS, C_QUICK
    from battery_triage.m9_twin.issue08 import accounting_total

    days = tw.cfg.days
    label = tw.rec
    sale_value = float(sum(r[6] for r in label))
    counts_f = sum(r[5] == "F" for r in label)
    counts_m = sum(r[5] == "M" for r in label)
    inspection_cost = float(counts_f * C_FULL * cost_mult + counts_m * C_MOD * cost_mult)
    inspection_F_cost = float(counts_f * C_FULL * cost_mult)
    inspection_M_cost = float(counts_m * C_MOD * cost_mult)
    recorded_cost = float(sum(r[7] for r in label))
    tier1_cost = recorded_cost - inspection_cost
    T = days * 24.0
    h = tw.cfg.hold_day / 24.0
    holding_hours = sum(max(0.0, min(r[4], T) - r[2]) for r in label)
    holding_hours += sum(max(0.0, T - u[1]) for u in tw.unlab.values())
    holding_cost = float(h * holding_hours)
    refused = tw.refused
    outsourced_gross = float(sum(r[2] + tw.cfg.c_out for r in refused))
    outsourced_cost = float(len(refused) * tw.cfg.c_out)
    transport_cost = float(sum(r[8] for r in label) + sum(u[2] for u in tw.unlab.values())
                           + sum(r[3] for r in refused))
    terminal_value = float(sum(float(tw.P[f"v{int(tw.P['route1'][u[4]])}"][u[4]])
                               for u in tw.unlab.values()))
    parts = {"sale_value": sale_value, "outsourced_gross_value": outsourced_gross,
             "tier1_cost": tier1_cost, "inspection_cost": inspection_cost,
             "holding_cost": holding_cost, "outsourced_cost": outsourced_cost,
             "transport_cost": transport_cost, "terminal_value": terminal_value,
             "equipment_cost": equipment_per_day * days}
    checked = accounting_total(parts)
    run_total = total["net_terminal_per_day"] * days
    if abs(checked["net_terminal_total"] - run_total) > 0.01:
        raise AssertionError(f"accounting mismatch: {checked['net_terminal_total']} vs {run_total}")
    if abs(checked["net_terminal_after_equip_total"]
           - (total["net_terminal_per_day"] - equipment_per_day) * days) > 0.01:
        raise AssertionError("equipment-adjusted accounting mismatch")
    row = {f"{key}_total": value for key, value in parts.items()}
    row.update({f"{key}_per_day": value / days for key, value in parts.items()})
    row.update(checked)
    row["net_operating_per_day"] = checked["net_operating_total"] / days
    row["net_terminal_per_day"] = checked["net_terminal_total"] / days
    row["net_terminal_after_equip_per_day"] = checked["net_terminal_after_equip_total"] / days
    row["simulator_net_terminal_per_day"] = total["net_terminal_per_day"]
    row["reconciliation_error_usd"] = checked["net_terminal_total"] - run_total
    row["inspection_F_count"] = int(counts_f)
    row["inspection_M_count"] = int(counts_m)
    row["inspection_F_cost_total"] = inspection_F_cost
    row["inspection_M_cost_total"] = inspection_M_cost
    row["labelled_count"] = len(label)
    row["outsourced_count"] = len(refused)
    row["tier1_cost_check_only"] = tier1_cost
    return row


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()
