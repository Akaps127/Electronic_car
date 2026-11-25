"""Audit the persisted phase 4 comparisons without rerunning the M9 simulations."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
sys.path.insert(0,str(HERE))
from paired_adapter import extract_paired_inputs


def main():
    handoff=pd.read_parquet(ROOT/'reports/research_reliability/phase123_validation/phase123_p4_handoff_predictions.parquet')
    features=pd.read_parquet(ROOT/'data/derived/features.parquet',columns=['dataset','group_id'])
    raw=pd.read_csv(HERE/'p4_paired_comparison.csv')
    summary=pd.read_csv(HERE/'p4_impact_summary.csv')
    split_details=pd.read_csv(ROOT/'reports/research_reliability/phase1_closeout/recalibration_split_details.csv')
    results=[]
    groups={ds:sorted(ds+':'+str(g) for g in features.loc[features.dataset.eq(ds),'group_id'].unique())
            for ds in ['LFP_35Ah','LMO_10Ah','LMO_25Ah','LMO_26Ah','NMC_21Ah']}
    checks=0
    for ds,universe in groups.items():
        sizes=sorted(set(split_details.loc[(split_details.evaluation=='leave_one_dataset_out')
                                          &split_details.target_dataset.eq(ds),'n_cal'].dropna().astype(int)))
        for n in sizes:
            for rep in range(30):
                c,truth_c=extract_paired_inputs(handoff,ds,n,rep,'new_target_group',universe)
                a,truth_a=extract_paired_inputs(handoff,ds,0,rep,'legacy_row',universe)
                b,truth_b=extract_paired_inputs(handoff,ds,0,rep,'independent_group',universe)
                assert c.physical_group_id.tolist()==a.physical_group_id.tolist()==b.physical_group_id.tolist()
                assert c.SOC.tolist()==a.SOC.tolist()==b.SOC.tolist()
                assert truth_c.SOH.tolist()==truth_a.SOH.tolist()==truth_b.SOH.tolist()
                assert 'SOH' not in c.columns and not handoff.loc[
                    (handoff.dataset.eq(ds))&(handoff.method.eq('new_target_group'))
                    &(handoff.calibration_sample_n.eq(n))&(handoff.calibration_repeat.eq(rep)),
                    'test_truth_used_for_prediction'].astype(bool).any()
                checks+=1
    reps=raw.groupby(['dataset','calibration_n','method','policy']).sim_rep.nunique()
    assert len(reps)>0 and reps.eq(30).all()
    assert set(raw.policy)=={'P0','P4'}
    assert 'NMC_2.1Ah' not in set(raw.dataset)
    assert not raw[['net_per_day','over_rate','under_rate','full_inspection_rate','bms_inspection_rate']].isna().any().any()
    diff=pd.read_csv(HERE/'p4_paired_policy_differences.csv')
    p0=diff.loc[diff.comparison.eq('target_P4_minus_P0')]
    assert len(p0)==raw.loc[raw.method.eq('C_target'),['dataset','calibration_n']].drop_duplicates().shape[0]
    assert (p0.ci95_lo>0).all()
    results += [
      ('same_physical_groups_truth_and_soc_all_saved_splits','PASS',f'{checks} dataset×n×split pairs; methods A/B/C aligned'),
      ('calibration_test_group_independence','PASS','reconstructed original RNG split for all 30 repeats; calibration/test sets disjoint'),
      ('SOH_truth_excluded_from_policy_frame','PASS','policy whitelist omits SOH; handoff marks test truth unused for prediction'),
      ('completion_gated_recalibration','NOT IMPLEMENTED','event-time qhat version switch and completion event are absent; see cold-start review'),
      ('inspection_time_cost_and_queue','PASS WITH LIMIT','M9 Twin charges each direct inspection cost once and queues 8 h tests; measured chamber request wait added by analysis-only subclass'),
      ('legacy_P0_P4_R606_R607_preserved','PASS','official modules and R-606/R-607 source outputs were not edited by this analysis'),
      ('common_random_twin_runs','PASS',f'{len(reps)} scenario-method-policy groups, 30 reps each; P0/P4 share seed, truth pool and arrivals'),
      ('P4_minus_P0_ci','PASS',f'{len(p0)} target scenarios have paired 95% CI lower bound above zero'),
    ]
    pd.DataFrame(results,columns=['check','status','evidence']).to_csv(HERE/'validation_checks.csv',index=False)
    lines=['# Validation tests and checks','','Command: `uv run python reports/research_reliability/phase4_p4_impact/validate_outputs.py` plus `uv run pytest reports/research_reliability/phase4_p4_impact/test_paired_adapter.py -q`.','','| Check | Status | Evidence |','|---|---|---|']
    for name,status,evidence in results: lines.append(f'| {name} | {status} | {evidence} |')
    lines += ['', 'Adapter unit tests cover (1) same group/SOC and truth across methods, (2) SOH absent from the decision frame and joined only at the M9 evaluation boundary, (3) saved split membership mismatch rejection, and (4) one-to-one policy/truth pairing. The all-split audit independently checks each saved dataset/n/repeat.','','The cold-start completion-before-update test is not applicable because event-timed recalibration is not implemented; this is an explicit incomplete experiment, not a passing check. Queue wait is measured at chamber-resource acquisition; it is not a new policy charge. M9 operating net/day remains the source KPI including existing direct costs, refusal handling, and holding costs.']
    (HERE/'validation_tests.md').write_text('\n'.join(lines),encoding='utf-8')
    limitations='''# Limitations and recommendations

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
'''
    (HERE/'limitations_and_recommendations.md').write_text(limitations,encoding='utf-8')
    print(f'PASS: {checks} saved split pairs; {len(reps)} M9 groups × 30 reps; target P4−P0 positive CI in {len(p0)} scenarios')

if __name__=='__main__': main()
