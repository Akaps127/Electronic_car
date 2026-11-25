"""M12 operational twin: hooks leave old runs unchanged, state sync is exact, actions reach routing."""
import dataclasses
import datetime as dt
from pathlib import Path

import numpy as np
import pytest

from battery_triage.m9_twin.network_twin import NetConfig, NetTwin, summarize

POOL = Path(__file__).resolve().parents[1] / "data" / "derived" / "twin_pools" / "net_base.npz"
pytestmark = pytest.mark.skipif(not POOL.exists(), reason="network battery pool not built")
STORE = {"KECO_SH": 150, "KECO_HS": 150, "KECO_JE": 150, "KECO_DS": 150, "POHANG": 400}


@pytest.fixture(scope="module")
def pool():
    from battery_triage.m9_twin.pool import load_pool
    return load_pool(str(POOL))


def _cfg(**kw):
    base = dict(policy="P4", routing="R2", start="2029-03-01", days=40, storage=STORE)
    base.update(kw)
    return NetConfig(**base)


def _key(tw):
    tot, _ = summarize(tw)
    return (round(tot["net_per_day"], 6), tot["arrivals"], tot["refused"], tot["unlabelled_end"],
            sum(sum(x[1:]) for x in tw.daily))


def test_default_hooks_do_not_change_a_run(pool):
    a = NetTwin(_cfg(), pool, seed=5, rep=0).run()
    b = NetTwin(_cfg(shocks=[], outages=[], closed={}, sale_days=(1,), skip_full=False), pool, seed=5, rep=0).run()
    assert _key(a) == _key(b)


def test_snapshot_accounts_for_every_pack_in_the_yard(pool):
    from battery_triage.m12_ops import ops_twin as ot
    tw = NetTwin(_cfg(days=80), pool, seed=5, rep=1).start()
    tw.env.run(until=50 * 24.0)
    snap = ot.snapshot(tw)
    for cid, v in snap["centers"].items():
        assert v["occ"] == len(v["qF"]) + len(v["qM"]) + len(v["sale"]), cid


def test_forecast_twin_starts_from_the_snapshot(pool):
    from battery_triage.m12_ops import ops_twin as ot
    tw = NetTwin(_cfg(days=80), pool, seed=5, rep=2).start()
    tw.env.run(until=43 * 24.0)
    snap = ot.snapshot(tw)
    f = NetTwin(ot.twin_config(_cfg(), snap, days=5), pool, seed=9, rep=0).run()
    assert list(f.daily[0][1:]) == [v["occ"] for v in snap["centers"].values()]
    assert f.d0 == snap["date"]


def test_closed_center_receives_no_new_packs(pool):
    tw = NetTwin(_cfg(closed={"KECO_SH": 30}), pool, seed=5, rep=0).run()
    j = tw.ids.index("KECO_SH")
    arrivals = [r for r in tw.rec if r[0] == j and r[2] < 30 * 24.0]
    arrivals += [u for u in tw.unlab.values() if u[0] == j and u[1] < 30 * 24.0]
    assert arrivals == []


def test_blocked_never_closes_every_center(pool):
    tw = NetTwin(_cfg(closed={c: 99 for c in STORE}), pool, seed=5, rep=0)
    assert tw.blocked(0.0) == set()


def test_skip_full_cuts_outsourcing_when_another_yard_has_room(pool):
    tight = {**{c: 5000 for c in STORE}, "KECO_SH": 40}     # one yard tight, the others roomy
    a = NetTwin(_cfg(storage=tight), pool, seed=5, rep=0).run()
    b = NetTwin(_cfg(storage=tight, skip_full=True), pool, seed=5, rep=0).run()
    assert len(b.refused) < len(a.refused)


def test_shock_scales_province_dispatches(pool):
    off = NetTwin(_cfg(shocks=[(0, 40, (0,), 0.0)]), pool, seed=5, rep=0).run()
    assert sum(int(n[0]) for _, n in off.disp) == 0
    assert sum(int(n[8]) for _, n in off.disp) > 0


def test_outage_removes_capacity_only_inside_its_window(pool):
    a = NetTwin(_cfg(), pool, seed=5, rep=0)
    b = NetTwin(_cfg(outages=[("POHANG", 10, 20, 0.5)]), pool, seed=5, rep=0)
    j = a.ids.index("POHANG")
    ca, cb = a.C[j], b.C[j]
    inside = (ca.Wt >= 240) & (ca.Wt < 480)
    assert np.all(cb.capF[inside] == np.floor(ca.capF[inside] * 0.5))
    assert np.all(cb.capF[~inside] == ca.capF[~inside])


def test_second_bid_cutoff_moves_mid_month_sales_earlier():
    cfg1, cfg2 = NetConfig(start="2029-03-01"), NetConfig(start="2029-03-01", sale_days=(1, 16))
    t = 4 * 24.0                                                 # 2029-03-05
    one = NetTwin.ship_time(type("T", (), {"cfg": cfg1, "d0": dt.date(2029, 3, 1),
                                           "date": lambda self, x: dt.date(2029, 3, 1) + dt.timedelta(days=int(x // 24))})(), t)
    two = NetTwin.ship_time(type("T", (), {"cfg": cfg2, "d0": dt.date(2029, 3, 1),
                                           "date": lambda self, x: dt.date(2029, 3, 1) + dt.timedelta(days=int(x // 24))})(), t)
    assert one == (31 + 28) * 24.0                               # April 1st + 28 days
    assert two == (15 + 28) * 24.0                               # March 16th + 28 days


def test_inflow_estimate_tracks_a_surge(pool):
    from battery_triage.m12_ops import ops_twin as ot
    tw = NetTwin(_cfg(days=60, shocks=[(0, 60, None, 1.5)]), pool, seed=5, rep=0).start()
    tw.env.run(until=56 * 24.0)
    est, plan = ot.estimate_rate(tw, tw.env.now).sum(), ot.plan_rate(tw, tw.env.now).sum()
    assert 1.25 * plan < est < 1.6 * plan
