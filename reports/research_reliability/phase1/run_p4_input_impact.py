from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from battery_triage.m4_voi.voi import Economics, Posterior, _allowed, voi

OUT = Path(__file__).parent
METHODS = ["legacy_row", "independent_row", "independent_group"]
FIELD5 = ["LMO_10Ah", "NMC_21Ah", "LFP_35Ah", "LMO_25Ah", "LMO_26Ah"]

pred = pd.read_csv(OUT / "cqr_comparison_reps.csv")
lodo = pred[(pred.evaluation == "leave_one_dataset_out") & pred.dataset.isin(FIELD5)]
legacy = lodo[(lodo.method == "legacy_row") & lodo.SOH.between(.82, .88)]
quotas = {"LFP_35Ah": 7, "LMO_10Ah": 7, "LMO_25Ah": 7, "LMO_26Ah": 7, "NMC_21Ah": 2}
sample = pd.concat([
    legacy[legacy.dataset.eq(dataset)].sort_values(["battery_id", "group_key"])
    .drop_duplicates("battery_key").head(quota)
    for dataset, quota in quotas.items()
], ignore_index=True)
assert sample.groupby("dataset").battery_key.nunique().to_dict() == quotas
sample_keys = sample.battery_key.tolist()
paired = lodo[lodo.battery_key.isin(sample_keys)].copy()
assert paired.groupby("battery_key").method.nunique().eq(len(METHODS)).all()
assert paired.groupby(["battery_key", "method"]).size().eq(1).all()
assert paired.groupby("battery_key").SOH.nunique().eq(1).all()
assert paired.groupby("battery_key").SOC.nunique().eq(1).all()
assert paired.groupby("battery_key").group_key.nunique().eq(1).all()

eco = Economics()
rows = []
for sample_i, key in enumerate(sample_keys):
    one = paired[paired.battery_key.eq(key)]
    assert set(one.method) == set(METHODS)
    for _, pack in one.iterrows():
        chem = "NMC" if str(pack.dataset).startswith("NMC") else ("LFP" if str(pack.dataset).startswith("LFP") else "LMO")
        q = np.array([pack.q05, pack.q25, pack.q50, pack.q75, pack.q95], dtype=float)
        posterior = Posterior(q, np.random.default_rng(9300 + sample_i), K=512)
        p_rm = float(np.dot(posterior.w, (eco.grade(posterior.s) >= 2).astype(float)))
        high_allowed = bool(_allowed(eco, posterior.s, posterior.w, beta=.05)[2])
        values = voi(eco, chem, posterior, np.random.default_rng(9900 + sample_i), n_outer=80, beta=.05)
        net_bms = values["bms"] - eco.c_bms
        net_full = values["full"] - eco.c_full
        action = max([("now", 0.0), ("bms", net_bms), ("full", net_full)], key=lambda x: x[1])[0]
        rows.append({
            "dataset": pack.dataset, "battery_id": pack.battery_id, "battery_key": key,
            "group_key": pack.group_key, "SOH": pack.SOH, "SOC": pack.SOC,
            "evaluation": pack.evaluation, "fold": pack.fold, "method": pack.method,
            "q05": pack.q05, "q25": pack.q25, "q50": pack.q50, "q75": pack.q75, "q95": pack.q95,
            "synthetic_pack_P_SOH_ge_085": p_rm, "high_grade_allowed_beta005": high_allowed,
            "voi_bms_usd": values["bms"], "voi_full_usd": values["full"],
            "net_bms_after_direct_cost_usd": net_bms, "net_full_after_direct_cost_usd": net_full,
            "local_action_proxy": action, "rng_note": "common seeds across methods per sample",
            "interpretation": "M4 VOI proxy only; excludes P4 shadow prices, facility queues, and true pack/module mapping"
        })

result = pd.DataFrame(rows)
assert result.battery_key.nunique() == len(sample_keys)
assert len(result) == len(sample_keys) * len(METHODS)
result.to_csv(OUT / "p4_input_impact_reps.csv", index=False)
print(f"Wrote {len(result)} paired M4 proxy rows for {len(sample_keys)} unique boundary batteries")
