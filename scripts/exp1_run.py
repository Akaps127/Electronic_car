"""Experiment 1: SOH interval prediction - in-dataset CV, SOC modes, external validation.

Run: uv run python scripts/exp1_run.py
Out: data/derived/m2_oof_predictions.parquet, reports/runs/<stamp>_exp1/ (config, metrics), reports/exp1_metrics.csv
"""
import datetime as dt
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from battery_triage.m2_soh_interval.model import (crossval_dataset, fit_predict_fold, pick_measurement,
                                                  summarize, clopper_pearson)

cfg = yaml.safe_load(open("configs/base.yaml", encoding="utf-8"))
SEED = cfg["seed"]
d = pd.read_parquet("data/derived/features.parquet")
FIELD5 = ["LMO_10Ah", "NMC_21Ah", "LFP_35Ah", "LMO_25Ah", "LMO_26Ah"]

# ---- 1) within-dataset nested CV -> out-of-fold predictions (all SOC rows)
oof = pd.concat([crossval_dataset(g, n_splits=cfg["m2"]["cv_folds"], seed=SEED) for _, g in d.groupby("dataset")],
                ignore_index=True)
oof.to_parquet("data/derived/m2_oof_predictions.parquet", index=False)

rows = []
for mode in ["random_one", "fixed_50", "low_soc"]:
    sel = pick_measurement(oof, mode, seed=SEED)
    for ds, g in sel.groupby("dataset"):
        rows.append(dict(eval="in_dataset_cv", mode=mode, dataset=ds, **summarize(g)))
    pooled = sel[sel.dataset.isin(FIELD5)]
    rows.append(dict(eval="in_dataset_cv", mode=mode, dataset="FIELD5_POOLED", **summarize(pooled)))

# ---- 2) external: Batch 1 -> Batch 2 (authors' validation batch), and leave-one-dataset-out
def external(train_sets, test_sets, tag):
    tr = d[d.dataset.isin(train_sets)]
    te = d[d.dataset.isin(test_sets)]
    p = fit_predict_fold(tr, te, seed=SEED)
    sel = pick_measurement(p, "random_one", seed=SEED)
    for ds, g in sel.groupby("dataset"):
        rows.append(dict(eval=tag, mode="random_one", dataset=ds, **summarize(g)))

b1 = [x for x in d.dataset.unique() if d.loc[d.dataset == x, "batch"].iloc[0] == 1]
external(b1, ["LMO_25Ah", "LMO_26Ah"], "batch1_to_batch2")
for ds in sorted(d.dataset.unique()):
    external([x for x in d.dataset.unique() if x != ds], [ds], "leave_one_dataset_out")

m = pd.DataFrame(rows)
m.to_csv("reports/exp1_metrics.csv", index=False)

# ---- run folder (reproducibility: config + code fingerprint, CLAUDE.md rule 6)
stamp = dt.datetime.now().strftime("%Y%m%d_%H%M")
run = Path(f"reports/runs/{stamp}_exp1"); run.mkdir(parents=True, exist_ok=True)
code = b"".join(Path(p).read_bytes() for p in sorted(["src/battery_triage/m2_soh_interval/model.py", __file__]))
json.dump({"seed": SEED, "config": cfg, "code_sha256": hashlib.sha256(code).hexdigest(),
           "command": "uv run python scripts/exp1_run.py"}, open(run / "run.json", "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
m.to_csv(run / "metrics.csv", index=False)
pd.set_option("display.width", 250)
cols = ["eval", "mode", "dataset", "n_batteries", "mae_mean", "mae_ridge", "mae_lgb", "mae_q50", "coverage",
        "coverage_lo", "coverage_hi", "width", "straddle_0.85", "straddle_0.85_lo", "straddle_0.60", "flip_0.85"]
print(m[cols].round(3).to_string(index=False))
print("run folder:", run)
