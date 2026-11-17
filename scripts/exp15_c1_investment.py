"""Issue 15: audit C1 annualized costs and re-optimize selected 2030/2033 conditions.

Run: uv run python scripts/exp15_c1_investment.py
Outputs are new issue15 files; legacy exp5/7/8 evidence is read-only.
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

from battery_triage.m10_network import network as net, saa

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
YEARS = [2030, 2033]

# Focused screening: cover the requested one-factor ranges in 2030, then carry
# the high-price/fast-test corner and important one-factor cases into 2033.
SCENARIOS = {
    2030: [
        ("base", 1.0, 8.0, 1.0), ("rack_0p5", .5, 8.0, 1.0),
        ("rack_1p5", 1.5, 8.0, 1.0), ("rack_2p0", 2.0, 8.0, 1.0),
        ("test_4h", 1.0, 4.0, 1.0), ("test_6h", 1.0, 6.0, 1.0),
        ("rack_0p5_test_4h", .5, 4.0, 1.0), ("rack_2p0_test_4h", 2.0, 4.0, 1.0),
        ("worker_0p8", 1.0, 8.0, .8), ("worker_1p2", 1.0, 8.0, 1.2),
    ],
    2033: [
        ("base", 1.0, 8.0, 1.0), ("rack_2p0", 2.0, 8.0, 1.0),
        ("test_4h", 1.0, 4.0, 1.0), ("rack_2p0_test_4h", 2.0, 4.0, 1.0),
        ("worker_1p2", 1.0, 8.0, 1.2),
    ],
}


def commit_hash() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    except Exception:
        return "unavailable"


def assumption_audit() -> pd.DataFrame:
    rows = [
        ("rack_price", 42536, "USD/rack-year", "연구 가정", "체임버 연환산비와 동일; 직접 비교 가능한 24모듈 랙 견적 미확인"),
        ("module_test_time", 8, "hours", "근거 부족", "팩과 같은 충방전 원리라는 가정; 검사 프로토콜·완충 시간 실측 없음"),
        ("rack_capacity", 1, "pack/rack/weekday at 8h", "범위만 확인", "SAA: 주 5일 1회; 트윈은 8h당 1회. 4h면 두 모델 모두 2회 처리 용량"),
        ("worker_capacity", 6, "packs/worker/weekday", "계산", "480분 / 75.3분 = 6.37, 정수화로 6; 준비·안전·이동시간 별도 미반영"),
        ("worker_cost", 37782, "USD/worker-year", "계산", "25,830원/시간 × 2,080시간 ÷ 1,422원/USD; 부대비용 미포함"),
        ("equipment_life", 5, "years", "연구 가정", "체임버 비용의 연환산을 위한 정액 5년; 모듈 랙 실수명·잔존가치 자료 없음"),
        ("maintenance_install", np.nan, "USD", "근거 부족", "별도 설치·유지보수 비용 항목 없음"),
        ("lead_time", np.nan, "days", "근거 부족", "SAA는 해당 연도 즉시 설치 가능으로 취급; 조달 소요 70~90일 공고 사례는 참고치"),
        ("discount_replacement_salvage", 0, "rate / replacement / salvage", "연구 가정", "SAA 연환산 목적함수에 할인·교체·잔존가치 없음"),
    ]
    return pd.DataFrame(rows, columns=["item", "value", "unit", "status", "basis"])


def _read_legacy(year: int, case: str = "base") -> tuple[pd.DataFrame, pd.DataFrame]:
    centers = pd.read_csv(REPORTS / "exp5_centers.csv")
    plan = pd.read_csv(REPORTS / "exp5_plan.csv")
    c = centers[(centers.case == case) & (centers.year == year)].copy().set_index("center")
    prev = centers[(centers.case == case) & (centers.year == year - 1)].copy().set_index("center")
    return c, prev


def _assignment(frame: pd.DataFrame, inst: saa.Instance) -> np.ndarray:
    a = np.zeros((len(inst.sido), len(inst.centers)))
    for j, cid in enumerate(inst.centers):
        assigned = str(frame.loc[cid, "sido"])
        for s in assigned.split(", "):
            if s in inst.sido:
                a[inst.sido.index(s), j] = 1
    return a


def reoptimize() -> pd.DataFrame:
    from battery_triage.m9_twin.pool import load_pool

    pool = load_pool(str(ROOT / "data/derived/twin_pools/net_base.npz"))
    cls = saa.pack_classes(pool)
    rows, center_rows = [], []
    manifest = {"commit": commit_hash(), "seed_rule": "training=year; evaluation=15000+year",
                "N": 50, "out_of_sample_N": 300, "scenarios": []}
    for year in YEARS:
        legacy, prev = _read_legacy(year)
        prev = prev.loc[net.center_table(0).index]
        base = prev[["pack_ch", "racks", "workers"]].to_numpy(float)
        initial = net.center_table(0).loc[prev.index, ["F0", "R0", "B0"]].to_numpy(float)
        for name, rack_mult, module_h, worker_mult in SCENARIOS[year]:
            start = time.perf_counter()
            inst = saa.make_instance(year, cls, N=50, seed=year, base=base,
                                     rack_cost_mult=rack_mult, module_test_h=module_h,
                                     worker_cost_mult=worker_mult)
            d = saa.solve(inst, time_limit=900, gap=5e-3, duals=True)
            # The same independent sample evaluates both the old year-specific
            # decision and the newly optimized decision.
            ev = saa.make_instance(year, cls, N=300, seed=15000 + year, base=base,
                                   rack_cost_mult=rack_mult, module_test_h=module_h,
                                   worker_cost_mult=worker_mult)
            new_oos = saa.evaluate(ev, d.add, d.a, duals=False)
            legacy_total = legacy.loc[inst.centers, ["pack_ch", "racks", "workers"]].to_numpy(float)
            old_add = saa.equipment_additions(base, legacy_total)
            old_a = _assignment(legacy.loc[inst.centers], inst)
            old_oos = saa.evaluate(ev, old_add, old_a, duals=False)
            cumul = saa.carry_forward_equipment(base, d.add)
            annualized_cumulative = saa.annualized_equipment_cost(cumul, initial, inst.cost)
            # Compare the same out-of-sample LP objective; all costs use the
            # tested scenario prices and annual wages.
            row = dict(year=year, condition=name, rack_cost_mult=rack_mult, module_test_h=module_h,
                       worker_cost_mult=worker_mult, add_racks=int(d.add[:, 1].sum()),
                       cumulative_racks=int(cumul[:, 1].sum()), add_workers=int(d.add[:, 2].sum()),
                       cumulative_workers=int(cumul[:, 2].sum()), add_pack_channels=int(d.add[:, 0].sum()),
                       legacy_add_racks=int(old_add[:, 1].sum()), legacy_add_workers=int(old_add[:, 2].sum()),
                       new_annual_cost=saa.annualized_equipment_cost(d.add, np.zeros_like(d.add), inst.cost),
                       new_cumulative_annualized_cost=annualized_cumulative,
                       legacy_annual_cost=saa.annualized_equipment_cost(old_add, np.zeros_like(old_add), inst.cost),
                       legacy_cumulative_annualized_cost=saa.annualized_equipment_cost(legacy_total, initial, inst.cost),
                       new_oos_value=new_oos["value"], legacy_oos_value=old_oos["value"],
                       oos_reoptimization_delta=new_oos["value"] - old_oos["value"],
                       objective_in_sample=d.obj, solve_sec=d.sec, wall_sec=time.perf_counter() - start,
                       mip_gap=d.gap, seed_train=year, seed_oos=15000 + year, N=50, N_oos=300,
                       commit=manifest["commit"])
            rows.append(row)
            dt = saa.design_table(inst, d).reset_index(names="center")
            dt.insert(0, "condition", name); dt.insert(0, "year", year)
            center_rows.append(dt)
            manifest["scenarios"].append({"year": year, "condition": name, "seed": year,
                                          "rack_cost_mult": rack_mult, "module_test_h": module_h,
                                          "worker_cost_mult": worker_mult, "sec": d.sec, "gap": d.gap})
            print(f"{year} {name}: rack={row['cumulative_racks']} workers={row['cumulative_workers']} "
                  f"OOS Δ={row['oos_reoptimization_delta']:.0f}, {d.sec:.1f}s", flush=True)
    pd.DataFrame(rows).to_csv(REPORTS / "exp15_reoptimization.csv", index=False)
    pd.concat(center_rows).to_csv(REPORTS / "exp15_centers.csv", index=False)
    (REPORTS / "exp15_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return pd.DataFrame(rows)


def operational_compare(reps: int = 5) -> pd.DataFrame:
    """Paired 2030 digital-twin comparison: current, legacy C1, and reoptimized C1."""
    from battery_triage.m9_twin.network_twin import NetConfig, NetTwin, summarize
    from battery_triage.m9_twin.pool import load_pool

    pool = load_pool(str(ROOT / "data/derived/twin_pools/net_base.npz"))
    cls = saa.pack_classes(pool)
    old_centers = pd.read_csv(REPORTS / "exp5_centers.csv")
    new_centers = pd.read_csv(REPORTS / "exp15_centers.csv")
    selected = {"base", "rack_2p0", "test_4h", "rack_2p0_test_4h"}
    rows, center_rows = [], []
    for condition, rack_mult, module_h, worker_mult in SCENARIOS[2030]:
        if condition not in selected:
            continue
        legacy = old_centers[(old_centers.case == "base") & (old_centers.year == 2030)].set_index("center")
        previous = old_centers[(old_centers.case == "base") & (old_centers.year == 2029)].set_index("center")
        new = new_centers[(new_centers.year == 2030) & (new_centers.condition == condition)].set_index("center")
        center_ids = list(net.center_table(0).index)
        initial = net.center_table(0).loc[center_ids, ["F0", "R0", "B0"]].to_numpy(float)
        old_total = legacy.loc[center_ids, ["pack_ch", "racks", "workers"]].to_numpy(float)
        old_base = previous.loc[center_ids, ["pack_ch", "racks", "workers"]].to_numpy(float)
        new_total = new.loc[center_ids, ["pack_ch", "racks", "workers"]].to_numpy(float)
        # A: current in-use equipment, with its own scenario-specific duals.
        current_inst = saa.make_instance(2030, cls, N=50, seed=2030, base=initial,
                                         rack_cost_mult=rack_mult, module_test_h=module_h,
                                         worker_cost_mult=worker_mult)
        current_eval = saa.evaluate(current_inst, np.zeros_like(initial), saa.nearest_assignment(current_inst))
        designs = {
            "A_current_P4R2": (initial, current_eval["lam"], 0.0),
        }
        # B: legacy C1 equipment remains fixed; recalculate its shadow prices
        # under this condition. C: use the newly optimized equipment and duals.
        legacy_add = saa.equipment_additions(old_base, old_total)
        legacy_inst = saa.make_instance(2030, cls, N=50, seed=2030, base=old_base,
                                        rack_cost_mult=rack_mult, module_test_h=module_h,
                                        worker_cost_mult=worker_mult)
        legacy_eval = saa.evaluate(legacy_inst, legacy_add, _assignment(legacy.loc[center_ids], legacy_inst))
        cost_vec = legacy_inst.cost
        old_annual_cost = saa.annualized_equipment_cost(old_total, initial, cost_vec)
        designs["B_legacy_C1_P4R2"] = (old_total, legacy_eval["lam"], old_annual_cost)
        dnew = new.loc[center_ids, ["pack_ch", "racks", "workers"]].to_numpy(float)
        dnew_add = saa.equipment_additions(old_base, dnew)
        new_assignment = _assignment(new.loc[center_ids], legacy_inst)
        new_eval = saa.evaluate(legacy_inst, dnew_add, new_assignment)
        new_annual_cost = saa.annualized_equipment_cost(dnew, initial, cost_vec)
        designs["C_reoptimized_C1_P4R2"] = (dnew, new_eval["lam"], new_annual_cost)

        for config, (equipment, lam, annual_cost) in designs.items():
            eq = {2030: {cid: tuple(int(v) for v in equipment[j]) for j, cid in enumerate(center_ids)}}
            prices = {2030: {cid: (float(lam[j, 0]), float(lam[j, 1])) for j, cid in enumerate(center_ids)}}
            for rep in range(reps):
                t0 = time.perf_counter()
                tw = NetTwin(NetConfig(policy="P4", routing="R2", start="2030-01-01", days=365,
                                       case="base", equip=eq, lam=prices, module_test_h=module_h),
                            pool, seed=71, rep=rep).run()
                total, yearly = summarize(tw)
                annual = yearly[0]
                rows.append(dict(condition=condition, rack_cost_mult=rack_mult, module_test_h=module_h,
                                 worker_cost_mult=worker_mult, config=config, rep=rep,
                                 net_terminal_per_day=total["net_terminal_per_day"],
                                 annualized_equipment_cost=annual_cost,
                                 equipment_cost_per_day=annual_cost / 365,
                                 net_after_equipment=total["net_terminal_per_day"] - annual_cost / 365,
                                 days_to_label=total["days_to_label"], util_F=annual["util_F"],
                                 util_R=annual["util_R"], storage_max=annual["storage_max"],
                                 refused=annual["refused"],
                                 arrivals=total["arrivals"], unlabelled_end=total["unlabelled_end"],
                                 solve_sec=total["solve_mean"], wall_sec=time.perf_counter() - t0,
                                 seed=71, rep_seed=rep, commit=commit_hash()))
                for j, c in enumerate(tw.C):
                    a, b = 0.0, 365 * 24.0
                    fmask = (c.Wt >= a) & (c.Wt < b)
                    rmask = fmask & np.roll(c.W[:, 1] == 1, 1)
                    center_rows.append(dict(condition=condition, config=config, rep=rep, center=c.id,
                                            util_F=float(c.usedF[fmask].sum() / c.offF[fmask].sum())
                                            if c.offF[fmask].sum() else np.nan,
                                            util_R=float(c.usedR[fmask].sum() / c.offR[rmask].sum())
                                            if c.offR[rmask].sum() else np.nan,
                                            storage_end=c.occ))
            print(f"Twin {condition}/{config}: done {reps} paired reps", flush=True)
    out = pd.DataFrame(rows)
    out.to_csv(REPORTS / "exp15_investment_comparison.csv", index=False)
    summary = out.groupby(["condition", "config"], as_index=False).agg(
        net_after_equipment_mean=("net_after_equipment", "mean"),
        net_after_equipment_sd=("net_after_equipment", "std"),
        label_days_mean=("days_to_label", "mean"),
        util_F_mean=("util_F", "mean"), util_R_mean=("util_R", "mean"),
        storage_max_mean=("storage_max", "mean"), refused_mean=("refused", "mean"),
        annualized_equipment_cost=("annualized_equipment_cost", "mean"),
    )
    summary.to_csv(REPORTS / "exp15_investment_comparison_summary.csv", index=False)
    pd.DataFrame(center_rows).to_csv(REPORTS / "exp15_investment_centers.csv", index=False)
    return out


def reoptimize_demand() -> pd.DataFrame:
    """Low/high 2030 demand checks after the base-demand screening."""
    from battery_triage.m9_twin.pool import load_pool

    pool = load_pool(str(ROOT / "data/derived/twin_pools/net_base.npz"))
    cls = saa.pack_classes(pool)
    rows = []
    for demand in ("low", "high"):
        year = 2030
        legacy, prev = _read_legacy(year, demand)
        prev = prev.loc[net.center_table(0).index]
        base = prev[["pack_ch", "racks", "workers"]].to_numpy(float)
        initial = net.center_table(0).loc[prev.index, ["F0", "R0", "B0"]].to_numpy(float)
        for name, rack_mult, module_h, worker_mult in (("base", 1.0, 8.0, 1.0), ("test_4h", 1.0, 4.0, 1.0)):
            inst = saa.make_instance(year, cls, N=50, seed=year, case=demand, base=base,
                                     rack_cost_mult=rack_mult, module_test_h=module_h,
                                     worker_cost_mult=worker_mult)
            d = saa.solve(inst, time_limit=900, gap=5e-3, duals=True)
            ev = saa.make_instance(year, cls, N=300, seed=15000 + year, case=demand, base=base,
                                   rack_cost_mult=rack_mult, module_test_h=module_h,
                                   worker_cost_mult=worker_mult)
            new_oos = saa.evaluate(ev, d.add, d.a, duals=False)
            legacy_total = legacy.loc[inst.centers, ["pack_ch", "racks", "workers"]].to_numpy(float)
            old_add = saa.equipment_additions(base, legacy_total)
            old_oos = saa.evaluate(ev, old_add, _assignment(legacy.loc[inst.centers], inst), duals=False)
            total = saa.carry_forward_equipment(base, d.add)
            rows.append(dict(year=year, demand_case=demand, condition=f"demand_{demand}_{name}",
                             rack_cost_mult=rack_mult, module_test_h=module_h, worker_cost_mult=worker_mult,
                             add_racks=int(d.add[:, 1].sum()), cumulative_racks=int(total[:, 1].sum()),
                             add_workers=int(d.add[:, 2].sum()), cumulative_workers=int(total[:, 2].sum()),
                             new_cumulative_annualized_cost=saa.annualized_equipment_cost(total, initial, inst.cost),
                             legacy_cumulative_annualized_cost=saa.annualized_equipment_cost(legacy_total, initial, inst.cost),
                             new_oos_value=new_oos["value"], legacy_oos_value=old_oos["value"],
                             oos_reoptimization_delta=new_oos["value"] - old_oos["value"],
                             objective_in_sample=d.obj, solve_sec=d.sec, mip_gap=d.gap,
                             seed_train=year, seed_oos=15000 + year, N=50, N_oos=300, commit=commit_hash()))
            print(f"2030 demand={demand} {name}: racks={total[:, 1].sum():.0f}, "
                  f"workers={total[:, 2].sum():.0f}, OOS Δ={rows[-1]['oos_reoptimization_delta']:.0f}", flush=True)
    path = REPORTS / "exp15_reoptimization.csv"
    previous = pd.read_csv(path) if path.exists() else pd.DataFrame()
    pd.concat([previous, pd.DataFrame(rows)], ignore_index=True).to_csv(path, index=False)
    return pd.DataFrame(rows)


def main():
    assumption_audit().to_csv(REPORTS / "exp15_assumption_audit.csv", index=False)
    if len(sys.argv) > 1 and sys.argv[1] == "ops":
        operational_compare()
    elif len(sys.argv) > 1 and sys.argv[1] == "demand":
        reoptimize_demand()
    else:
        reoptimize()


if __name__ == "__main__":
    main()
