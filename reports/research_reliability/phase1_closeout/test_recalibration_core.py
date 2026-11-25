import numpy as np
import pandas as pd
import pytest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from recalibration_core import (
    apply_cqr,
    assert_disjoint_group_sets,
    choose_soc_calibration,
    available_calibration_sizes,
    conformal_qhat,
    prediction_metrics,
    select_one_per_group,
)


def test_finite_sample_qhat_uses_exact_conformal_order_statistic():
    scores = np.arange(1, 21, dtype=float)
    assert conformal_qhat(scores[:10], coverage=0.90) == 10.0
    assert conformal_qhat(scores, coverage=0.90) == 19.0


def test_soc_bands_pool_when_either_band_has_fewer_than_minimum_groups():
    scores = np.arange(1, 16, dtype=float)
    low_soc = np.array([True] * 5 + [False] * 10)
    qhats, mode = choose_soc_calibration(scores, low_soc, min_groups_per_band=10)
    expected = conformal_qhat(scores, coverage=0.90)
    assert mode == "pooled_fallback"
    assert qhats[True] == expected
    assert qhats[False] == expected


def test_soc_bands_separate_when_both_have_enough_groups():
    scores = np.arange(1, 25, dtype=float)
    low_soc = np.array([True] * 12 + [False] * 12)
    qhats, mode = choose_soc_calibration(scores, low_soc, min_groups_per_band=10)
    assert mode == "mondrian"
    assert qhats[True] == conformal_qhat(scores[:12], coverage=0.90)
    assert qhats[False] == conformal_qhat(scores[12:], coverage=0.90)


def test_apply_cqr_preserves_order_and_point_quantile():
    raw = np.array([[0.40, 0.45, 0.50, 0.48, 0.60], [0.70, 0.72, 0.75, 0.80, 0.78]])
    low_soc = np.array([True, False])
    calibrated = apply_cqr(raw, low_soc, {True: 0.10, False: 0.05})
    assert np.all(np.diff(calibrated, axis=1) >= 0)
    assert np.array_equal(calibrated[:, 2], np.sort(raw, axis=1)[:, 2])
    assert calibrated[0, 0] == pytest.approx(0.30)
    assert calibrated[0, -1] == pytest.approx(0.70)


def test_group_disjoint_guard_rejects_overlap():
    with pytest.raises(AssertionError, match="overlap"):
        assert_disjoint_group_sets({"a", "b"}, {"b", "c"})


def test_measurement_selection_is_one_row_per_physical_group():
    frame = pd.DataFrame({
        "group_id": [1, 1, 2, 2, 3],
        "battery_id": [11, 11, 12, 12, 13],
        "SOC": [10, 50, 10, 50, 30],
    })
    selected = select_one_per_group(frame, seed=7)
    assert selected.group_id.nunique() == len(selected) == 3
    assert selected.group_id.is_unique


def test_sample_sizes_respect_minimum_heldout_group_count():
    assert available_calibration_sizes(52, sizes=(10, 20, 40, 60), min_test_groups=10) == [10, 20]
    assert available_calibration_sizes(56, sizes=(10, 20, 40, 60), min_test_groups=10) == [10, 20, 40]


def test_prediction_metrics_report_coverage_width_and_directional_boundary_errors():
    got = prediction_metrics(
        y=np.array([0.82, 0.84, 0.86, 0.88]),
        q05=np.array([0.83, 0.83, 0.86, 0.90]),
        q50=np.array([0.86, 0.86, 0.84, 0.86]),
        q95=np.array([0.88, 0.87, 0.87, 0.91]),
    )
    assert got["coverage90"] == pytest.approx(0.5)
    assert got["mean_width"] == pytest.approx((.05 + .04 + .01 + .01) / 4)
    assert got["boundary_straddle085"] == pytest.approx(0.5)
    assert got["boundary_miss_rate"] == pytest.approx(0.5)
    assert got["boundary_over_share"] == pytest.approx(0.5)
    assert got["boundary_under_share"] == pytest.approx(0.25)
