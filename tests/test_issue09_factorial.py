import pytest

from battery_triage.m9_twin.factorial import interaction, shapley_contributions


@pytest.mark.parametrize(
    ("values", "expected"),
    [
        ({"P0_R1": 0, "P0_R2": 0, "P4_R1": 0, "P4_R2": 10}, 10),
        ({"P0_R1": 0, "P0_R2": 5, "P4_R1": 5, "P4_R2": 10}, 0),
        ({"P0_R1": 0, "P0_R2": 10, "P4_R1": 10, "P4_R2": 15}, -5),
    ],
)
def test_interaction_handles_positive_zero_and_negative(values, expected):
    assert interaction(values) == expected


def test_shapley_contributions_sum_to_total_policy_improvement():
    values = {"P0_R1": 10, "P0_R2": 18, "P4_R1": 35, "P4_R2": 50}
    phi_p, phi_r = shapley_contributions(values)
    assert phi_p == 28.5
    assert phi_r == 11.5
    assert phi_p + phi_r == values["P4_R2"] - values["P0_R1"]


def test_p0_r2_wait_score_exempts_bms_immediate_decisions():
    from battery_triage.m9_twin.factorial import p0_r2_wait_score

    assert p0_r2_wait_score(has_bms=True, tier1=True, wait_days=7, hold_day=2) == 0
    assert p0_r2_wait_score(has_bms=False, tier1=True, wait_days=7, hold_day=2) == -14
    assert p0_r2_wait_score(has_bms=True, tier1=False, wait_days=7, hold_day=2) == -14
