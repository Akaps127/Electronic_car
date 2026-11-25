import numpy as np

from battery_triage.m10_network import saa
from battery_triage.m9_twin import network_twin


class TinyClasses:
    def mix(self, p_bms):
        return np.array([1.0])

    nF = np.array([1.0])
    nM = np.array([2.0])


def test_worker_cost_multiplier_changes_annualized_c1_cost():
    base = saa.make_instance(2030, TinyClasses(), N=1, seed=1)
    higher = saa.make_instance(2030, TinyClasses(), N=1, seed=1, worker_cost_mult=1.2)

    assert np.isclose(higher.cost[2], base.cost[2] * 1.2)
    assert np.array_equal(higher.D, base.D)


def test_module_test_time_changes_only_rack_capacity():
    eight = saa.make_instance(2030, TinyClasses(), N=1, seed=1, module_test_h=8)
    four = saa.make_instance(2030, TinyClasses(), N=1, seed=1, module_test_h=4)

    assert np.isclose(four.cap[:, 1], eight.cap[:, 1] * 2).all()
    assert np.array_equal(four.cap[:, 0], eight.cap[:, 0])
    assert np.array_equal(four.cap[:, 2], eight.cap[:, 2])


def test_twin_rack_rate_matches_continuous_saa_capacity_for_six_hour_test():
    assert np.isclose(network_twin.rack_cycles_per_window(6), 8 / 6)


def test_c1_new_units_carry_forward_and_only_new_units_are_incremental():
    prior = np.array([[2.0, 3.0, 1.0]])
    additions = np.array([[0.0, 2.0, 1.0]])

    current = saa.carry_forward_equipment(prior, additions)

    assert np.array_equal(current, [[2.0, 5.0, 2.0]])
    assert np.array_equal(saa.equipment_additions(prior, current), additions)


def test_cumulative_annualized_cost_excludes_existing_base_and_counts_new_units_once():
    initial = np.array([[2.0, 0.0, 0.0]])
    current = np.array([[2.0, 5.0, 2.0]])
    unit_cost = np.array([100.0, 200.0, 300.0])

    assert saa.annualized_equipment_cost(current, initial, unit_cost) == 1600.0
