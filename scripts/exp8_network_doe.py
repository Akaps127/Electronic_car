"""Experiment 8: designed experiment on the national network twin (work order 3장 D-3, exp8).

13 factors, Latin hypercube 200 points. Each point builds its own pack pool (prediction overconfidence, reuse value,
misgrade penalty change the packs' numbers) and runs, with common random numbers (5 replications), 2030-2031:
  cur_P0    current equipment (Seoul metro 2 + other KECO keco_other + Pohang 75), 2027 rule, nearest center
  cur_P4R2  current equipment, P4 + routing R2                                   (rule only)
  des_P4R2  C1 base design (added racks and workers x equip_mult), P4 + R2 with C1 shadow prices   (proposal)
The C1 design is kept fixed (robustness of one plan across conditions). Net = sale value - test cost - holding -
transport - yearly cost of added equipment, with the conservative end value (decision #50).
Old factors (exp4) kept where the network twin has them; shifts and truck batch size do not exist here
(KECO staff rule and daily shipments are fixed).
Run: uv run python scripts/exp8_network_doe.py [run|analyse]
"""
from __future__ import annotations

import datetime as dt
import multiprocessing as mp
import sys
import time
import warnings
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
POOL_DIR = Path("data/derived/twin_pools")
START, DAYS = "2030-01-01", (dt.date(2032, 1, 1) - dt.date(2030, 1, 1)).days
REPS = 5
FACTORS = {  # name: (low, high, kind)
    "vol_mult": (0.5, 2.0, "real"), "bms_case": (0, 2, "int"), "miscal": (1.0, 3.0, "real"),
    "equip_mult": (0.5, 1.5, "real"), "keco_other": (0, 2, "int"), "p_fail": (0.0, 0.15, "real"),
    "v_ru_mult": (1.0, 2.5, "real"), "hold_mult": (0.5, 1.5, "real"), "penalty_mult": (1.0, 5.0, "real"),
    "transport_krw": (30.0, 300.0, "real"), "direct": (0.20, 0.44, "real"), "module_h": (4.0, 8.0, "real"),
    "rack_cost_mult": (0.5, 1.0, "real")}
LABEL = {"vol_mult": "물량 배수", "bms_case": "BMS 경로(저·중·고)", "miscal": "예측 과신 배수", "equip_mult": "설계 설비 배수",
         "keco_other": "지방 공단 체임버", "p_fail": "고장률", "v_ru_mult": "매각 예정가 대비 재사용 가치 배수", "hold_mult": "보관비 배수",
         "penalty_mult": "오판정 페널티 배수", "transport_krw": "운송비(원/개·km)", "direct": "직행 재활용 비율",
         "module_h": "모듈 시험 시간", "rack_cost_mult": "랙 가격 배수"}
BMS = ["low", "mid", "high"]


def design(n=200, seed=8) -> pd.DataFrame:
    from scipy.stats import qmc
    u = qmc.LatinHypercube(d=len(FACTORS), seed=seed).random(n)
    X = {}
    for j, (f, (lo, hi, kind)) in enumerate(FACTORS.items()):
        x = lo + u[:, j] * (hi - lo + (1 if kind == "int" else 0))
        X[f] = np.floor(x).clip(lo, hi).astype(int) if kind == "int" else x
    d = pd.DataFrame(X)
    d.insert(0, "point", range(n))
    return d


def _build(args):
    from battery_triage.m4_voi.voi import Economics
    from battery_triage.m9_twin.pool import build_pool, save_pool
    point, miscal, v_ru_mult, penalty_mult = args
    path = POOL_DIR / f"ndoe_{point}.npz"
    if path.exists():
        return point
    oof = pd.read_parquet("data/derived/m2_oof_predictions.parquet")
    eco = Economics(v_ru=19.4 / 2 * v_ru_mult, penalty_mult=penalty_mult)
    save_pool(build_pool(oof, n=2000, seed=300 + point, p_bms=0.5, miscal=miscal, eco=eco, K=400), str(path))
    return point


_P = {}


