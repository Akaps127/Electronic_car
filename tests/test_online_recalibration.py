import numpy as np
import pandas as pd
import pytest

from battery_triage.m12_ops.online_recalibration import (
    BatteryDomain,
    CompletedSOHInspection,
    OnlineCQRCalibrator,
    active_recalibration_net_value,
    estimate_future_recalibration_value,
    select_active_recalibration,
)


def event(group, *, soh=0.8, lo=0.75, hi=0.85, at=1.0, origin="passive_p4", complete=True):
    return CompletedSOHInspection("LMO10", group, soh, lo, hi, at, origin, complete)


def test_qhat_publishes_after_minimum_completed_groups_and_only_for_later_arrivals():
    cal = OnlineCQRCalibrator(min_groups=2)
    assert cal.complete(event("g1", at=2.0)) is None
    assert cal.qhat_at("LMO10", 10.0) is None
    qhat = cal.complete(event("g2", soh=0.9, lo=0.75, hi=0.85, at=4.0))

    assert qhat == pytest.approx(0.05)
    assert cal.qhat_at("LMO10", 3.0) is None
    assert cal.qhat_at("LMO10", 4.0) == pytest.approx(0.05)
    adjusted = cal.adjust_quantiles("LMO10", 4.0, np.array([0.7, 0.76, 0.8, 0.84, 0.9]))
    np.testing.assert_allclose(adjusted, [0.65, 0.76, 0.8, 0.84, 0.95])


def test_online_qhat_uses_the_same_finite_sample_order_statistic_as_batch_cqr():
    cal = OnlineCQRCalibrator(min_groups=20)
    for i in range(20):
        score = i / 100
        observed = CompletedSOHInspection(
            "LMO10", f"g{i}", 0.5 + score, 0.5, 0.5,
            float(i), "passive_p4",
        )
        qhat = cal.complete(observed)

    assert qhat == pytest.approx(0.19)


def test_online_calibrator_rejects_incomplete_duplicate_and_evaluation_groups():
    cal = OnlineCQRCalibrator(min_groups=1)
    cal.add_evaluation_groups({"eval-1"})
    with pytest.raises(ValueError, match="completed"):
        cal.complete(event("g0", complete=False))
    with pytest.raises(ValueError, match="evaluation"):
        cal.complete(event("eval-1"))
    cal.complete(event("g1"))
    with pytest.raises(ValueError, match="duplicate"):
        cal.complete(event("g1"))
    with pytest.raises(ValueError, match="overlap"):
        cal.add_evaluation_groups({"g1"})


def test_active_value_takes_future_value_and_charges_incremental_costs_once():
    value = active_recalibration_net_value(
        incremental_p4_value_after_costs=3.0,
        future_recalibration_value=8.0,
        incremental_direct_cost=2.0,
        incremental_capacity_opportunity_cost=4.0,
    )
    assert value == 5.0


def test_future_value_uses_only_predecision_independent_development_evidence():
    dev = pd.DataFrame([
        {"domain": "LMO10", "n_cal": 10, "available_at": 4.0,
         "physical_group_id": "dev-1", "value_per_future_arrival": 2.0},
        {"domain": "LMO10", "n_cal": 10, "available_at": 10.0,
         "physical_group_id": "dev-2", "value_per_future_arrival": 100.0},
    ])
    estimate = estimate_future_recalibration_value(
        development=dev, domain="LMO10", n_cal=10, decision_time=8.0,
        expected_future_arrivals=5, calibration_groups={"cal-1"},
        evaluation_groups={"eval-1"},
    )
    assert estimate == {"future_value": 10.0, "per_arrival": 2.0, "n_dev_groups": 1}
    with pytest.raises(ValueError, match="overlap"):
        estimate_future_recalibration_value(
            development=dev, domain="LMO10", n_cal=10, decision_time=8.0,
            expected_future_arrivals=5, calibration_groups={"dev-1"},
            evaluation_groups={"eval-1"},
        )
    assert select_active_recalibration(
        incremental_p4_value_after_costs=0, future_recalibration_value=10,
        incremental_direct_cost=2, incremental_capacity_opportunity_cost=4,
    ) == (True, 4.0)


def test_calibration_physical_group_ids_are_unique_across_domains():
    cal = OnlineCQRCalibrator(min_groups=1)
    cal.complete(event("g1"))
    other_domain = CompletedSOHInspection(
        "LMO26", "g1", 0.8, 0.75, 0.85, 2.0, "passive_p4", True
    )

    with pytest.raises(ValueError, match="duplicate"):
        cal.complete(other_domain)


def test_calibration_events_must_arrive_in_completion_time_order():
    cal = OnlineCQRCalibrator(min_groups=1)
    cal.complete(event("g1", at=10.0))

    with pytest.raises(ValueError, match="chronological"):
        cal.complete(event("g2", at=5.0))


def test_soc_specific_qhat_uses_m2_bands_and_completion_versions_are_isolated():
    cal = OnlineCQRCalibrator(min_groups=2)
    for i, soc, score in ((0, 10, 0.01), (1, 15, 0.02), (2, 50, 0.10), (3, 60, 0.20)):
        cal.complete(CompletedSOHInspection(
            "LMO10", f"soc-{i}", 0.8 + score, 0.8, 0.8, float(i + 1),
            "passive_p4", True, float(soc),
        ))
    assert cal.qhat_at("LMO10", 4.0, soc=10) == pytest.approx(0.02)
    assert cal.qhat_at("LMO10", 4.0, soc=50) == pytest.approx(0.20)
    assert cal.qhat_at("LMO10", 2.0, soc=50) is None

    forecast = cal.clone()
    forecast.complete(CompletedSOHInspection(
        "LMO10", "forecast-only", 1.1, 0.8, 0.8, 10.0,
        "active_recalibration", True, 50.0,
    ))
    assert cal.qhat_at("LMO10", 20.0, soc=50) == pytest.approx(0.20)
    assert forecast.qhat_at("LMO10", 20.0, soc=50) != cal.qhat_at("LMO10", 20.0, soc=50)


def test_domain_key_namespaces_calibration_by_chemistry_capacity_and_model():
    assert BatteryDomain("lmo", 10, "batch-7").key() == "LMO|10Ah|batch-7"
    assert BatteryDomain("LMO", 26, "batch-7").key() != BatteryDomain("LMO", 10, "batch-7").key()
