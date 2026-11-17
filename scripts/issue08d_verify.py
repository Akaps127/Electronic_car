from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "issue08_p4_cost_lambda" / "issue08d_accounting"
sys.path.insert(0, str(ROOT / "scripts"))
import issue08d_run as runner


def main():
    runner._init_worker()
    repeated, event_rows, _ = runner._worker_run(("R2_C1lambda", "R2", True, True, 0))
    raw = pd.read_csv(OUT / "replications.csv")
    saved = raw[(raw.arm == "R2_C1lambda") & (raw.rep == 0)].iloc[0]
    compared = ["legacy_net_per_day", "corrected_net_per_day", "omitted_cost_total",
                "omitted_tier1_total", "omitted_direct_test_total", "arrivals", "refused",
                "unlabelled_end", "full_tests", "module_tests", "days_to_label",
                "terminal_value_total", "tier1_refused", "tier1_unresolved_end"]
    differences = {key: float(repeated[key] - saved[key]) for key in compared}
    if any(abs(value) > 1e-9 for value in differences.values()):
        raise AssertionError(f"same-seed rerun differs: {differences}")

    saved_events = pd.read_csv(OUT / "cost_events.csv")
    saved_events = saved_events[(saved_events.arm == "R2_C1lambda") & (saved_events.rep == 0)]
    actual = pd.DataFrame(event_rows).groupby(["year_incurred", "category"]).amount_usd.sum().sort_index()
    expected = saved_events.groupby(["year_incurred", "category"]).amount_usd.sum().sort_index()
    event_difference = (actual - expected).fillna(0.0)
    if len(event_difference) and float(np.max(np.abs(event_difference))) > 1e-9:
        raise AssertionError(f"same-seed event costs differ: {event_difference.to_dict()}")
    result = {"arm": "R2_C1lambda", "rep": 0, "seed": 71,
              "max_abs_replication_difference": max(abs(v) for v in differences.values()),
              "max_abs_event_cost_difference": float(np.max(np.abs(event_difference))) if len(event_difference) else 0.0,
              "compared_metrics": compared, "differences": differences,
              "current_source": "repository src/battery_triage/m9_twin/network_twin.py"}
    path = OUT / "reproducibility_check.json"
    path.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
