import pandas as pd

source = pd.read_csv('reports/research_reliability/phase1_closeout/recalibration_comparison.csv')
source = source[(source.evaluation == 'leave_one_dataset_out') & source.target_dataset.isin(['LMO_10Ah','LMO_26Ah']) & (source.replicate == 0)]
rows = []
for dataset, n_cal in [('LMO_10Ah',20),('LMO_26Ah',10)]:
    specs = [('Legacy', 'legacy_row', 0), ('Recal', 'new_target_group', n_cal)]
    for label, method, count in specs:
        f = source[(source.target_dataset == dataset) & (source.method == method) & (source.n_cal == count)]
        row = dict(dataset=dataset, policy=label, calibration_n=count, test_groups=f.group_id.nunique(),
                   qhat_low_mean=f.qhat_low.mean(), qhat_high_mean=f.qhat_high.mean(),
                   coverage90=f.SOH.between(f.q05,f.q95,inclusive='both').mean(),
                   width_mean=(f.q95-f.q05).mean(), q50_mae=(f.q50-f.SOH).abs().mean(),
                   overclassification=((f.q50 >= .85) & (f.SOH < .85)).mean(),
                   underclassification=((f.q50 < .85) & (f.SOH >= .85)).mean(),
                   boundary_straddle085=((f.q05 < .85) & (f.q95 > .85)).mean())
        for q in ('q05','q25','q50','q75','q95'):
            row[f'{q}_mean'] = f[q].mean()
        rows.append(row)
pd.DataFrame(rows).to_csv('reports/m12_adaptive_policy_research/preflight/ai_quantile_metrics.csv',index=False)
print(pd.DataFrame(rows).to_string(index=False))
