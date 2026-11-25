"""Correct an audit-only double subtraction without rerunning the simulations."""
from pathlib import Path

import pandas as pd

from issue11_storage_economics import OUT, _summarize


def main():
    raw = OUT / "storage_economic_replications.csv"
    archive = OUT / "storage_economic_replications_preaccounting_v1.csv"
    if not raw.exists():
        raise FileNotFoundError(raw)
    if not archive.exists():
        raw.replace(archive)
    df = pd.read_csv(archive)
    days = (pd.Timestamp("2034-01-01") - pd.Timestamp("2027-01-01")).days
    # The original refused-tuple field is v_best - c_out. The initial audit
    # mistakenly subtracted c_out twice; restore that booked amount here.
    df["m9_net_rebuilt_per_day"] += df["external_test_cost"] / days
    df["m9_net_reconciliation_error"] = df["m9_net_rebuilt_per_day"] - df["m9_net_reported_per_day"]
    df["net_ex_terminal_after_equip"] = df["m9_net_rebuilt_per_day"] - df["equipment_cost_per_day"]
    df["net_including_terminal_after_equip"] = (
        df["m9_net_rebuilt_per_day"] + df["terminal_value"] / days - df["equipment_cost_per_day"])
    max_error = float(df.m9_net_reconciliation_error.abs().max())
    if max_error > 1e-6:
        raise AssertionError(f"Corrected accounting still fails to reconcile: {max_error}")
    center = pd.read_csv(OUT / "storage_economic_centers.csv")
    summary, paired = _summarize(df)
    df.to_csv(raw, index=False)
    summary.to_csv(OUT / "storage_routing_comparison.csv", index=False)
    summary.to_csv(OUT / "routing_economic_decomposition.csv", index=False)
    paired.to_csv(OUT / "storage_routing_paired.csv", index=False)
    print(f"Reconciled {len(df)} runs; max abs error={max_error:.3g}; center rows preserved={len(center)}")


if __name__ == "__main__":
    main()
