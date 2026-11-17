"""Phase 2: national demand and distances (M10), center scheduling MILP (M11)."""
import numpy as np
import pandas as pd
import pytest

from battery_triage.m10_network import network as net
from battery_triage.m11_schedule.milp import Center, Costs, make_instance, plan_milp, run, windows
from battery_triage.m9_twin.pool import build_pool


def test_demand_passes_anchors_and_sido_sums():
    assert net.national_demand(2025) == 8321
    for case, v in net.NATIONAL_2030.items():
        assert abs(net.national_demand(2030, case) - v) < 1e-6
    s = net.sido_demand(2028)
    assert abs(s.sum() - net.national_demand(2028)) < 1e-6 and len(s) == 17


def test_distance_positive_and_home_center_nearest():
    d = net.distance_matrix()
    assert (d.to_numpy() > 0).all()
    home = {"경기": "KECO_SH", "충남": "KECO_HS", "전북": "KECO_JE", "대구": "KECO_DS"}
    for sido, cid in home.items():
        assert d.loc[sido].idxmin() == cid


def test_milp_hand_case():
    # 3 packs, 1 channel, Monday 00:00. Net gains 73.9 / 33.9 / -16.1 -> two tests, third labelled now.
    W = windows(3)
    u = np.full(3, 1000.0)
    pl = plan_milp(u, np.array([100.0, 60.0, 10.0]), np.full(3, -1e4), W, 0, 4,
                   np.ones(len(W)), np.zeros(len(W)), np.zeros(len(W)), Costs(), 0.0)
    assert pl.now.tolist() == [2] and sorted(pl.full) == [0, 1] and sorted(pl.full.values()) == [0, 1]
    hold = 5.5 / 24 * (17 + 33)                                  # results at 17:00 and next day 09:00
    assert pl.obj == pytest.approx(3000 + 73.9 + 33.9 - hold, abs=1e-6)


@pytest.fixture(scope="module")
def pool():
    oof = pd.read_parquet("data/derived/m2_oof_predictions.parquet")
    return build_pool(oof, n=200, seed=0, K=200)


def test_infinite_capacity_milp_equals_p4(pool):
    # with no congestion both choose, pack by pack, the path with the largest net gain at the first window
    inst = make_instance(pool, n=20, days_arr=5, seed=1)
    big = Center(pack_ch=100, racks=100, bench=100)
    a, b = run(pool, inst, big, Costs(), "P4"), run(pool, inst, big, Costs(), "MILP")
    assert (a["n_F"], a["n_M"], a["n_now"]) == (b["n_F"], b["n_M"], b["n_now"])
    assert a["net"] == pytest.approx(b["net"], rel=1e-9)


def test_module_value_is_calibrated(pool):
    # expected module-path gain from the posterior vs realised gain over many packs (within 15%)
    realised = pool["v_mod"] - np.array([pool[f"v{r}"][i] for i, r in enumerate(pool["route1"])])
    assert abs(pool["g_mod"].mean() - realised.mean()) < 0.15 * abs(realised.mean())


# ---------------------------------------------------------------- C1, network twin, D-14 (2026-11-12)
def test_bms_share_path_cases():
    assert net.bms_share_path(2030, "low") == 0.414
    assert net.bms_share_path(2027, "mid") == 0.75 and net.bms_share_path(2030, "mid") == 0.572
    assert net.bms_share_path(2031, "high") == 0.572 and net.bms_share_path(2032, "high") == 1.0


def test_saa_matches_brute_force():
    # 2 provinces x 2 centers, one pack class, one scenario, one month: enumerate every design and compare
    import itertools
    from battery_triage.m10_network import saa
    cls = saa.Classes(np.array([1.0]), np.array([1.0]), np.array([100.0]), np.array([300.0]))
    D = np.array([[[20.0, 15.0]]])
    tr = np.array([[1.0, 50.0], [60.0, 2.0]])
    cap = np.array([[10.0, 5.0, 30.0], [10.0, 5.0, 30.0]])
    cost = np.array([500.0, 800.0, 200.0])
    inst = saa.Instance(2030, D, np.array([1.0]), cls, tr, cap, np.zeros((2, 3)), np.full((2, 3), 3.0),
                        np.full(2, 1e6), cost, ["A", "B"], ["s1", "s2"])
    best = -np.inf
    for c1, c2 in itertools.product(range(2), repeat=2):
        A = np.zeros(2); A[c1] += 20; A[c2] += 15
        trans = 20 * tr[0, c1] + 15 * tr[1, c2]
        for add in itertools.product(range(4), repeat=6):
            n = np.array(add, float).reshape(2, 3)
            v = -trans - (n * cost).sum()
            for j in range(2):
                m = min(A[j], 5 * n[j, 1], 30 * n[j, 2])
                f = min(A[j] - m, 10 * n[j, 0])
                v += 300 * m + 100 * f
            best = max(best, v)
    d = saa.solve(inst, gap=1e-9, duals=False)
    assert d.obj == pytest.approx(best, abs=1e-6)


