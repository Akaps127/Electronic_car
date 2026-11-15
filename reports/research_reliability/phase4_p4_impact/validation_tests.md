# Validation tests and checks

Command: `uv run python reports/research_reliability/phase4_p4_impact/validate_outputs.py` plus `uv run pytest reports/research_reliability/phase4_p4_impact/test_paired_adapter.py -q`.

| Check | Status | Evidence |
|---|---|---|
| same_physical_groups_truth_and_soc_all_saved_splits | PASS | 510 dataset×n×split pairs; methods A/B/C aligned |
| calibration_test_group_independence | PASS | reconstructed original RNG split for all 30 repeats; calibration/test sets disjoint |
| SOH_truth_excluded_from_policy_frame | PASS | policy whitelist omits SOH; handoff marks test truth unused for prediction |
| completion_gated_recalibration | NOT IMPLEMENTED | event-time qhat version switch and completion event are absent; see cold-start review |
| inspection_time_cost_and_queue | PASS WITH LIMIT | M9 Twin charges each direct inspection cost once and queues 8 h tests; measured chamber request wait added by analysis-only subclass |
| legacy_P0_P4_R606_R607_preserved | PASS | official modules and R-606/R-607 source outputs were not edited by this analysis |
| common_random_twin_runs | PASS | 102 scenario-method-policy groups, 30 reps each; P0/P4 share seed, truth pool and arrivals |
| P4_minus_P0_ci | PASS | 17 target scenarios have paired 95% CI lower bound above zero |

Adapter unit tests cover (1) same group/SOC and truth across methods, (2) SOH absent from the decision frame and joined only at the M9 evaluation boundary, (3) saved split membership mismatch rejection, and (4) one-to-one policy/truth pairing. The all-split audit independently checks each saved dataset/n/repeat.

The cold-start completion-before-update test is not applicable because event-timed recalibration is not implemented; this is an explicit incomplete experiment, not a passing check. Queue wait is measured at chamber-resource acquisition; it is not a new policy charge. M9 operating net/day remains the source KPI including existing direct costs, refusal handling, and holding costs.