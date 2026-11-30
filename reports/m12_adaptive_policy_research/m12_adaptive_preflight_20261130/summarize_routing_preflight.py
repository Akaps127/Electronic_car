"""Rebuild the M12 adaptive routing preflight summaries from paired raw rows."""
from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import t

ROOT = Path(__file__).resolve().parents[3]
RUN = Path(__file__).resolve().parent
RAW = RUN / "raw"
CELLS = {
    "A_capacity_0.75_share_0.50": RAW / "routing_A_B_2033" / "factorial_reps.csv",
    "B_capacity_3_share_0.40": RAW / "routing_A_B_2033" / "factorial_reps.csv",
    "transition_capacity_1_share_0.495": RAW / "routing_boundary_2033" / "factorial_reps.csv",
}
CONTRASTS = (
    ("pure_skip_full", "R0P_ON", "R0_OFF"),
    ("legacy_fallback_increment", "R0_ON", "R0P_ON"),
    ("R2_ON_vs_assignment_preserving_R0_ON", "R2_ON", "R0P_ON"),
)
METRICS = (
    "net_terminal_after_equip", "net_per_day", "refused", "outsourced_rate",
    "days_to_label", "unlabelled_end", "storage_end", "max_center_occupancy",
    "label_value_per_day", "outsource_margin_per_day", "inspection_cost_per_day",
    "holding_cost_per_day", "transport_cost_per_day", "terminal_value_per_day",
    "assignment_changes",
)


def ci(values: np.ndarray) -> tuple[float, float, float]:
    x = np.asarray(values, dtype=float)
    mean = float(x.mean())
    margin = float(t.ppf(0.975, len(x) - 1) * x.std(ddof=1) / np.sqrt(len(x))) if len(x) > 1 else 0.0
    return mean, mean - margin, mean + margin


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_cell(name: str, path: Path) -> pd.DataFrame:
    df = pd.read_csv(path)
    if name.startswith("A_"):
        df = df[(df.capacity == 0.75) & (df.share == 0.5)]
    elif name.startswith("B_"):
        df = df[(df.capacity == 3.0) & (df.share == 0.4)]
    else:
        df = df[(df.capacity == 1.0) & (df.share == 0.495)]
    return df.copy()


