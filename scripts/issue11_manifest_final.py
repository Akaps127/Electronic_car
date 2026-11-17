"""Append the final Issue 11 artifacts to the existing run manifest."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "reports" / "issue11_r2" / "run_manifest.json"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    source_files = [
        "reports/exp8_doe_design.csv", "reports/exp8_doe.csv", "reports/exp5_centers.csv",
        "reports/exp5_plan.csv", "data/derived/twin_pools/net_base.npz",
    ]
    scripts = [
        "scripts/issue11_storage_economics.py", "scripts/issue11_storage_economics_reconcile.py",
        "scripts/issue11_storage_cost_summary.py", "scripts/issue11_center_summary.py",
        "scripts/issue11_r0_stress.py", "scripts/issue11_final_metrics.py",
        "scripts/issue11_exp8_pool_smoke.py", "scripts/issue11_exp8_lambda_corrected.py",
        "scripts/issue11_exp8_lambda_finalize.py", "scripts/issue11_manifest_final.py",
    ]
    outputs = [
        "reports/issue11_r2/issue11_final_report.md",
        "reports/issue11_r2/storage_economic_replications.csv",
        "reports/issue11_r2/storage_economic_replications_preaccounting_v1.csv",
        "reports/issue11_r2/storage_economic_centers.csv",
        "reports/issue11_r2/storage_routing_comparison.csv",
        "reports/issue11_r2/routing_economic_decomposition.csv",
        "reports/issue11_r2/storage_routing_paired.csv",
        "reports/issue11_r2/storage_cost_delta_per_day.csv",
        "reports/issue11_r2/storage_center_summary.csv",
        "reports/issue11_r2/stress_r0_replications.csv",
        "reports/issue11_r2/stress_r0_centers.csv",
        "reports/issue11_r2/stress_r0_paired.csv",
        "reports/issue11_r2/exp8_lambda_corrected_replications.csv",
        "reports/issue11_r2/exp8_lambda_corrected_comparison.csv",
        "reports/issue11_r2/exp8_lambda_corrected_summary.csv",
        "reports/issue11_r2/exp8_lambda_corrected_manifest.json",
        "reports/issue11_r2/exp8_lambda_current_prices.json",
        "reports/issue11_r2/exp8_pool_smoke/replay.csv",
        "reports/issue11_r2/exp8_pool_smoke/comparison.csv",
    ]
    for path in [*source_files, *scripts, *outputs]:
        if not (ROOT / path).exists():
            raise FileNotFoundError(path)
    hashes = data.setdefault("sha256", {})
    for rel in [*source_files, *scripts, *outputs]:
        hashes[rel] = sha(ROOT / rel)
    old_outputs = set(data.get("outputs", []))
    data["outputs"] = sorted(old_outputs | {Path(p).name for p in outputs})
    data["final_addendum"] = {
        "storage": {"policies": ["P4+R0", "P4+R1", "P4+R2"],
                    "scenarios": ["S0_unlimited", "S1_current"],
                    "paired_reps": 30, "seed": 71, "max_net_reconciliation_error_per_day": 1.2e-10},
        "r0_stress": {"year": 2033, "share_cases": ["base", "capital60", "noncapital70"],
                      "paired_reps": 30, "seed": 811},
        "exp8_lambda_correction": {"points": 200, "reps_per_point": 5, "rows": 1000,
                                   "seed": 81, "confidence_interval": "t on DOE point means, df=199",
                                   "checkpoint_files": 20},
        "source_tree_clean": False,
        "working_tree_note": "Pre-existing uncommitted repository changes were preserved; only new Issue 11 scripts/artifacts were added.",
    }
    MANIFEST.write_text(json.dumps(data, indent=2), encoding="utf-8")
    print(f"Updated manifest: {MANIFEST}")


if __name__ == "__main__":
    main()
