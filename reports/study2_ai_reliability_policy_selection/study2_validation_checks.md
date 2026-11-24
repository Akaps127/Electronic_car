# Study 2 verification

Command: `uv run python scripts/verify_study2_artifacts.py`

| Check | Status | Evidence |
|---|---|---|
| 17_feasible_conditions | PASS | rows=17 |
| economic_A_B_classification | PASS | B=5; A=12; unresolved=0 |
| B_P4_beats_P0_all_conditions | PASS | positive paired CI lower bounds=17/17 |
| 30_common_random_M9_reps | PASS | method-policy-condition groups=102; all_n30=True |
| A_B_point_error_unchanged | PASS | max absolute q50-MAE difference=0 |
| longterm_replication_counts | PASS | rows=240; reps_per_group=[30] |
| longterm_year_coverage | PASS | rows=1680; years=[2027, 2028, 2029, 2030, 2031, 2032, 2033] |
| longterm_policy_CIs | PASS | paired comparisons=8; all A/B P4-P0 lower bounds positive |
| one_year_seven_year_direction_match | PASS | LMO_10Ah n20 stays B<A; LMO_26Ah n10 stays B>A |
| longterm_input_sha256 | PASS | verified=5 source files |
| presentation_artifacts | PASS | PNG/PDF/SVG and condition CSV present |
