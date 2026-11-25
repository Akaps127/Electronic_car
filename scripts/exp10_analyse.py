"""Experiment 10 follow-up analysis (decision #53): surge-window accuracy, warning lead vs a trend rule.

The early warning is compared with a rule an operator could run without a twin: extend the last 7 days of
yard growth 14 days ahead (center) or the national yard total (outsourcing starts only when every yard is full
under the reactive rule). Writes B_surge_window_accuracy.csv, B_yard_full_onsets.csv, B_outsourcing_onsets.csv.
Usage: uv run python scripts/exp10_analyse.py
"""
import pickle, glob, datetime as dt, numpy as np, pandas as pd
pd.set_option("display.width", 220)
D0 = dt.date(2027, 1, 1)
def day(s): return (dt.date.fromisoformat(s) - D0).days
fc = pd.read_csv("reports/exp10_ops_twin/B_forecast_rows.csv")
sw = fc[(fc.scen == "surge") & (fc.day >= day("2029-02-15")) & (fc.day < day("2029-06-15"))]
acc_sw = sw.groupby(["forecast", "lead"]).agg(mae=("abs_err", "mean"), cov=("in80", "mean"), n=("in80", "size"))
acc_sw.to_csv("reports/exp10_ops_twin/B_surge_window_accuracy.csv")
print("SURGE WINDOW accuracy\n", acc_sw)
# per-center in surge window, metro center
print(sw[sw.center == "KECO_SH"].groupby(["forecast", "lead"]).agg(mae=("abs_err", "mean"), bias=("q50", "mean"), real=("real", "mean")))
sw2 = sw.assign(err=sw.q50 - sw.real)
print("bias (pred-real) by forecast, surge window:\n", sw2.groupby(["forecast","lead"]).err.mean())
rows = []
for f in sorted(glob.glob("reports/exp10_ops_twin/raw/B_*.pkl")):
    r = pickle.load(open(f, "rb"))
    ref, daily, sto = r["refused"], r["daily"], np.array(r["storage"])
    dd = np.array([x["day"] for x in r["log"]])
    for j, cid in enumerate(r["ids"]):
        tj = np.sort(ref[ref[:, 1] == j, 0]) if len(ref) else np.array([])
        # occupancy-based onset: first day the yard reaches its limit after >= 28 days below it
        occ = np.array([daily[d][j] for d in sorted(daily)]); days = np.array(sorted(daily))
        full = occ >= sto[j]
        onsets = [days[k] for k in range(28, len(days)) if full[k] and not full[k-28:k].any()
                  and dd.min() + 7 <= days[k] <= dd.max() + 14]
        for o in onsets:
            def lead(warn):
                before = np.flatnonzero(dd <= o)
                if not len(before) or not warn[before[-1]]: return 0.0
                m = before[-1]
                while m - 1 >= 0 and warn[m - 1] and o - dd[m - 1] <= 21: m -= 1
                return float(o - dd[m])
            p_s = np.array([x["p14_s"][j] for x in r["log"]])  # refusal-based prob; also use occupancy band
            q_s = np.array([x["q_s14"][2, j] >= sto[j] for x in r["log"]])   # 90th pct of day-14 occupancy hits limit
            q_s7 = np.array([x["q_s7"][2, j] >= sto[j] for x in r["log"]])
            twin_warn = q_s | q_s7
            occd = {d: daily[d][j] for d in daily}
            trend = np.array([(occd[x] + 2 * (occd[x] - occd.get(x - 7, occd[x]))) >= sto[j] for x in dd])
            rows.append(dict(scen=r["scen"], rep=r["rep"], center=cid, onset=str(D0 + dt.timedelta(days=int(o))),
                             lead_twin=lead(twin_warn), lead_trend=lead(trend)))
L = pd.DataFrame(rows)
print(L.groupby("scen")[["lead_twin", "lead_trend"]].describe().T.round(1))
print("ALL onsets", len(L), "twin mean", L.lead_twin.mean().round(1), "trend mean", L.lead_trend.mean().round(1),
      "twin>trend", (L.lead_twin > L.lead_trend).sum(), "equal", (L.lead_twin == L.lead_trend).sum(), "twin<trend", (L.lead_twin < L.lead_trend).sum())
print(L.groupby("center")[["lead_twin","lead_trend"]].mean().round(1))
L.to_csv("reports/exp10_ops_twin/B_yard_full_onsets.csv", index=False)

# ---- outsourcing onsets
rows = []
for f in sorted(glob.glob("reports/exp10_ops_twin/raw/B_*.pkl")):
    r = pickle.load(open(f, "rb"))
    ref, daily, sto = r["refused"], r["daily"], np.array(r["storage"])
    dd = np.array([x["day"] for x in r["log"]])
    tot = {d: daily[d].sum() for d in daily}
    for j, cid in enumerate(r["ids"]):
        tj = np.sort(ref[ref[:, 1] == j, 0]) if len(ref) else np.array([])
        prev = -1e9
        for x in tj:
            if x - prev >= 28 and dd.min() + 7 <= x <= dd.max() + 14:
                def lead(warn):
                    before = np.flatnonzero(dd <= x)
                    if not len(before) or not warn[before[-1]]: return 0.0
                    m = before[-1]
                    while m - 1 >= 0 and warn[m - 1] and x - dd[m - 1] <= 21: m -= 1
                    return float(x - dd[m])
                tw = np.array([q["p14_s"][j] >= 0.5 for q in r["log"]])
                # trend on the national yard total (refusals start when every yard is full under the rule)
                tr = np.array([(tot[d] + 2 * (tot[d] - tot.get(d - 7, tot[d]))) >= sto.sum() for d in dd])
                tr_c = np.array([(daily[d][j] + 2 * (daily[d][j] - daily.get(d - 7, daily[d])[j])) >= sto[j] for d in dd])
                rows.append(dict(scen=r["scen"], rep=r["rep"], center=cid, onset=str(D0 + dt.timedelta(days=int(x))),
                                 lead_twin=lead(tw), lead_trend_nat=lead(tr), lead_trend_center=lead(tr_c)))
            prev = x
L = pd.DataFrame(rows)
print(L.groupby("scen")[["lead_twin", "lead_trend_nat", "lead_trend_center"]].mean().round(1))
print("n", len(L), "means", L[["lead_twin", "lead_trend_nat", "lead_trend_center"]].mean().round(1).to_dict())
print("twin > both", ((L.lead_twin > L.lead_trend_nat) & (L.lead_twin > L.lead_trend_center)).sum(),
      "twin >= max", (L.lead_twin >= L[["lead_trend_nat","lead_trend_center"]].max(axis=1)).sum(), "zero-lead twin", (L.lead_twin == 0).sum(),
      "zero-lead trend_nat", (L.lead_trend_nat == 0).sum())
print(L.onset.str[:7].value_counts().sort_index().to_dict())
L.to_csv("reports/exp10_ops_twin/B_outsourcing_onsets.csv", index=False)
