"""Sensitivity analysis (one-at-a-time + 2-D break-even map) with the light environment.

Each setting rebuilds the pack pool (posterior, VOI, true values) under the changed assumption, then evaluates
P0 (BMS or full test), P3, P4 on 2030 and 2033 (2 chambers), 20 episodes, common random numbers.
Run: uv run python scripts/sens_run.py
"""
import multiprocessing as mp

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

N_PACKS, EPIS = 1500, 20


def build_pool(seed=42, eco_kw=None, quick_scale=1.0, p_bms=0.414, sigma_mod=0.023, kwh=64.0):
    from battery_triage.m3_inflow.inflow import PackFactory, PackParams
    from battery_triage.m4_voi.voi import Economics, Posterior, voi, decide_now, realized_value, best_feasible
    from battery_triage.m7_simulation.sim import CHEM
    eco = Economics(kwh=kwh, **(eco_kw or {}))
    oof = pd.read_parquet("data/derived/m2_oof_predictions.parquet")
    fac = PackFactory(oof, ["LMO_10Ah", "NMC_21Ah", "LFP_35Ah", "LMO_25Ah", "LMO_26Ah"],
                      PackParams(p_bms=p_bms, sigma_mod=sigma_mod, kwh=kwh))
    rng = np.random.default_rng(seed)
    cols = {k: [] for k in ["p_rm", "p_ru", "s05", "s50", "s95", "voi_full", "ev_now", "chem_NMC", "chem_LFP",
                            "chem_LMO", "real_now", "real_best", "cost_pre", "has_bms"]}
    for i in range(N_PACKS):
        p = fac.draw(rng); chem = CHEM[p["dataset"]]
        q = p["q"]; q = q[2] + (q - q[2]) * quick_scale          # widen prediction error (decision #29)
        r = np.random.default_rng([seed, i])
        post = Posterior(q, r, K=500, sigma_mod=sigma_mod)
        pre = eco.c_quick
        if p["has_bms"]:
            post.update_bms(p["bms"], eco.sigma_bms); pre += eco.c_bms
        s = post.resample(r, 500)
        route, ev = decide_now(eco, chem, post)
        g = int(eco.grade(np.array([p["soh"]]))[0]); v = eco.route_values(chem)
        for k, val in dict(p_rm=post.w @ (post.s >= eco.theta_rm), p_ru=post.w @ (post.s >= eco.theta_ru),
                           s05=np.quantile(s, .05), s50=np.median(s), s95=np.quantile(s, .95),
                           voi_full=voi(eco, chem, post, r)["full"], ev_now=ev, chem_NMC=chem == "NMC",
                           chem_LFP=chem == "LFP", chem_LMO=chem == "LMO",
                           real_now=realized_value(eco, chem, route, p["soh"]),
                           real_best=eco.kwh * p["soh"] * best_feasible(v, np.array([g]))[0],
                           cost_pre=pre, has_bms=float(p["has_bms"])).items():
            cols[k].append(float(val))
    return {k: np.array(v) for k, v in cols.items()}, eco


def evaluate_setting(args):
    name, level, kw, env_kw = args
    from battery_triage.m3_inflow.inflow import regional_daily_rate
    from battery_triage.m8_rl.env import TriageEnv, evaluate
    pool, eco = build_pool(**kw)
    out = []
    for year in (2030, 2033):
        lam = regional_daily_rate(year)
        fn = lambda: TriageEnv(pool, lam, chambers=2, c_full=eco.c_full, **env_kw)
        res = {pol: [r["net_per_day"] for r in evaluate(fn, pol, episodes=EPIS)] for pol in ["P0", "P3", "P4"]}
        out.append(dict(param=name, level=level, year=year, **{f"net_{p}": np.mean(v) for p, v in res.items()},
                        gain_P3_vs_P0=float(np.mean(np.array(res["P3"]) - np.array(res["P0"]))),
                        gain_P4_vs_P0=float(np.mean(np.array(res["P4"]) - np.array(res["P0"])))))
    return out


