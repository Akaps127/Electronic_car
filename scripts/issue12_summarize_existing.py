from pathlib import Path
import pandas as pd, numpy as np
from scipy.stats import t
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'reports'/'improvement_12'; OUT.mkdir(parents=True,exist_ok=True)
def interval(x):
 x=np.asarray(x,dtype=float); n=len(x); mean=x.mean(); h=t.ppf(.975,n-1)*x.std(ddof=1)/np.sqrt(n) if n>1 else np.nan
 return mean,mean-h,mean+h,int((x>0).sum()),n
rows=[]
p=pd.read_csv(ROOT/'reports'/'exp7_milp.csv')
wide=p.pivot(index='rep',columns='policy',values='net_term_after_equip')
x=(wide['MILP']-wide['P4']).dropna(); m,lo,hi,w,n=interval(x)
rows.append(dict(study='exp7_national_S0',period='2027-2033',comparison='C2_MILP_minus_P4',n=n,mean_delta=m,ci95_low=lo,ci95_high=hi,wins=w,
                 policy_c2_mean=wide['MILP'].mean(),policy_p4_mean=wide['P4'].mean(),unit='USD/day terminal_included'))
q=pd.read_csv(ROOT/'reports'/'exp7_milp_years.csv')
year_rows=[]
for y,g in q.groupby('year'):
 g=g.assign(net_after_equip=g.net_per_day-g.equip_per_day)
 w=g.pivot(index='rep',columns='config',values='net_after_equip')
 x=(w['des_MILP']-w['des_P4']).dropna(); m,lo,hi,win,n=interval(x)
 metrics=g.groupby('config')[['net_after_equip','days_to_label','F_per_day','M_per_day','now_share','util_F','util_R','storage_mean','storage_max','unlabelled_end']].mean()
 year_rows.append(dict(year=int(y),n=n,C2_net_after_equip=metrics.loc['des_MILP','net_after_equip'],
  P4_net_after_equip=metrics.loc['des_P4','net_after_equip'],C2_minus_P4=m,ci95_low=lo,ci95_high=hi,wins=win,
  C2_days_to_label=metrics.loc['des_MILP','days_to_label'],P4_days_to_label=metrics.loc['des_P4','days_to_label'],
  C2_F_per_day=metrics.loc['des_MILP','F_per_day'],P4_F_per_day=metrics.loc['des_P4','F_per_day'],
  C2_M_per_day=metrics.loc['des_MILP','M_per_day'],P4_M_per_day=metrics.loc['des_P4','M_per_day'],
  C2_util_R=metrics.loc['des_MILP','util_R'],P4_util_R=metrics.loc['des_P4','util_R'],
  C2_storage_mean=metrics.loc['des_MILP','storage_mean'],P4_storage_mean=metrics.loc['des_P4','storage_mean'],
  C2_end_unlabelled=metrics.loc['des_MILP','unlabelled_end'],P4_end_unlabelled=metrics.loc['des_P4','unlabelled_end']))
 rows.append(dict(study='exp7_national_S0',period=str(int(y)),comparison='C2_MILP_minus_P4',n=n,mean_delta=m,ci95_low=lo,ci95_high=hi,wins=win,
                  policy_c2_mean=w['des_MILP'].mean(),policy_p4_mean=w['des_P4'].mean(),unit='USD/day C1_cost_deducted'))
q.to_csv(OUT/'issue12_yearly_existing.csv',index=False)
pd.DataFrame(year_rows).to_csv(OUT/'issue12_yearly.csv',index=False)
e=pd.read_csv(ROOT/'reports'/'exp6_big_center.csv')
for load,g in e.groupby('load'):
 w=g.pivot(index='rep',columns='policy',values='net_per_day')
 x=(w['MILP']-w['P4L']).dropna(); m,lo,hi,win,n=interval(x)
 rows.append(dict(study='exp6_pohang_S0',period=f'{int(load)}_packs/day',comparison='C2_MILP_minus_P4_plus_lambda',n=n,mean_delta=m,ci95_low=lo,ci95_high=hi,wins=win,
                  policy_c2_mean=w['MILP'].mean(),policy_p4_mean=w['P4L'].mean(),unit='USD/day C1_cost_deducted'))
 x=(w['MILP']-w['P4']).dropna(); m,lo,hi,win,n=interval(x)
 rows.append(dict(study='exp6_pohang_S0',period=f'{int(load)}_packs/day',comparison='C2_MILP_minus_P4_no_lambda',n=n,mean_delta=m,ci95_low=lo,ci95_high=hi,wins=win,
                  policy_c2_mean=w['MILP'].mean(),policy_p4_mean=w['P4'].mean(),unit='USD/day C1_cost_deducted'))
# Add G5 result as a small center context comparison.
g=pd.read_csv(ROOT/'reports'/'g5_milp_vs_p4.csv'); w=g.pivot(index='seed',columns='policy',values='net_per_pack'); x=w.MILP-w.P4
m,lo,hi,win,n=interval(x)
rows.append(dict(study='g5_small_center_S0',period='50_packs_7days',comparison='C2_MILP_minus_P4',n=n,mean_delta=m,ci95_low=lo,ci95_high=hi,wins=win,
                 policy_c2_mean=w.MILP.mean(),policy_p4_mean=w.P4.mean(),unit='USD/pack'))
pd.DataFrame(rows).to_csv(OUT/'issue12_experiments.csv',index=False)
print(pd.DataFrame(rows).to_string(index=False))


