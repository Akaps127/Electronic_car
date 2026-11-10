"""Experiment 2-b: value of disassembly (M5) by labour and automation, 2030 Seoul-metro public inflow.

Each day: Poisson arrivals; each pack is graded at pack level (true pack SOH, best feasible route);
M5 chooses P/M/C per pack from expected values (quick-test posterior), realized with true modules.
Run: uv run python scripts/exp2b_disassembly.py
"""
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

from battery_triage import viz
from battery_triage.m3_inflow.inflow import PackFactory, regional_daily_rate
from battery_triage.m4_voi.voi import Economics, sample_mean_from_quantiles, best_feasible
from battery_triage.m5_disassembly_milp.milp import Labour, expected_level_values, solve_day, unit_value
from battery_triage.m7_simulation.sim import CHEM

eco = Economics()
oof = pd.read_parquet("data/derived/m2_oof_predictions.parquet")
fac = PackFactory(oof, ["LMO_10Ah", "NMC_21Ah", "LFP_35Ah", "LMO_25Ah", "LMO_26Ah"])
lam = regional_daily_rate(2030)
DAYS, NM, SIG_C = 60, 24, 0.01

rng = np.random.default_rng(42)
days = []
for d in range(DAYS):
    packs = [fac.draw(rng) for _ in range(rng.poisson(lam))]
    days.append(packs)

rows = []
for workers in [0, 1, 2, 3]:
    for auto in [False, True]:
        lab = Labour(workers=workers, automation=auto)
        ev_rng = np.random.default_rng(7)
        tot_base, tot_opt, n_m, n_c, n = 0.0, 0.0, 0, 0, 0
        for packs in days:
            W, T, real = [], [], []
            for p in packs:
                chem = CHEM[p["dataset"]]
                v = eco.route_values(chem); g = int(eco.grade(np.array([p["soh"]]))[0])
                pack_val = float(eco.kwh * p["soh"] * best_feasible(v, np.array([g]))[0])
                mu_s = sample_mean_from_quantiles(p["q"], ev_rng.random(300))
                e = expected_level_values(eco, chem, pack_val, mu_s, NM, 0.023, SIG_C, ev_rng)
                W.append([e["P"], e["M"] - lab.cost("M", NM), e["C"] - lab.cost("C", NM)])
                T.append([lab.time("P"), lab.time("M"), lab.time("C")])
                mods = p["modules"]
                cells = mods[:, None] + ev_rng.normal(0, SIG_C, (NM, 4))
                real.append([pack_val,
                             unit_value(eco, chem, mods, np.full(NM, eco.kwh / NM)).sum() - lab.cost("M", NM),
                             unit_value(eco, chem, np.clip(cells, 0, 1.05), np.full((NM, 4), eco.kwh / NM / 4)).sum()
                             - lab.cost("C", NM)])
            if not packs:
                continue
            W, T, real = np.array(W), np.array(T), np.array(real)
            lv, _ = solve_day(W, T, lab.minutes)
            tot_base += real[:, 0].sum()
            tot_opt += real[np.arange(len(lv)), lv].sum()
            n_m += int((lv == 1).sum()); n_c += int((lv == 2).sum()); n += len(lv)
        rows.append(dict(workers=workers, automation=auto, value_per_day=tot_opt / DAYS,
                         uplift_per_day=(tot_opt - tot_base) / DAYS, share_module=n_m / n, share_cell=n_c / n))
r = pd.DataFrame(rows)
r.to_csv("reports/exp2b_disassembly.csv", index=False)
print(r.round(3).to_string(index=False))

viz.setup()
fig, ax = plt.subplots(figsize=(7.4, 4.0))
for auto, col, lab in [(False, viz.SEQ_BLUE[3], "수작업"), (True, viz.HIGHLIGHT[1], "분해 자동화 (비용 −43.75%)")]:
    s = r[r.automation == auto]
    ax.plot(s.workers, s.uplift_per_day, marker="o", color=col, lw=2.2, label=lab)
    for x, y, sh in zip(s.workers, s.uplift_per_day, s.share_module):
        if x == 0:
            continue
        top = r.uplift_per_day.max()
        ax.text(x + (-0.06 if auto else 0.06), y + (0.07 if auto else -0.10) * top, f"분해 {sh:.0%}",
                ha="right" if auto else "left", va="center", fontsize=8.5, color=col)
top = r.uplift_per_day.max()
ax.set_ylim(-0.08 * top, 1.25 * top)
ax.set_xticks([0, 1, 2, 3]); ax.set_xlabel("분해 작업자 수 (하루 8시간)")
ax.set_ylabel("분해로 늘어난 하루 가치 (USD)")
man = r[~r.automation].set_index("workers").uplift_per_day
viz.titled(ax, f"작업자를 늘릴수록 분해 이득이 커지지만 증가 폭은 줄어든다 (1명 \\${man[1]:,.0f} → 3명 \\${man[3]:,.0f})",
           "2030년 수도권 공공 물량, 팩마다 '통째 / 모듈 / 셀'을 정수계획으로 선택, 모듈 검사 24 × 10분 포함 (60일 평균)")
ax.legend(loc="lower right", fontsize=9)
viz.source_note(fig, "R-201 · Lander 2023 · F44 · 결정 #26·#35")
viz.save(fig, "fig5-10_disassembly_value")
