import numpy as np
import pandas as pd
import pytest

from battery_triage.study3_capacity_investment import (
    classify_ci,
    paired_delta,
    scale_instance_demand,
    select_mode_rows,
    standardize_reused_price_rows,
)


def test_paired_delta_matches_runs_by_rep_and_reports_t_interval():
    current = pd.DataFrame({"rep": [0, 1, 2], "net": [100.0, 100.0, 100.0]})
    investment = pd.DataFrame({"rep": [2, 0, 1], "net": [103.0, 101.0, 102.0]})

    result = paired_delta(current, investment)

    assert result["n"] == 3
    assert result["mean"] == pytest.approx(2.0)
    assert result["ci95_low"] < 2.0 < result["ci95_high"]
    assert result["wins"] == 3


def test_paired_delta_rejects_unmatched_replication_ids():
    current = pd.DataFrame({"rep": [0, 1], "net": [100.0, 100.0]})
    investment = pd.DataFrame({"rep": [0, 2], "net": [101.0, 102.0]})

    with pytest.raises(ValueError, match="same replication IDs"):
        paired_delta(current, investment)


@pytest.mark.parametrize(
    ("low", "high", "expected"),
    [(1.0, 2.0, "C1 우세"), (-2.0, -1.0, "기존 설비 우세"), (-1.0, 1.0, "불확정")],
)
def test_ci_classifier_uses_entire_interval(low, high, expected):
    assert classify_ci(low, high) == expected


def test_scale_instance_demand_copies_without_mutating_source():
    class Instance:
        D = np.array([[[2.0, 4.0]]])

    source = Instance()
    scaled = scale_instance_demand(source, 1.5)

    assert scaled.D.tolist() == [[[3.0, 6.0]]]
    assert source.D.tolist() == [[[2.0, 4.0]]]


@pytest.mark.parametrize("multiplier", [0.0, -1.0, float("nan")])
def test_scale_instance_demand_rejects_nonpositive_or_nonfinite_values(multiplier):
    class Instance:
        D = np.ones((1, 1, 1))

    with pytest.raises(ValueError, match="finite positive"):
        scale_instance_demand(Instance(), multiplier)


def test_select_mode_rows_uses_the_mode_column_not_dataframe_method():
    rows = pd.DataFrame({"mode": ["flow_price", "robustness"], "condition": ["a", "b"]})

    selected = select_mode_rows(rows, "flow_price")

    assert selected["condition"].tolist() == ["a"]


def test_reused_15c_rows_preserve_rack_price_multiplier():
    rows = pd.DataFrame({"rack_cost_mult": [0.5, 1.0], "config": ["A", "C"]})

    standardized = standardize_reused_price_rows(rows)

    assert standardized["rack_price_mult"].tolist() == [0.5, 1.0]
