import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.study2_m12_ai_reliability import candidate_pool_with_frozen_queues, freeze_snapshot_queues


def _candidate_pool(q50, value):
    return {
        "battery_id": np.array(["battery-1", "battery-2"]),
        "soc": np.array([10, 50]),
        "ds": np.array(["LMO_10Ah", "LMO_10Ah"]),
        "soh": np.array([0.82, 0.91]),
        "modules": np.array([[0.81, 0.83], [0.90, 0.92]]),
        "bms": np.array([0.81, 0.90]),
        "has_bms": np.array([True, False]),
        "kwh": np.array([60.0, 60.0]),
        "q50": np.array(q50),
        "g_full1": np.array(value),
    }


def test_m12_recalibration_what_if_preserves_existing_work_and_changes_only_new_decisions():
    legacy = _candidate_pool([0.80, 0.92], [20.0, 30.0])
    recalibrated = _candidate_pool([0.82, 0.94], [24.0, 34.0])
    snap = {"centers": {"C": {"qF": [0], "qM": [1],
                               "in_progress": [{"pool_idx": 0, "how": "F"}],
                               "in_transit": [{"pool_idx": 1}]}}}

    hybrid = candidate_pool_with_frozen_queues(recalibrated, legacy)
    recal_snapshot = freeze_snapshot_queues(snap, len(legacy["soh"]))

    assert hybrid["battery_id"].tolist() == ["battery-1", "battery-2", "battery-1", "battery-2"]
    np.testing.assert_array_equal(hybrid["q50"][:2], recalibrated["q50"])
    np.testing.assert_array_equal(hybrid["q50"][2:], legacy["q50"])
    assert recal_snapshot["centers"]["C"]["qF"] == [2]
    assert recal_snapshot["centers"]["C"]["qM"] == [3]
    assert recal_snapshot["centers"]["C"]["in_progress"][0]["pool_idx"] == 2
    assert recal_snapshot["centers"]["C"]["in_transit"][0]["pool_idx"] == 1
    assert snap["centers"]["C"]["qF"] == [0]
    assert snap["centers"]["C"]["in_progress"][0]["pool_idx"] == 0