def task(args):
    from battery_triage.m9_twin.pool import load_pool
    from battery_triage.m9_twin.network_twin import NetConfig, NetTwin, summarize
    from battery_triage.m10_network import network as net
    r, config, rep = args
    key = int(r["point"])
    if _P.get("key") != key:
        _P.clear(); _P["key"] = key; _P["p"] = load_pool(str(POOL_DIR / f"ndoe_{key}.npz"))
    cen = _P.setdefault("cen", pd.read_csv("reports/exp5_centers.csv"))
    base = cen[cen.case == "base"]
    ko = int(r["keco_other"])
    cur_eq = {2030: {c: (ko, 0, 0) for c in ["KECO_HS", "KECO_JE", "KECO_DS"]}}
    kw = dict(start=START, days=DAYS, case="base", bms_case=BMS[int(r["bms_case"])], volume=float(r["vol_mult"]),
              p_fail=float(r["p_fail"]), hold_day=5.5 * float(r["hold_mult"]), direct=float(r["direct"]),
              transport_mult=float(r["transport_krw"]) / 95.0, module_test_h=float(r["module_h"]))
    eq_day = 0.0
    if config == "cur_P0":
        kw.update(policy="P0", routing="R1", equip=cur_eq)
    elif config == "cur_P4R2":
        kw.update(policy="P4", routing="R2", equip=cur_eq)
    else:
        ct = net.center_table(ko)
        eq, lam, cost = {}, {}, []
        for y in (2030, 2031):
            c = base[base.year == y].set_index("center")
            eq[y], lam[y] = {}, {}
            add_y = np.zeros(3)
            for cid, row in c.iterrows():
                b0 = ct.loc[cid, ["F0", "R0", "B0"]].to_numpy(float)
                tot = np.array([row.pack_ch, row.racks, row.workers], float)
                add = np.round((tot - net.center_table(0).loc[cid, ["F0", "R0", "B0"]].to_numpy(float)) * float(r["equip_mult"]))
                add = np.maximum(add, 0)
                eq[y][cid] = tuple(int(v) for v in b0 + add)
                lam[y][cid] = (float(row.lam_F), float(row.lam_M))
                add_y += add
            cost.append(add_y @ np.array([net.CHAMBER_USD_YEAR, net.RACK_USD_YEAR * float(r["rack_cost_mult"]),
                                          net.WORKER_USD_YEAR]))
        kw.update(policy="P4", routing="R2", equip=eq, lam=lam)
        eq_day = float(np.mean(cost)) / 365.0
    tw = NetTwin(NetConfig(**kw), _P["p"], seed=81, rep=rep).run()
    tot, _ = summarize(tw)
    return dict(point=key, config=config, rep=rep, net=tot["net_terminal_per_day"] - eq_day,
                net_no_end=tot["net_per_day"] - eq_day, equip_per_day=eq_day, over_rate=tot["over_rate"],
                days_to_label=tot["days_to_label"], arrivals=tot["arrivals"], unlabelled_end=tot["unlabelled_end"])


def stage_run():
    d = design()
    d.to_csv("reports/exp8_doe_design.csv", index=False)
    POOL_DIR.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    with mp.Pool(14) as p:
        p.map(_build, [(int(r.point), float(r.miscal), float(r.v_ru_mult), float(r.penalty_mult)) for r in d.itertuples()])
    print(f"pools {(time.time() - t0) / 60:.1f} min", flush=True)
    jobs = [(r, c, rep) for r in d.to_dict("records") for c in ["cur_P0", "cur_P4R2", "des_P4R2"] for rep in range(REPS)]
    out = []
    t0 = time.time()
    with mp.Pool(14) as p:
        for j, o in enumerate(p.imap_unordered(task, jobs, chunksize=3)):
            out.append(o)
            if (j + 1) % 150 == 0:
                el = time.time() - t0
                print(f"{j + 1}/{len(jobs)} {el / 60:.1f} min eta {(len(jobs) - j - 1) * el / (j + 1) / 60:.1f}", flush=True)
    pd.DataFrame(out).to_csv("reports/exp8_doe.csv", index=False)


