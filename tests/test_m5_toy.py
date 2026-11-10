"""Hand-solved toy (decision #26): 3 packs x 3 levels, 480 labour-minutes.

values (USD, already net of disassembly cost):
           P     M     C        time(min):  P 0, M 75, C 468
 pack A   100   900   950
 pack B   500   600   620
 pack C   200   800   700
By hand: all-M uses 225 min -> 900+600+800 = 2300.
 A->C (+50 over M) needs 468 min, with B,C at P: 950+500+200 = 1650 (worse).
 Best feasible = all at M (2300); any C upgrade exceeds 480 min together with two Ms (468+150=618).
With 150 min only: two Ms; best pair = A(M)+C(M)+B(P) = 900+800+500 = 2200.
"""
import numpy as np
import pytest

from battery_triage.m5_disassembly_milp.milp import solve_day, Labour

W = np.array([[100, 900, 950], [500, 600, 620], [200, 800, 700]], float)
T = np.array([[0, 75, 468]] * 3, float)


def test_toy_480_minutes():
    lv, obj = solve_day(W, T, 480)
    assert lv.tolist() == [1, 1, 1] and obj == pytest.approx(2300)


def test_toy_150_minutes():
    lv, obj = solve_day(W, T, 150)
    assert lv.tolist() == [1, 0, 1] and obj == pytest.approx(2200)


def test_automation_cuts_pack_to_module_cost():
    a, b = Labour(automation=False), Labour(automation=True)
    assert b.cost("M", 0) == pytest.approx(a.cost("M", 0) * (1 - 0.4375))
