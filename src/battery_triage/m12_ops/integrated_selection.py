"""Paired analysis helpers for the integrated policy-selection study."""
from __future__ import annotations

import itertools

import numpy as np
import pandas as pd
from scipy.stats import t


FACTOR_LEVELS = {
    "route": ("R0", "R2"),
    "ai_policy": ("Legacy", "Recal"),
    "investment": ("I0", "I1"),
}


def paired_factorial_effects(raw: pd.DataFrame, value: str) -> pd.DataFrame:
    """Return paired factorial contrasts and t-based 95% confidence intervals.

    Main effects are high-minus-low averaged over the other factors. Interaction
    effects are the corresponding difference-in-differences, averaged over any
    remaining factors. Replication IDs must contain one observation for every
    cell so arm-specific missingness cannot silently alter the paired estimand.
    """
    required = {"rep", value, *FACTOR_LEVELS}
    missing = required - set(raw.columns)
    if missing:
        raise ValueError(f"factorial data missing columns: {sorted(missing)}")
    frame = raw[["rep", value, *FACTOR_LEVELS]].copy()
    if frame[value].isna().any() or not np.isfinite(frame[value].to_numpy(float)).all():
        raise ValueError("factorial values must be finite")
    for factor, levels in FACTOR_LEVELS.items():
        observed = set(frame[factor].unique())
        if observed != set(levels):
            raise ValueError(f"{factor} must have levels {levels}; got {sorted(observed)}")
    if frame.duplicated(["rep", *FACTOR_LEVELS]).any():
        raise ValueError("each replication must contain each factorial cell exactly once")
    cell_count = len(FACTOR_LEVELS["route"]) * len(FACTOR_LEVELS["ai_policy"]) * len(FACTOR_LEVELS["investment"])
    if not frame.groupby("rep", observed=True).size().eq(cell_count).all():
        raise ValueError("each replication must contain all eight factorial cells")

    cell_values = frame.pivot(index="rep", columns=list(FACTOR_LEVELS), values=value)
    contrasts: dict[str, pd.Series] = {}
    factors = tuple(FACTOR_LEVELS)
    for order in (1, 2, 3):
        for included in itertools.combinations(factors, order):
            excluded = tuple(f for f in factors if f not in included)
            contrast = pd.Series(0.0, index=cell_values.index)
            for held in itertools.product(*(FACTOR_LEVELS[f] for f in excluded)):
                held_values = dict(zip(excluded, held))
                for corners in itertools.product((0, 1), repeat=order):
                    selection = held_values | {
                        factor: FACTOR_LEVELS[factor][corner]
                        for factor, corner in zip(included, corners)
                    }
                    cell = tuple(selection[f] for f in factors)
                    sign = (-1) ** (order - sum(corners))
                    contrast += sign * cell_values[cell]
            contrast /= 2 ** len(excluded)
            key = "_x_".join(included)
            contrasts[key] = contrast

    rows = []
    for effect, values in contrasts.items():
        data = values.to_numpy(float)
        n = len(data)
        mean = float(data.mean())
        half = float(t.ppf(0.975, n - 1) * data.std(ddof=1) / np.sqrt(n)) if n > 1 else float("nan")
        rows.append(dict(effect=effect, n=n, estimate=mean,
                         ci95_low=mean - half, ci95_high=mean + half))
    return pd.DataFrame(rows)


