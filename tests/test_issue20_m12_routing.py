from types import SimpleNamespace

import numpy as np

from battery_triage.m9_twin.network_twin import NetConfig, NetTwin
from battery_triage.m12_ops.routing_selection import (
    classify_policy,
    factorial_effects,
    select_by_forecast,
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


def _routing_stub(*, variant, occupancy, nearest=0, assigned=1, distances=(1.0, 2.0, 3.0)):
    tw = NetTwin.__new__(NetTwin)
    tw.cfg = NetConfig(routing="R0", skip_full=True, routing_variant=variant,
                       storage={j: 10 for j in range(len(occupancy))})
    tw.C = [SimpleNamespace(occ=occ, transit=0, storage=10) for occ in occupancy]
    tw.closed = {}
    tw.nearest = np.array([nearest])
    tw.tr = np.array([distances], dtype=float)
    tw.year = lambda _t: 2027
    tw.cfg.assign = {2027: np.eye(len(occupancy), dtype=float)[[assigned]]}
    return tw


def test_preserving_r0_keeps_c1_assignment_when_it_is_not_full():
    tw = _routing_stub(variant="preserve_assignment", occupancy=(2, 9, 1), nearest=0, assigned=1)

    assert tw.route(0, 0, 0.0) == 1


def test_legacy_r0_fallback_still_prefers_nearest_when_any_center_is_blocked():
    tw = _routing_stub(variant="legacy", occupancy=(2, 9, 10), nearest=0, assigned=1)

    assert tw.route(0, 0, 0.0) == 0


def test_preserving_r0_reroutes_only_when_assigned_center_is_full():
    tw = _routing_stub(variant="preserve_assignment", occupancy=(2, 10, 1), nearest=2, assigned=1)

    assert tw.route(0, 0, 0.0) == 0


def test_preserving_r0_uses_same_all_full_overflow_fallback():
    tw = _routing_stub(variant="preserve_assignment", occupancy=(10, 10, 10), nearest=0, assigned=1)

    assert tw.blocked(0.0) == set()
    assert tw.route(0, 0, 0.0) == 1
