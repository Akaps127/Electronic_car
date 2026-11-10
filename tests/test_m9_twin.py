"""M9 digital twin: calendar gating, emergent capacity, exact BMS share (D-10), bookkeeping, extreme conditions."""
import numpy as np
import pandas as pd
import pytest

from battery_triage.m9_twin.pool import build_pool
from battery_triage.m9_twin.twin import Twin, TwinConfig, summarize
from battery_triage.m9_twin.twin import tests_per_week as cycles_per_week


@pytest.fixture(scope="module")
def pool():
    oof = pd.read_parquet("data/derived/m2_oof_predictions.parquet")
    return build_pool(oof, n=200, seed=0, K=200)


def test_bms_share_exact(pool):
    assert pool["has_bms"].sum() == round(0.414 * 200)          # D-10


def test_cycles_per_week_from_shifts():
    assert cycles_per_week(TwinConfig(shifts=1)) == 10.0          # 2 per chamber per weekday
    assert cycles_per_week(TwinConfig(shifts=2)) == 15.0


def test_next_on_weekday_shift(pool):
    tw = Twin(TwinConfig(start="2027-01-04", days=14, rate_periods=[(0, 1.0)]), pool, 0, 0)   # Monday
    assert tw.next_on(3.0) == 9.0                 # Monday 03:00 -> 09:00
    assert tw.next_on(12.0) == 12.0               # inside shift
    assert tw.next_on(18.0) == 18.0               # shift end inclusive
    assert tw.next_on(4 * 24 + 19.0) == 7 * 24 + 9.0   # Friday 19:00 -> next Monday 09:00


def test_little_identity_and_no_arrivals(pool):
    cfg = TwinConfig(policy="P0", start="2027-01-01", days=200, rate_periods=[(0, 1e-9)], init_uneval=30, init_labelled=5)
    tot, _ = summarize(Twin(cfg, pool, 1, 0).run())
    assert tot["labelled"] == 30 and tot["refused"] == 0
    assert abs(tot["little_L"] - tot["little_lamW"]) < 1e-8


def test_storage_overflow_goes_outside(pool):
    cfg = TwinConfig(policy="P0", start="2027-01-01", days=120, rate_periods=[(0, 30.0)], storage=50)
    tot, _ = summarize(Twin(cfg, pool, 1, 0).run())
    assert tot["refused"] > 0 and tot["storage_max"] <= 50


def test_saturated_capacity_matches_shift_rule(pool):
    cfg = TwinConfig(policy="P0_2023", start="2023-01-02", days=28, rate_periods=[(0, 30.0)], storage=10 ** 6,
                     sale=False, p_fail=0.0, batch_mean=1.0)
    tot, _ = summarize(Twin(cfg, pool, 1, 0).run())
    assert 3.8 <= tot["labelled"] / 20 <= 4.05    # 20 weekdays, 2 chambers x 2 per day
