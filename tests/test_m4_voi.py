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
