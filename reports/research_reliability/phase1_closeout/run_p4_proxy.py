from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))
from battery_triage.m4_voi.voi import Economics, Posterior, _allowed, voi

pred = pd.read_csv(OUT / "recalibration_comparison.csv")
pred = pred[pred.replicate == 0].copy()
eco = Economics()
rows = []
domains = pred[["evaluation", "target_dataset"]].drop_duplicates().itertuples(index=False, name=None)
for evaluation, target in domains:
  base_rows = pred[(pred.evaluation.eq(evaluation)) & (pred.target_dataset.eq(target)) & (pred.n_cal.eq(0))]
  sizes = sorted(pred[(pred.evaluation.eq(evaluation)) & (pred.target_dataset.eq(target)) & pred.method.eq("new_target_group")].n_cal.unique())
  for ncal in [0] + sizes:
    frame = base_rows if ncal == 0 else pd.concat([base_rows, pred[(pred.evaluation.eq(evaluation)) & (pred.target_dataset.eq(target)) & (pred.n_cal.eq(ncal)) & pred.method.eq("new_target_group")]], ignore_index=True)
    methods = ["legacy_row", "independent_group"] if ncal == 0 else ["legacy_row", "independent_group", "new_target_group"]
    records = {}
    for method in methods:
        f = frame[frame.method.eq(method)].sort_values("group_key").copy()
        if f.empty:
            continue
        out = []
        for i, (_, pack) in enumerate(f.iterrows()):
            chem = "NMC" if str(target).startswith("NMC") else ("LFP" if str(target).startswith("LFP") else "LMO")
            q = pack[["q05", "q25", "q50", "q75", "q95"]].to_numpy(float)
            posterior = Posterior(q, np.random.default_rng(42000 + i), K=512)
            grade_now, _ = __import__("battery_triage.m4_voi.voi", fromlist=["decide_now"]).decide_now(eco, chem, posterior, beta=.05)
            values = voi(eco, chem, posterior, np.random.default_rng(52000 + i), n_outer=80, beta=.05)
            net_bms, net_full = values["bms"] - eco.c_bms, values["full"] - eco.c_full
            action, action_gain = max([("now", 0.0), ("bms", net_bms), ("full", net_full)], key=lambda x: x[1])
            action_route = grade_now
            if action != "now":
                # The local M4 VOI proxy chooses test type; grade before result remains current safe grade.
                action_route = grade_now
            out.append({"group_key": pack.group_key, "SOH": pack.SOH, "SOC": pack.SOC,
                        "action": action, "grade": action_route, "q50_grade": int(pack.q50 >= .85),
                        "true_grade": int(pack.SOH >= .85), "voi_bms": values["bms"], "voi_full": values["full"],
                        "net_bms": net_bms, "net_full": net_full,
                        "direct_inspection_cost": eco.c_bms if action == "bms" else (eco.c_full if action == "full" else 0),
                        "net_selected_voi": action_gain})
        records[method] = pd.DataFrame(out)
    if not records:
        continue
    base = records["legacy_row"].set_index("group_key")
    for method, f in records.items():
        f = f.set_index("group_key").loc[base.index]
        rows.append({"evaluation": evaluation, "target_dataset": target, "n_cal": ncal, "method": method,
                     "n_test": len(f), "inspection_selection_rate": float(f.action.ne("now").mean()),
                     "inspection_change_vs_A": int(f.action.ne(base.action).sum()),
                     "method_change_vs_A": int((f.action.where(f.action.ne("now"), "none") != base.action.where(base.action.ne("now"), "none")).sum()),
                     "grade_change_vs_A": int(f.grade.ne(base.grade).sum()),
                     "q50_grade_flip_rate": float(f.q50_grade.ne(f.true_grade).mean()),
                     "overgrade_rate": float((f.grade > f.true_grade).mean()),
                     "undergrade_rate": float((f.grade < f.true_grade).mean()),
                     "mean_direct_inspection_cost_usd": float(f.direct_inspection_cost.mean()),
                     "mean_one_step_net_voi_usd": float(f.net_selected_voi.mean()),
                     "calibration_precision_cost_usd": ncal * 26.1,
                     "local_proxy": "M4 one-step VOI on synthetic pack posterior; no P4 lambda/queue/operating twin replay"})

result = pd.DataFrame(rows)
result.to_csv(OUT / "p4_impact_comparison.csv", index=False)
print(f"Wrote {len(result)} local P4/M4 proxy rows", flush=True)
