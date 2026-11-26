"""Experiment 10: operational digital twin (M12, decision #53).

A  rule     : 7-year paired comparison, P4/R2 under finite storage (S1, issue 06) with and without the reactive
              storage rule (routing skips a full yard), 30 paired reps.
B  shadow   : 2028-2030, the twin syncs every Monday and forecasts 21 days (10 reps) without acting.
              Realities: base | surge (Seoul, Incheon, Gyeonggi inflow x1.3, 2029-03-01..06-01) |
              outage (KECO_SH loses half its test capacity, 2029-09-01..10-01). The shocks are not announced.
              Two forecasts per week: synced inflow (last 28 days) and plan inflow. 3 reality reps each.
C  plans    : from the 2029-07-01 state of the base reality (rep 0..2), 18 months ahead (to 2030-12-31),
              10 reps per plan: as-is | bid twice a month (1st, 16th) | +250 yard slots at one center (x5) |
              all yards x1.5. No cost is charged for a plan; the gain per slot-day is the break-even rent.

Writes reports/exp10_ops_twin/. Usage: uv run python scripts/exp10_ops_twin.py [A|B|C|all] [--quick]
"""
from __future__ import annotations

import argparse
import dataclasses
import datetime as dt
import hashlib
import json
import multiprocessing as mp
import os
import pickle
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
OUT = Path(os.environ.get("M12_EXP10_OUTPUT_DIR", ROOT / "reports" / "exp10_ops_twin")).resolve()
RAW = OUT / "raw"
START = dt.date(2027, 1, 1)
SEED = 71
_P = None
_IN = None


def day(s: str) -> int:
    return (dt.date.fromisoformat(s) - START).days


def _setup():
    global _P, _IN
    if _P is None:
        import exp9_storage_capacity as e
        from battery_triage.m9_twin.pool import load_pool
        _P = load_pool(str(e.POOL))
        eq, asg, lam, _, costs = e._inputs()
        _IN = dict(eq=eq, asg=asg, lam=lam, storage=dict(e.BASE_STORAGE),
                   equip_cost=float(np.mean([costs[y] for y in e.YEARS]) / 365.0))
    return _P, _IN


def base_cfg(days: int, **kw):
    from battery_triage.m9_twin.network_twin import NetConfig
    _, I = _setup()
    return NetConfig(policy="P4", routing="R2", case="base", start=START.isoformat(), days=days,
                     equip=I["eq"], assign=I["asg"], lam=I["lam"], storage=I["storage"], **kw)


def scenario_kw(name: str) -> dict:
    from battery_triage.m10_network import network as net
    if name == "base":
        return {}
    if name == "surge":
        idx = tuple(net.SIDO.index(s) for s in ("서울", "인천", "경기"))
        return {"shocks": [(day("2029-03-01"), day("2029-06-01"), idx, 1.3)]}
    if name == "outage":
        return {"outages": [("KECO_SH", day("2029-09-01"), day("2029-10-01"), 0.5)]}
    raise ValueError(name)


# ---------------------------------------------------------------- A
def job_a(args):
    rep, rule = args
    from battery_triage.m9_twin.network_twin import NetTwin, summarize
    P, I = _setup()
    days = (dt.date(2034, 1, 1) - START).days
    tw = NetTwin(base_cfg(days, skip_full=rule), P, seed=SEED, rep=rep).run()
    tot, yrs = summarize(tw)
    row = dict(rep=rep, rule=rule, net_terminal_after_equip=tot["net_terminal_per_day"] - I["equip_cost"],
               refused=tot["refused"], arrivals=tot["arrivals"], days_to_label=tot["days_to_label"])
    row.update({f"refused_{r['year']}": r["refused"] for r in yrs})
    row.update({f"net_{r['year']}": r["net_per_day"] for r in yrs})
    return row


