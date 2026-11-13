"""Gate G6: verification and validation of the network twin (Phase 2 work order 3장 D-2).

  A1  regression: the single-center twin (M9) is unchanged -> rerun exp4 V&V and compare with R-601 / R-602
      (run separately: uv run python scripts/exp4_twin.py vv, after copying reports/exp4_vv.csv)
  A2  the network twin with one center (Seoul metro) vs the single-center twin, same arrivals, full test for all:
      throughput per weekday, days to label, storage (two loads: under and over capacity)
  B   national public stock 2025-08-31 (1,205, F13) -> 2026-08-31 (1,478, F53) on the four KECO centers.
      Pre-registered before running (decision #50): Seoul metro 2 chambers (F10); the other three centers are not
      confirmed, so each runs with 0, 1 or 2 chambers (2 = procurement record). Pass if 1,478 lies inside the
      union of the 95 % prediction ranges. The yearly output is compared with the 2025 supply 1,021 (F15).
  C   Pohang alone, full test for all, saturated arrivals: packs per day vs the published 150 per day (F77).
Run: uv run python scripts/g6_network_vv.py
"""
from __future__ import annotations

import datetime as dt
import multiprocessing as mp
import warnings

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
POOL = "data/derived/twin_pools/net_base.npz"
_P = {}


def pool():
    from battery_triage.m9_twin.pool import load_pool
    if "p" not in _P:
        _P["p"] = load_pool(POOL)
    return _P["p"]


def run_net(args):
    from battery_triage.m9_twin.network_twin import NetConfig, NetTwin, summarize
    tag, kw, rep, meta = args
    tw = NetTwin(NetConfig(**kw), pool(), seed=42, rep=rep).run()
    tot, rows = summarize(tw)
    T = tw.cfg.days * 24.0
    shipped = sum(1 for r in tw.rec if r[4] <= T) + sum(int(v) for v in tw.cfg.init_labelled.values())
    tested = sum(1 for r in tw.rec if r[5] == "F")
    by_c = {f"occ_{c.id}": c.occ for c in tw.C}
    return dict(tag=tag, rep=rep, **meta, storage_end=sum(c.occ for c in tw.C), shipped=shipped, tested=tested,
                labelled=len(tw.rec), days_to_label=tot["days_to_label"], **by_c)


def run_twin(args):
    from battery_triage.m9_twin.twin import TwinConfig, Twin, summarize
    tag, kw, rep, meta = args
    tw = Twin(TwinConfig(**kw), pool(), seed=42, rep=rep).run()
    tot, _ = summarize(tw)
    T = tw.cfg.days * 24.0
    return dict(tag=tag, rep=rep, **meta, storage_end=int(tw.occ), shipped=len([1 for v in tw.leave.values() if v <= T]),
                tested=int(sum(r[7] for r in tw.rec)), labelled=len(tw.rec), days_to_label=tot["days_to_label"])


def main():
    tasks_net, tasks_twin = [], []
    # ---- A2: one center, two loads (packs per day), 2 years from an empty yard, 30 reps
    for load in [1.5, 4.0]:
        for rep in range(30):
            tasks_twin.append(("A2", dict(policy="P0_2023", start="2027-01-04", days=730, rate_periods=[(0, load)],
                                          chambers={0: 2}, storage=10 ** 9, batch_mean=4.0, p_fail=0.05), rep,
                               dict(model="twin", load=load)))
            tasks_net.append(("A2", dict(policy="P0R", start="2027-01-04", days=730, rate_periods=[(0, load)],
                                         centers=["KECO_SH"], tier1=False), rep, dict(model="network", load=load)))
    # ---- B: four KECO centers, 2025-08-31 -> 2026-08-31
    from battery_triage.m10_network import network as net
    keco = ["KECO_SH", "KECO_HS", "KECO_JE", "KECO_DS"]
    d = net.distance_matrix()[keco]
    share = net.sido_share()
    c_share = share.groupby(d.idxmin(axis=1)).sum().reindex(keco).fillna(0.0)
    n_days = (dt.date(2026, 8, 31) - dt.date(2025, 8, 31)).days
    day26 = (dt.date(2026, 1, 1) - dt.date(2025, 8, 31)).days
    init_u = {c: round(966 * c_share[c]) for c in keco}
    init_l = {c: round((1205 - 966) * c_share[c]) for c in keco}
    for k_other in [0, 1, 2]:
        eq = {2025: {c: (2 if c == "KECO_SH" else k_other, 0, 0) for c in keco}}
        for pol in ["P0R"]:
            for rep in range(30):
                tasks_net.append(("B", dict(policy=pol, start="2025-08-31", days=n_days, centers=keco, tier1=False,
                                            rate_periods=[(0, 1323 / 365), (day26, 778 / 243)], equip=eq,
                                            storage={c: 1253 for c in keco}, init_uneval=init_u, init_labelled=init_l),
                                  rep, dict(k_other=k_other, policy=pol)))
    # ---- C: Pohang alone, saturated
    for rep in range(10):
        for pf in [0.0]:
            tasks_net.append(("C", dict(policy="P0R", start="2027-01-04", days=56, rate_periods=[(0, 300.0)],
                                        centers=["POHANG"], tier1=False), rep, dict(p_fail_v=pf)))
    with mp.Pool(14) as p:
        out = p.map(run_net, tasks_net, chunksize=2) + p.map(run_twin, tasks_twin, chunksize=2)
    df = pd.DataFrame(out)
    df.to_csv("reports/g6_vv.csv", index=False)
    pd.Series(c_share).to_csv("reports/g6_vvB_center_share.csv")

    print("== A2 one center: network vs single-center twin (2 years)")
    a = df[df.tag == "A2"].copy()
    a["tests_per_weekday"] = a.tested / (730 * 5 / 7)
    print(a.groupby(["load", "model"])[["tests_per_weekday", "days_to_label", "storage_end"]].agg(["mean", "std"]).round(2).to_string())
    print("== B national stock 2026-08-31 (actual 1,478) and yearly output (2025 supply 1,021)")
    b = df[df.tag == "B"]
    for k, g in b.groupby("k_other"):
        lo, hi = np.percentile(g.storage_end, [2.5, 97.5])
        print(f"other centers {k} chambers: storage {g.storage_end.mean():.0f} [{lo:.0f}, {hi:.0f}]  shipped {g.shipped.mean():.0f}"
              f"  tested {g.tested.mean():.0f}  by center {g[[c for c in g.columns if c.startswith('occ_')]].mean().round(0).to_dict()}")
    print("== C Pohang saturated: tests per day", (df[df.tag == "C"].tested / 56).describe().round(1).to_dict())


if __name__ == "__main__":
    main()
