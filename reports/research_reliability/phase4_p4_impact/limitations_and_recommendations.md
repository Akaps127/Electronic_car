# Limitations and recommendations

## Limitations

- The evaluated populations are 13–25 held-out physical groups per dataset. Each M9 pool resamples those groups to represent a stream; this does not create new independent batteries. M9 simulation replications quantify stochastic operations conditional on this small held-out population.
- P4 operational results use calibration repeat 0 only. Its CI varies Twin random seeds, not calibration split. The 30 calibration repeats are reported separately for prediction metrics and must not be conflated with the M9 replication CI.
- Results are five PulseBat lab datasets, not field-return battery packs, and they use one fixed M9 2030 single-center setup with two chambers. The nationwide network model and mixed fleet were not evaluated.
- The 30-rep simulation reuses one generated 600-row virtual pool per policy/dataset/split. P0 and P4 share it for paired comparisons. Pool Monte Carlo generation variance is not included in the reported CI.
- Handoff's `calibration_truth_used_for_qhat` field is method-level, not per-row calibration membership. Calibration group identities were reconstructed from Phase 1's documented sorted group table, seed `42 + 10000 + repeat`, 25% test holdout and calibration-pool ordering; exact match to saved test groups is enforced.
- M9 policy uses prediction quantiles and measured BMS information for VOI. Actual SOH is carried only into simulation payoff/grade evaluation and post-full-test exact routing. A real BMS sensor stream and actual full-test measurement noise are not present in this LODO handoff; the existing M9 assumptions are retained.
- P4 net/day reports use existing M9 `summarize()` KPI. Analysis separately captures completed-pack value/direct cost and chamber request wait. Completed-pack holding-cost subtotal omits unresolved-at-horizon holding; the M9 net KPI itself includes unfinished holding and refusal terms. Therefore the component subtotal is not an additive reconciliation of total net.
- Experiment B is incomplete: the simulator does not gate qhat/model-version activation on completion of 10/20/40/60 full inspections, and calibration acquisition queue/opportunity cost is not integrated into the post-calibration operating stream. Direct cost and chamber-hours are reported as lower bounds only.
- The 5% overgrade criterion is a research risk-management target, not a legal threshold. Physical-group confidence intervals are wide for several datasets because test groups are few. A 30-run Twin CI cannot resolve that sampling uncertainty.

## Recommendations

1. Treat this result as conditional evidence that recalibration can reduce overgrading while lowering net operating value in some conditions; do not adopt an automatic 40-unit rule from this experiment.
2. Keep R-607's idealized conclusion qualified. It did not simulate actual qhat recalibration and counted cold-start units at arrival, not completion.
3. If the team wants a deployment claim, add an event-timed calibration state that stores calibration group IDs, inspection completion times, qhat/model version, and prevents test-label use before the update; then pair acquisition and post-update operation under the same Twin queue.
4. Re-evaluate with actual retired pack data and a mixed established/new-model stream. Include calibration-split uncertainty and virtual-pool Monte Carlo uncertainty in a predeclared hierarchical or nested resampling design.
5. Preserve P4 itself. The evidence supports conditioning its economic claim on prediction coverage/width and chamber congestion; it does not justify changing the policy threshold based on these small public-data samples.