def stage_analyse():
    d = pd.read_csv("reports/exp8_doe_design.csv")
    t = pd.read_csv("reports/exp8_doe.csv")
    F = list(FACTORS)
    w = t.pivot_table(index=["point", "rep"], columns="config", values="net")
    o = t.pivot_table(index=["point", "rep"], columns="config", values="over_rate")
    dl = t.pivot_table(index=["point", "rep"], columns="config", values="days_to_label")
    g = (w.des_P4R2 - w.cur_P0).groupby("point")
    gr = (w.cur_P4R2 - w.cur_P0).groupby("point")
    res = pd.DataFrame({"gain": g.mean(), "gain_ci": 1.96 * g.std() / np.sqrt(g.count()), "gain_rule": gr.mean(),
                        "ratio": (w.des_P4R2.groupby("point").mean() / w.cur_P0.groupby("point").mean()),
                        "over_prop": o.des_P4R2.groupby("point").mean(), "over_cur": o.cur_P0.groupby("point").mean(),
                        "days_cur": dl.cur_P0.groupby("point").mean(), "days_prop": dl.des_P4R2.groupby("point").mean(),
                        "net_cur": w.cur_P0.groupby("point").mean(), "net_prop": w.des_P4R2.groupby("point").mean()}).reset_index()
    res["equip_extra"] = res.gain - res.gain_rule              # C1 equipment on top of rule + routing
    res = res.merge(d, on="point")
    res.to_csv("reports/exp8_doe_points.csv", index=False)
    lo = {f: d[f].min() for f in F}; hi = {f: d[f].max() for f in F}
    Z = pd.DataFrame({f: 2 * (d[f] - lo[f]) / (hi[f] - lo[f]) - 1 for f in F})
    quad = {f: Z[f].nunique() > 2 for f in F}

    def X(drop=None):
        cols = [np.ones(len(Z))]
        for f in F:
            if f == drop:
                continue
            cols.append(Z[f].to_numpy())
            if quad[f]:
                cols.append(Z[f].to_numpy() ** 2)
        for a, b in combinations(F, 2):
            if drop not in (a, b):
                cols.append((Z[a] * Z[b]).to_numpy())
        return np.column_stack(cols)

    def r2(y, drop=None):
        A = X(drop)
        beta, *_ = np.linalg.lstsq(A, y, rcond=None)
        ss = ((y - A @ beta) ** 2).sum()
        r = 1 - ss / ((y - y.mean()) ** 2).sum()
        n, k = A.shape
        return r, 1 - (1 - r) * (n - 1) / (n - k)

    rows = []
    for resp in ["gain", "over_prop", "gain_rule", "equip_extra"]:
        y = res.sort_values("point")[resp].to_numpy()
        full, adj = r2(y)
        for f in F:
            rows.append(dict(response=resp, factor=f, label=LABEL[f], r2_full=full, r2_adj=adj, r2_drop=full - r2(y, f)[0]))
    imp = pd.DataFrame(rows)
    imp.to_csv("reports/exp8_doe_importance.csv", index=False)
    sig = (res.gain - res.gain_ci > 0).sum()
    print(f"points with significant gain {sig}/{len(res)}; gain median {res.gain.median():.0f} USD/day; "
          f"min gain {res.gain.min():.0f}; equipment pays on top of rule+routing at {(res.equip_extra > 0).sum()}/{len(res)} "
          f"(median {res.equip_extra.median():.0f})")
    print(f"rule-only gain > 0: {(res.gain_rule > 0).sum()}/{len(res)}, median {res.gain_rule.median():.0f}")
    print(f"proposal misgrade <= 5%: {(res.over_prop <= 0.05).sum()}/{len(res)}; current: {(res.over_cur <= 0.05).sum()}")
    for m in [1.5, 1.7, 2.0, 2.4]:
        s = res[res.miscal < m]
        print(f"  miscal < {m}: wins {(s.gain > 0).sum()}/{len(s)}, legal {(s.over_prop <= 0.05).sum()}/{len(s)}")
    print("days to label median: current", res.days_cur.median().round(1), "proposal", res.days_prop.median().round(2))
    for resp in ["gain", "over_prop", "gain_rule", "equip_extra"]:
        s = imp[imp.response == resp].sort_values("r2_drop", ascending=False)
        print(resp, f"R2 {s.r2_full.iloc[0]:.3f} (adj {s.r2_adj.iloc[0]:.3f})",
              ", ".join(f"{a} {b:.0%}" for a, b in zip(s.label.head(6), s.r2_drop.head(6) / s.r2_drop.sum())))
    print("losing points:\n", res[res.gain <= 0][["point", "gain", "vol_mult", "miscal", "equip_mult", "keco_other",
                                                  "transport_krw", "rack_cost_mult"]].round(2).to_string())


if __name__ == "__main__":
    for s in sys.argv[1:] or ["run", "analyse"]:
        {"run": stage_run, "analyse": stage_analyse}[s]()
