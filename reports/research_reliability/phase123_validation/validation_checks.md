| Check | Status | Evidence |
|---|---|---|
| input_dataset_shape | PASS | shape=(4628, 33) |
| NMC_2.1Ah_physical_group_mapping | PASS | battery_ids=67; groups=12; rows=670 |
| dataset_battery_group_one_to_one_except_shared_cells | PASS | each battery maps to one group; only the 12 NMC 2.1Ah physical cell groups contain multiple battery IDs |
| target_calibration_test_group_disjointness | PASS | 750 split-size records; failures=0 |
| source_target_dataset_overlap_absent | PASS | overlapping split records=0 |
| factorial_methods_share_same_test_groups | PASS | rows=1985; unique test groups=397; 5 conditions per group |
| factorial_effects_separated | PASS | B-A coverage=0.000000; C-B coverage=0.110831 [0.080605,0.143577] |
| external_error_metrics_include_group_CIs | PASS | factorial rows with MAE, boundary coverage and conditional grade-error CIs=30 |
| original_M2_all_FIELD5_LODO_saved_prediction_reproduction | PASS | rows=3958; max_quantile_absdiff=0; max_qhat_absdiff=0 |
| handoff_required_fields_and_no_missing_values | PASS | rows=30770; columns=27; null_cells=0 |
| handoff_quantiles_ordered | PASS | rows=30770 |
| handoff_prediction_key_unique | PASS | duplicate_keys=0 |
| handoff_grade_and_coverage_recompute | PASS | stored interval and grade flags match their source columns |
| physical_support_clip_preserves_coverage | PASS | source SOH=[0.426472,1.029492]; clipped coverage differences=0 |
| test_truth_excluded_from_prediction | PASS | target calibration labels affect qhat only; each row's test SOH is evaluation-only |
| handoff_has_distinct_repeat_split_ids | PASS | methods=9; unique prediction keys=30770 |
