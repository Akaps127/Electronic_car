"""M12 operational twin: hooks leave old runs unchanged, state sync is exact, actions reach routing."""
import dataclasses
import datetime as dt
from pathlib import Path

import numpy as np
import pytest

from battery_triage.m9_twin.network_twin import NetConfig, NetTwin, summarize
from battery_triage.m12_ops import ops_twin as ot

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
        assert v["occ"] == len(v["qF"]) + len(v["qM"]) + len(v["sale"]) + len(v["in_progress"]), cid


def test_forecast_twin_starts_from_the_snapshot(pool):
    from battery_triage.m12_ops import ops_twin as ot
    tw = NetTwin(_cfg(days=80), pool, seed=5, rep=2).start()
    tw.env.run(until=43 * 24.0)
    snap = ot.snapshot(tw)
    f = NetTwin(ot.twin_config(_cfg(), snap, days=5), pool, seed=9, rep=0).run()
    assert list(f.daily[0][1:]) == [v["occ"] for v in snap["centers"].values()]
    assert f.d0 == snap["date"]


def test_look_ahead_snapshot_isolates_online_recalibration_state(pool):
    from battery_triage.m12_ops.online_recalibration import CompletedSOHInspection, OnlineCQRCalibrator

    live_state = OnlineCQRCalibrator(min_groups=1)
    tw = NetTwin(_cfg(days=20), pool, seed=19, rep=0).start()
    tw.env.run(until=2 * 24.0)
    snap = ot.snapshot(tw, online_recalibration_state=live_state)
    assert snap["online_recalibration_state"] is not live_state
    snap["online_recalibration_state"].complete(
        CompletedSOHInspection("D", "forecast-only", .8, .7, .9, 3.0, "passive_p4", True, 50.0)
    )
    assert live_state.events == {}
    ot.look_ahead(_cfg(days=3), snap, pool, reps=1, seed=29, days=3)
    assert live_state.events == {}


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


@pytest.mark.parametrize("routing", ["R0", "R2"])
def test_skip_full_can_be_toggled_independently_for_research_routing(routing, pool):
    enabled = NetTwin(_cfg(routing=routing, skip_full=True), pool, seed=5, rep=0)
    disabled = NetTwin(_cfg(routing=routing, skip_full=False), pool, seed=5, rep=0)
    enabled.C[0].occ = enabled.C[0].storage
    disabled.C[0].occ = disabled.C[0].storage

    assert 0 in enabled.blocked(0.0)
    assert 0 not in disabled.blocked(0.0)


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


def test_inflow_estimate_ignores_dispatches_after_the_snapshot_time(pool):
    from battery_triage.m12_ops import ops_twin as ot

    tw = NetTwin(_cfg(), pool, seed=5, rep=0)
    tw.disp = [(day, np.full(17, count)) for day, count in ((1, 3), (2, 4))]
    at_snapshot = ot.estimate_rate(tw, 3 * 24.0)
    tw.disp.append((4, np.full(17, 1000)))

    assert np.array_equal(ot.estimate_rate(tw, 3 * 24.0), at_snapshot)


def test_restored_sale_inventory_pays_future_holding_cost(pool):
    cfg = _cfg(days=2, rate_sido=[0.0] * 17, init_sale={"KECO_SH": [24.0]}, hold_day=5.5)
    tw = NetTwin(cfg, pool, seed=5, rep=0).run()
    total, _ = summarize(tw)

    assert total["net_per_day"] == pytest.approx(-2.75)
    assert total["storage_end"] == 0