def select_policy_comparisons(
    raw: pd.DataFrame,
    operating_metric: str,
    development_reps: list[int],
    validation_reps: list[int],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Select T0-T3 only on development replications and evaluate on held-out reps.

    T2 chooses each factor separately using its corresponding marginal signal:
    route and AI use operating performance; investment uses NPV. T3 selects a
    joint arm by development mean NPV. T4 is emitted only as a validation-set
    oracle reference and must not be used as an actionable policy.
    """
    required = {"rep", "route", "ai_policy", "investment", operating_metric, "npv"}
    missing = required - set(raw.columns)
    if missing:
        raise ValueError(f"selection data missing columns: {sorted(missing)}")
    development = set(int(x) for x in development_reps)
    validation = set(int(x) for x in validation_reps)
    if not development or not validation or development & validation:
        raise ValueError("development and validation replications must be nonempty and disjoint")
    if not development | validation <= set(raw.rep.astype(int).unique()):
        raise ValueError("requested development or validation replication is missing")

    frame = raw.copy()
    factors = ["route", "ai_policy", "investment"]
    observed_investments = set(frame.investment.unique())
    allowed_investments = ("I0", "I1", "I2", "I3")
    investment_levels = tuple(x for x in allowed_investments if x in observed_investments)
    if (observed_investments != set(investment_levels) or "I0" not in investment_levels
            or len(investment_levels) < 2):
        raise ValueError("investment candidates must include I0 and use known I0-I3 labels")
    if set(frame.route.unique()) != set(FACTOR_LEVELS["route"]):
        raise ValueError("selection requires both routing candidates")
    if set(frame.ai_policy.unique()) != set(FACTOR_LEVELS["ai_policy"]):
        raise ValueError("selection requires both AI candidates")
    if frame.duplicated(["rep", *factors]).any():
        raise ValueError("duplicate factorial arm within replication")
    for rep in development | validation:
        group = frame[frame.rep.astype(int).eq(rep)]
        expected_arms = 4 * len(investment_levels)
        if len(group) != expected_arms or group[factors].drop_duplicates().shape[0] != expected_arms:
            raise ValueError(f"replication {rep} does not contain all factorial arms")

    dev = frame[frame.rep.astype(int).isin(development)]
    val = frame[frame.rep.astype(int).isin(validation)]
    marginal_route = dev.groupby("route", observed=True)[operating_metric].mean()
    marginal_ai = dev.groupby("ai_policy", observed=True)[operating_metric].mean()
    marginal_investment = dev.groupby("investment", observed=True).npv.mean()
    t2 = (str(marginal_route.idxmax()), str(marginal_ai.idxmax()),
          str(marginal_investment.idxmax()))
    t3_row = (dev.groupby(factors, observed=True).npv.mean().reset_index()
              .sort_values(["npv", *factors], ascending=[False, True, True, True], kind="stable")
              .iloc[0])
    t3 = tuple(str(t3_row[f]) for f in factors)
    t1_row = (dev[dev.investment.eq("I0")]
              .groupby(["route", "ai_policy"], observed=True)[operating_metric].mean()
              .reset_index().sort_values([operating_metric, "route", "ai_policy"],
                                         ascending=[False, True, True], kind="stable")
              .iloc[0])
    policies = {
        "T0": ("R0", "Legacy", "I0"),
        "T1": (str(t1_row.route), str(t1_row.ai_policy), "I0"),
        "T2": t2,
        "T3": t3,
    }
    selected = pd.DataFrame([
        dict(policy=label, **dict(zip(factors, arm)),
             selection_basis=("fixed baseline" if label == "T0" else
                              "best development operating arm with I0" if label == "T1" else
                              "independent marginal choices" if label == "T2" else
                              "joint development mean NPV"))
        for label, arm in policies.items()
    ])

    evaluated_rows = []
    for policy, arm in policies.items():
        chosen = val
        for factor, level in zip(factors, arm):
            chosen = chosen[chosen[factor].eq(level)]
        for _, row in chosen.iterrows():
            evaluated_rows.append(dict(policy=policy, rep=int(row.rep),
                                       route=row.route, ai_policy=row.ai_policy,
                                       investment=row.investment,
                                       **{operating_metric: float(row[operating_metric]),
                                          "npv": float(row.npv)}))
    for rep, group in val.groupby("rep", observed=True):
        oracle = group.sort_values(["npv", *factors], ascending=[False, True, True, True],
                                   kind="stable").iloc[0]
        evaluated_rows.append(dict(policy="T4", rep=int(rep), route=oracle.route,
                                   ai_policy=oracle.ai_policy, investment=oracle.investment,
                                   **{operating_metric: float(oracle[operating_metric]),
                                      "npv": float(oracle.npv)}))
    return selected, pd.DataFrame(evaluated_rows)
