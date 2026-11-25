from datetime import date
from types import SimpleNamespace

import numpy as np
import pytest
import simpy

from battery_triage.m9_twin.network_twin import NetTwin, summarize


class _Rng:
    def __init__(self, draw):
        self.draw = draw

    def random(self):
        return self.draw

    def integers(self, high):
        return 0


def _summary_twin(days, cost_by_year):
    twin = SimpleNamespace(
        cfg=SimpleNamespace(days=days, hold_day=0.0, policy="P4", routing="R1"),
        rec=[], unlab={}, refused=[], d0=date(2027, 1, 1), daily=[], C=[],
        P={"route1": np.array([], dtype=int), "v1": np.array([])},
        solve_sec=[], cost_by_year=cost_by_year, rep=0,
    )
    twin.year = lambda t: 2027 + int(t // (365.0 * 24.0))
    return twin


def test_summary_counts_first_tier_and_started_test_cost_without_a_label():
    total, annual = summarize(
        _summary_twin(365, {2027: {"tier1_bms": 18.2, "inspection_F": 26.1}})
    )
    assert total["net_per_day"] == pytest.approx(-(18.2 + 26.1) / 365)
    assert annual[0]["net"] == pytest.approx(-(18.2 + 26.1))


def test_summary_assigns_cost_once_to_the_year_it_was_incurred():
    total, annual = summarize(_summary_twin(730, {
        2027: {"tier1_pulse": 3.0}, 2028: {"inspection_M": 48.9},
    }))
    assert [row["net"] for row in annual] == pytest.approx([-3.0, -48.9])
    assert total["net_per_day"] == pytest.approx(-(3.0 + 48.9) / 730)


def test_draw_records_bms_or_pulse_cost_before_any_center_decision():
    twin = SimpleNamespace(
        cfg=SimpleNamespace(tier1=True, bms_case="mid"), rng=_Rng(0.0),
        bms_idx=np.array([0]), nob_idx=np.array([1]),
        P={"has_bms": np.array([True, False])}, year=lambda _t: 2027,
        cost_by_year={},
    )
    twin.record_cost = lambda t, category, amount: twin.cost_by_year.setdefault(2027, {}).__setitem__(
        category, twin.cost_by_year.get(2027, {}).get(category, 0.0) + amount
    )
    assert NetTwin.draw(twin, 18.0) == 0
    assert twin.cost_by_year[2027]["tier1_bms"] == pytest.approx(18.2)
    twin.rng = _Rng(1.0)
    assert NetTwin.draw(twin, 36.0) == 1
    assert twin.cost_by_year[2027]["tier1_pulse"] == pytest.approx(3.0)


@pytest.mark.parametrize(("how", "expected"), [("F", 52.2), ("M", 97.8)])
def test_result_records_inspection_cost_when_test_starts_not_when_label_posts(how, expected):
    env = simpy.Environment()
    twin = SimpleNamespace(
        env=env, cfg=SimpleNamespace(cost_mult=2.0), year=lambda _t: 2027,
        cost_by_year={}, P={"v_best": np.array([100.0])},
        label=lambda *args, **kwargs: None,
    )
    twin.record_cost = lambda t, category, amount: twin.cost_by_year.setdefault(2027, {}).__setitem__(
        category, twin.cost_by_year.get(2027, {}).get(category, 0.0) + amount
    )
    center = SimpleNamespace(Wt=np.array([10.0]))
    env.process(NetTwin.result(twin, center, 0, 9, 0, expected, how))
    env.run(until=1.0)
    assert twin.cost_by_year[2027][f"inspection_{how}"] == pytest.approx(expected)
