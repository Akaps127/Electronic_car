"""fig1-03: yearly regional (수도권) public inflow vs chamber capacity of the 2023 practice."""
import numpy as np
import matplotlib.pyplot as plt

from battery_triage import viz
from battery_triage.m3_inflow.inflow import regional_daily_rate, PUBLIC_KNOWN

viz.setup()
years = np.arange(2025, 2034)
rate = np.array([regional_daily_rate(y) for y in years])
kind = ["실적" if y == 2025 else ("공단 전망" if y in PUBLIC_KNOWN else "보간") for y in years]
col = {"실적": viz.SEQ_BLUE[5], "공단 전망": viz.SEQ_BLUE[4], "보간": viz.SEQ_BLUE[2]}
fig, ax = plt.subplots(figsize=(7.6, 4.0))
for k in ["실적", "보간", "공단 전망"]:
    m = np.array([x == k for x in kind])
    ax.bar(years[m], rate[m], width=0.62, color=col[k], label=k)
for x, v in zip(years, rate):
    ax.text(x, v + 0.3, f"{v:.1f}", ha="center", fontsize=9, color=viz.TEXT_PRIMARY)
ax.axhline(4, color=viz.GRADE_COLORS["RC"], lw=1.6, ls="--")
ax.text(2024.62, 4.3, "체임버 2대 전수 정밀검사\n처리 능력 = 하루 4개", fontsize=9,
        color=viz.GRADE_COLORS["RC"], va="bottom")
ax.set_xticks(years); ax.set_ylabel("수도권 거점 하루 평균 유입 (개)"); ax.set_ylim(0, 18)
first = int(years[np.argmax(rate > 4)])
viz.titled(ax, f"{first}년이면 들어오는 배터리가 지금 방식의 처리 능력을 넘는다",
           "공공 반납 배터리 발생(2025 실적 1,508 → 2030 공단 전망 9,658) × 수도권 비중 0.365")
ax.legend(loc="upper left", fontsize=9, bbox_to_anchor=(0, 0.98))
viz.source_note(fig, "F51·F52·F31, 결정 #3·#5")
viz.save(fig, "fig1-03_inflow_vs_capacity")
print("crossover", first)