def test_network_twin_conserves_packs_and_r1_is_nearest(pool):
    from battery_triage.m9_twin.network_twin import NetConfig, NetTwin
    tw = NetTwin(NetConfig(policy="P4", start="2030-01-01", days=45, volume=0.05), pool, seed=1, rep=0).run()
    arrived = len(tw.rec) + len(tw.unlab) + len(tw.refused)
    assert arrived == tw.n + len(tw.refused) and arrived > 0
    for r in tw.rec:
        assert r[0] == tw.nearest[r[1]]


def test_milp_inflow_removes_hold_when_backlog_never_clears():
    # 30 packs worth testing, one channel: with no inflow they are held for later windows (D-12);
    # when more packs keep arriving than the channel can test, holding is a false promise -> label now (D-14)
    W = windows(10)
    n = 30
    args = (np.full(n, 1000.0), np.full(n, 200.0), np.full(n, -1e4), W, 0, 4,
            np.ones(len(W)), np.zeros(len(W)), np.zeros(len(W)), Costs(), 0.0)
    assert len(plan_milp(*args).now) == 0
    assert len(plan_milp(*args, inflow=100.0).now) == n - 4


def test_milp_sale_endpoint_cost_uses_each_choice_shipment_date():
    # A result on Jan 1 at 17:00 ships on the next monthly batch. A's cost is
    # exactly the twin's endpoint.
    W = np.array([[9.0, 1.0], [17.0, 0.0], [33.0, 1.0], [41.0, 0.0], [57.0, 1.0]])
    capF = np.full(len(W), 1.0)
    zeros = np.zeros(len(W))
    cost = Costs(hold_day=5.5)
    base = plan_milp(np.array([100.0]), np.array([100.0]), np.array([-1000.0]), W, 0, 2,
                     capF, zeros, zeros, cost, 9.0, hold=False)
    sale = plan_milp(np.array([100.0]), np.array([100.0]), np.array([-1000.0]), W, 0, 2,
                     capF, zeros, zeros, cost, 9.0, hold=False,
                     ship_time_fn=lambda t: 24.0 * 31.0)
    # The selected F path's old endpoint is its result at 17:00; A adds only
    # the post-result interval through the shipment on Feb 1 (744 hours).
    assert sale.obj == pytest.approx(base.obj - (5.5 / 24.0) * (24.0 * 31.0 - 17.0))


def test_milp_lambda_tail_does_not_reprice_explicit_capacity_choices():
    W = windows(5)
    args = (np.array([100.0]), np.array([100.0]), np.array([-1000.0]), W, 0, 2,
            np.ones(len(W)), np.zeros(len(W)), np.zeros(len(W)), Costs(), 9.0)
    no_hold = plan_milp(*args, hold=False)
    lambda_no_hold = plan_milp(*args, hold=False, lambda_tail=(1e6, 1e6))
    assert lambda_no_hold.obj == pytest.approx(no_hold.obj)


def test_calendar_horizon_counts_starts_by_elapsed_days():
    from battery_triage.m9_twin.network_twin import horizon_window_count

    # KECO: windows only Mon-Fri. A Friday 09:00 decision includes only Friday
    # starts within three calendar days; the 3-day end boundary is exclusive.
    kekco = np.array([9, 17, 81, 97, 105, 121, 129, 145, 153, 169,
                       177, 193, 249, 265, 273, 289, 297, 313, 321, 337], dtype=float)
    assert horizon_window_count(kekco, 0, 9.0, 3, True) == 2
    assert horizon_window_count(kekco, 0, 9.0, 7, True) == 10
    assert horizon_window_count(kekco, 0, 9.0, 14, True) == 20
    # Automatic site has two windows every calendar day, including weekends.
    auto = np.arange(9.0, 9.0 + 12.0 * 28, 12.0)
    assert horizon_window_count(auto, 0, 9.0, 3, True) == 6
    assert horizon_window_count(auto, 0, 9.0, 7, True) == 14
    assert horizon_window_count(auto, 0, 9.0, 14, True) == 28
