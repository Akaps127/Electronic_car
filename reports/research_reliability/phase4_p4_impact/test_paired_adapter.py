from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paired_adapter import extract_paired_inputs, to_m9_pool_frame


def handoff_fixture():
    rows = []
    universe = [f"g{x:02}" for x in range(20)]
    perm = np.random.default_rng(42 + 10000).permutation(len(universe))
    test_groups = {universe[i] for i in perm[:10]}
    for method in ["legacy_row", "independent_group"]:
        for group_id in universe:
            group = int(group_id[1:])
            for soc in [10, 20]:
                rows.append(dict(
                    evaluation="leave_one_dataset_out", dataset="LMO_25Ah", chemistry="LMO",
                    battery_id=f"b{group}", physical_group_id=group_id, SOC=soc,
                    SOH=0.9 + group / 100, q05=0.6, q25=0.7,
                    q50=0.8 + ((method.startswith("C") or method == "independent_group") * .01),
                    q75=0.9, q95=1.0, method=method, calibration_sample_n=0,
                    calibration_repeat=0, split_id="source", calibration_truth_used_for_qhat=False,
                    test_truth_used_for_prediction=False,
                ))
    for group_id in sorted(test_groups):
        group = int(group_id[1:])
        rows.append(dict(
            evaluation="leave_one_dataset_out", dataset="LMO_25Ah", chemistry="LMO",
            battery_id=f"b{group}", physical_group_id=group_id, SOC=10,
            SOH=0.9 + group / 100, q05=0.6, q25=0.7, q50=0.8, q75=0.9, q95=1.0,
            method="new_target_group", calibration_sample_n=10, calibration_repeat=0,
            split_id="leave_one_dataset_out:LMO_25Ah:rep=0:ncal=10",
            calibration_truth_used_for_qhat=True, test_truth_used_for_prediction=False,
        ))
    return pd.DataFrame(rows), universe, test_groups


def test_target_test_groups_are_disjoint_and_soc_paired():
    frame, universe, expected_test = handoff_fixture()
    policy, truth = extract_paired_inputs(frame, "LMO_25Ah", 10, 0, "new_target_group", universe)
    assert set(policy.physical_group_id) == expected_test
    assert policy.groupby("physical_group_id").SOC.nunique().max() == 1
    assert "SOH" not in policy
    assert set(truth.physical_group_id) == set(policy.physical_group_id)


def test_m9_pool_frame_pairs_prediction_and_truth_without_changing_labels():
    frame, universe, _ = handoff_fixture()
    policy, truth = extract_paired_inputs(frame, "LMO_25Ah", 10, 0, "new_target_group", universe)
    pool_input = to_m9_pool_frame(policy, truth)
    assert pool_input.SOH.tolist() == truth.SOH.tolist()
    assert pool_input.q50.tolist() == policy.q50.tolist()
    assert pool_input.battery_id.tolist() == policy.battery_id.tolist()


def test_prediction_conditions_keep_identical_truth_and_groups():
    frame, universe, _ = handoff_fixture()
    legacy, legacy_truth = extract_paired_inputs(frame, "LMO_25Ah", 0, 0, "legacy_row", universe)
    group, group_truth = extract_paired_inputs(frame, "LMO_25Ah", 0, 0, "independent_group", universe)
    assert legacy.physical_group_id.tolist() == group.physical_group_id.tolist()
    assert legacy.SOC.tolist() == group.SOC.tolist()
    assert legacy_truth.SOH.tolist() == group_truth.SOH.tolist()
    assert legacy.q50.tolist() != group.q50.tolist()


def test_handoff_test_groups_must_match_reconstructed_split():
    frame, universe, _ = handoff_fixture()
    frame = frame.loc[~((frame.method == "new_target_group") & (frame.physical_group_id == "g00"))]
    with pytest.raises(ValueError, match="does not match handoff"):
        extract_paired_inputs(frame, "LMO_25Ah", 10, 0, "new_target_group", universe)