def test_look_ahead_does_not_mutate_the_live_twin_or_snapshot(pool):
    import copy
    from battery_triage.m12_ops import ops_twin as ot

    tw = NetTwin(_cfg(days=35), pool, seed=7, rep=2).start()
    tw.env.run(until=21 * 24.0)
    snap = ot.snapshot(tw)
    snap_before = copy.deepcopy(snap)
    now_before = tw.env.now
    centers_before = [(c.occ, c.transit, list(c.qF), list(c.qM),
                       c.capF.copy(), c.capR.copy(), c.capB.copy()) for c in tw.C]
    costs_before = copy.deepcopy(tw.cost_by_year)
    closed_before = dict(tw.closed)

    ot.look_ahead(_cfg(days=3), snap, pool, reps=1, seed=31, days=3)

    assert tw.env.now == now_before
    assert tw.cost_by_year == costs_before
    assert tw.closed == closed_before
    for c, before in zip(tw.C, centers_before):
        occ, transit, qf, qm, capf, capr, capb = before
        assert (c.occ, c.transit, list(c.qF), list(c.qM)) == (occ, transit, qf, qm)
        assert np.array_equal(c.capF, capf)
        assert np.array_equal(c.capR, capr)
        assert np.array_equal(c.capB, capb)
    for cid, state in snap_before["centers"].items():
        assert snap["centers"][cid]["sale"] == state["sale"]
        for key, capacity in state["cap"].items():
            assert np.array_equal(snap["centers"][cid]["cap"][key], capacity)


def test_investment_snapshot_adds_capacity_only_after_installation_and_preserves_work(pool):
    snap = {
        "t": 24.0,
        "centers": {
            "C": {
                "qF": [1], "qM": [2],
                "in_progress": [{"remaining_hours": 12.0, "pool_idx": 3}],
                "cap": {
                    "capF": np.array([2.0, 2.0, 2.0, 2.0]),
                    "offF": np.array([2.0, 2.0, 2.0, 2.0]),
                    "capR": np.array([3.0, 3.0, 3.0, 3.0]),
                    "offR": np.array([3.0, 3.0, 3.0, 3.0]),
                    "capB": np.array([0.0, 2.0, 0.0, 2.0]),
                },
                "window_time": np.array([30.0, 42.0, 54.0, 66.0]),
                "bench_window": np.array([False, True, False, True]),
            }
        },
    }

    candidate = ot.investment_snapshot(
        snap, {"C": {"F": 1, "R": 2, "B": 1}}, install_after_days=1.0,
        module_test_h=8.0,
    )

    assert candidate["centers"]["C"]["cap"]["capF"].tolist() == [2, 2, 3, 3]
    assert candidate["centers"]["C"]["cap"]["offF"].tolist() == [2, 2, 3, 3]
    assert candidate["centers"]["C"]["cap"]["capR"].tolist() == [3, 3, 5, 5]
    assert candidate["centers"]["C"]["cap"]["capB"].tolist() == [0, 2, 0, 8]
    assert candidate["centers"]["C"]["qF"] == [1]
    assert candidate["centers"]["C"]["qM"] == [2]
    assert candidate["centers"]["C"]["in_progress"] == [{"remaining_hours": 12.0, "pool_idx": 3}]
    assert snap["centers"]["C"]["cap"]["capF"].tolist() == [2, 2, 2, 2]


def test_investment_snapshot_rejects_negative_capacity_or_installation_delay():
    snap = {"t": 0.0, "centers": {"C": {"cap": {}, "window_time": [], "bench_window": []}}}
    with pytest.raises(ValueError, match="nonnegative"):
        ot.investment_snapshot(snap, {"C": {"F": -1}}, install_after_days=0)
    with pytest.raises(ValueError, match="installation delay"):
        ot.investment_snapshot(snap, {}, install_after_days=-1)


