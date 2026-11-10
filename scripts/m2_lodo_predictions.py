"""Leave-one-dataset-out predictions for the 5 field datasets (a 'new car model' the predictor has never seen).

Same model and settings as experiment 1 (scripts/exp1_run.py, external()); here the predictions are saved so the
digital twin can draw uncalibrated predictions for a newly introduced model (decision #31, experiment 4).
Run: uv run python scripts/m2_lodo_predictions.py  -> data/derived/m2_lodo_predictions.parquet
"""
import pandas as pd
import yaml

from battery_triage.m2_soh_interval.model import fit_predict_fold

cfg = yaml.safe_load(open("configs/base.yaml", encoding="utf-8"))
d = pd.read_parquet("data/derived/features.parquet")
FIELD5 = ["LMO_10Ah", "NMC_21Ah", "LFP_35Ah", "LMO_25Ah", "LMO_26Ah"]
out = []
for ds in FIELD5:
    tr = d[d.dataset != ds]
    te = d[d.dataset == ds]
    p = fit_predict_fold(tr, te, seed=cfg["seed"])
    out.append(p)
    print(ds, "MAE", round((p.q50 - p.SOH).abs().mean(), 4), "cover90", round(((p.q05 <= p.SOH) & (p.SOH <= p.q95)).mean(), 3))
pd.concat(out, ignore_index=True).to_parquet("data/derived/m2_lodo_predictions.parquet", index=False)
