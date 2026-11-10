"""Experiment 3/4: when does a smarter policy pay off? Rules (P3, P4) vs PPO (P5) in the light environment.

1) pool: 4,000 packs with posterior features and true values (M3 + M4)  -> data/derived/m8_pool.npz
2) rules over scenarios (year x chambers), 30 episodes each, common random numbers
3) PPO on the congested scenarios, learning curve + evaluation (G4: converged and >= P3)
Run: uv run python scripts/exp4_rl.py
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

from battery_triage import viz
from battery_triage.m3_inflow.inflow import PackFactory, regional_daily_rate
from battery_triage.m4_voi.voi import Economics, Posterior, voi, decide_now, realized_value, best_feasible
from battery_triage.m7_simulation.sim import CHEM
from battery_triage.m8_rl.env import TriageEnv, evaluate

eco = Economics()
POOL = Path("data/derived/m8_pool.npz")
if not POOL.exists():
    oof = pd.read_parquet("data/derived/m2_oof_predictions.parquet")
    fac = PackFactory(oof, ["LMO_10Ah", "NMC_21Ah", "LFP_35Ah", "LMO_25Ah", "LMO_26Ah"])
    rng = np.random.default_rng(42)
    rows = []
    for i in range(4000):
        p = fac.draw(rng); chem = CHEM[p["dataset"]]
        r = np.random.default_rng([42, i])
        post = Posterior(p["q"], r, K=600)
        pre = eco.c_quick
        if p["has_bms"]:
            post.update_bms(p["bms"], eco.sigma_bms); pre += eco.c_bms
        s = post.resample(r, 600)
        route, ev = decide_now(eco, chem, post)
        g = int(eco.grade(np.array([p["soh"]]))[0]); v = eco.route_values(chem)
        rows.append(dict(p_rm=float(post.w @ (post.s >= eco.theta_rm)), p_ru=float(post.w @ (post.s >= eco.theta_ru)),
                         s05=float(np.quantile(s, .05)), s50=float(np.median(s)), s95=float(np.quantile(s, .95)),
                         voi_full=voi(eco, chem, post, r)["full"], ev_now=ev,
                         chem_NMC=float(chem == "NMC"), chem_LFP=float(chem == "LFP"), chem_LMO=float(chem == "LMO"),
                         real_now=realized_value(eco, chem, route, p["soh"]),
                         real_best=float(eco.kwh * p["soh"] * best_feasible(v, np.array([g]))[0]),
                         cost_pre=pre, has_bms=float(p["has_bms"])))
    df = pd.DataFrame(rows)
    np.savez(POOL, **{c: df[c].to_numpy() for c in df.columns})
pool = dict(np.load(POOL))

# ---- 2) rules across congestion scenarios
scen = [(y, k) for y in (2030, 2031, 2033) for k in (1, 2, 3)]
rule_rows = []
for y, k in scen:
    lam = regional_daily_rate(y)
    fn = lambda: TriageEnv(pool, lam, chambers=k)
    for pol in ["NEVER", "P0", "P3", "P4"]:
        for e, r in enumerate(evaluate(fn, pol, episodes=30)):
            rule_rows.append(dict(year=y, chambers=k, policy=pol, ep=e, **r))
rules = pd.DataFrame(rule_rows)

# ---- 3) PPO on selected scenarios
from stable_baselines3 import PPO
from stable_baselines3.common.monitor import Monitor

rl_rows, curves = [], {}
for y, k in [(2030, 2), (2033, 2), (2033, 1)]:
    lam = regional_daily_rate(y)
    env = Monitor(TriageEnv(pool, lam, chambers=k))
    model = PPO("MlpPolicy", env, n_steps=2048, batch_size=256, learning_rate=3e-4, gamma=0.999,
                ent_coef=0.0, seed=0, verbose=0)
    model.learn(total_timesteps=300_000)
    curves[(y, k)] = np.array(env.get_episode_rewards()) * 1000 / 365      # USD/day per training episode (episode = 365 days, D-09)
    pol = lambda o, m=model: m.predict(o, deterministic=True)[0]
    for e, r in enumerate(evaluate(lambda: TriageEnv(pool, lam, chambers=k), pol, episodes=30)):
        rl_rows.append(dict(year=y, chambers=k, policy="P5", ep=e, **r))
    model.save(f"data/derived/m8_ppo_{y}_k{k}")
allr = pd.concat([rules, pd.DataFrame(rl_rows)])
allr.to_csv("reports/exp4_rl_vs_rules.csv", index=False)
json.dump({f"{y}_k{k}": c.tolist() for (y, k), c in curves.items()}, open("reports/exp4_learning_curves.json", "w"))

summ = allr.groupby(["year", "chambers", "policy"]).agg(net=("net_per_day", "mean"), sd=("net_per_day", "std"),
                                                       tested=("tested_share", "mean")).reset_index()
summ["ci"] = 1.96 * summ.sd / np.sqrt(30)
print(summ.round(1).to_string(index=False))

# paired differences vs P3 (CRN: same episode seeds)
piv = allr.pivot_table(index=["year", "chambers", "ep"], columns="policy", values="net_per_day")
diffs = []
for (y, k), g in piv.groupby(level=[0, 1]):
    for pol in ["P3", "P4", "P5"]:
        if pol in g and g[pol].notna().all():
            d = g[pol] - g["P0"]
            diffs.append(dict(year=y, chambers=k, policy=pol, base="P0", diff=d.mean(), ci=1.96 * d.std(ddof=1) / np.sqrt(len(d))))
    for base in ["P3", "P4"]:
        if "P5" in g and g["P5"].notna().all():
            d = g["P5"] - g[base]
            diffs.append(dict(year=y, chambers=k, policy="P5", base=base, diff=d.mean(), ci=1.96 * d.std(ddof=1) / np.sqrt(len(d))))
diffs = pd.DataFrame(diffs); diffs.to_csv("reports/exp4_paired_diffs.csv", index=False)
print(diffs.round(1).to_string(index=False))

# ---- figures
viz.setup()
fig, ax = plt.subplots(figsize=(7.6, 4.0))
for (y, k), col in zip(curves, [viz.SEQ_BLUE[3], viz.HIGHLIGHT[0], viz.HIGHLIGHT[1]]):
    c = curves[(y, k)]
    sm = pd.Series(c).rolling(10, min_periods=1).mean()
    ax.plot(sm.values, color=col, lw=2, label=f"{y}년, 체임버 {k}대")
    p4 = summ[(summ.year == y) & (summ.chambers == k) & (summ.policy == "P4")].net.iloc[0]
    ax.axhline(p4, color=col, ls=":", lw=1.2)
ax.set_xlabel("학습 에피소드 (1개 = 365일)"); ax.set_ylabel("하루 순이익 (USD, 10개 이동평균)")
viz.titled(ax, "강화학습 학습 곡선", "점선 = 같은 조건의 혼잡 인지 규칙(P4)")
ax.legend(loc="lower right", fontsize=9)
viz.source_note(fig, "R-401 · PPO (stable-baselines3) · 결정 #6")
viz.save(fig, "fig5-30_rl_learning_curve")

fig, ax = plt.subplots(figsize=(7.8, 4.2))
labels, xs = [], []
for j, (y, k) in enumerate(scen):
    for m, (pol, col) in enumerate([("P3", viz.POLICY_COLORS["P3"]), ("P4", viz.POLICY_COLORS["P4"]), ("P5", viz.POLICY_COLORS["P5"])]):
        row = diffs[(diffs.year == y) & (diffs.chambers == k) & (diffs.policy == pol) & (diffs.base == "P0")]
        if row.empty:
            continue
        x = j + (m - 1) * 0.25
        ax.errorbar(x, row["diff"].iloc[0], yerr=row["ci"].iloc[0], fmt="o", color=col, ms=6,
                    label={"P3": "P3 정보가치(혼잡 무시)", "P4": "P4 혼잡 인지 규칙", "P5": "P5 강화학습"}[pol])
    labels.append(f"{y}\n{k}대")
ax.axhline(0, color=viz.TEXT_SECONDARY, lw=1)
ax.set_xticks(range(len(scen)), labels); ax.set_ylabel("현행 P0 대비 하루 순이익 차이 (USD, 95% CI)")
viz.titled(ax, "체임버가 모자랄수록 혼잡을 아는 정책의 이득이 커진다", "같은 배터리·같은 순서로 비교 (공통 난수 30회), 경량 환경")
h, l = ax.get_legend_handles_labels(); ax.legend(dict(zip(l, h)).values(), dict(zip(l, h)).keys(), fontsize=9, loc="upper left")
viz.source_note(fig, "R-402 · 실험 3")
viz.save(fig, "fig5-31_coupling_vs_gain")
