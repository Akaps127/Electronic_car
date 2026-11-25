from __future__ import annotations
import multiprocessing as mp
import sys, time
from pathlib import Path
import pandas as pd
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import accounting_reconcile_phase2_issue10 as source

def main():
    jobs=[('S1','R2',rep) for rep in range(source.REPS)]
    rows=[]; started=time.time()
    with mp.Pool(6) as pool:
        for n,res in enumerate(pool.imap_unordered(source.run_one,jobs),1):
            rows.append(res[0])
            if n%5==0 or n==len(jobs): print(f'S1 R2 components: {n}/30 in {time.time()-started:.1f}s',flush=True)
    df=pd.DataFrame(rows).sort_values('rep')
    dst=source.OUT/'issue10_s1_r2_component_replay.csv'
    df.to_csv(dst,index=False)
    print(f'written {dst}; max rebuild residual={df.accounting_rebuild_residual_per_day.abs().max():.3g}',flush=True)

if __name__=='__main__':
    mp.freeze_support(); main()
