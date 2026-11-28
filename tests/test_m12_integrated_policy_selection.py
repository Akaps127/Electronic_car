import pandas as pd

from battery_triage.m12_ops.integrated_selection import (
    paired_factorial_effects,
    select_policy_comparisons,
)


def test_paired_factorial_effects_uses_all_arms_and_difference_in_differences():
    rows = []
    values = {
        ("R0", "Legacy", "I0"): 10.0,
        ("R0", "Legacy", "I1"): 15.0,
        ("R0", "Recal", "I0"): 12.0,
        ("R0", "Recal", "I1"): 20.0,
        ("R2", "Legacy", "I0"): 13.0,
        ("R2", "Legacy", "I1"): 20.0,
        ("R2", "Recal", "I0"): 19.0,
        ("R2", "Recal", "I1"): 31.0,
    }
    for rep in range(3):
        for (route, ai, investment), value in values.items():
            rows.append({"rep": rep, "route": route, "ai_policy": ai,
                         "investment": investment, "value": value + rep})

    effects = paired_factorial_effects(pd.DataFrame(rows), "value")
    estimates = effects.set_index("effect").estimate

    assert estimates["route"] == 6.5
    assert estimates["ai_policy"] == 6.0
    assert estimates["investment"] == 8.0
    assert estimates["route_x_ai_policy"] == 5.0
    assert estimates["route_x_investment"] == 3.0
    assert estimates["ai_policy_x_investment"] == 4.0
    assert estimates["route_x_ai_policy_x_investment"] == 2.0


def test_policy_comparison_uses_development_only_and_keeps_oracle_separate():
    rows = []
    for rep in range(3):
        for route in ("R0", "R2"):
            for ai in ("Legacy", "Recal"):
                for investment in ("I0", "I1"):
                    rows.append({
                        "rep": rep, "route": route, "ai_policy": ai,
                        "investment": investment,
                        "operating": 10 if rep < 2 and route == "R2" else 0,
                        "npv": 10 if rep < 2 and investment == "I1" else 0,
                    })
    raw = pd.DataFrame(rows)
    # Validation values are changed after development selection: T3 must remain
    # on development I1 even though the validation sample favors I0.
    validation_mask = raw.rep.eq(2)
    raw.loc[validation_mask & raw.investment.eq("I1"), "npv"] = -10
    raw.loc[validation_mask & raw.investment.eq("I0"), "npv"] = 20

    selected, evaluated = select_policy_comparisons(
        raw, operating_metric="operating", development_reps=[0, 1],
        validation_reps=[2],
    )

    t3 = selected[selected.policy.eq("T3")].iloc[0]
    oracle = evaluated[evaluated.policy.eq("T4")].iloc[0]
    assert t3.investment == "I1"
    assert oracle.investment == "I0"


def test_policy_comparison_supports_defer_and_step_investment_candidates():
    rows = []
    investments = ("I0", "I1", "I2", "I3")
    for rep in range(3):
        for route in ("R0", "R2"):
            for ai in ("Legacy", "Recal"):
                for investment in investments:
                    rows.append({
                        "rep": rep, "route": route, "ai_policy": ai,
                        "investment": investment,
                        "operating": 5 if route == "R2" else 0,
                        "npv": {"I0": 0, "I1": 2, "I2": 4, "I3": 6}[investment],
                    })
    raw = pd.DataFrame(rows)
    selected, evaluated = select_policy_comparisons(
        raw, operating_metric="operating", development_reps=[0, 1],
        validation_reps=[2],
    )

    assert selected[selected.policy.eq("T2")].iloc[0].investment == "I3"
    assert selected[selected.policy.eq("T3")].iloc[0].investment == "I3"
    assert set(evaluated.policy) == {"T0", "T1", "T2", "T3", "T4"}
