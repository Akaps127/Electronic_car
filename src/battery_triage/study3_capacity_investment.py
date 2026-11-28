"""Shared statistics and scenario helpers for study 3."""
from __future__ import annotations

import copy
import math

import numpy as np
import pandas as pd
from scipy.stats import t


def classify_ci(low: float, high: float) -> str:
    """Classify investment advantage using the whole paired 95% interval."""
    if low > 0:
        return "C1 우세"
    if high < 0:
        return "기존 설비 우세"
    return "불확정"


def paired_delta(current, investment, value: str = "net", rep: str = "rep") -> dict:
    """Summarize investment-minus-current using matched replication IDs."""
    a = current[[rep, value]].rename(columns={value: "current"})
    b = investment[[rep, value]].rename(columns={value: "investment"})
    if a[rep].duplicated().any() or b[rep].duplicated().any():
        raise ValueError("replication IDs must be unique within each arm")
    joined = a.merge(b, on=rep, how="outer", validate="one_to_one", indicator=True)
    if not joined["_merge"].eq("both").all():
        raise ValueError("current and investment must have the same replication IDs")
    delta = (joined["investment"] - joined["current"]).to_numpy(dtype=float)
    if not np.isfinite(delta).all():
        raise ValueError("paired net values must be finite")
    n = len(delta)
    if n < 2:
        raise ValueError("at least two paired replications are required")
    mean = float(delta.mean())
    half = float(t.ppf(0.975, n - 1) * delta.std(ddof=1) / math.sqrt(n))
    return {"n": n, "mean": mean, "ci95_low": mean - half, "ci95_high": mean + half,
            "wins": int(np.count_nonzero(delta > 0)), "losses": int(np.count_nonzero(delta < 0)),
            "ties": int(np.count_nonzero(delta == 0)), "classification": classify_ci(mean - half, mean + half)}


def validate_paired_draws(frame: pd.DataFrame, pair_fields: list[str], digest_field: str) -> int:
    """Require each compared arm in a pair to use the same exogenous draw trace."""
    required = {*pair_fields, digest_field}
    if not required.issubset(frame.columns):
        raise ValueError(f"pairing fields missing: {sorted(required - set(frame.columns))}")
    if frame[digest_field].isna().any():
        raise ValueError("draw digest cannot be missing")
    counts = frame.groupby(pair_fields, dropna=False)[digest_field].nunique(dropna=False)
    mismatches = counts[counts != 1]
    if not mismatches.empty:
        raise ValueError(f"draw pairing mismatch in {len(mismatches)} paired groups")
    return int(len(counts))


