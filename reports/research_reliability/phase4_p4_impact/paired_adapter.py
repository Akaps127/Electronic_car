"""Paired P4 handoff adapter with a strict policy/truth boundary."""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd
import numpy as np

POLICY_COLUMNS = ["dataset", "battery_id", "physical_group_id", "SOC", "q05", "q25", "q50", "q75", "q95"]
TRUTH_COLUMNS = ["dataset", "battery_id", "physical_group_id", "SOH"]


@dataclass(frozen=True)
class PairedInputs:
    policy: pd.DataFrame
    truth: pd.DataFrame
    calibration_groups: frozenset[str]
    method: str
    calibration_n: int
    repeat: int


def extract_paired_inputs(
    handoff: pd.DataFrame,
    dataset: str,
    calibration_n: int,
    repeat: int,
    method: str,
    group_universe: list[str] | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return one same-SOC row per independent test group as (policy, truth).

    For target calibration, the stored split's held-out rows define both the SOC
    measurement and physical-group test population. Other prediction methods are
    joined onto those exact battery/SOC keys.
    """
    required = {
        "evaluation", "dataset", "battery_id", "physical_group_id", "SOC", "SOH",
        "q05", "q25", "q50", "q75", "q95", "method", "calibration_sample_n",
        "calibration_repeat", "split_id", "calibration_truth_used_for_qhat",
        "test_truth_used_for_prediction",
    }
    missing = required - set(handoff.columns)
    if missing:
        raise ValueError(f"handoff is missing columns: {sorted(missing)}")
    if calibration_n not in (0, 10, 20, 40, 60):
        raise ValueError(f"unsupported calibration size: {calibration_n}")
    ds = handoff.loc[
        handoff.evaluation.eq("leave_one_dataset_out") & handoff.dataset.eq(dataset)
    ].copy()
    if ds.empty:
        raise ValueError(f"no LODO handoff rows for {dataset}")

    if calibration_n:
        target = ds.loc[
            ds.method.eq("new_target_group")
            & ds.calibration_sample_n.eq(calibration_n)
            & ds.calibration_repeat.eq(repeat)
        ]
        if target.empty:
            raise ValueError(f"no target split for {dataset}, n={calibration_n}, repeat={repeat}")
        if target.split_id.nunique() != 1:
            raise ValueError("target calibration repeat maps to multiple split IDs")
        if group_universe is None:
            raise ValueError("group_universe is required to reconstruct the saved target split")
        ordered_groups = sorted(set(map(str, group_universe)))
        n_groups = len(ordered_groups)
        n_test = max(10, int(np.ceil(0.25 * n_groups)))
        sizes = [n for n in (10, 20, 40, 60) if n <= n_groups - n_test]
        if calibration_n not in sizes:
            raise ValueError(f"n={calibration_n} is infeasible for {n_groups} groups")
        perm = np.random.default_rng(42 + 10000 + repeat).permutation(n_groups)
        test_groups = set(ordered_groups[i] for i in perm[:n_test])
        calibration_groups = frozenset(ordered_groups[i] for i in perm[n_test:n_test + calibration_n])
        observed_test_groups = set(target.physical_group_id.astype(str))
        if observed_test_groups != test_groups:
            raise ValueError("reconstructed target split does not match handoff test groups")
        test = target.copy()
        if test_groups & calibration_groups:
            raise ValueError("calibration/test physical-group overlap")
        if test.test_truth_used_for_prediction.astype(bool).any():
            raise ValueError("test SOH was marked as prediction input")
    else:
        # Existing target-split LODO predictions preserve the same random test
        # groups and selected SOC used later by each target recalibration repeat.
        source = ds.loc[ds.method.eq(method) & ds.calibration_sample_n.eq(0)
                        & ds.test_truth_used_for_prediction.eq(False)]
        if source.empty:
            raise ValueError(f"no rows for method {method} in {dataset}")
        source = source.loc[source.calibration_repeat.eq(repeat)]
        test = source.sort_values(["physical_group_id", "SOC"]).drop_duplicates("physical_group_id")
        calibration_groups = frozenset()

    # Match candidate predictions to the exact target test batteries and SOC readings.
    keys = test[["dataset", "battery_id", "physical_group_id", "SOC"]].drop_duplicates()
    candidate = ds.loc[
        ds.method.eq(method) & ds.calibration_sample_n.eq(calibration_n)
        & ds.calibration_repeat.eq(repeat)
        & ds.test_truth_used_for_prediction.eq(False)
    ].copy()
    merged = keys.merge(candidate, on=["dataset", "battery_id", "physical_group_id", "SOC"],
                        how="left", validate="one_to_one", suffixes=("", "_candidate"))
    if merged.q05.isna().any():
        raise ValueError(f"method {method} lacks paired prediction rows for selected test groups/SOC")
    truth = merged[TRUTH_COLUMNS].drop_duplicates().sort_values("physical_group_id").reset_index(drop=True)
    if truth.physical_group_id.duplicated().any():
        raise ValueError("a physical group has inconsistent SOH truth")
    policy = merged[POLICY_COLUMNS].sort_values("physical_group_id").reset_index(drop=True)
    if policy.physical_group_id.duplicated().any():
        raise ValueError("more than one SOC row selected for a physical group")
    if set(policy.physical_group_id) != set(truth.physical_group_id):
        raise ValueError("policy and truth physical groups differ")
    if "SOH" in policy.columns:
        raise AssertionError("SOH truth leaked into policy-facing frame")
    return policy, truth


def to_m9_pool_frame(policy: pd.DataFrame, truth: pd.DataFrame) -> pd.DataFrame:
    """Join evaluation truth only at the M9 simulation boundary.

    `build_pool` uses SOH to generate realized grades/values and post-inspection
    exact routes; its VOI decisions are calculated from q05..q95 and BMS state.
    """
    if "SOH" in policy.columns:
        raise ValueError("policy frame must not contain SOH")
    merged = policy.merge(truth, on=["dataset", "battery_id", "physical_group_id"],
                          how="inner", validate="one_to_one", suffixes=("", "_truth"))
    if len(merged) != len(policy) or len(merged) != len(truth):
        raise ValueError("policy and truth rows are not a one-to-one paired set")
    return merged[["dataset", "battery_id", "SOC", "SOH", "q05", "q25", "q50", "q75", "q95"]]
