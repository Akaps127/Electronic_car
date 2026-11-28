import numpy as np
import pandas as pd
import pytest

from battery_triage.study3_capacity_investment import (
    classify_ci,
    investment_cashflow,
    validate_paired_draws,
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


def test_investment_cashflow_separates_operating_value_capex_wages_and_terminal_values():
    initial = {"C": (1, 1, 1)}
    schedule = {2027: {"C": (1, 1, 1)}, 2028: {"C": (2, 2, 2)},
                2029: {"C": (2, 2, 2)}, 2030: {"C": (2, 2, 2)}}
    operation = {2027: 0.0, 2028: 100.0, 2029: 100.0, 2030: 100.0}

    flow = investment_cashflow(schedule, initial, operation, unit_capex=(100.0, 200.0),
                               worker_annual_cost=10.0, life_years=3, discount_rate=0.0,
                               installation_rate=0.10, maintenance_rate=0.05,
                               terminal_battery_value=20.0)

    assert flow.loc[flow.year.eq(2028), "capex"].item() == pytest.approx(330.0)
    assert flow.loc[flow.year.eq(2028), "worker_cost"].item() == pytest.approx(10.0)
    assert flow.loc[flow.year.eq(2028), "maintenance"].item() == pytest.approx(15.0)
    assert flow.loc[flow.year.eq(2030), "terminal_battery_value"].item() == pytest.approx(20.0)
    assert flow.loc[flow.year.eq(2030), "equipment_salvage"].item() == pytest.approx(100.0)
    assert flow.discounted_cashflow.sum() == pytest.approx(15.0)


def test_investment_cashflow_rejects_equipment_schedule_that_shrinks():
    with pytest.raises(ValueError, match="cannot decrease"):
        investment_cashflow({2027: {"C": (2, 1, 1)}, 2028: {"C": (1, 1, 1)}},
                            {"C": (1, 1, 1)}, {2027: 0.0, 2028: 0.0},
                            unit_capex=(100.0, 200.0), worker_annual_cost=10.0,
                            life_years=5, discount_rate=0.07, installation_rate=0.1,
                            maintenance_rate=0.05)


def test_investment_cashflow_allows_negative_incremental_inventory_terminal_value():
    flow = investment_cashflow({2027: {"C": (1, 1, 1)}}, {"C": (1, 1, 1)},
                               {2027: 100.0}, unit_capex=(0.0, 0.0),
                               worker_annual_cost=0.0, life_years=5,
                               discount_rate=0.0, installation_rate=0.0,
                               maintenance_rate=0.0, terminal_battery_value=-10.0)
    assert flow.terminal_battery_value.item() == pytest.approx(-10.0)
    assert flow.discounted_cashflow.item() == pytest.approx(90.0)


def test_validate_paired_draws_checks_each_experiment_pair():
    rows = pd.DataFrame({"dataset": ["LMO", "LMO", "NMC", "NMC"],
                         "rep": [0, 0, 0, 0], "draw_sha": ["a", "a", "b", "b"]})
    assert validate_paired_draws(rows, ["dataset", "rep"], "draw_sha") == 2
    rows.loc[1, "draw_sha"] = "different"
    with pytest.raises(ValueError, match="draw pairing mismatch"):
        validate_paired_draws(rows, ["dataset", "rep"], "draw_sha")