def investment_cashflow(schedule: dict, initial_equipment: dict, operating_delta: dict,
                        unit_capex: tuple[float, float], worker_annual_cost: float,
                        life_years: int, discount_rate: float, installation_rate: float,
                        maintenance_rate: float, terminal_battery_value: float = 0.0,
                        include_terminal_battery: bool = True,
                        include_equipment_salvage: bool = True) -> pd.DataFrame:
    """Build incremental CAPEX cash flows without charging M9 operating costs twice.

    Equipment tuples are (pack channels, racks, workers). Existing equipment is sunk;
    new chamber and rack purchases use explicit scenario proxies, while incremental
    workers are paid annually. The two terminal values remain separate columns.
    """
    if not schedule:
        raise ValueError("equipment schedule cannot be empty")
    life = int(life_years)
    if life < 1:
        raise ValueError("life_years must be a positive integer")
    numbers = [discount_rate, installation_rate, maintenance_rate, worker_annual_cost,
               terminal_battery_value, *unit_capex]
    if any(not np.isfinite(float(x)) for x in numbers):
        raise ValueError("cash-flow assumptions must be finite")
    if discount_rate <= -1 or min(installation_rate, maintenance_rate, worker_annual_cost,
                                  *unit_capex) < 0:
        raise ValueError("cash-flow costs must be nonnegative and discount rate greater than -1")
    years = sorted(int(y) for y in schedule)
    if len(years) != len(schedule):
        raise ValueError("equipment schedule years must be unique integers")
    previous = {cid: tuple(int(x) for x in values) for cid, values in initial_equipment.items()}
    initial = dict(previous)
    assets: list[dict] = []
    rows = []
    for year in years:
        target = {cid: tuple(int(x) for x in values)
                  for cid, values in schedule[year].items()}
        for cid, values in previous.items():
            target.setdefault(cid, values)
        if any(len(values) != 3 or any(x < 0 for x in values) for values in target.values()):
            raise ValueError("equipment tuples must contain three nonnegative integer counts")
        for cid, values in target.items():
            before = previous.get(cid, (0, 0, 0))
            if any(values[k] < before[k] for k in range(3)):
                raise ValueError("equipment schedule cannot decrease existing capacity")

        expired = {kind: sum(a["qty"] for a in assets
                             if a["kind"] == kind and a["year"] + life <= year)
                   for kind in ("F", "R")}
        assets = [a for a in assets if a["year"] + life > year]
        added = {
            "F": sum(target[cid][0] - previous.get(cid, (0, 0, 0))[0] for cid in target) + expired["F"],
            "R": sum(target[cid][1] - previous.get(cid, (0, 0, 0))[1] for cid in target) + expired["R"],
        }
        for kind in ("F", "R"):
            qty = int(added[kind])
            if qty:
                cost = float(unit_capex[0 if kind == "F" else 1])
                assets.append(dict(kind=kind, year=year, qty=qty, unit_cost=cost))
        capex_base = sum(added[kind] * float(unit_capex[0 if kind == "F" else 1])
                         for kind in ("F", "R"))
        capex = capex_base * (1.0 + installation_rate)
        maintenance = maintenance_rate * sum(a["qty"] * a["unit_cost"] for a in assets)
        new_workers = sum(max(0, target[cid][2] - initial.get(cid, (0, 0, 0))[2])
                          for cid in target)
        worker_cost = new_workers * worker_annual_cost
        operation = float(operating_delta.get(year, 0.0))
        terminal = float(terminal_battery_value) if include_terminal_battery and year == years[-1] else 0.0
        salvage = 0.0
        if include_equipment_salvage and year == years[-1]:
            salvage = sum(a["qty"] * a["unit_cost"] *
                          max(0, life - (year - a["year"])) / life for a in assets)
        net = operation + terminal + salvage - capex - maintenance - worker_cost
        discount_factor = (1.0 + discount_rate) ** (year - years[0])
        rows.append(dict(year=year, operating_delta=operation, capex=capex,
                         maintenance=maintenance, worker_cost=worker_cost,
                         terminal_battery_value=terminal, equipment_salvage=salvage,
                         net_cashflow=net, discount_factor=discount_factor,
                         discounted_cashflow=net / discount_factor,
                         cash_available_before_capex=operation + terminal + salvage - maintenance - worker_cost))
        previous = target
    return pd.DataFrame(rows)


def scale_instance_demand(instance, multiplier: float):
    """Return a copied C1 instance with scenario demand multiplied uniformly."""
    multiplier = float(multiplier)
    if not math.isfinite(multiplier) or multiplier <= 0:
        raise ValueError("demand multiplier must be finite positive")
    scaled = copy.copy(instance)
    scaled.D = np.asarray(instance.D, dtype=float).copy() * multiplier
    return scaled


def select_mode_rows(frame, mode: str):
    """Select rows by the explicit mode column (DataFrame.mode is a method)."""
    if "mode" not in frame.columns:
        raise ValueError("results must contain a mode column")
    return frame.loc[frame["mode"].eq(mode)].copy()


def standardize_reused_price_rows(frame):
    """Map the 15-C rack-price field to the study-3 schema without losing values."""
    if "rack_cost_mult" not in frame.columns:
        raise ValueError("reused 15-C rows must contain rack_cost_mult")
    result = frame.copy()
    price = result["rack_cost_mult"].astype(float)
    if "rack_price_mult" in result.columns:
        result["rack_price_mult"] = result["rack_price_mult"].fillna(price)
    else:
        result["rack_price_mult"] = price
    return result