# ---------------------------------------------------------------- B
def job_b(args):
    scen, rep, reps, end = args
    from battery_triage.m9_twin.network_twin import NetTwin
    from battery_triage.m12_ops import ops_twin as ot
    P, _ = _setup()
    t_c, t_e = day("2028-01-03") * 24.0, day(end) * 24.0              # 2028-01-03 is a Monday
    tw = NetTwin(base_cfg(int(t_e // 24), skip_full=True, **scenario_kw(scen)), P, seed=SEED, rep=rep).start()
    base = base_cfg(ot.HORIZON, skip_full=True)
    tw.env.run(until=t_c)
    log, t, week = [], t_c, 0
    t0 = time.time()
    while t < t_e - 24.0 * ot.HORIZON:
        snap = ot.snapshot(tw)
        rec = dict(day=int(round(t / 24)), occ_now=[v["occ"] for v in snap["centers"].values()],
                   rate_sync=float(snap["rate"].sum()), rate_plan=float(snap["plan"].sum()))
        for sync in (True, False):
            runs = ot.look_ahead(base, snap, P, reps, seed=200000 + 1000 * rep + week, sync=sync)
            first = np.array([r["first_over"] for r in runs])
            occ = np.array([r["occ"] for r in runs])
            k = "s" if sync else "p"
            rec[f"p7_{k}"] = (first < 7).mean(axis=0)
            rec[f"p14_{k}"] = (first < 14).mean(axis=0)
            for lead in (7, 14):
                rec[f"q_{k}{lead}"] = np.quantile(occ[:, lead, :], [0.1, 0.5, 0.9], axis=0)
        log.append(rec)
        t += 24.0 * 7
        tw.env.run(until=t)
        week += 1
    tw.env.run(until=t_e)
    daily = {x[0]: np.array(x[1:]) for x in tw.daily}
    ref = np.array([(r[0] / 24.0, r[1]) for r in tw.refused]).reshape(-1, 2)
    res = dict(scen=scen, rep=rep, log=log, daily=daily, refused=ref, ids=tw.ids,
               storage=[c.storage for c in tw.C], sec=time.time() - t0)
    with open(RAW / f"B_{scen}_{rep}.pkl", "wb") as f:
        pickle.dump(res, f)
    return scen, rep, res["sec"]


# ---------------------------------------------------------------- C
PLAN_ADD = 250


def plans(storage: dict) -> dict:
    out = {"as_is": {}, "bid_twice": {"sale_days": (1, 16)}}
    for cid in storage:
        out[f"add_{cid}"] = {"storage": {**storage, cid: storage[cid] + PLAN_ADD}}
    out["all_x1.5"] = {"storage": {k: int(round(v * 1.5)) for k, v in storage.items()}}
    return out


def job_c(args):
    rep, plan, reps, *rest = args
    horizon_q = rest[0] if rest else None                         # --quick: short horizon
    hold = rest[1] if len(rest) > 1 else 5.5                      # holding-cost sensitivity (decision #37)
    from battery_triage.m9_twin.network_twin import NetTwin, summarize
    from battery_triage.m12_ops import ops_twin as ot
    P, I = _setup()
    t_s = day("2029-07-01") * 24.0
    tw = NetTwin(base_cfg(day("2029-07-02"), skip_full=True), P, seed=SEED, rep=rep).start()
    tw.env.run(until=t_s)
    snap = ot.snapshot(tw)
    horizon = horizon_q or (dt.date(2031, 1, 1) - dt.date(2029, 7, 1)).days
    vol = float(snap["rate"].sum() / snap["plan"].sum())          # synced level, plan growth by year
    base = base_cfg(horizon, skip_full=True, hold_day=hold)
    kw = plans(I["storage"])[plan]
    cfg = dataclasses.replace(ot.twin_config(base, snap, horizon, None, True, **kw), rate_sido=None, volume=vol)
    rows = []
    for r in range(reps):
        tw2 = NetTwin(cfg, P, seed=300000 + rep, rep=r).run()
        tot, yrs = summarize(tw2)
        rows.append(dict(rep=rep, plan=plan, r=r, hold=hold, net_total=tot["net_terminal_per_day"] * horizon,
                         refused=tot["refused"], days=horizon, volume=vol,
                         refused_2030=next((y["refused"] for y in yrs if y["year"] == 2030), 0)))
    return rows


# ---------------------------------------------------------------- analysis
def ci(x):
    from scipy.stats import t
    x = np.asarray(x, float)
    h = t.ppf(0.975, len(x) - 1) * x.std(ddof=1) / np.sqrt(len(x)) if len(x) > 1 else np.nan
    return x.mean(), x.mean() - h, x.mean() + h


def analyse_b():
    rows, warn = [], []
    for f in sorted(RAW.glob("B_*.pkl")):
        res = pickle.load(open(f, "rb"))
        ids, sto = res["ids"], np.array(res["storage"])
        ref = res["refused"]
        for rec in res["log"]:
            d = rec["day"]
            for k in ("s", "p"):
                for lead in (7, 14):
                    real = res["daily"].get(d + lead)
                    if real is None:
                        continue
                    q = rec[f"q_{k}{lead}"]
                    for j, cid in enumerate(ids):
                        rows.append(dict(scen=res["scen"], rep=res["rep"], day=d, center=cid, forecast=k, lead=lead,
                                         real=real[j], q10=q[0, j], q50=q[1, j], q90=q[2, j], storage=sto[j]))
            for j, cid in enumerate(ids):
                over14 = bool(np.any((ref[:, 1] == j) & (ref[:, 0] >= d) & (ref[:, 0] < d + 14))) if len(ref) else False
                warn.append(dict(scen=res["scen"], rep=res["rep"], day=d, center=cid, event14=over14,
                                 p14_s=rec["p14_s"][j], p14_p=rec["p14_p"][j]))
    fc, wn = pd.DataFrame(rows), pd.DataFrame(warn)
    fc["abs_err"] = (fc.q50 - fc.real).abs()
    fc["in80"] = (fc.real >= fc.q10) & (fc.real <= fc.q90)
    fc.to_csv(OUT / "B_forecast_rows.csv", index=False)
    wn.to_csv(OUT / "B_warning_rows.csv", index=False)
    acc = fc.groupby(["scen", "forecast", "lead"]).agg(
        mae=("abs_err", "mean"), mae_share_of_storage=("abs_err", lambda s: (s / fc.loc[s.index, "storage"]).mean()),
        coverage80=("in80", "mean"), n=("in80", "size")).reset_index()
    acc.to_csv(OUT / "B_accuracy.csv", index=False)
    # warning skill at p14 >= 0.5
    out = []
    for (scen,), g in wn.groupby(["scen"]):
        for k in ("s", "p"):
            p = g[f"p14_{k}"].to_numpy(); e = g.event14.to_numpy()
            w = p >= 0.5
            out.append(dict(scen=scen, forecast=k, events=int(e.sum()), weeks=len(e),
                            hit_rate=float((w & e).sum() / max(1, e.sum())),
                            false_alarm_ratio=float((w & ~e).sum() / max(1, w.sum())),
                            brier=float(np.mean((p - e) ** 2))))
    sk = pd.DataFrame(out)
    sk.to_csv(OUT / "B_warning_skill.csv", index=False)
    # lead time: overflow onsets after >= 28 quiet days, earliest unbroken warning (p14 >= 0.5) before them
    leads = []
    for f in sorted(RAW.glob("B_*.pkl")):
        res = pickle.load(open(f, "rb"))
        ref = res["refused"]
        dec_days = np.array([r["day"] for r in res["log"]])
        for j, cid in enumerate(res["ids"]):
            tj = np.sort(ref[ref[:, 1] == j, 0]) if len(ref) else np.array([])
            prev = -1e9
            for x in tj:
                if x - prev >= 28 and dec_days.min() + 7 <= x <= dec_days.max() + 14:
                    for k in ("s", "p"):
                        ps = np.array([r[f"p14_{k}"][j] for r in res["log"]])
                        before = np.flatnonzero(dec_days <= x)
                        lead = 0.0
                        if len(before) and ps[before[-1]] >= 0.5:
                            m = before[-1]
                            while m - 1 >= 0 and ps[m - 1] >= 0.5 and x - dec_days[m - 1] <= 21:
                                m -= 1
                            lead = float(x - dec_days[m])
                        leads.append(dict(scen=res["scen"], rep=res["rep"], center=cid, onset_day=float(x),
                                          onset=str(START + dt.timedelta(days=int(x))), forecast=k, lead_days=lead))
                prev = x
    ld = pd.DataFrame(leads)
    ld.to_csv(OUT / "B_lead_times.csv", index=False)
    return acc, sk, ld


def analyse_c(rows):
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "C_plan_rows.csv", index=False)
    base = df[df.plan == "as_is"].set_index(["rep", "r"])
    out = []
    for plan, g in df.groupby("plan"):
        g = g.set_index(["rep", "r"])
        d = (g.net_total - base.net_total.loc[g.index]) / g.days
        m, lo, hi = ci(d)
        slots = PLAN_ADD if plan.startswith("add_") else (sum(_setup()[1]["storage"].values()) * 0.5
                                                        if plan == "all_x1.5" else np.nan)
        out.append(dict(plan=plan, n=len(d), gain_per_day=m, ci_low=lo, ci_high=hi, wins=int((d > 0).sum()),
                        refused_mean=g.refused.mean(), refused_2030_mean=g.refused_2030.mean(),
                        added_slots=slots, gain_per_slot_day=m / slots if slots == slots else np.nan))
    s = pd.DataFrame(out).sort_values("gain_per_day", ascending=False)
    s.to_csv(OUT / "C_plan_summary.csv", index=False)
    return s


def analyse_a(rows):
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "A_rule_reps.csv", index=False)
    a = df[~df.rule].set_index("rep"); b = df[df.rule].set_index("rep")
    d = b.net_terminal_after_equip - a.net_terminal_after_equip
    m, lo, hi = ci(d)
    yr = {y: (b[f"refused_{y}"] - a[f"refused_{y}"]).mean() for y in range(2027, 2034)}
    s = dict(gain_per_day=m, ci_low=lo, ci_high=hi, wins=int((d > 0).sum()), n=len(d),
             refused_static=a.refused.mean(), refused_rule=b.refused.mean(), refused_change_by_year=yr,
             net_static=a.net_terminal_after_equip.mean(), net_rule=b.net_terminal_after_equip.mean())
    json.dump(s, open(OUT / "A_rule_summary.json", "w"), indent=1, default=float)
    return s


def build_parser():
    ap = argparse.ArgumentParser()
    ap.add_argument("part", nargs="?", default="all")
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--workers", type=int, default=14)
    ap.add_argument("--output-dir", default=str(OUT),
                    help="결과 경로 (기본값은 기존 reports/exp10_ops_twin)")
    return ap


def configure_output(path: str | Path) -> None:
    global OUT, RAW
    OUT = Path(path).resolve()
    RAW = OUT / "raw"
    os.environ["M12_EXP10_OUTPUT_DIR"] = str(OUT)
    RAW.mkdir(parents=True, exist_ok=True)


def reproducibility_hashes() -> dict:
    def sha256(path: Path) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    code = ("scripts/exp10_ops_twin.py", "scripts/exp9_storage_capacity.py",
            "src/battery_triage/m9_twin/network_twin.py", "src/battery_triage/m12_ops/ops_twin.py",
            "src/battery_triage/m10_network/network.py")
    inputs = ("data/derived/twin_pools/net_base.npz", "data/params/parameters.csv",
              "reports/exp5_centers.csv", "reports/exp5_plan.csv")
    return {"code_sha256": {name: sha256(ROOT / name) for name in code},
            "input_sha256": {name: sha256(ROOT / name) for name in inputs}}


def main(argv=None):
    a = build_parser().parse_args(argv)
    configure_output(a.output_dir)
    OUT.mkdir(parents=True, exist_ok=True); RAW.mkdir(exist_ok=True)
    nA, nB, nC, rB = (2, 1, 2, 3) if a.quick else (30, 3, 10, 10)
    commit = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=ROOT).stdout.strip()
    json.dump(dict(commit=commit, quick=a.quick, part=a.part, started=dt.datetime.now().isoformat(),
                   seed=SEED, output_dir=str(OUT),
                   repetitions=dict(A_paired=nA, B_reality=nB, B_forecast=rB, C_paired=nC),
                   **reproducibility_hashes()),
              open(OUT / f"manifest_{a.part}.json", "w"), indent=1)
    with mp.Pool(a.workers) as pool:
        if a.part in ("A", "all"):
            rows = pool.map(job_a, [(r, rule) for r in range(nA) for rule in (False, True)])
            print("A", analyse_a(rows), flush=True)
        if a.part in ("B", "all"):
            end = "2028-03-15" if a.quick else "2031-01-01"
            jobs = [(s, r, rB, end) for s in ("base", "surge", "outage") for r in range(nB)]
            for res in pool.imap_unordered(job_b, jobs):
                print("B done", res, flush=True)
            acc, sk, ld = analyse_b()
            lead_txt = (ld.groupby(["scen", "forecast"]).lead_days.describe().to_string() if len(ld)
                        else "no overflow onset in the window")
            print(acc.to_string(), sk.to_string(), lead_txt,
                  sep="\n", flush=True)
        if a.part == "Chold":                                      # holding cost x0.5 and x0 for the main plans
            jobs = [(rep, p, nC, None, h) for h in (2.75, 0.0) for rep in range(3)
                    for p in ("as_is", "bid_twice", "all_x1.5", "add_KECO_SH")]
            rows = [r for rr in pool.map(job_c, jobs) for r in rr]
            df = pd.DataFrame(rows)
            df.to_csv(OUT / "C_hold_rows.csv", index=False)
            out = []
            for h, g in df.groupby("hold"):
                b = g[g.plan == "as_is"].set_index(["rep", "r"])
                for plan, gg in g.groupby("plan"):
                    gg = gg.set_index(["rep", "r"])
                    m, lo, hi = ci((gg.net_total - b.net_total.loc[gg.index]) / gg.days)
                    out.append(dict(hold=h, plan=plan, gain_per_day=m, ci_low=lo, ci_high=hi,
                                    refused_mean=gg.refused.mean()))
            out = pd.DataFrame(out)
            out.to_csv(OUT / "C_hold_summary.csv", index=False)
            print(out.to_string(), flush=True)
        if a.part in ("C", "all"):
            _, I = _setup()
            jobs = [(rep, p, nC) + ((60,) if a.quick else ()) for rep in range(3 if not a.quick else 1)
                    for p in plans(I["storage"])]
            rows = [r for rr in pool.map(job_c, jobs) for r in rr]
            print(analyse_c(rows).to_string(), flush=True)


if __name__ == "__main__":
    main()
