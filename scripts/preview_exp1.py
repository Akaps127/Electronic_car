# 실험1 미리보기. 실행: uv run python scripts/preview_exp1.py data/derived  (저장소 루트에서)
import pandas as pd, numpy as np, glob, lightgbm as lgb, warnings; warnings.filterwarnings('ignore')
from sklearn.model_selection import GroupKFold
rows=[]; summ=[]
for f in sorted(glob.glob('data/raw/pulsebat_processed/*_W_5000.xlsx')):
    d=pd.read_excel(f,'SOC ALL'); name=f.split('/')[-1].replace('_W_5000.xlsx','')
    d['grp']=d['ID'].astype(str).str.split('-').str[0] if name.startswith('NMC_2.1') else d['ID'].astype(str)
    U=[f'U{i}' for i in range(1,22)]
    for soc in [50]:  # 단일 SOC 시나리오(제안값): 현장 간이진단은 한 SOC에서 1회 측정
        s=d[d.SOC==soc].reset_index(drop=True); X=s[U].values; y=s.SOH.values; g=s.grp.values
        k=min(5,len(np.unique(g)))
        pred=np.zeros(len(y)); lo=np.zeros(len(y)); hi=np.zeros(len(y))
        for tr,te in GroupKFold(k).split(X,y,g):
            p=dict(n_estimators=300,learning_rate=0.05,num_leaves=8,min_child_samples=5,verbose=-1)
            m=lgb.LGBMRegressor(**p).fit(X[tr],y[tr]); pred[te]=m.predict(X[te])
            # 분할 등각: 학습셋 내부 잔차의 90% 분위(간이 버전)
            inner=np.zeros(len(tr)); 
            for a,b in GroupKFold(min(4,len(np.unique(g[tr])))).split(X[tr],y[tr],g[tr]):
                inner[b]=lgb.LGBMRegressor(**p).fit(X[tr][a],y[tr][a]).predict(X[tr][b])
            q=np.quantile(np.abs(y[tr]-inner),0.9)
            lo[te]=pred[te]-q; hi[te]=pred[te]+q
        cov=np.mean((y>=lo)&(y<=hi)); w=np.mean(hi-lo)
        c08=np.mean((lo<0.8)&(hi>0.8)); c06=np.mean((lo<0.6)&(hi>0.6))
        summ.append(dict(dataset=name,n_batteries=len(y),n_groups=len(np.unique(g)),SOC=soc,MAE=round(np.mean(np.abs(y-pred)),4),
            coverage90=round(cov,3),mean_width=round(w,4),straddle_0_8=round(c08,3),straddle_0_6=round(c06,3)))
        for i in range(len(y)): rows.append(dict(dataset=name,ID=s.ID[i],SOH=y[i],pred=pred[i],lo=lo[i],hi=hi[i]))
S=pd.DataFrame(summ); print(S.to_string(index=False))
import sys; out=sys.argv[1]; S.to_csv(out+'/exp1_preview_summary.csv',index=False); pd.DataFrame(rows).to_csv(out+'/exp1_preview_predictions.csv',index=False)
