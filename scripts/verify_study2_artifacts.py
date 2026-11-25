"""Validate Study 2 summaries against preserved M9 runs and manifests."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports/study2_ai_reliability_policy_selection"
PHASE4 = ROOT / "reports/research_reliability/phase4_p4_impact"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    checks: list[dict[str, str]] = []

    def check(name: str, ok: bool, evidence: str) -> None:
        checks.append({"check": name, "status": "PASS" if ok else "FAIL", "evidence": evidence})

    table = pd.read_csv(OUT / "policy_comparison_by_condition.csv")
    paired = pd.read_csv(PHASE4 / "p4_paired_policy_differences.csv")
    raw = pd.read_csv(PHASE4 / "p4_paired_comparison.csv")
    summary = pd.read_csv(PHASE4 / "p4_impact_summary.csv")
    check("17_feasible_conditions", len(table) == 17, f"rows={len(table)}")
    check("economic_A_B_classification", (table.economic_choice_A_or_B.eq("B_recalibrate_economically").sum() == 5
                                            and table.economic_choice_A_or_B.eq("A_keep_economically").sum() == 12
                                            and table.economic_choice_A_or_B.eq("unresolved").sum() == 0),
          f"B={int(table.economic_choice_A_or_B.eq('B_recalibrate_economically').sum())}; A={int(table.economic_choice_A_or_B.eq('A_keep_economically').sum())}; unresolved={int(table.economic_choice_A_or_B.eq('unresolved').sum())}")
    check("B_P4_beats_P0_all_conditions", len(paired[paired.comparison.eq("target_P4_minus_P0")]) == 17
          and paired.loc[paired.comparison.eq("target_P4_minus_P0"), "ci95_lo"].gt(0).all(),
          f"positive paired CI lower bounds={int(paired.loc[paired.comparison.eq('target_P4_minus_P0'),'ci95_lo'].gt(0).sum())}/17")
    sims = raw.groupby(["dataset", "calibration_n", "method", "policy"]).sim_rep.nunique()
    check("30_common_random_M9_reps", len(sims) == 102 and sims.eq(30).all(),
          f"method-policy-condition groups={len(sims)}; all_n30={bool(sims.eq(30).all())}")
    check("A_B_point_error_unchanged", table.A_q50_mae_mean.round(12).eq(table.B_q50_mae_mean.round(12)).all(),
          f"max absolute q50-MAE difference={float((table.A_q50_mae_mean-table.B_q50_mae_mean).abs().max()):.3g}")

    long_reps = pd.read_csv(OUT / "final_longterm_replicates.csv")
    long_year = pd.read_csv(OUT / "final_longterm_yearly.csv")
    long_diff = pd.read_csv(OUT / "final_longterm_paired_differences.csv")
    check("longterm_replication_counts", len(long_reps) == 240 and long_reps.groupby(
        ["dataset", "method", "policy"]).rep.nunique().eq(30).all(),
          f"rows={len(long_reps)}; reps_per_group={sorted(long_reps.groupby(['dataset','method','policy']).rep.nunique().unique().tolist())}")
    check("longterm_year_coverage", len(long_year) == 1680 and set(long_year.year.unique()) == set(range(2027, 2034)),
          f"rows={len(long_year)}; years={sorted(long_year.year.unique().tolist())}")
    check("longterm_policy_CIs", len(long_diff) == 8 and long_diff.n_reps.eq(30).all()
          and long_diff[long_diff.comparison.isin(["P4_minus_P0_A", "P4_minus_P0_B"])].ci95_lo.gt(0).all(),
          f"paired comparisons={len(long_diff)}; all A/B P4-P0 lower bounds positive")
    one_year = paired[paired.comparison.eq("target_minus_lodo")].set_index(["dataset", "calibration_n"])
    long_p4 = long_diff[long_diff.comparison.eq("B_minus_A_P4")].set_index(["dataset", "calibration_n"])
    consistent = all((one_year.loc[k, "difference_usd_day"] > 0) == (r.difference_usd_day > 0)
                     for k, r in long_p4.iterrows())
    check("one_year_seven_year_direction_match", consistent,
          "LMO_10Ah n20 stays B<A; LMO_26Ah n10 stays B>A")

    manifest = json.loads((OUT / "final_longterm_manifest.json").read_text(encoding="utf-8"))
    hash_ok = all(sha256(ROOT / rel) == expected for rel, expected in manifest["source_sha256"].items())
    check("longterm_input_sha256", hash_ok, f"verified={len(manifest['source_sha256'])} source files")
    check("presentation_artifacts", all((OUT / name).exists() for name in [
        "policy_selection_map.png", "policy_selection_map.pdf", "policy_selection_map.svg",
        "policy_comparison_by_condition.csv"]), "PNG/PDF/SVG and condition CSV present")

    result = pd.DataFrame(checks)
    result.to_csv(OUT / "study2_validation_checks.csv", index=False, encoding="utf-8-sig")
    lines = ["# Study 2 verification", "", "Command: `uv run python scripts/verify_study2_artifacts.py`", "",
             "| Check | Status | Evidence |", "|---|---|---|"]
    lines += [f"| {r['check']} | {r['status']} | {r['evidence']} |" for r in checks]
    (OUT / "study2_validation_checks.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(result.to_string(index=False))
    if not result.status.eq("PASS").all():
        raise SystemExit(1)


if __name__ == "__main__":
    main()