def main() -> None:
    absolute_rows: list[dict] = []
    effect_rows: list[dict] = []
    audit_rows: list[dict] = []
    decision_rows: list[dict] = []
    evaluated: dict[str, pd.DataFrame] = {}

    for name, path in CELLS.items():
        df = load_cell(name, path)
        evaluated[name] = df
        expected_arms = {"R0_OFF", "R0_ON", "R0P_ON", "R2_OFF", "R2_ON"}
        if set(df.arm) != expected_arms:
            raise ValueError(f"{name}: expected five routing arms, got {sorted(set(df.arm))}")
        for rep, pair in df.groupby("rep"):
            if pair.draw_hash.nunique() != 1 or pair.draw_count.nunique() != 1 or pair.arrivals.nunique() != 1:
                raise ValueError(f"{name} replication {rep}: common-random-number pairing failed")
        n = int(df.rep.nunique())
        max_residual = float(df.accounting_residual_per_day.abs().max())
        audit_rows.append({
            "scenario": name, "n_pairs": n, "arms": len(expected_arms),
            "draw_hash_groups_with_mismatch": int((df.groupby("rep").draw_hash.nunique() != 1).sum()),
            "arrival_groups_with_mismatch": int((df.groupby("rep").arrivals.nunique() != 1).sum()),
            "draw_count_groups_with_mismatch": int((df.groupby("rep").draw_count.nunique() != 1).sum()),
            "max_abs_accounting_residual_usd_per_day": max_residual,
        })
        for arm, group in df.groupby("arm"):
            for metric in METRICS:
                mean, low, high = ci(group[metric].to_numpy())
                absolute_rows.append({"scenario": name, "arm": arm, "metric": metric,
                                      "n": len(group), "mean": mean, "ci_low": low,
                                      "ci_high": high, "wins_vs_zero": int((group[metric] > 0).sum())})
        pivot = df.pivot(index="rep", columns="arm")
        for contrast, better, baseline in CONTRASTS:
            if better not in pivot.columns.get_level_values(1) or baseline not in pivot.columns.get_level_values(1):
                continue
            for metric in METRICS:
                delta = (pivot[metric][better] - pivot[metric][baseline]).to_numpy()
                mean, low, high = ci(delta)
                effect_rows.append({"scenario": name, "contrast": contrast,
                                    "better_arm": better, "baseline_arm": baseline,
                                    "metric": metric, "n": len(delta), "mean_delta": mean,
                                    "ci_low": low, "ci_high": high,
                                    "wins": int((delta > 0).sum()),
                                    "win_rate": float((delta > 0).mean())})
        r2_minus_preserve = (pivot["net_terminal_after_equip"]["R2_ON"]
                             - pivot["net_terminal_after_equip"]["R0P_ON"])
        mean, low, high = ci(r2_minus_preserve.to_numpy())
        decision_rows.append({
            "scenario": name,
            "observed_context": ("storage 0.75x, regional share 0.50" if name.startswith("A_") else
                                 "storage 3.0x, regional share 0.40" if name.startswith("B_") else
                                 "storage 1.0x, regional share 0.495; prior transition-boundary candidate"),
            "fixed_candidate_selected_on_preflight": "R2_ON" if low > 0 else "undetermined",
            "R2_ON_minus_R0P_ON_usd_per_day": mean,
            "ci_low": low, "ci_high": high, "n": len(r2_minus_preserve),
            "wins": int((r2_minus_preserve > 0).sum()),
            "adaptive_policy_executed": False,
        })

    pd.DataFrame(absolute_rows).to_csv(RUN / "arm_absolute_summary.csv", index=False)
    effects = pd.DataFrame(effect_rows)
    effects.to_csv(RUN / "paired_policy_contrasts.csv", index=False)
    pd.DataFrame(audit_rows).to_csv(RUN / "pairing_accounting_audit.csv", index=False)
    pd.DataFrame(decision_rows).to_csv(RUN / "policy_transition_records.csv", index=False)

    fig, ax = plt.subplots(figsize=(8.5, 4.8), constrained_layout=True)
    labels, means, lows, highs = [], [], [], []
    for row in decision_rows:
        labels.append(row["scenario"].split("_")[0])
        means.append(row["R2_ON_minus_R0P_ON_usd_per_day"])
        lows.append(means[-1] - row["ci_low"])
        highs.append(row["ci_high"] - means[-1])
    positions = np.arange(len(labels))
    ax.bar(positions, means, color=["#1f6b7a", "#1f6b7a", "#a98c37"])
    ax.errorbar(positions, means, yerr=[lows, highs], fmt="none", ecolor="#222222", capsize=5)
    ax.axhline(0, color="#555555", linewidth=1)
    ax.set_xticks(positions, labels)
    ax.set_ylabel("R2_ON − R0P_ON (USD/day; terminal included)")
    ax.set_title("Fixed R2 advantage over assignment-preserving R0")
    fig.savefig(RUN / "fixed_routing_contrast.png", dpi=180)
    plt.close(fig)

    inputs = [path for path in CELLS.values()]
    manifests = [RAW / "routing_A_B_2033" / "run_manifest.json",
                 RAW / "routing_boundary_2033" / "run_manifest.json"]
    manifest = {
        "run_id": "m12_adaptive_preflight_20261130",
        "created_at_utc": datetime.now(UTC).isoformat(),
        "branch_head_at_A_B_run": json.loads(manifests[0].read_text(encoding="utf-8"))["commit"],
        "branch_head_at_boundary_pilot": json.loads(manifests[1].read_text(encoding="utf-8"))["commit"],
        "scenarios": {name: {"n_pairs": int(frame.rep.nunique()),
                              "arms": sorted(frame.arm.unique().tolist())}
                      for name, frame in evaluated.items()},
        "inspection_contract": {"pack_F_hours": 8, "module_M_hours": 8,
                                 "inspection_duration_is_policy_variable": False},
        "decision": "No dynamic selector or seven-year adaptive run; gate is evaluated against R2_ON.",
        "analysis_script_sha256": sha(Path(__file__).resolve()),
        "input_sha256": {path.relative_to(ROOT).as_posix(): sha(path) for path in set(inputs + manifests)},
        "source_manifests": [path.relative_to(ROOT).as_posix() for path in manifests],
        "accounting": "M9 NetTwin summary; terminal inventory included in net_terminal_after_equip; lambda is a decision shadow value, not cash cost.",
        "pairing": "Within each replication, arms share arrival counts and per-pack draw hash; service/failure paths remain endogenous.",
    }
    (RUN / "analysis_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
