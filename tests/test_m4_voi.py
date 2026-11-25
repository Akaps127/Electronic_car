import numpy as np
import pytest
from scipy.stats import norm

from battery_triage.m4_voi.voi import Economics, Posterior, value_matrix, voi, decide_now


def _post_at(mu, sd, K=4000, seed=0):
    rng = np.random.default_rng(seed)
    p = Posterior(np.array([mu - 1.645 * sd, mu - 0.674 * sd, mu, mu + 0.674 * sd, mu + 1.645 * sd]),
                  rng, K=K, n_modules=1, sigma_mod=1e-9)
    return p


def test_no_value_when_far_from_boundaries():
    eco = Economics()
    p = _post_at(0.95, 0.01)        # surely >= 0.85
    out = voi(eco, "NMC", p, np.random.default_rng(1))
    assert out["full"] == pytest.approx(0.0, abs=1e-6)
    assert out["bms"] == pytest.approx(0.0, abs=1e-6)


def test_full_vs_hand_calculation_two_grade_case():
    """Pack straddles 0.85 symmetrically. Hand calc (closed form, normal posterior):
    decide-now chooses RM or RU; perfect info picks the right one per draw."""
    eco = Economics(penalty_mult=1.0)
    mu, sd = 0.85, 0.03
    p = _post_at(mu, sd, K=20000)
    V = value_matrix(eco, "LMO", p.s)
    u0 = decide_now(eco, "LMO", p)[1]        # P(RM)=0.5 < 0.95 -> may not label RM -> best allowed is RU
    assert decide_now(eco, "LMO", p)[0] == 1
    ufull = V.max(axis=0) @ p.w
    # closed form: E[best] where best = 64*s*27.8 if s>=.85 else 64*s*19.4 (LMO: RU 19.4 > RC -10)
    s = np.linspace(mu - 6 * sd, mu + 6 * sd, 200001); f = norm.pdf(s, mu, sd); ds = s[1] - s[0]
    best = np.where(s >= 0.85, 64 * s * eco.v_rm, 64 * s * eco.v_ru)
    assert ufull == pytest.approx((best * f).sum() * ds, rel=0.01)
    assert voi(eco, "LMO", p, np.random.default_rng(2))["full"] == pytest.approx(ufull - u0, rel=1e-6)
    assert ufull - u0 > eco.c_full          # here a full test pays off


def test_bms_value_bounded_by_full_and_converges():
    eco = Economics()
    p = _post_at(0.86, 0.03, K=3000)
    rng = np.random.default_rng(3)
    v = voi(eco, "NMC", p, rng, n_outer=600)
    assert v["bms"] <= v["full"] + 1.0
    eco0 = Economics(sigma_bms=1e-4)
    v0 = voi(eco0, "NMC", p, np.random.default_rng(3), n_outer=600)
    assert v0["bms"] == pytest.approx(v0["full"], rel=0.05)


def test_downgrade_rule_picks_best_feasible_route():
    p = _post_at(0.70, 0.005)
    assert decide_now(Economics(), "NMC", p)[0] == 1          # reuse 19.4 > recycle 10
    assert decide_now(Economics(), "LFP", p)[0] == 1          # reuse 19.4 > recycle -10
    low = Economics(v_ru=5.0)                                  # if reuse were worth less than recycling,
    assert decide_now(low, "NMC", p)[0] == 0                   # the pack is downgraded to recycling


def test_posterior_uses_supplied_nested_common_random_numbers():
    q = np.array([0.70, 0.78, 0.82, 0.86, 0.94])
    u = np.array([0.01, 0.10, 0.50, 0.90, 0.99])
    z = np.arange(15, dtype=float).reshape(5, 3) / 10
    small = Posterior(q, np.random.default_rng(1), K=3, n_modules=3, sigma_mod=0.02,
                      common_u=u, common_module_z=z)
    large = Posterior(q, np.random.default_rng(99), K=5, n_modules=3, sigma_mod=0.02,
                      common_u=u, common_module_z=z)

    np.testing.assert_array_equal(small.s, large.s[:3])


def test_posterior_module_count_and_pack_soh_method_are_applied():
    q = np.array([0.88, 0.89, 0.90, 0.91, 0.92])
    z = np.array([[0.0, 1.0, 2.0, 3.0], [1.0, 2.0, 3.0, 4.0]])
    p10 = Posterior(q, np.random.default_rng(1), K=2, n_modules=4, sigma_mod=0.01,
                    common_u=np.array([0.5, 0.5]), common_module_z=z, soh_method="p10")
    mean = Posterior(q, np.random.default_rng(1), K=2, n_modules=4, sigma_mod=0.01,
                     common_u=np.array([0.5, 0.5]), common_module_z=z, soh_method="mean")
    assert np.all(mean.s > p10.s)
    with pytest.raises(ValueError):
        Posterior(q, np.random.default_rng(1), K=2, n_modules=4, sigma_mod=0.01,
                  common_u=np.array([0.5, 0.5]), common_module_z=z, soh_method="median")


def test_voi_uses_supplied_outer_random_numbers_for_paired_estimates():
    eco = Economics()
    post = _post_at(0.86, 0.03, K=3000, seed=11)
    outer_u = np.linspace(0.01, 0.99, 40)
    outer_z = np.linspace(-2.0, 2.0, 40)
    first = voi(eco, "NMC", post, np.random.default_rng(1), n_outer=40,
                common_outer_u=outer_u, common_outer_z=outer_z)
    second = voi(eco, "NMC", post, np.random.default_rng(999), n_outer=40,
                 common_outer_u=outer_u, common_outer_z=outer_z)

    assert first == second
