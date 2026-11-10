"""Experiment 1-b: how many batteries per type are enough? (supports decision #31, answers 'is the data too small?')

For each field-retired dataset: hold out 20% of batteries as a fixed test set; train on n = 10..60 batteries
(10 random subsets each), one random-SOC measurement per test battery; report MAE and 90% coverage.
Run: uv run python scripts/exp1_learning_curve.py
"""
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from sklearn.model_selection import GroupShuffleSplit

from battery_triage import viz
from battery_triage.m2_soh_interval.model import fit_predict_fold, pick_measurement

d = pd.read_parquet("data/derived/features.parquet")
FIELD5 = ["LMO_10Ah", "NMC_21Ah", "LFP_35Ah", "LMO_25Ah", "LMO_26Ah"]
NS = [10, 20, 30, 40, 60]
rows = []
for ds in FIELD5:
    g = d[d.dataset == ds]
    tr_idx, te_idx = next(GroupShuffleSplit(1, test_size=0.2, random_state=0).split(g, groups=g.group_id))
    pool, test = g.iloc[tr_idx], g.iloc[te_idx]
    groups = pool.group_id.unique()
    for n in NS:
        if n > len(groups):
            continue
        for rep in range(10):
            rng = np.random.default_rng(rep)
            pick = rng.choice(groups, n, replace=False)
            p = fit_predict_fold(pool[pool.group_id.isin(pick)], test, seed=rep)
            sel = pick_measurement(p, "random_one", seed=rep)
            rows.append(dict(dataset=ds, n=n, rep=rep, mae=float((sel.pred_lgb - sel.SOH).abs().mean()),
                             coverage=float(((sel.SOH >= sel.q05) & (sel.SOH <= sel.q95)).mean()),
                             width=float((sel.q95 - sel.q05).mean())))
r = pd.DataFrame(rows)
r.to_csv("reports/exp1_learning_curve.csv", index=False)
s = r.groupby(["dataset", "n"]).agg(mae=("mae", "mean"), cov=("coverage", "mean"), width=("width", "mean")).reset_index()
print(s.round(3).to_string(index=False))

# relative MAE vs the largest n available per dataset
s["mae_rel"] = s.groupby("dataset").mae.transform(lambda x: x / x.iloc[-1])
viz.setup()
fig, axes = plt.subplots(1, 2, figsize=(9.6, 3.9))
cols = dict(zip(FIELD5, [viz.CATEGORICAL[i] for i in (0, 2, 6, 3, 4)]))
for ds in FIELD5:
    c = s[s.dataset == ds]
    axes[0].plot(c.n, c.mae, marker="o", color=cols[ds], lw=2, label=ds.replace("_", " "))
    axes[1].plot(c.n, c["cov"], marker="o", color=cols[ds], lw=2)
axes[0].set_xlabel("학습에 쓴 배터리 수"); axes[0].set_ylabel("평균 절대 오차 (SOH)")
axes[1].axhline(0.90, color=viz.TEXT_SECONDARY, ls="--", lw=1); axes[1].set_ylim(0.5, 1.02)
axes[1].set_xlabel("학습에 쓴 배터리 수"); axes[1].set_ylabel("90% 범위 적중률")
for ax in axes:
    ax.axvline(40, color=viz.GRADE_COLORS["RC"], ls=":", lw=1.2)
axes[0].legend(fontsize=8.5, loc="upper right")
m40 = s[s.n == 40].mae.mean(); m10 = s[s.n == 10].mae.mean()
viz.titled(axes[0], f"차종마다 배터리 40개면 오차가 대부분 줄어든다",
           f"5종 평균 오차: 10개 {m10:.3f} → 40개 {m40:.3f}. 학습 배터리가 적으면 적중률도 무너진다(10개일 때 최저 "
           f"{s[s.n == 10]['cov'].min():.2f}). 점선 = 새 차종 기준 40개 (결정 #31)")
viz.source_note(fig, "R-107 · 각 점 = 무작위 학습 묶음 10개 평균, 시험 배터리 고정 20%")
viz.save(fig, "fig5-04_learning_curve")
