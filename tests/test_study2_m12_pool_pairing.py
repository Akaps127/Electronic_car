import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.study2_m12_ai_reliability import assert_paired_pool_identity


def _pool():
    return {
        "battery_id": np.array(["cell-a", "cell-b"]),
        "soc": np.array([10, 50]),
        "ds": np.array(["LMO_10Ah", "LMO_10Ah"]),
        "soh": np.array([0.82, 0.91]),
        "modules": np.array([[0.81, 0.83], [0.90, 0.92]]),
        "bms": np.array([0.81, 0.90]),
        "has_bms": np.array([True, False]),
        "kwh": np.array([60.0, 60.0]),
        "q50": np.array([0.80, 0.92]),
        "g_full1": np.array([20.0, 30.0]),
    }


def test_pairing_allows_prediction_changes_but_preserves_identity_and_truth():
    legacy = _pool()
    recal = _pool()
    recal["q50"] += 0.02
    recal["g_full1"] += 4.0

    assert_paired_pool_identity(legacy, recal)


def test_pairing_rejects_same_index_when_battery_id_differs():
    legacy = _pool()
    recal = _pool()
    recal["battery_id"][0] = "different-battery"

    with pytest.raises(ValueError, match="battery_id"):
        assert_paired_pool_identity(legacy, recal)


def test_pairing_rejects_changed_latent_inspection_outcome():
    legacy = _pool()
    recal = _pool()
    recal["bms"][1] += 0.01

    with pytest.raises(ValueError, match="bms"):
        assert_paired_pool_identity(legacy, recal)






def test_network_worker_context_contains_only_picklable_values():
    import pickle
    from scripts.study2_m12_ai_reliability import _network_inputs

    pickle.dumps(_network_inputs())


def test_policy_route_interaction_is_difference_of_paired_policy_effects():
    from scripts.study2_m12_ai_reliability import policy_route_interaction

    effects = policy_route_interaction(
        legacy_r0=np.array([10.0, 15.0]), recal_r0=np.array([12.0, 17.0]),
        legacy_r2=np.array([14.0, 18.0]), recal_r2=np.array([20.0, 20.0]),
    )
    np.testing.assert_array_equal(effects["recal_minus_legacy_r0"], [2.0, 2.0])
    np.testing.assert_array_equal(effects["recal_minus_legacy_r2"], [6.0, 2.0])
    np.testing.assert_array_equal(effects["interaction"], [4.0, 0.0])


def test_pool_identity_metadata_round_trips_through_npz(tmp_path):
    from battery_triage.m9_twin.pool import load_pool, save_pool

    pool = _pool()
    pool["eco"] = {"c_full": 26.1, "c_bms": 18.2, "c_quick": 3.0}
    path = tmp_path / "paired.npz"
    save_pool(pool, str(path))
    loaded = load_pool(str(path))

    for key in ("battery_id", "soc", "ds", "soh", "modules", "bms", "has_bms", "kwh"):
        np.testing.assert_array_equal(loaded[key], pool[key])
