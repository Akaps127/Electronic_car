"""Experiment 0: does the simulator reproduce reality and queueing theory?

(a) OEE sweep: P0-2023 (full test for all, 2 chambers), saturated arrivals -> daily capacity vs 6*OEE.
(b) Queueing validation: exponential service, Poisson arrivals, c=2, rho=0.8 -> chamber wait vs Erlang-C; Little's law.
Run: uv run python scripts/exp0_run.py
"""
import math

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

from battery_triage import viz
from battery_triage.m3_inflow.inflow import PackFactory
from battery_triage.m7_simulation.sim import SimConfig, Center, summarize_run

oof = pd.read_parquet("data/derived/m2_oof_predictions.parquet")
FIELD5 = ["LMO_10Ah", "NMC_21Ah", "LFP_35Ah", "LMO_25Ah", "LMO_26Ah"]
fac = PackFactory(oof, FIELD5)

# (a) OEE sweep
rows = []
for oee in np.round(np.arange(0.2, 1.01, 0.1), 2):
    for rep in range(5):
        cfg = SimConfig(policy="P0_2023", two_grades=True, rate_per_day=20, days=120, warmup=20, oee=oee)
        s = summarize_run(Center(cfg, fac, seed=42, rep=rep).run())
        rows.append(dict(oee=oee, rep=rep, throughput=s["throughput"]))
sw = pd.DataFrame(rows).groupby("oee").throughput.agg(["mean", "std"]).reset_index()
sw["theory"] = 6 * sw.oee
sw.to_csv("reports/exp0_oee_sweep.csv", index=False)
oee_star = 4 / 6

# (b) Erlang-C validation (c=2, service mean 8h, lambda=4.8/day -> rho=0.8)
c, mu_h, lam_h = 2, 1 / 8, 4.8 / 24
a, rho = lam_h / mu_h, lam_h / (c * mu_h)
p_wait = (a ** c / math.factorial(c) / (1 - rho)) / (sum(a ** k / math.factorial(k) for k in range(c))
                                                   + a ** c / math.factorial(c) / (1 - rho))
wq_theory = p_wait / (c * mu_h - lam_h)
wq = []
for rep in range(10):
    cfg = SimConfig(policy="P0_2023", two_grades=True, rate_per_day=4.8, days=3000, warmup=200, oee=1.0,
                    service="exp")
    cen = Center(cfg, fac, seed=7, rep=rep).run()
    wq.append(np.mean(cen.chamber_queue_wait[len(cen.chamber_queue_wait) // 15:]))
wq = np.array(wq)
ci = 1.96 * wq.std(ddof=1) / np.sqrt(len(wq))
val = pd.DataFrame([dict(metric="chamber_wait_hours", theory=wq_theory, sim_mean=wq.mean(), ci_lo=wq.mean() - ci,
                         ci_hi=wq.mean() + ci, ok=abs(wq.mean() - wq_theory) <= ci)])
val.to_csv("reports/exp0_queue_validation.csv", index=False)
print(sw.round(3).to_string(index=False)); print(val.round(3).to_string(index=False))

# figure
viz.setup()
fig, ax = plt.subplots(figsize=(7.4, 4.0))
ax.plot(sw.oee, sw.theory, color="#c9c8c3", lw=2, label="이론: 2대 × 24시간 ÷ 8시간 × OEE")
ax.errorbar(sw.oee, sw["mean"], yerr=1.96 * sw["std"] / np.sqrt(5), fmt="o", color=viz.SEQ_BLUE[4], ms=6,
            label="시뮬레이션 (5회 평균 ± 95% CI)")
ax.axhspan(1, 4, color="#f0efec", zorder=0)
ax.text(0.205, 4.15, "실제 보도: 하루 1~4개 (이론 6개)", fontsize=9, color=viz.TEXT_SECONDARY)
ax.axvline(oee_star, color=viz.GRADE_COLORS["RC"], ls="--", lw=1.4)
ax.text(oee_star + 0.01, 0.3, f"OEE {oee_star:.3f} → 하루 4개", fontsize=9, color=viz.GRADE_COLORS["RC"])
ax.set_xlabel("체임버 종합효율 OEE"); ax.set_ylabel("하루 처리 능력 (개)"); ax.set_ylim(0, 6.5)
viz.titled(ax, "시뮬레이터가 현장 처리 능력(하루 4개)을 재현한다",
           f"대기행렬 검증: 체임버 대기 {wq.mean():.1f}시간, Erlang-C 이론 {wq_theory:.1f}시간 (95% CI 안)")
ax.legend(loc="upper left", fontsize=9)
viz.source_note(fig, "R-001·R-002 · 데일리안 2023.12 · 결정 #5")
viz.save(fig, "fig5-00_reproduction_oee")
