"""Rebuild one declared exp8 pool and check original DOE arms are reproducible."""
from __future__ import annotations

import datetime as dt
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "issue11_r2" / "exp8_pool_smoke"
POINT = 0
SEED = 81
REP = 0
DAYS = (dt.date(2032, 1, 1) - dt.date(2030, 1, 1)).days


def main():
    from battery_triage.m4_voi.voi import Economics
    from battery_triage.m9_twin.pool import build_pool, save_pool, load_pool
    from battery_triage.m9_twin.network_twin import NetConfig, NetTwin, summarize
    from battery_triage.m10_network import network as net
    from exp8_network_doe import design

    OUT.mkdir(parents=True, exist_ok=True)
    design_row = design().iloc[POINT].to_dict()
    pool_path = OUT / f"ndoe_{POINT}.npz"
    if not pool_path.exists():
        oof = pd.read_parquet(ROOT / "data" / "derived" / "m2_oof_predictions.parquet")
        eco = Economics(v_ru=19.4 / 2 * float(design_row["v_ru_mult"]),
                        penalty_mult=float(design_row["penalty_mult"]))
        p = build_pool(oof, n=2000, seed=300 + POINT, p_bms=0.5,
                       miscal=float(design_row["miscal"]), eco=eco, K=400)
        save_pool(p, str(pool_path))
    pool = load_pool(str(pool_path))
    ko = int(design_row["keco_other"])
    equip = {2030: {c: (ko, 0, 0) for c in ("KECO_HS", "KECO_JE", "KECO_DS")}}
    kw = dict(start="2030-01-01", days=DAYS, case="base",
              bms_case=("low", "mid", "high")[int(design_row["bms_case"])],
              volume=float(design_row["vol_mult"]), p_fail=float(design_row["p_fail"]),
              hold_day=5.5 * float(design_row["hold_mult"]), direct=float(design_row["direct"]),
              transport_mult=float(design_row["transport_krw"]) / 95.0,
              module_test_h=float(design_row["module_h"]), equip=equip)
    rows = []
    for config, policy, routing in (("cur_P0", "P0", "R1"),
                                    ("cur_P4R2", "P4", "R2"),
                                    ("des_P4R2", "P4", "R2")):
        opts = dict(kw, policy=policy, routing=routing, lam={})
        eq_day = 0.0
        if config == "des_P4R2":
            centers = pd.read_csv(ROOT / "reports" / "exp5_centers.csv")
            eq, lam, daily_cost = {}, {}, []
            for year in (2030, 2031):
                c = centers[(centers.case == "base") & (centers.year == year)].set_index("center")
                eq[year], lam[year] = {}, {}
                adds = []
                for cid, r in c.iterrows():
                    b0 = net.center_table(ko).loc[cid, ["F0", "R0", "B0"]].to_numpy(float)
                    tot = r[["pack_ch", "racks", "workers"]].to_numpy(float)
                    add = (tot - net.center_table(0).loc[cid, ["F0", "R0", "B0"]].to_numpy(float)) * float(design_row["equip_mult"])
                    add = __import__("numpy").maximum(__import__("numpy").round(add), 0)
                    eq[year][cid] = tuple(int(v) for v in b0 + add)
                    lam[year][cid] = (float(r.lam_F), float(r.lam_M))
                    adds.append(add)
                daily_cost.append(__import__("numpy").sum(__import__("numpy").array(adds) @ __import__("numpy").array([net.CHAMBER_USD_YEAR, net.RACK_USD_YEAR * float(design_row["rack_cost_mult"]), net.WORKER_USD_YEAR])))
            opts.update(equip=eq, lam=lam)
            eq_day = sum(daily_cost) / 2 / 365
        twin = NetTwin(NetConfig(**opts), pool, seed=SEED, rep=REP).run()
        total, _ = summarize(twin)
        rows.append(dict(point=POINT, config=config, rep=REP, net=total["net_terminal_per_day"] - eq_day,
                         net_no_end=total["net_per_day"] - eq_day, equip_per_day=eq_day,
                         over_rate=total["over_rate"], days_to_label=total["days_to_label"],
                         arrivals=total["arrivals"], unlabelled_end=total["unlabelled_end"],
                         pool=str(pool_path), pool_rows=len(pool["grade"])))
    actual = pd.DataFrame(rows)
    existing = pd.read_csv(ROOT / "reports" / "exp8_doe.csv")
    expected = existing[(existing.point == POINT) & (existing.rep == REP)]
    compare = expected.merge(actual, on=["point", "config", "rep"], suffixes=("_old", "_rebuilt"))
    compare["net_delta"] = compare.net_rebuilt - compare.net_old
    compare["over_rate_delta"] = compare.over_rate_rebuilt - compare.over_rate_old
    compare["days_delta"] = compare.days_to_label_rebuilt - compare.days_to_label_old
    actual.to_csv(OUT / "replay.csv", index=False)
    compare.to_csv(OUT / "comparison.csv", index=False)
    print(compare[["config", "net_old", "net_rebuilt", "net_delta", "days_delta", "over_rate_delta"]].to_string(index=False))


if __name__ == "__main__":
    main()
