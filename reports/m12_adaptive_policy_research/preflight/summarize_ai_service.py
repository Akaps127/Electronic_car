import pandas as pd
import numpy as np
from scipy.stats import t

rep = pd.read_csv('reports/study2_m12_ai_reliability/final_1year_replicates.csv')
metrics = ['days_to_label','refused','unlabelled_end','storage_end','outsourced_share','mean_occupancy','max_occupancy']
rows = []
for ds in ('LMO_10Ah','LMO_26Ah'):
    f = rep[(rep.dataset == ds) & rep.arm.isin(['P4-Legacy','P4-Recal'])]
    wide = f.pivot(index='rep', columns='arm', values=metrics)
    for metric in metrics:
        legacy = wide[(metric,'P4-Legacy')].to_numpy()
        recal = wide[(metric,'P4-Recal')].to_numpy()
        delta = recal - legacy
        half = t.ppf(.975,len(delta)-1) * delta.std(ddof=1) / np.sqrt(len(delta))
        rows.append(dict(dataset=ds,metric=metric,n=len(delta),legacy_mean=legacy.mean(),recal_mean=recal.mean(),
                         paired_delta=delta.mean(),ci_low=delta.mean()-half,ci_high=delta.mean()+half,
                         wins=int((delta>0).sum())))
pd.DataFrame(rows).to_csv('reports/m12_adaptive_policy_research/preflight/ai_operating_service_contrasts.csv',index=False)
print(pd.DataFrame(rows).to_string(index=False))
