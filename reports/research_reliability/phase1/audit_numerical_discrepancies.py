from __future__ import annotations
import csv
from pathlib import Path
import pandas as pd
from battery_triage.m2_soh_interval import model
ROOT = Path(__file__).resolve().parents[3]
AUDIT = ROOT.parent / "audit-worktrees" / "research-review-phase-a" / "reports" / "diagnostics"
OUT = Path(__file__).with_name("numerical_discrepancy_audit.csv")
pred = pd.read_parquet(ROOT / "data/derived/m2_lodo_predictions.parquet")
def select_one(frame, seed):
    # Preserve the original exp1_run.py scope: sample once from the pooled prediction table.
    return model.pick_measurement(frame, "random_one", seed=seed)
def boundary_metrics(frame):
    b=frame[frame.SOH.between(.82,.88)]
    return len(b), float(b.SOH.between(b.q05,b.q95).mean()), float(((b.q50>=.85)&(b.SOH<.85)).mean())
rows=[]
sel=select_one(pred,42); n,cov,over=boundary_metrics(sel)
rows.append({"item":"LODO boundary coverage and q50 overestimate","reported_values":"75.8% / 20.9%","recomputed_value":f"{cov:.6%} / {over:.6%}","source":"m2_lodo_predictions.parquet; model.pick_measurement(random_one, seed=42), boundary SOH [0.82,0.88]","n_batteries_or_runs":len(sel),"n_boundary":n,"groups":"physical dataset:group_id; 5 FIELD datasets pooled, battery-weighted","denominator":"coverage: covered intervals / n_boundary; overestimate: (q50>=0.85 & SOH<0.85) / n_boundary","finding":"Reported pair reproduces when the original pooled-table random_one selection is used.","action":"Retain 75.8% and 20.9%, documenting global selection scope and the boundary denominators."})
split_scope=pd.concat([g.groupby("battery_id",group_keys=False).sample(1,random_state=42) for _,g in pred.groupby("dataset",sort=False)],ignore_index=True)
sn,scov,sover=boundary_metrics(split_scope)
rows.append({"item":"LODO dataset-reset random_one sensitivity","reported_values":"72.5% / 19.8%","recomputed_value":f"{scov:.6%} / {sover:.6%}","source":"m2_lodo_predictions.parquet; random_one reseeded within each dataset (not original exp1_run scope)","n_batteries_or_runs":len(split_scope),"n_boundary":sn,"groups":"physical dataset:group_id; 5 FIELD datasets pooled, battery-weighted","denominator":"same boundary denominators as preceding row","finding":"Separately restarting the same random seed for each dataset selects different SOC rows and yields 72.5% / 19.8%.","action":"Do not mix this alternate selection scope with the original pooled-table result."})
exp=pd.read_csv(ROOT/"reports/exp4_main.csv"); p4=exp[exp.policy_label.eq("P4")]; p4x=exp[exp.policy_label.eq("P4X")]; mixed=exp[exp.policy.eq("P4")]
for label,frame in [("P4 exact policy_label",p4),("P4X three-chamber variant",p4x),("policy=P4 (P4 + P4X mixed)",mixed)]:
 rows.append({"item":"P4 undergrade rate aggregation","reported_values":"7.3% / 6.0%","recomputed_value":f"{label}: {frame.under_rate.mean():.6%}","source":"reports/exp4_main.csv","n_batteries_or_runs":len(frame),"n_boundary":"not applicable","groups":"30 paired replications per exact policy","denominator":"under_rate from twin; each run's labelled-battery denominator","finding":"Filtering policy='P4' combines policy_label P4 and P4X. Exact P4 alone rounds to 7.3%; combined rounds to 6.0%.","action":"Use P4=7.3% and identify P4X separately; preserve original CSV."})
with OUT.open("w",newline="",encoding="utf-8-sig") as f:
 w=csv.DictWriter(f,fieldnames=rows[0].keys()); w.writeheader(); w.writerows(rows)
print(f"Wrote {OUT}; pooled LODO boundary n={n}, coverage={cov:.6f}, over={over:.6f}; dataset-reset sensitivity={scov:.6f}/{sover:.6f}")
print(f"P4 n={len(p4)} under={p4.under_rate.mean():.6f}; P4X n={len(p4x)} under={p4x.under_rate.mean():.6f}; mixed={mixed.under_rate.mean():.6f}")
