"""Read-only consistency check for existing research-review evidence.

This does not rerun models or simulations and writes only the new CSV beside this script.
Run from any working directory with: uv run python reports/research_reliability/validate_existing_evidence.py
"""
from __future__ import annotations

import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
AUDIT = ROOT.parent / "audit-worktrees" / "research-review-phase-a" / "reports" / "diagnostics"
OUT = Path(__file__).with_name("existing_evidence_mincheck.csv")


def rows(path: Path):
    with path.open(newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def one(path: Path, **criteria):
    matches = [r for r in rows(path) if all(r[k] == str(v) for k, v in criteria.items())]
    if len(matches) != 1:
        raise ValueError(f"Expected one row in {path.name} for {criteria}, got {len(matches)}")
    return matches[0]


def record(name: str, value: str, expected: str, check: bool, source: str):
    return {"check": name, "observed": value, "expected_reference": expected,
            "status": "PASS" if check else "FAIL", "source": source}


checks = []
source = "diagnostics/ai_boundary_metrics.csv"
r = one(AUDIT / "ai_boundary_metrics.csv", evaluation="within_dataset_groupkfold", dataset="FIELD5_POOLED", slice="all")
checks.append(record("AI_FIELD5_internal_mae", f"{float(r['mae_q50']):.6f}", "0.0208", abs(float(r["mae_q50"]) - 0.0208) < 0.0001, source))
checks.append(record("AI_FIELD5_internal_coverage", f"{float(r['coverage90']):.6f}", "0.919 (~91.9%)", abs(float(r["coverage90"]) - 0.919) < 0.002, source))
r = one(AUDIT / "ai_boundary_metrics.csv", evaluation="leave_one_dataset_out", dataset="FIELD5_POOLED", slice="all")
checks.append(record("AI_LODO_mae", f"{float(r['mae_q50']):.6f}", "0.0920", abs(float(r["mae_q50"]) - 0.0920) < 0.001, source))
checks.append(record("AI_LODO_coverage", f"{float(r['coverage90']):.6f}", "0.496 (~49.6%)", abs(float(r["coverage90"]) - 0.496) < 0.003, source))

source = "diagnostics/g6_storage_validation_summary.csv"
r = one(AUDIT / "g6_storage_validation_summary.csv", k_other=0, p_fail_v=0.05)
covered = r["prediction_interval_covers_observed"].lower() == "true"
checks.append(record("G6_pfail_5_observation_covered", r["prediction_interval_covers_observed"], "False; G6 miss remains", not covered and float(r["observed_1478"]) == 1478, source))
r = one(AUDIT / "g6_storage_validation_summary.csv", k_other=0, p_fail_v=0.1)
checks.append(record("G6_pfail_10_sensitivity", r["prediction_interval_covers_observed"], "True only as sensitivity", r["prediction_interval_covers_observed"].lower() == "true", source))

source = "diagnostics/p4_error_stress_summary.csv"
r = one(AUDIT / "p4_error_stress_summary.csv", pool="miscal_5", policy="P4")
checks.append(record("P4_virtual_miscal5_overgrade", f"{float(r['overgrade_rate']):.6f}", "0.1319 (~13.2%), virtual stress", abs(float(r["overgrade_rate"]) - 0.131945) < 0.001, source))

source = "diagnostics/p4_cost_lambda_paired.csv"
r = one(AUDIT / "p4_cost_lambda_paired.csv", scenario="lambda_zero", metric="net_per_day")
checks.append(record("P4_lambda0_paired_delta", f"{float(r['difference_vs_baseline']):.2f}", "-26166 USD/day", abs(float(r["difference_vs_baseline"]) + 26166) < 1, source))

source = "diagnostics/r2_routing_sensitivity.csv"
r = one(AUDIT / "r2_routing_sensitivity.csv", scenario="base", metric="net_per_day")
checks.append(record("R2_minus_R1_paired_delta", f"{float(r['R2_minus_R1']):.2f}", "+6811 USD/day", abs(float(r["R2_minus_R1"]) - 6811) < 1, source))

model = (ROOT / "src/battery_triage/m2_soh_interval/model.py").read_text(encoding="utf-8")
tune = model.index("params = _select_params(X, y, g, seed)")
cal_split = model.index("GroupShuffleSplit(1, test_size=0.25", tune)
checks.append(record("M2_calibration_selection_order", f"tuning at {tune}; calibration split at {cal_split}", "tuning before calibration split; independence issue confirmed", tune < cal_split, "src/battery_triage/m2_soh_interval/model.py"))

net = (ROOT / "src/battery_triage/m9_twin/network_twin.py").read_text(encoding="utf-8")
checks.append(record("Network_storage_default", "storage: dict | None = None" if "storage: dict | None = None" in net else "default not matched", "unlimited when exp7 does not pass storage", "storage: dict | None = None" in net, "src/battery_triage/m9_twin/network_twin.py"))

with OUT.open("w", newline="", encoding="utf-8-sig") as f:
    writer = csv.DictWriter(f, fieldnames=["check", "observed", "expected_reference", "status", "source"])
    writer.writeheader()
    writer.writerows(checks)

failed = [r for r in checks if r["status"] != "PASS"]
print(f"Wrote {OUT}")
print(f"Checks: {len(checks) - len(failed)}/{len(checks)} passed")
for r in failed:
    print(f"FAIL {r['check']}: observed={r['observed']} expected={r['expected_reference']}")
raise SystemExit(1 if failed else 0)