if __name__ == "__main__":
    base = dict()
    R = 9.69                      # KECO reserve per actual kWh (F64)
    one = [("기준", "기준", {}, {}),
           ("재제조 경계", "0.80", dict(eco_kw=dict(theta_rm=0.80)), {}),
           ("재제조 경계", "0.70", dict(eco_kw=dict(theta_rm=0.70)), {}),
           ("빠른 검사 오차", "×1.5", dict(quick_scale=1.5), {}),
           ("검사 직접비", "×2", dict(eco_kw=dict(c_full=52.2, c_bms=36.4, c_quick=6.0)), {}),
           ("보관비", "×0.5", {}, dict(hold_day=2.75)),
           ("오판정 페널티", "×2", dict(eco_kw=dict(penalty_mult=2.0)), {}),
           ("오판정 페널티", "×5", dict(eco_kw=dict(penalty_mult=5.0)), {}),
           ("재사용 가치", "예정가 1배", dict(eco_kw=dict(v_ru=R)), {}),
           ("재사용 가치", "예정가 2.5배", dict(eco_kw=dict(v_ru=2.5 * R)), {}),
           ("재제조 가치", "비율 0.55", dict(eco_kw=dict(v_rm=108 * 0.55 - 37)), {}),
           ("재제조 가치", "비율 0.70", dict(eco_kw=dict(v_rm=108 * 0.70 - 37)), {}),
           ("BMS 가용률", "0", dict(p_bms=0.0), {}),
           ("BMS 가용률", "0.8", dict(p_bms=0.8), {}),
           ("모듈 편차", "0.01", dict(sigma_mod=0.01), {}),
           ("모듈 편차", "0.04", dict(sigma_mod=0.04), {}),
           ("팩 용량", "28 kWh", dict(kwh=28.0), {})]
    grid = []
    for m in [1.0, 1.5, 2.0, 2.5]:
        for ratio in [0.55, 0.60, 0.65, 0.70]:
            grid.append((f"grid|{m}|{ratio}", "", dict(eco_kw=dict(v_ru=m * R, v_rm=108 * ratio - 37)), {}))
    with mp.Pool(max(1, mp.cpu_count() - 2)) as pool:
        res = pool.map(evaluate_setting, one + grid, chunksize=1)
    rows = [r for rr in res for r in rr]
    df = pd.DataFrame(rows)
    one_df = df[~df.param.str.startswith("grid")]
    one_df.to_csv("reports/sens_1d.csv", index=False)
    g = df[df.param.str.startswith("grid") & (df.year == 2030)].copy()
    g["x"] = g.param.str.split("|").str[1].astype(float); g["y"] = g.param.str.split("|").str[2].astype(float)
    g["x_name"] = "재사용 가치 (공공 매각 예정가의 배수)"; g["y_name"] = "재제조 판매가 / 신품 EV 팩"
    g = g.rename(columns={"gain_P4_vs_P0": "gain_per_day"})
    g[["x", "y", "gain_per_day", "x_name", "y_name", "net_P0", "net_P4"]].to_csv("reports/sens_grid.csv", index=False)
    print(one_df.round(1).to_string(index=False)); print(g[["x", "y", "gain_per_day"]].round(0).to_string(index=False))

    from battery_triage import viz
    viz.setup()
    b = one_df[(one_df.year == 2030)]
    base_gain = float(b[b.param == "기준"].gain_P4_vs_P0.iloc[0])
    b = b[b.param != "기준"].assign(label=lambda x: x.param + " " + x.level).sort_values("gain_P4_vs_P0")
    fig, ax = plt.subplots(figsize=(7.6, 4.6))
    ax.barh(b.label, b.gain_P4_vs_P0, color=[viz.SEQ_BLUE[4] if v > 0 else viz.GRADE_COLORS["RC"] for v in b.gain_P4_vs_P0])
    ax.axvline(base_gain, color=viz.TEXT_SECONDARY, ls="--", lw=1.2)
    ax.text(base_gain, len(b) - 0.4, f" 기준 ${base_gain:,.0f}/일", fontsize=9, color=viz.TEXT_SECONDARY)
    ax.axvline(0, color=viz.TEXT_PRIMARY, lw=1)
    ax.set_xlabel("P4(제안) − P0(현행) 하루 순이익 차이 (USD), 2030년 체임버 2대")
    ax.grid(axis="y", visible=False); ax.grid(axis="x", visible=True)
    nneg = int((b.gain_P4_vs_P0 <= 0).sum())
    viz.titled(ax, "가정을 하나씩 바꿔도 제안 방식이 현행보다 낫다" if nneg == 0 else f"{nneg}개 조건에서 결론이 바뀐다",
               "한 번에 하나씩 바꾼 민감도 (20회 평균, 공통 난수)")
    viz.source_note(fig, "R-501 · reports/sens_1d.csv")
    viz.save(fig, "fig5-40_sensitivity_tornado")

    piv = g.pivot(index="y", columns="x", values="gain_per_day")
    fig, ax = plt.subplots(figsize=(6.6, 4.4))
    vmax = np.abs(piv.values).max()
    from matplotlib.colors import LinearSegmentedColormap
    cmap = LinearSegmentedColormap.from_list("div", [viz.DIVERGING[-1], viz.DIVERGING[3], viz.DIVERGING[0]])
    im = ax.imshow(piv.values, origin="lower", cmap=cmap, vmin=-vmax, vmax=vmax, aspect="auto")
    ax.set_xticks(range(len(piv.columns)), [f"{x:.1f}배" for x in piv.columns])
    ax.set_yticks(range(len(piv.index)), [f"{y:.2f}" for y in piv.index])
    for i in range(piv.shape[0]):
        for j in range(piv.shape[1]):
            ax.text(j, i, f"{piv.values[i, j]:,.0f}", ha="center", va="center", fontsize=8.5, color=viz.TEXT_PRIMARY)
    ax.set_xlabel("재사용 가치 (공공 매각 예정가의 배수)"); ax.set_ylabel("재제조 판매가 / 신품 EV 팩"); ax.grid(False)
    fig.colorbar(im, ax=ax, label="P4 − P0 (USD/일)")
    viz.titled(ax, "손익분기 지도: 파란 칸에서 제안 방식이 더 번다", "2030년 수도권 공공 물량, 체임버 2대")
    viz.source_note(fig, "R-502 · reports/sens_grid.csv")
    viz.save(fig, "fig5-41_breakeven_map")
