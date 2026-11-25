from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "final_integration"
DESIGN = ROOT / "reports" / "exp8_doe_design.csv"
POINTS = ROOT / "reports" / "exp8_doe_points.csv"
OLD_RUNS = ROOT / "reports" / "exp8_doe.csv"
CENTERS = ROOT / "reports" / "exp5_centers.csv"

# Locked before phase-final simulations: exact old DOE IDs plus selection reasons.
SELECTED = [
    (5, "central DOE point nearest standardized factor centroid"),
    (37, "lower-volume/light-demand design stratum"),
    (192, "higher-volume/heavy-demand design stratum"),
    (71, "high-volume, high-failure, long-module-test congestion stress"),
    (94, "high holding and transport cost pressure"),
    (138, "high BMS availability case"),
    (186, "high C1 rack-cost and longer module-duration stress"),
    (68, "largest legacy proposal-minus-current-P0 gain; favorable prior case"),
    (198, "smallest legacy proposal-minus-current-P0 gain; least favorable prior case"),
    (143, "second-highest legacy current-P0 terminal unlabelled stock; stock-pressure stratum"),
]
ARMS = ("A_current_lambda0", "B_current_C1lambda", "C_C1_lambda0", "D_C1_C1lambda")
BMS = ("low", "mid", "high")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def configs_for_point(row: dict, center_table: pd.DataFrame, plan: pd.DataFrame) -> dict[str, dict]:
    from battery_triage.m10_network import network as net

    point = int(row["point"])
    ko = int(row["keco_other"])
    current_equipment = {2030: {c: (ko, 0, 0) for c in ("KECO_HS", "KECO_JE", "KECO_DS")}}
    c1_equipment, c1_lambda, annual_cost = {}, {}, []
    c1_case = center_table[center_table.case == "base"]
    table_ko, table_zero = net.center_table(ko), net.center_table(0)
    for year in (2030, 2031):
        year_rows = c1_case[c1_case.year == year].set_index("center")
        c1_equipment[year], c1_lambda[year] = {}, {}
        add_y = np.zeros(3)
        for cid, r in year_rows.iterrows():
            current = table_ko.loc[cid, ["F0", "R0", "B0"]].to_numpy(float)
            target = np.array([r.pack_ch, r.racks, r.workers], dtype=float)
            add = np.maximum(np.round((target - table_zero.loc[cid, ["F0", "R0", "B0"]].to_numpy(float))
                                      * float(row["equip_mult"])), 0)
            c1_equipment[year][cid] = tuple(int(v) for v in current + add)
            c1_lambda[year][cid] = (float(r.lam_F), float(r.lam_M))
            add_y += add
        annual_cost.append(add_y @ np.array([net.CHAMBER_USD_YEAR,
                                             net.RACK_USD_YEAR * float(row["rack_cost_mult"]),
                                             net.WORKER_USD_YEAR]))
    equip_day = float(np.mean(annual_cost)) / 365.0
    common = dict(policy="P4", routing="R2", start="2030-01-01", days=730,
                  case="base", bms_case=BMS[int(row["bms_case"])], volume=float(row["vol_mult"]),
                  p_fail=float(row["p_fail"]), hold_day=5.5 * float(row["hold_mult"]),
                  direct=float(row["direct"]), transport_mult=float(row["transport_krw"]) / 95.0,
                  module_test_h=float(row["module_h"]), storage=None, seed=81,
                  pool_seed=300 + point, pool_n=2000)
    return {
        "A_current_lambda0": dict(**common, equipment=current_equipment, lambda_prices={}, equipment_cost_per_day=0.0),
        "B_current_C1lambda": dict(**common, equipment=current_equipment, lambda_prices=c1_lambda, equipment_cost_per_day=0.0),
        "C_C1_lambda0": dict(**common, equipment=c1_equipment, lambda_prices={}, equipment_cost_per_day=equip_day),
        "D_C1_C1lambda": dict(**common, equipment=c1_equipment, lambda_prices=c1_lambda, equipment_cost_per_day=equip_day),
    }


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    design = pd.read_csv(DESIGN)
    point_summary = pd.read_csv(POINTS)
    old_runs = pd.read_csv(OLD_RUNS)
    center_table = pd.read_csv(CENTERS)
    plan = pd.read_csv(ROOT / "reports" / "exp5_plan.csv")
    if len(design) != 200 or len(old_runs) != 3000:
        raise ValueError(f"Unexpected source size: design={len(design)}, old_runs={len(old_runs)}")
    if design.point.duplicated().any() or point_summary.point.duplicated().any():
        raise ValueError("DOE point IDs must be unique")
    selected_ids = [p for p, _ in SELECTED]
    if len(set(selected_ids)) != 10 or not set(selected_ids) <= set(design.point):
        raise ValueError("The locked sample must contain 10 unique, existing DOE IDs")
    gain = point_summary.set_index("point").gain
    current = (old_runs[old_runs.config == "cur_P0"].groupby("point")
               .agg(old_current_unlabelled_end=("unlabelled_end", "mean")))
    expected_high = int(gain.idxmax())
    expected_low = int(gain.idxmin())
    stock_rank = current.old_current_unlabelled_end.rank(method="min", ascending=False).astype(int)
    expected_stock = int(current.old_current_unlabelled_end.idxmax())
    locked = {p for p, _ in SELECTED}
    if (expected_high, expected_low) != (68, 198) or int(stock_rank.loc[143]) != 2:
        raise AssertionError(
            "Frozen outcome-stratum point IDs no longer match source DOE data: "
            f"high={expected_high}, low={expected_low}, stock_max={expected_stock}, "
            f"stock_rank_143={int(stock_rank.loc[143])}"
        )
    if not {68, 198, 143} <= locked:
        raise AssertionError("Outcome-stratum points were not frozen")
    factor_cols = [c for c in design.columns if c != "point"]
    configs = []
    condition_rows = []
    for point, reason in SELECTED:
        row = design.loc[design.point == point].iloc[0].to_dict()
        arms = configs_for_point(row, center_table, plan)
        ref = arms["A_current_lambda0"]
        for arm, cfg in arms.items():
            compare_fields = [k for k in ref if k not in ("equipment", "lambda_prices", "equipment_cost_per_day")]
            if any(cfg[k] != ref[k] for k in compare_fields):
                raise AssertionError(f"Non-manipulated condition differs for point={point}, arm={arm}")
            configs.append(dict(point=point, selection_reason=reason, arm=arm,
                                equipment_json=json.dumps(cfg["equipment"], sort_keys=True),
                                lambda_json=json.dumps(cfg["lambda_prices"], sort_keys=True),
                                equipment_cost_per_day=cfg["equipment_cost_per_day"],
                                lambda_cash_deduction=0.0,
                                **{k: row[k] for k in factor_cols},
                                seed=81, reps_planned=30, pool_seed=300 + point,
                                pool_n=2000, start="2030-01-01", days=730,
                                storage="unlimited S0", terminal="conservative end value included"))
        condition_rows.append(dict(point=point, selection_reason=reason,
                                   prior_gain_usd_day=float(gain.loc[point]),
                                   prior_current_p0_unlabelled_end=float(current.loc[point, "old_current_unlabelled_end"]),
                                   high_gain_point=expected_high, low_gain_point=expected_low,
                                   highest_unlabelled_point=expected_stock,
                                   **{k: row[k] for k in factor_cols}))
    audit = pd.DataFrame(configs)
    # Establish that each A/B/C/D row differs only in the three intended factors.
    for point, g in audit.groupby("point"):
        assert len(g) == 4 and set(g.arm) == set(ARMS)
        assert g.seed.nunique() == g.reps_planned.nunique() == g.pool_seed.nunique() == 1
        assert g.storage.nunique() == g.terminal.nunique() == 1
        assert (g[g.arm.isin(["B_current_C1lambda", "D_C1_C1lambda"])].lambda_cash_deduction == 0).all()
        assert (g[g.arm.isin(["A_current_lambda0", "B_current_C1lambda"])].equipment_cost_per_day == 0).all()
    # Add the three actual historical arms for every one of the 200 DOE points.
    # This makes the configuration audit exhaustive and keeps the new controlled
    # 2x2 sample visibly separate from the legacy package comparison.
    original_rows = []
    for row in design.to_dict("records"):
        point = int(row["point"])
        arms = configs_for_point(row, center_table, plan)
        original = {
            "cur_P0": dict(arms["A_current_lambda0"], policy="P0", routing="R1"),
            "cur_P4R2": arms["A_current_lambda0"],
            "des_P4R2": arms["D_C1_C1lambda"],
        }
        for arm, cfg in original.items():
            original_rows.append(dict(
                audit_set="original_exp8_all_200_points", point=point, arm=arm,
                selection_reason="historical exp8 arm; full design audit",
                policy=cfg["policy"], routing=cfg["routing"],
                equipment_json=json.dumps(cfg["equipment"], sort_keys=True),
                lambda_json=json.dumps(cfg["lambda_prices"], sort_keys=True),
                equipment_cost_per_day=cfg["equipment_cost_per_day"],
                lambda_cash_deduction=0.0, **{k: row[k] for k in factor_cols},
                seed=81, reps_historical=5, pool_seed=300 + point, pool_n=2000,
                start="2030-01-01", days=730, storage="unlimited S0",
                terminal="conservative end value included"))
    audit["audit_set"] = "new_fair_2x2_selected_10_points"
    audit["policy"] = "P4"
    audit["routing"] = "R2"
    audit["reps_historical"] = np.nan
    audit = pd.concat([pd.DataFrame(original_rows), audit], ignore_index=True, sort=False)
    audit.to_csv(OUT / "doe_arm_configuration_audit.csv", index=False)
    pd.DataFrame(condition_rows).to_csv(OUT / "doe_representative_conditions.csv", index=False)
    source_paths = [DESIGN, POINTS, OLD_RUNS, CENTERS, ROOT / "reports" / "exp5_plan.csv",
                    ROOT / "scripts" / "exp8_network_doe.py",
                    ROOT / "src" / "battery_triage" / "m9_twin" / "network_twin.py"]
    manifest = {"baseline_head": "e9f995eb26a1e1a378604e32b523aadc9328541a",
                "selected_points": [{"point": p, "reason": r} for p, r in SELECTED],
                "sample_frozen_before_new_simulation": True,
                "source_hashes": {str(p.relative_to(ROOT)): sha256(p) for p in source_paths},
                "output_hashes": {n: sha256(OUT / n) for n in
                                  ("doe_arm_configuration_audit.csv", "doe_representative_conditions.csv")},
                "prior_result_strata": {"highest_gain_point": expected_high,
                                         "lowest_gain_point": expected_low,
                                         "highest_current_unlabelled_point": expected_stock},
                "arms": {a: "equipment/price condition controlled; λ omitted from cash cost" for a in ARMS},
                "historical_configuration_audit": "all 200 points x original 3 arms; cur_P4R2 lambda=0; des_P4R2 uses C1 equipment and C1 lambda"}
    (OUT / "doe_preflight_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Audited {len(audit)} arms over {len(selected_ids)} frozen DOE points.")
    print(pd.DataFrame(condition_rows)[["point", "selection_reason", "vol_mult", "prior_gain_usd_day",
                                        "prior_current_p0_unlabelled_end"]].to_string(index=False))


if __name__ == "__main__":
    main()
