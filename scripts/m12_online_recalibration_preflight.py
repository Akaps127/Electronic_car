from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports/m12_adaptive_policy_research/online_recalibration_active_voi"
OUT.mkdir(parents=True, exist_ok=True)
DATA = ROOT / "data/derived/features.parquet"
HIST = ROOT / "reports/research_reliability/phase1_closeout/recalibration_comparison.csv"
CODE_INPUTS = [
    ROOT / "src/battery_triage/m12_ops/online_recalibration.py",
    ROOT / "src/battery_triage/m2_soh_interval/model.py",
    ROOT / "src/battery_triage/m9_twin/network_twin.py",
    ROOT / "src/battery_triage/m12_ops/ops_twin.py",
]

def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

features = pd.read_parquet(DATA)
historical = pd.read_csv(HIST)
assignments = []
inventory = []
for idx, domain in enumerate(("LMO_10Ah", "LMO_26Ah", "LFP_35Ah")):
    frame = features.loc[features.dataset.eq(domain)].copy()
    one = historical.loc[(historical.target_dataset == domain)
                         & (historical.method == "independent_group")
                         & (historical.n_cal == 0)].sort_values(["replicate", "group_id"])
    one = one.drop_duplicates("group_id")[["group_id", "SOC"]].copy()
    one["group_id"] = one.group_id.astype(str)
    if one.group_id.nunique() != frame.group_id.nunique():
        raise RuntimeError(f"held-out prediction groups do not cover physical group inventory for {domain}")
    one["band"] = one.SOC.le(20).map({True: "soc<=20", False: "soc>20"})
    target_n = ({"initial_calibration": 20, "online_acquisition_pool": 10, "final_evaluation": 10}
                if domain == "LFP_35Ah" else
                {"initial_calibration": 20, "online_acquisition_pool": 20, "final_evaluation": 24})
    order_roles = ["initial_calibration", "online_acquisition_pool", "final_evaluation"]
    rng = __import__("numpy").random.default_rng(4100 + idx)
    for band in ("soc<=20", "soc>20"):
        ids = one.loc[one.band.eq(band), "group_id"].to_numpy().copy()
        ids = ids[rng.permutation(len(ids))]
        cursor = 0
        for role in order_roles:
            take = target_n[role] // 2
            selected = ids[cursor:cursor + take]
            cursor += len(selected)
            assignments += [{"domain": domain, "physical_group_id": gid, "soc_band": band,
                             "planned_role": role, "executed": False} for gid in selected]
        assignments += [{"domain": domain, "physical_group_id": gid, "soc_band": band,
                         "planned_role": "voi_development", "executed": False} for gid in ids[cursor:]]
    roles = pd.DataFrame([r for r in assignments if r["domain"] == domain])
    h = historical.loc[(historical.target_dataset == domain) &
                       (historical.method == "independent_group") &
                       (historical.n_cal == 0)]
    inventory.append({
        "domain": domain,
        "unique_physical_groups_features": int(one.group_id.nunique()),
        "soc_low_groups_sampled_seed42": int(one.band.eq("soc<=20").sum()),
        "soc_high_groups_sampled_seed42": int(one.band.eq("soc>20").sum()),
        "historical_heldout_groups_per_replicate": int(h.groupby("replicate").group_id.nunique().median()),
        "historical_replicates": int(h.replicate.nunique()),
        "planned_role_counts": json.dumps(roles.planned_role.value_counts().to_dict(), sort_keys=True),
        "role_overlap": int(roles.physical_group_id.duplicated().sum()),
        "status": "allocation feasibility only; no online or operational replay",
    })

pd.DataFrame(assignments).sort_values(["domain", "planned_role", "physical_group_id"]).to_csv(OUT / "planned_group_roles.csv", index=False)
pd.DataFrame(inventory).to_csv(OUT / "data_inventory.csv", index=False)
(OUT / "experiment_config.json").write_text(json.dumps({
    "study": "M12 online recalibration and future information value",
    "scope": "diagnostic pilot only; no policy simulation",
    "policy_hours": {"F": 8, "M": 8},
    "domains": ["LMO_10Ah", "LMO_26Ah"],
    "planned_role_split_per_domain": {"initial_calibration": 20, "voi_development": "remainder", "online_acquisition_pool": 20, "final_evaluation": 24},
    "role_split_status": "illustrative, disjoint physical group allocation; not consumed by an experiment",
    "stop_reason": ["no timestamped P4 inspection decisions/completions", "PulseBat labels are cell/group tests, not EV pack SOH", "no M12 event-linked calibration integration", "no validated economic future-value development target"],
    "compared_policies": ["P4-Legacy", "P4-Recal", "P4-Passive", "P4-Random", "P4-Active"],
    "all_policy_runs_executed": False,
}, ensure_ascii=False, indent=2), encoding="utf-8")
head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
branch = subprocess.check_output(["git", "branch", "--show-current"], cwd=ROOT, text=True).strip()
(OUT / "run_manifest.json").write_text(json.dumps({
    "kind": "preflight feasibility audit; not a simulation run",
    "branch": branch, "head_before_changes": head,
    "command": ".venv\\Scripts\\python.exe scripts/m12_online_recalibration_preflight.py",
    "inputs": {str(p.relative_to(ROOT)): sha(p) for p in (DATA, HIST)},
    "code_hashes": {str(p.relative_to(ROOT)): sha(p) for p in CODE_INPUTS if p.exists()},
    "outputs": ["data_inventory.csv", "planned_group_roles.csv", "policy_run_matrix.csv"],
    "official_results_modified": False,
}, ensure_ascii=False, indent=2), encoding="utf-8")
policies = ["P4-Legacy", "P4-Recal", "P4-Passive", "P4-Random", "P4-Active"]
pd.DataFrame([{"policy": p, "status": "not run", "reason": "operational data/integration gate not met"} for p in policies]).to_csv(OUT / "policy_run_matrix.csv", index=False)
for name, cols in {
    "inspection_decision_log.csv": ["policy", "domain", "physical_group_id", "decision_time", "action", "selection_reason"],
    "inspection_completion_log.csv": ["policy", "domain", "physical_group_id", "completion_time", "actual_soh", "origin"],
    "qhat_update_log.csv": ["policy", "domain", "completion_time", "soc_band", "n_groups", "qhat"],
    "future_voi_log.csv": ["policy", "domain", "decision_time", "n_cal", "forecast_arrivals", "future_value", "incremental_cost", "net_value"],
}.items():
    pd.DataFrame(columns=cols).to_csv(OUT / name, index=False)
print(json.dumps({"inventory": inventory, "out": str(OUT)}, ensure_ascii=False, indent=2))