def test_investment_candidates_are_paired_and_keep_capex_separate_from_short_forecast(pool):
    twin = NetTwin(_cfg(days=40), pool, seed=10, rep=0).start()
    snap = ot.snapshot(twin)
    candidates = {
        "hold": {"capacity_delta": {}, "capex": 0.0},
        "defer": {"capacity_delta": {"KECO_SH": {"F": 2}},
                  "install_after_days": 30, "capex": 1000.0,
                  "maintenance_per_day": 10.0},
        "install": {"capacity_delta": {}, "install_after_days": 1,
                    "maintenance_per_day": 10.0, "worker_per_day": 4.0},
    }

    rows = ot.compare_investment_candidates(_cfg(), snap, pool, candidates,
                                           reps=2, seed=81, days=3)

    assert len(rows) == 6
    hold = {row["rep"]: row for row in rows if row["candidate"] == "hold"}
    defer = {row["rep"]: row for row in rows if row["candidate"] == "defer"}
    for rep in (0, 1):
        assert defer[rep]["operating_value"] == pytest.approx(hold[rep]["operating_value"])
        assert defer[rep]["capex"] == 1000.0
        assert defer[rep]["maintenance_cost"] == 0.0
        assert defer[rep]["forecast_net_after_investment_opex"] == pytest.approx(
            defer[rep]["operating_value"])
    installed = [row for row in rows if row["candidate"] == "install"]
    assert all(row["maintenance_cost"] == pytest.approx(20.0) for row in installed)
    assert all(row["labor_cost"] == pytest.approx(8.0) for row in installed)


def test_snapshot_restores_in_transit_pack_without_recharging_transport(pool):
    from battery_triage.m12_ops import ops_twin as ot

    live = NetTwin(_cfg(days=10), pool, seed=5, rep=0).start()
    cid = live.C[0].id
    live.C[0].transit = 1
    live.in_transit[0] = dict(center=0, sido=0, t_arrive=6.0, pool_idx=3, transport=12.5)
    snap = ot.snapshot(live)
    snap["rate"] = np.zeros(17)
    snap["plan"] = np.zeros(17)
    restored_cfg = ot.twin_config(_cfg(days=3), snap, days=3)
    restored = NetTwin(restored_cfg, pool, seed=9, rep=0).start()

    assert len(snap["centers"][cid]["in_transit"]) == 1
    assert restored.C[0].transit == 1
    restored.env.run(until=7.0)
    assert restored.C[0].transit == 0
    assert len(restored.rec) + len(restored.unlab) + len(restored.refused) == 1
    if restored.rec:
        assert restored.rec[0][8] == 0.0
    if restored.unlab:
        assert next(iter(restored.unlab.values()))[2] == 0.0
    if restored.refused:
        assert restored.refused[0][3] == 0.0


def test_live_trucks_are_present_in_the_snapshot_until_arrival(pool):
    from battery_triage.m12_ops import ops_twin as ot

    live = NetTwin(_cfg(days=4, rate_sido=[2.0] * 17), pool, seed=17, rep=0).start()
    live.env.run(until=18.1)
    snap = ot.snapshot(live)

    assert sum(c.transit for c in live.C) > 0
    assert sum(len(v["in_transit"]) for v in snap["centers"].values()) == sum(
        c.transit for c in live.C
    )


def test_restored_in_progress_test_keeps_future_value_without_recharging_test_fee(pool):
    from battery_triage.m12_ops import ops_twin as ot

    live = NetTwin(_cfg(days=4, rate_sido=[0.0] * 17), pool, seed=5, rep=0).start()
    c = live.C[0]
    pid, pool_idx = 9000, 3
    c.occ += 1
    live.unlab[pid] = (c.j, 0.0, 0.0, 0, pool_idx)
    live.inprog[pid] = dict(center=c.j, t_result=2.0, pool_idx=pool_idx, sido=0, how="F")
    snap = ot.snapshot(live)
    snap["rate"] = np.zeros(17)
    snap["plan"] = np.zeros(17)
    restored = NetTwin(ot.twin_config(_cfg(days=2), snap, days=2), pool, seed=9, rep=0).run()
    total, _ = summarize(restored)

    assert len(snap["centers"][c.id]["in_progress"]) == 1
    assert len(restored.rec) == 1
    assert restored.rec[0][5] == "F"
    assert total["net_per_day"] == pytest.approx((float(pool["v_best"][pool_idx]) - 11.0) / 2.0)
    assert not any(category.startswith("inspection_")
                   for costs in restored.cost_by_year.values() for category in costs)
