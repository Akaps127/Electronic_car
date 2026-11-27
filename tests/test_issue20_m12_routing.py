import numpy as np

from battery_triage.m12_ops.routing_selection import (
    classify_policy,
    select_by_forecast,
    factorial_effects,
    summarize_paired,
)


def test_factorial_effects_separate_routing_and_skip_full_contributions():
    values = {
        "R0_OFF": np.array([10.0, 12.0]),
        "R2_OFF": np.array([13.0, 14.0]),
        "R0_ON": np.array([11.0, 14.0]),
        "R2_ON": np.array([16.0, 18.0]),
    }

    effects = factorial_effects(values)

    np.testing.assert_array_equal(effects["routing_off"], [3.0, 2.0])
    np.testing.assert_array_equal(effects["routing_on"], [5.0, 4.0])
    np.testing.assert_array_equal(effects["skip_r0"], [1.0, 2.0])
    np.testing.assert_array_equal(effects["skip_r2"], [3.0, 4.0])
    np.testing.assert_array_equal(effects["interaction"], [2.0, 2.0])


def test_paired_summary_reports_mean_ci_and_win_rate():
    summary = summarize_paired(np.array([1.0, 2.0, 3.0, -1.0]))

    assert summary["n"] == 4
    assert summary["mean"] == 1.25
    assert summary["wins"] == 3
    assert summary["win_rate"] == 0.75
    assert summary["ci_low"] < summary["mean"] < summary["ci_high"]


def test_policy_classification_requires_ci_excluding_zero():
    assert classify_policy(-2.0, -3.0, -1.0) == "R0"
    assert classify_policy(2.0, 1.0, 3.0) == "R2"
    assert classify_policy(0.1, -0.2, 0.3) == "uncertain"


def test_forecast_selector_keeps_policy_undecided_when_paired_ci_crosses_zero():
    assert select_by_forecast(np.array([2.0, 3.0, 4.0, 5.0]))["policy"] == "R2"
    assert select_by_forecast(np.array([-5.0, -4.0, -3.0, -2.0]))["policy"] == "R0"
    assert select_by_forecast(np.array([-1.0, 0.0, 1.0, 2.0]))["policy"] == "uncertain"
