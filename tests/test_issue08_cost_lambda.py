from types import SimpleNamespace

import pytest

from battery_triage.m9_twin.network_twin import NetConfig, NetTwin
from battery_triage.m9_twin.issue08 import accounting_total


def _twin(config):
    twin = object.__new__(NetTwin)
    twin.cfg = config
    twin.ids = ["A"]
    twin.d0 = __import__("datetime").date(2027, 1, 1)
    twin._ystart = __import__("numpy").array([-float("inf")])
    twin._lam_cache = {}
    return twin


def test_routing_price_can_be_overridden_without_changing_decision_price():
    cfg = NetConfig(lam={2027: {"A": (7.0, 11.0)}}, route_lam={2027: {"A": (2.0, 3.0)}})
    twin = _twin(cfg)
    assert twin.lam_at(0, 0) == (7.0, 11.0)
    assert twin.route_lam_at(0, 0) == (2.0, 3.0)


def test_routing_price_defaults_to_decision_price():
    twin = _twin(NetConfig(lam={2027: {"A": (7.0, 11.0)}}))
    assert twin.route_lam_at(0, 0) == twin.lam_at(0, 0)


def test_accounting_components_reconcile_to_net_and_equipment_adjusted_net():
    parts = {
        "sale_value": 1200.0,
        "outsourced_gross_value": 500.0,
        "tier1_cost": 20.0,
        "inspection_cost": 100.0,
        "holding_cost": 15.0,
        "outsourced_cost": 60.0,
        "transport_cost": 25.0,
        "terminal_value": 80.0,
        "equipment_cost": 40.0,
    }
    out = accounting_total(parts)
    assert out["net_terminal_total"] == pytest.approx(1560.0)
    assert out["net_terminal_after_equip_total"] == pytest.approx(1520.0)



def test_r2_route_uses_routing_price_but_keeps_decision_price_separate():
    from types import SimpleNamespace
    import numpy as np

    cfg = NetConfig(policy="P4", routing="R2", lam={2027: {"A": (2.0, 3.0), "B": (0.0, 0.0)}},
                    route_lam={2027: {"A": (20.0, 0.0), "B": (0.0, 0.0)}})
    twin = _twin(cfg)
    twin.ids = ["A", "B"]
    twin.C = [SimpleNamespace(qF=[], qM=[], transit=0, rate_per_day=lambda path, t: 100.0),
              SimpleNamespace(qF=[], qM=[], transit=0, rate_per_day=lambda path, t: 100.0)]
    twin.tr = np.zeros((1, 2))
    twin.gains = lambda i: (10.0, 0.0)
    assert twin.route(0, 0, 0) == 1
    assert twin.lam_at(0, 0) == (2.0, 3.0)

