import numpy as np
import pandas as pd
import pytest

from battery_triage.m3_inflow.inflow import (national_inflow, regional_daily_rate, PackFactory, PackParams,
                                             PUBLIC_KNOWN, aggregate_module_soh)


def test_endpoints_and_monotone():
    for y, v in PUBLIC_KNOWN.items():
        assert national_inflow(y) == v
    s = [national_inflow(y) for y in range(2025, 2034)]
    assert all(b >= a for a, b in zip(s, s[1:]))
    assert national_inflow(2030, "all_ev") == 107500
    assert regional_daily_rate(2030) == pytest.approx(9658 * 0.3648 / 365)


def test_cumulative_vs_keco_forecast():
    # 2026-2033 must stay below the 2026-2035 cumulative forecast 87,492 (F52)
    tot = sum(national_inflow(y) for y in range(2026, 2034))
    assert 60000 < tot < 87492


def test_pack_min_module_gap_matches_order_statistic():
    oof = pd.DataFrame({"dataset": "X", "battery_id": "b", "SOC": 50, "SOH": 0.9,
                        "q05": 0.85, "q25": 0.88, "q50": 0.9, "q75": 0.92, "q95": 0.95}, index=[0])
    f = PackFactory(oof, ["X"], PackParams(n_modules=24, sigma_mod=0.023))
    rng = np.random.default_rng(0)
    gaps = [0.9 - f.draw(rng)["soh"] for _ in range(4000)]
    # E[max of 24 iid N(0,1)] ~= 1.948  -> expected gap 1.948 * 0.023 = 0.0448
    assert np.mean(gaps) == pytest.approx(1.948 * 0.023, abs=0.002)


def test_pack_factory_supports_module_count_and_soh_aggregation():
    oof = pd.DataFrame({"dataset": "X", "battery_id": "b", "SOC": 50, "SOH": 0.9,
                        "q05": 0.85, "q25": 0.88, "q50": 0.9, "q75": 0.92, "q95": 0.95}, index=[0])
    pack = PackFactory(oof, ["X"], PackParams(n_modules=18, sigma_mod=0.01, soh_method="mean"))\
        .draw(np.random.default_rng(12))
    assert len(pack["modules"]) == 18
    assert pack["soh"] == pytest.approx(np.mean(pack["modules"]))


def test_pack_soh_aggregation_scenarios_and_validation():
    modules = np.array([0.70, 0.80, 0.90, 1.00])
    assert aggregate_module_soh(modules) == 0.70
    assert aggregate_module_soh(modules, "p10") == pytest.approx(0.73)
    assert aggregate_module_soh(modules, "mean") == pytest.approx(0.85)
    with pytest.raises(ValueError):
        aggregate_module_soh(modules, "median")
