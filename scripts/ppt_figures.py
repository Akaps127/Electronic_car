"""Figures made for the presentation (presentation/figures_new/). Data figures use project results;
diagrams carry no numbers beyond the fact-ledger values written on them.
Run: uv run python scripts/ppt_figures.py
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

from battery_triage import viz
from battery_triage.m4_voi.voi import Economics, Posterior, voi, decide_now

OUT = "presentation/figures_new"
G = viz.GRADE_COLORS
INK, SUB, GRID = viz.TEXT_PRIMARY, viz.TEXT_SECONDARY, viz.GRID
PROP = viz.CATEGORICAL[3]          # proposal color (P4 in the report)
BASE = viz.BASELINE_GRAY
VIOLET, GREEN = viz.HIGHLIGHT


def box(ax, x, y, w, h, text, fc="#ffffff", ec=GRID, lw=1.4, fs=10, color=INK, weight="normal"):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.06",
                                fc=fc, ec=ec, lw=lw))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs, color=color, weight=weight,
            linespacing=1.35)


def arrow(ax, x0, y0, x1, y1, color=SUB, lw=1.6, style="-|>", rad=0.0):
    ax.add_patch(FancyArrowPatch((x0, y0), (x1, y1), arrowstyle=style, mutation_scale=14, color=color, lw=lw,
                                 connectionstyle=f"arc3,rad={rad}"))


def canvas(w=10, h=4):
    fig, ax = plt.subplots(figsize=(w, h))
    ax.set_xlim(0, w)
    ax.set_ylim(0, h)
    ax.axis("off")
    return fig, ax


# ---------------------------------------------------------------- p02 grade band + misgrade cost
def p02_grades():
    fig, ax = canvas(10, 3.6)
    x0, x1 = 0.6, 9.4
    sc = lambda s: x0 + (s - 0.4) / 0.6 * (x1 - x0)
    for lo, hi, k in [(0.4, 0.6, "RC"), (0.6, 0.85, "RU"), (0.85, 1.0, "RM")]:
        ax.add_patch(plt.Rectangle((sc(lo), 2.0), sc(hi) - sc(lo), 0.8, fc=G[k], ec="white", lw=2))
        name = {"RC": "재활용\n녹여서 금속 회수", "RU": "재사용\nESS 등 다른 용도", "RM": "재제조\n손봐서 다시 차에"}[k]
        ax.text((sc(lo) + sc(hi)) / 2, 2.4, name, ha="center", va="center", color="white", fontsize=10, weight="bold")
    for s in [0.4, 0.6, 0.85, 1.0]:
        ax.text(sc(s), 1.8, f"{s:.2f}", ha="center", va="top", fontsize=10, color=INK)
    ax.text(x0, 3.2, "건강도 SOH = 지금 담을 수 있는 용량 ÷ 새것일 때 용량", fontsize=11, color=INK, weight="bold")
    box(ax, 0.6, 0.15, 4.2, 1.0, "높게 잘못 판정하면\n상향 사용 금지 위반(F05) · 구매자 재검사 64만 원(F17)",
        fc="#fdecea", ec=viz.DIVERGING[5], fs=9.5)
    box(ax, 5.2, 0.15, 4.2, 1.0, "낮게 잘못 판정하면\n받을 돈을 잃음 · 코나 1개 경매 예정가 83.5만~144.4만 원(F69)",
        fc="#eaf2fc", ec=viz.SEQ_BLUE[4], fs=9.5)
    viz.save(fig, "p02_grade_band", OUT)
    plt.close(fig)


# ---------------------------------------------------------------- p03 two evaluation methods
def p03_methods():
    fig, axs = plt.subplots(1, 2, figsize=(10, 3.6), gridspec_kw={"width_ratios": [1.15, 1]})
    ax = axs[0]
    t = np.linspace(0, 8, 400)
    v = np.where(t < 4, 3.0 + 1.2 * (1 - np.exp(-t / 1.2)), 4.2 - 1.2 * (1 - np.exp(-(t - 4) / 1.6)) - 0.15 * (t - 4) / 4)
    ax.plot(t, v, color=G["RM"])
    ax.axvspan(0, 4, color=viz.SEQ_BLUE[0], alpha=0.6, lw=0)
    ax.text(2, 4.45, "끝까지 충전", ha="center", fontsize=9.5, color=INK)
    ax.text(6, 4.45, "끝까지 방전하며\n나오는 전기 양을 셈", ha="center", fontsize=9.5, color=INK)
    ax.set_xlim(0, 8)
    ax.set_ylim(2.6, 4.9)
    ax.set_xlabel("시간 (약 8시간)")
    ax.set_yticks([])
    ax.set_ylabel("전압 (개념도)")
    viz.titled(ax, "① 전기적 방식 (정밀검사)", "체임버에 넣고 완전 충방전 · 기준 측정 KC10031")
    ax = axs[1]
    ax.axis("off")
    ax.set_xlim(0, 5)
    ax.set_ylim(0, 4)
    box(ax, 0.2, 1.6, 1.8, 1.2, "배터리 팩\n(BMS = 관리 컴퓨터,\n주행 기록 저장)", fs=9)
    box(ax, 3.0, 1.6, 1.8, 1.2, "진단기\n기록으로\n건강도 계산", fs=9)
    arrow(ax, 2.05, 2.2, 2.95, 2.2)
    ax.text(2.5, 2.4, "연결", ha="center", fontsize=8.5, color=SUB)
    ax.text(0.2, 3.55, "② S/W 방식 (BMS 신속평가)", fontsize=13, weight="bold", color=INK)
    ax.text(0.2, 3.2, "1시간 이내 · 오차 약 2% (F11)", fontsize=9, color=SUB)
    ax.text(0.2, 0.9, "제조사 데이터가 있어야 함\n29종 중 국산 12종만 가능 (F12)", fontsize=9.5, color=viz.DIVERGING[5])
    fig.tight_layout()
    viz.save(fig, "p03_two_methods", OUT)
    plt.close(fig)


# ---------------------------------------------------------------- p04 returns per year + backlog
def p04_returns():
    yrs = ["2022", "2023", "2024", "2025", "2026.1~8"]
    scrap = [908, 958, 931, 1508, 882]
    coll = [426, 378, 800, 1323, 778]
    fig, axs = plt.subplots(1, 2, figsize=(10, 3.6), gridspec_kw={"width_ratios": [1.6, 1]})
    ax = axs[0]
    x = np.arange(len(yrs))
    ax.bar(x - 0.2, scrap, 0.38, color=BASE, label="반납 대상 폐차(말소)")
    ax.bar(x + 0.2, coll, 0.38, color=G["RM"], label="회수")
    for i in range(len(yrs)):
        ax.text(x[i] - 0.2, scrap[i] + 25, f"{scrap[i]:,}", ha="center", fontsize=8.5, color=INK)
        ax.text(x[i] + 0.2, coll[i] + 25, f"{coll[i]:,}", ha="center", fontsize=8.5, color=INK)
    ax.set_xticks(x, yrs)
    ax.set_ylim(0, 1750)
    ax.legend(loc="upper left")
    viz.titled(ax, "공공 반납 배터리는 1년에 1,500개 남짓", "연도별 말소·회수 대수 (국감 자료, F51)")
    ax = axs[1]
    ax.barh([0], [1205], color=GRID, height=0.5)
    ax.barh([0], [966], color=viz.DIVERGING[5], height=0.5)
    ax.text(966 / 2, 0, "미평가 966개\n(80%)", ha="center", va="center", color="white", weight="bold", fontsize=10)
    ax.text(966 + 120, 0, "평가\n239", ha="center", va="center", color=INK, fontsize=9)
    ax.set_xlim(0, 1300)
    ax.set_yticks([])
    ax.grid(False)
    viz.titled(ax, "그런데 보관분의 80%가 미평가", "2025.8 보관 1,205개 (F13)")
    fig.tight_layout()
    viz.source_note(fig, "F13, F51")
    viz.save(fig, "p04_returns_backlog", OUT)
    plt.close(fig)


def p04_chain():
    fig, ax = canvas(10, 2.4)
    items = [("수입차 등은\nBMS를 못 읽음", "정보 병목 (F12)"), ("8시간 정밀검사로\n몰림", ""), ("체임버 2대\n하루 1~4개", "설비 병목 (F79, F10)"),
             ("미평가 적체\n80%", "(F13)"), ("보관·물류비 증가\n판매 지연", "")]
    w, gap = 1.7, 0.33
    for i, (t, s) in enumerate(items):
        x = 0.15 + i * (w + gap)
        box(ax, x, 0.8, w, 1.0, t, fc="#ffffff" if i < 3 else "#fdecea", ec=GRID if i < 3 else viz.DIVERGING[5], fs=9.5)
        if s:
            ax.text(x + w / 2, 0.55, s, ha="center", fontsize=8.5, color=SUB)
        if i < len(items) - 1:
            arrow(ax, x + w + 0.02, 1.3, x + w + gap - 0.02, 1.3)
    ax.text(0.15, 2.1, "왜 막히나", fontsize=12, weight="bold", color=INK)
    viz.save(fig, "p04_bottleneck_chain", OUT)
    plt.close(fig)


# ---------------------------------------------------------------- p05 volume + law timeline
def p05_volume():
    fig, axs = plt.subplots(2, 1, figsize=(10, 4.6), gridspec_kw={"height_ratios": [2.4, 1]})
    ax = axs[0]
    yrs = ["2025", "2030", "2033 (추정)"]
    vals = [8321, 107500, 177000]
    cols = [BASE, G["RM"], viz.SEQ_BLUE[1]]
    ax.bar(range(3), vals, color=cols, width=0.55)
    for i, v in enumerate(vals):
        ax.text(i, v + 4000, f"{v:,}개", ha="center", fontsize=10, color=INK, weight="bold")
    ax.axhline(170000, color=SUB, lw=1, ls="--")
    ax.text(2.35, 173000, "국토부 담당자 2030~31 예상 약 17만 (F75)", va="bottom", ha="left", fontsize=8.5, color=SUB)
    ax.set_xticks(range(3), yrs)
    ax.set_ylim(0, 205000)
    ax.set_yticks([0, 50000, 100000, 150000, 200000], ["0", "5만", "10만", "15만", "20만"])
    ax.set_xlim(-0.5, 3.4)
    viz.titled(ax, "차에서 나오는 배터리는 2030년까지 13배", "전국 배출 전망 (F30, 2033은 결정 #41 추정)")
    ax = axs[1]
    ax.axis("off")
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 1.6)
    ax.plot([0.3, 9.7], [0.8, 0.8], color=GRID, lw=3)
    ev = [(0.6, "2024.11", "BMS 신속평가\n장비 도입"), (2.6, "2026.5", "사용후배터리법\n제정"), (4.5, "2026.10", "포항 자동평가\n센터 개관"),
          (6.6, "2027.5.27", "떼기 전\n성능평가 의무"), (8.6, "2027.7.1", "3등급 판정\n시행")]
    for x, d, t in ev:
        hot = d.startswith("2027")
        ax.plot(x, 0.8, "o", color=viz.DIVERGING[5] if hot else G["RM"], ms=9)
        ax.text(x, 1.05, d, ha="center", fontsize=9, weight="bold", color=INK)
        ax.text(x, 0.55, t, ha="center", va="top", fontsize=8.5, color=SUB)
    fig.tight_layout()
    viz.source_note(fig, "F01, F02, F11, F30, F74, F75, F77")
    viz.save(fig, "p05_volume_timeline", OUT)
    plt.close(fig)


# ---------------------------------------------------------------- p06 pipeline
def p06_pipeline():
    fig, ax = canvas(11, 3.4)
    steps = [("① 예측", "빠른 검사(펄스)로\n건강도 범위 예측"), ("② 판단", "정밀검사를 할지\n정보가치로 판단"),
             ("③ 최적화", "기계 시간의 값 λ\n계산 (쌍대값)"), ("④ 검증", "센터를 컴퓨터로\n재현해 7년 운영"),
             ("⑤ 전국", "센터 5곳·시도 17곳\n네트워크로 확장")]
    w, gap = 1.85, 0.3
    for i, (h, t) in enumerate(steps):
        x = 0.25 + i * (w + gap)
        box(ax, x, 1.2, w, 1.4, "", fc="#ffffff", ec=G["RM"] if i < 3 else GRID, lw=1.8)
        ax.text(x + w / 2, 2.3, h, ha="center", fontsize=12, weight="bold", color=INK)
        ax.text(x + w / 2, 1.75, t, ha="center", va="center", fontsize=9.5, color=SUB, linespacing=1.4)
        if i < 4:
            arrow(ax, x + w + 0.02, 1.9, x + w + gap - 0.02, 1.9)
    x2 = 0.25 + 1 * (w + gap) + w / 2
    x3 = 0.25 + 2 * (w + gap) + w / 2
    arrow(ax, x3, 1.15, x2, 1.15, color=PROP, lw=2.2, rad=-0.45)
    ax.text((x2 + x3) / 2, 0.45, "λ를 넘겨줌", ha="center", fontsize=9.5, color=PROP, weight="bold")
    ax.text(0.25, 3.05, "판정 파이프라인", fontsize=13, weight="bold", color=INK)
    viz.save(fig, "p06_pipeline", OUT)
    plt.close(fig)


# ---------------------------------------------------------------- p07 pulse concept
def p07_pulse():
    fig, axs = plt.subplots(2, 1, figsize=(8, 3.8), sharex=True)
    t = np.linspace(0, 6, 1200)
    cur = np.zeros_like(t)
    cur[(t > 0.5) & (t < 1.5)] = 1.0
    cur[(t > 3.0) & (t < 4.0)] = -1.0
    axs[0].plot(t, cur, color=BASE)
    axs[0].set_yticks([-1, 0, 1], ["−", "0", "+"])
    axs[0].set_ylabel("넣는 전류")
    viz.titled(axs[0], "짧은 전류를 넣었다 빼면 전압이 출렁인다", "개념도: 펄스 ±0.5~2.5C, 폭 30ms~5s (PulseBat 측정 방식)")

    def resp(r0, tau):
        v = np.zeros_like(t)
        for t0, t1, s in [(0.5, 1.5, 1), (3.0, 4.0, -1)]:
            on = (t >= t0) & (t < t1)
            v[on] += s * (r0 + 0.6 * r0 * (1 - np.exp(-(t[on] - t0) / tau)))
            off = t >= t1
            v[off] += s * (r0 + 0.6 * r0 * (1 - np.exp(-(t1 - t0) / tau))) * np.exp(-(t[off] - t1) / (tau * 0.6))
            v[off] -= 0
        return v
    axs[1].plot(t, resp(0.5, 0.25), color=G["RM"], label="건강한 배터리")
    axs[1].plot(t, resp(0.9, 0.35), color=G["RC"], label="낡은 배터리 (저항이 커서 더 크게 출렁임)")
    axs[1].set_ylabel("전압 변화")
    axs[1].set_yticks([])
    axs[1].set_xlabel("시간")
    axs[1].set_xticks([])
    axs[1].legend(loc="lower left", fontsize=8.5)
    fig.tight_layout()
    viz.save(fig, "p07_pulse_concept", OUT)
    plt.close(fig)


# ---------------------------------------------------------------- p08/p09/p11 example batteries (real model)
EX = {"A": ("NMC_21Ah:02LCC02100101A87Y0161151", "NMC", "NMC 21Ah"),
      "B": ("LFP_35Ah:51号", "LFP", "LFP 35Ah"),
      "C": ("LMO_10Ah:PIP15D01A03235252", "LMO", "LMO 10Ah")}


def example_data():
    d = pd.read_parquet("data/derived/m2_oof_predictions.parquet")
    eco = Economics()
    out = {}
    for k, (bid, chem, name) in EX.items():
        r = d[(d.battery_id == bid) & (d.SOC == 50)].iloc[0]
        q = r[["q05", "q25", "q50", "q75", "q95"]].values.astype(float)
        vs, posts = [], None
        for seed in range(5):
            rng = np.random.default_rng(seed)
            post = Posterior(q, rng, K=2000)
            vs.append(voi(eco, chem, post, rng)["full"])
            if seed == 0:
                posts = post
        route, _ = decide_now(eco, chem, posts)
        out[k] = dict(q=q, soh=float(r.SOH), name=name, voi=float(np.mean(vs)), post=posts.s, route=route,
                      p_rm=float((posts.s >= 0.85).mean()), pack_mean=float(posts.s.mean()))
    return out


def p08_ranges(ex):
    fig, ax = plt.subplots(figsize=(9, 3.4))
    for lo, hi, k in [(0.55, 0.6, "RC"), (0.6, 0.85, "RU"), (0.85, 1.02, "RM")]:
        ax.axvspan(lo, hi, color=G[k], alpha=0.10, lw=0)
    for x in [0.6, 0.85]:
        ax.axvline(x, color=SUB, lw=1, ls="--")
    for i, k in enumerate(["C", "B", "A"]):
        e = ex[k]
        ax.plot([e["q"][0], e["q"][4]], [i, i], color=G["RM"], lw=9, solid_capstyle="round", alpha=0.85)
        ax.plot(e["soh"], i, "o", color=INK, ms=8, zorder=5)
        ax.text(e["q"][4] + 0.006, i + 0.22, f"범위 {e['q'][0]:.3f}~{e['q'][4]:.3f} · 실제 {e['soh']:.3f}",
                fontsize=8.5, color=SUB)
    ax.set_xlim(0.55, 1.08)
    ax.set_ylim(-0.6, 2.7)
    ax.set_yticks(range(3), [f"배터리 {k}\n{ex[k]['name']}" for k in ["C", "B", "A"]], fontsize=10)
    ax.set_xlabel("건강도 (셀 예측)")
    ax.grid(False)
    ax.text(0.72, 2.5, "재사용", ha="center", color=G["RU"], fontsize=9, weight="bold")
    ax.text(0.93, 2.5, "재제조", ha="center", color=G["RM"], fontsize=9, weight="bold")
    viz.titled(ax, "B처럼 범위가 경계에 걸치면 등급을 확신할 수 없다", "파란 막대 = 90% 예측 범위, 검은 점 = 정밀검사로 잰 실제 값 (학습에 안 쓴 배터리)")
    viz.source_note(fig, "m2_oof_predictions, 충전량 50%")
    viz.save(fig, "p08_example_ranges", OUT)
    plt.close(fig)


def p09_voi(ex):
    fig, axs = plt.subplots(1, 2, figsize=(10, 3.6), gridspec_kw={"width_ratios": [1.3, 1]})
    ax = axs[0]
    s = ex["B"]["post"]
    bins = np.linspace(0.65, 0.98, 45)
    ax.hist(s[s < 0.85], bins=bins, color=G["RU"], alpha=0.85)
    ax.hist(s[s >= 0.85], bins=bins, color=G["RM"], alpha=0.85)
    ax.axvline(0.85, color=INK, lw=1.2, ls="--")
    ax.text(0.856, ax.get_ylim()[1] * 0.85, f"재제조일 확률 {ex['B']['p_rm']:.0%}", fontsize=10, color=G["RM"], weight="bold")
    ax.text(0.70, ax.get_ylim()[1] * 0.85, f"재사용 {1 - ex['B']['p_rm']:.0%}", fontsize=10, color=G["RU"], weight="bold")
    ax.set_xlabel("팩 건강도 (가장 약한 모듈 반영, 몬테카를로 2,000개)")
    ax.set_yticks([])
    viz.titled(ax, "배터리 B: 지금 판정하면 재사용", "높은 등급은 확률 95% 이상일 때만 (결정 #33)")
    ax = axs[1]
    ks = ["A", "B", "C"]
    v = [ex[k]["voi"] for k in ks]
    bars = ax.bar(ks, v, color=[GRID, PROP, PROP], width=0.55)
    ax.set_yscale("log")
    ax.set_ylim(0.2, 3000)
    ax.axhline(26.1, color=viz.DIVERGING[5], lw=1.5)
    ax.text(-0.4, 26.1 * 1.15, "검사비 \\$26.1", ha="left", fontsize=9, color=viz.DIVERGING[5])
    for b, x in zip(bars, v):
        ax.text(b.get_x() + b.get_width() / 2, x * 1.25, f"\\${x:,.1f}" if x < 10 else f"\\${x:,.0f}", ha="center",
                fontsize=10, weight="bold", color=INK)
    ax.set_ylabel("정밀검사의 정보가치 (USD, 로그)")
    viz.titled(ax, "B·C는 검사비보다 크다", "실제 판정 모듈 M4, 시드 5개 평균")
    fig.tight_layout()
    viz.source_note(fig, "M4 (결정 #10·#18·#22·#33)")
    viz.save(fig, "p09_voi_example", OUT)
    plt.close(fig)


def p11_threshold(ex):
    fig, ax = plt.subplots(figsize=(8.5, 3.4))
    ks = ["A", "B", "C"]
    v = [ex[k]["voi"] for k in ks]
    y = np.arange(3)[::-1]
    ax.barh(y, v, color=[GRID, PROP, PROP], height=0.5)
    ax.set_xscale("log")
    ax.set_xlim(0.3, 4000)
    for yy, x, k in zip(y, v, ks):
        ax.text(x * 1.15, yy, f"{k}: \\${x:,.1f}" if x < 10 else f"{k}: \\${x:,.0f}", va="center", fontsize=10, weight="bold")
    for thr, lab, c, yy, ha in [(26.1 + 57, "설계 설비 기준선\n\\$26 + λ \\$57 = \\$83", G["RM"], 2.55, "right"),
                                (26.1 + 301, "지금 장비 기준선\n\\$26 + λ \\$301 = \\$327", viz.DIVERGING[5], 2.55, "left")]:
        ax.axvline(thr, color=c, lw=1.6, ls="--")
        ax.text(thr * (0.93 if ha == "right" else 1.07), yy, lab, fontsize=8.5, color=c, va="center", ha=ha)
    ax.set_yticks(y, [f"배터리 {k}" for k in ks])
    ax.set_ylim(-0.6, 3.0)
    ax.grid(axis="x", color=GRID)
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("정밀검사의 정보가치 (USD, 로그)")
    viz.titled(ax, "기계가 붐비면 기준선이 올라가 B는 바로 판정, C는 그래도 검사", "선을 넘는 배터리만 정밀검사 (λ는 실험 5의 2030년 수도권 값)")
    viz.source_note(fig, "M4, exp5_centers.csv")
    viz.save(fig, "p11_threshold", OUT)
    plt.close(fig)


# ---------------------------------------------------------------- p10 queue growth by rule
def p10_queue():
    s = pd.read_csv("reports/exp2_summary.csv")
    s = s[(s.year == 2030) & (s.stream == "MIXED5")].set_index("policy")
    arr = float(s.loc["UB", "throughput_mean"])
    rules = [("P0", "2027 규칙", BASE), ("P2", "애매하면 검사", viz.CATEGORICAL[1]), ("P3", "정보가치 > 검사비", viz.DIVERGING[5]),
             ("P1", "빠른 검사만 (과대 판정 5.1%)", viz.CATEGORICAL[0]), ("P4", "제안", PROP)]
    d = np.arange(0, 366)
    fig, ax = plt.subplots(figsize=(9, 3.6))
    for p, lab, c in rules:
        g = max(0.0, arr - float(s.loc[p, "throughput_mean"]))
        ax.plot(d, g * d, color=c, lw=2.2 if p in ("P3", "P4") else 1.6, ls="-" if p != "P1" else ":")
        ly = g * 365 + {"P4": 45, "P1": -45}.get(p, 0)
        ax.text(368, ly, f"{lab}  {g * 365:,.0f}", va="center", fontsize=9, color=c)
    ax.axhline(1097, color=SUB, lw=1, ls="--")
    ax.text(5, 1097 + 25, "창고 1,097칸", fontsize=8.5, color=SUB)
    ax.set_xlim(0, 365)
    ax.set_xlabel("날짜 (2030년)")
    ax.set_ylabel("처리 못 하고 쌓인 배터리 (개)")
    viz.titled(ax, "검사비만 보면 정밀검사 줄이 가장 빨리 쌓인다", "(하루 도착 − 하루 처리) × 날짜, 실험 2의 30회 평균 처리량으로 계산")
    viz.source_note(fig, "reports/exp2_summary.csv (R-202)")
    viz.save(fig, "p10_queue_growth", OUT)
    plt.close(fig)


# ---------------------------------------------------------------- p12 center flow
def p12_center():
    fig, ax = canvas(11, 3.8)
    ax.add_patch(FancyBboxPatch((3.1, 0.25), 5.3, 3.2, boxstyle="round,pad=0.02,rounding_size=0.1",
                                fc="#fff7e6", ec=viz.CATEGORICAL[3], ls="--", lw=1.2))
    ax.text(3.25, 3.15, "창고 1,097칸 (F18) · 넘치면 외부 위탁 \\$450/개 (F17)", fontsize=9, color="#8a5a00", weight="bold")
    box(ax, 0.1, 1.4, 1.3, 1.0, "트럭 하역\n평일 09~18시", fs=9)
    box(ax, 1.6, 1.4, 1.3, 1.0, "펄스 검사\n10분 · \\$3", fs=9, ec=G["RM"])
    box(ax, 3.3, 1.4, 1.5, 1.0, "판단\nVOI > \\$26 + λ ?", fs=9, ec=PROP, lw=2)
    box(ax, 5.3, 2.1, 2.9, 0.85, "체임버 2대 (정밀검사)\n1대 하루 2회 = 하루 약 4개", fs=9)
    box(ax, 5.3, 0.55, 2.9, 0.85, "분해 작업대 (약한 모듈 교체)\n작업자 시간 한정", fs=9)
    box(ax, 8.8, 1.4, 2.1, 1.0, "등급 → 월 1회 매각\n마감 28일 뒤 출고 (F69)", fs=9)
    arrow(ax, 1.42, 1.9, 1.58, 1.9)
    arrow(ax, 2.92, 1.9, 3.28, 1.9)
    arrow(ax, 4.82, 2.1, 5.28, 2.5, color=PROP)
    ax.text(4.75, 2.55, "검사", fontsize=8.5, color=PROP)
    arrow(ax, 4.82, 1.75, 8.78, 1.75, color=PROP)
    ax.text(5.0, 1.55, "바로 판정", fontsize=8.5, color=PROP)
    arrow(ax, 8.22, 2.5, 8.78, 2.1)
    arrow(ax, 7.9, 2.08, 7.9, 1.42)
    arrow(ax, 8.22, 0.95, 8.78, 1.5)
    viz.save(fig, "p12_center_flow", OUT)
    plt.close(fig)


# ---------------------------------------------------------------- p16 profit waterfall + channel use
def p16_waterfall():
    steps = [("2027 규칙\n(현행)", -171049), ("+ 판정 규칙\n(P4)", 317516), ("+ 센터 선택\n(혼잡 반영)", 18014),
             ("= 제안\n(같은 장비)", None), ("+ 장비 최적\n추가", 3411), ("이론상\n최대치", 177196)]
    fig, ax = plt.subplots(figsize=(9.5, 3.8))
    run = 0
    for i, (lab, v) in enumerate(steps):
        if i == 0:
            ax.bar(i, v, color=BASE, width=0.6)
            run = v
            top = v
        elif v is None:
            ax.bar(i, run, color=PROP, width=0.6)
            top = run
        elif i == len(steps) - 1:
            ax.bar(i, v, color="none", edgecolor=BASE, ls="--", width=0.6)
            top = v
        else:
            ax.bar(i, v, bottom=run, color=G["RM"] if v > 10000 else viz.SEQ_BLUE[1], width=0.6)
            run += v
            top = run
        val = v if v is not None else 164482          # R-705 value (sum of rounded parts gives 164,481)
        ax.text(i, (top if top > 0 else 0) + 9000, f"{'+' if val > 0 else '−'}\\${abs(val):,.0f}", ha="center", fontsize=9.5,
                weight="bold", color=INK)
    ax.axhline(0, color=SUB, lw=1)
    ax.set_xticks(range(len(steps)), [s[0] for s in steps], fontsize=9)
    ax.set_ylim(-200000, 215000)
    ax.set_yticks([-150000, -100000, -50000, 0, 50000, 100000, 150000, 200000],
                  ["−15만", "−10만", "−5만", "0", "5만", "10만", "15만", "20만"])
    ax.set_ylabel("하루 순이익 (USD)")
    viz.titled(ax, "이익의 대부분은 판정 규칙에서 나오고, 장비 추가는 2%", "전국 2027~2033 하루 평균, 30회 (장비 추가 몫은 설비비 \\$20,620/일을 뺀 값)")
    viz.source_note(fig, "R-705, R-706, reports/exp7_main.csv")
    viz.save(fig, "p16_profit_waterfall", OUT)
    plt.close(fig)


def p16_channel_use():
    e = pd.read_csv("reports/exp7_main_years.csv")
    e = e[(e.case == "base") & (e.variant.isna())]
    m = e.groupby(["config", "year"]).util_F.mean().unstack(0)
    fig, ax = plt.subplots(figsize=(8.5, 3.2))
    yrs = m.index.values
    x = np.arange(len(yrs))
    ax.bar(x - 0.2, m["cur_P0"] * 100, 0.38, color=BASE, label="2027 규칙 · 가까운 센터로")
    ax.bar(x + 0.2, m["cur_P4R2"] * 100, 0.38, color=PROP, label="제안 · 혼잡을 보고 센터 선택")
    for i in range(len(x)):
        ax.text(x[i] + 0.2, m["cur_P4R2"].iloc[i] * 100 + 2, f"{m['cur_P4R2'].iloc[i] * 100:.0f}%", ha="center", fontsize=8.5)
        ax.text(x[i] - 0.2, m["cur_P0"].iloc[i] * 100 + 2, f"{m['cur_P0'].iloc[i] * 100:.0f}%", ha="center", fontsize=8.5, color=SUB)
    ax.set_xticks(x, yrs)
    ax.set_ylim(0, 110)
    ax.set_ylabel("팩 정밀검사 채널 가동률 (%)")
    ax.legend(loc="upper left")
    viz.titled(ax, "지금은 거의 노는 포항 채널을 제안은 끝까지 쓴다", "팩 채널 = 포항 75 + 수도권 2, 연평균 (같은 장비)")
    viz.source_note(fig, "reports/exp7_main_years.csv")
    viz.save(fig, "p16_channel_use", OUT)
    plt.close(fig)


# ---------------------------------------------------------------- p19 one-page summary
def p19_summary():
    fig, ax = canvas(11, 3.6)
    box(ax, 0.2, 1.1, 3.1, 1.9, "문제\n\n지금도 80% 미평가\n2027년 물량 13배\n전부 정밀검사면 체임버 147대", fc="#fdecea",
        ec=viz.DIVERGING[5], fs=10)
    box(ax, 3.95, 1.1, 3.1, 1.9, "해법\n\n정보가치 > 검사비 + λ\n일 때만 정밀검사\n(λ = 기계 시간의 값)", fc="#fff7e6",
        ec=PROP, fs=10, lw=2)
    box(ax, 7.7, 1.1, 3.1, 1.9, "결과 (같은 장비)\n\n수도권 관행의 4.3배\n전국 −\\$17.1만 → +\\$16.4만/일\n200개 상황 모두 승", fc="#eaf2fc",
        ec=G["RM"], fs=10)
    arrow(ax, 3.32, 2.05, 3.93, 2.05)
    arrow(ax, 7.07, 2.05, 7.68, 2.05)
    ax.text(5.5, 0.45, "장비를 사기 전에, 판정 방식부터", ha="center", fontsize=15, weight="bold", color=INK)
    viz.save(fig, "p19_summary", OUT)
    plt.close(fig)


if __name__ == "__main__":
    viz.setup()
    p02_grades(); p03_methods(); p04_returns(); p04_chain(); p05_volume(); p06_pipeline(); p07_pulse()
    ex = example_data()
    for k, e in ex.items():
        print(k, e["name"], "VOI", round(e["voi"], 1), "P(RM)", round(e["p_rm"], 3), "pack mean", round(e["pack_mean"], 3), "route", e["route"])
    p08_ranges(ex); p09_voi(ex); p11_threshold(ex)
    p10_queue(); p12_center(); p16_waterfall(); p16_channel_use(); p19_summary()
    print("done")
