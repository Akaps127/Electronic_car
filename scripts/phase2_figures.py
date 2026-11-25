"""Phase 2 figures (fig6-xx): network map, equipment plan, G6 V&V, big-center scheduling, 7-year network, DOE.

Run: uv run python scripts/phase2_figures.py [name ...]
"""
from __future__ import annotations

import sys

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from battery_triage import viz
from battery_triage.m10_network import network as net

viz.setup()
P4C = viz.POLICY_COLORS["P4"]
GRAY = viz.BASELINE_GRAY
DARK = viz.TEXT_SECONDARY
CEN_LABEL = {"KECO_SH": "수도권(시흥)", "KECO_HS": "충청권(홍성)", "KECO_JE": "호남권(정읍)", "KECO_DS": "영남권(달서)",
             "POHANG": "포항 자동평가"}


LABEL_POS = {"KECO_SH": (-0.2, 0.25, "right"), "KECO_HS": (-0.25, -0.25, "right"), "KECO_JE": (-0.25, 0.3, "right"),
             "KECO_DS": (-0.3, -0.95, "left"), "POHANG": (0.2, 0.3, "left")}


def ci(x):
    x = np.asarray(x, float)
    return 1.96 * x.std(ddof=1) / np.sqrt(len(x))


def fig_map(year=2030):
    cen = pd.read_csv("reports/exp5_centers.csv")
    c = cen[(cen.case == "base") & (cen.year == year)].set_index("center")
    pts, cs = net.sido_points(), net.center_table().loc[c.index]
    dem = net.sido_demand(year) * (1 - net.DIRECT_RECYCLE)
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11.8, 6.2), gridspec_kw=dict(width_ratios=[1, 1], wspace=0.08))
    for ax, mode in ((a1, "cur"), (a2, "des")):
        for s, r in pts.iterrows():
            if mode == "cur":
                j = net.distance_matrix()[list(c.index)].loc[s].idxmin()
            else:
                j = next(cid for cid, row in c.iterrows() if s in str(row.sido).split(", "))
            ax.plot([r.lon, cs.loc[j, "lon"]], [r.lat, cs.loc[j, "lat"]], color=viz.SEQ_BLUE[2], lw=0.6 + dem[s] / 6000, zorder=1)
            ax.scatter(r.lon, r.lat, s=8 + dem[s] / 80, color=viz.SEQ_BLUE[3], edgecolor=viz.SURFACE, lw=0.8, zorder=2)
        for cid, r in cs.iterrows():
            if mode == "cur":
                F, R, B = int(r.F0), 0, 0
            else:
                F, R, B = int(c.loc[cid, "pack_ch"]), int(c.loc[cid, "racks"]), int(c.loc[cid, "workers"])
            ax.scatter(r.lon, r.lat, s=180, marker="s", color=P4C if mode == "des" else GRAY, edgecolor=viz.TEXT_PRIMARY,
                       lw=0.8, zorder=3)
            txt = f"{CEN_LABEL[cid]}\n팩 {F}" + (f" · 랙 {R} · 작업자 {B}" if mode == "des" else "")
            dx, dy, ha = LABEL_POS[cid]
            ax.text(r.lon + dx, r.lat + dy, txt, fontsize=8.2, ha=ha, va="center", color=viz.TEXT_PRIMARY,
                    zorder=4, bbox=dict(boxstyle="round,pad=0.25", fc=viz.SURFACE, ec=viz.GRID, lw=0.6))
        ax.set_xlim(124.6, 131.4); ax.set_ylim(33.1, 38.4); ax.set_aspect(1.2)
        ax.grid(False); ax.set_xticks([]); ax.set_yticks([])
        for sp in ax.spines.values():
            sp.set_visible(False)
    viz.titled(a1, "지금: 가까운 센터로만 보내고, 검사는 수도권 2대뿐",
               "선 = 시도 → 센터 배정, 굵기 = 물량 (2030 기본 수요, 직행 재활용 제외)")
    viz.titled(a2, f"C1 설계({year}): 수요 가까이에 모듈 검사 설비를 둔다", "2단계 확률 MILP, 시나리오 50개, 실험 5")
    viz.source_note(fig, "결정 #42·#45·#51, 실험 5 (reports/exp5_centers.csv)")
    viz.save(fig, "fig6-01_network_map")


def fig_plan():
    p = pd.read_csv("reports/exp5_plan.csv")
    cen = pd.read_csv("reports/exp5_centers.csv")
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11.6, 4.3), gridspec_kw=dict(wspace=0.3))
    b = cen[cen.case == "base"].pivot_table(index="year", columns="center", values="racks").reindex(columns=list(CEN_LABEL))
    bottom = np.zeros(len(b))
    for k, cid in enumerate(b.columns):
        a1.bar(b.index, b[cid], bottom=bottom, color=viz.CATEGORICAL[k], width=0.7, edgecolor=viz.SURFACE, lw=1.2,
               label=CEN_LABEL[cid])
        bottom += b[cid].to_numpy()
    for y, v in zip(b.index, bottom):
        a1.text(y, v + 4, f"{v:.0f}", ha="center", fontsize=8.5, color=DARK)
    a1.legend(fontsize=8, loc="upper left", frameon=True, facecolor=viz.SURFACE, edgecolor=viz.GRID)
    a1.set_ylabel("모듈 랙 (대, 누적)")
    viz.titled(a1, "모듈 랙을 해마다 늘려 2033년 264대", "기본 수요. 팩 채널은 추가 0대 (포항 75채널로 충분)")
    for case, ls in (("low", ":"), ("base", "-"), ("high", "--")):
        s = p[p.case == case].sort_values("year")
        a2.plot(s.year, s.value_design_net / 1e6, color=P4C, ls=ls, lw=2.2, label=f"설계 ({case})")
        a2.plot(s.year, s.value_current / 1e6, color=GRAY, ls=ls, lw=1.8, label=f"현행 ({case})")
    a2.axhline(0, color=DARK, lw=0.8)
    a2.set_ylabel("정밀검사 순가치 (백만 USD/년)")
    a2.legend(fontsize=8, ncol=2, loc="upper left")
    viz.titled(a2, "설비비를 다 내고도 설계가 현행보다 해마다 더 번다",
               "1차 정보로 바로 판정한 경우 대비, 설비비·운송비·보관비 차감 (시나리오 평균)")
    viz.source_note(fig, "실험 5, R-703·R-704")
    viz.save(fig, "fig6-02_equipment_plan")


def fig_g6():
    v = pd.read_csv("reports/g6_vv.csv")
    dg = pd.read_csv("reports/g6_vvB_diag.csv")
    fig, ax = plt.subplots(figsize=(8.6, 4.0))
    rows = [("나머지 3곳 2대 (조달 기록)", v[(v.tag == "B") & (v.k_other == 2)].storage_end, GRAY),
            ("나머지 3곳 1대", v[(v.tag == "B") & (v.k_other == 1)].storage_end, GRAY),
            ("나머지 3곳 0대 · 고장 5% (미리 정한 기준)", v[(v.tag == "B") & (v.k_other == 0)].storage_end, P4C),
            ("나머지 3곳 0대 · 고장 10%", dg[(dg.k_other == 0) & (dg.p_fail_v == 0.10)].storage_end, GRAY),
            ("나머지 3곳 0대 · 고장 15%", dg[(dg.k_other == 0) & (dg.p_fail_v == 0.15)].storage_end, GRAY)]
    for j, (lab, s, col) in enumerate(rows):
        lo, hi = np.quantile(s, [0.025, 0.975])
        ax.plot([lo, hi], [j, j], color=col, lw=3, solid_capstyle="round")
        ax.plot(s.mean(), j, "o", color=col, ms=8, mec=viz.SURFACE, mew=1.5)
        ax.text(hi + 25, j, f"{s.mean():,.0f}", va="center", fontsize=9, color=DARK)
    ax.axvline(1478, color=viz.GRADE_COLORS["RC"], lw=1.6)
    ax.text(1478, -0.8, " 실제 2026.8: 1,478개 (F53)", color=viz.GRADE_COLORS["RC"], fontsize=9, va="center")
    ax.set_yticks(range(len(rows)), [r[0] for r in rows]); ax.invert_yaxis(); ax.set_ylim(len(rows) - 0.4, -1.2)
    ax.set_xlim(0, 1800); ax.grid(axis="y", visible=False); ax.grid(axis="x", visible=True)
    ax.set_xlabel("2026.8 말 전국 공공 보관량 예측 (개, 30회 · 점 = 평균, 막대 = 95% 범위)")
    viz.titled(ax, "실측은 '정밀검사는 수도권 2대만 한다'를 가리킨다",
               "공단 4곳 구조로 2025.8 → 2026.8 예측. 미리 정한 기준은 30개 차이로 미달(D-13), 고장 10%면 포함")
    viz.source_note(fig, "G6 V&V-B, R-702, 결정 #51")
    viz.save(fig, "fig6-03_g6_storage")




EXP7_LABEL = {"cur_P0R": "실제 관행 (전수 정밀)", "cur_P0": "현행 규칙 P0", "cur_P4": "+ 판정 규칙 P4",
              "cur_P4R2": "+ 라우팅 R2", "des_P0": "C1 설비만 (규칙 P0)", "des_P4": "C1 설비 + P4",
              "des_P4R2": "C1 설비 + P4 + R2", "des_UB": "상한 (C1 설비, 정답 앎)", "des_MILP": "C1 설비 + C2 MILP"}


def exp7_table():
    t = pd.read_csv("reports/exp7_main.csv")
    b = t[(t.case == "base") & (t.variant.fillna("") == "")]
    g = b.groupby("config").agg(net=("net_term_after_equip", "mean"), net_ci=("net_term_after_equip", ci),
                                net_no_end=("net_after_equip", "mean"), equip=("equip_per_day", "mean"),
                                days=("days_to_label", "mean"), over=("over_rate", "mean"),
                                unlab=("unlabelled_end", "mean"), storage=("storage_end", "mean"))
    return g.reindex([c for c in EXP7_LABEL if c in g.index])


def fig_network():
    g = exp7_table()
    order = ["cur_P0R", "cur_P0", "cur_P4", "cur_P4R2", "des_P0", "des_P4", "des_P4R2", "des_UB"]
    g = g.reindex(order)
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(12.0, 4.6), gridspec_kw=dict(width_ratios=[1.6, 1], wspace=0.08))
    y = np.arange(len(order))
    cols = [GRAY, GRAY, P4C, P4C, viz.SEQ_BLUE[3], P4C, P4C, GRAY]
    a1.barh(y, g.net / 1e3, xerr=g.net_ci / 1e3, color=cols, height=0.62, edgecolor=viz.SURFACE,
            error_kw=dict(ecolor=DARK, lw=1))
    for i, (k, r) in enumerate(g.iterrows()):
        a1.text(max(r.net, 0) / 1e3 + 8, i, ("−" if r.net < 0 else "") + f"${abs(r.net) / 1e3:,.0f}k", va="center", fontsize=9, color=DARK)
    a1.axvline(0, color=DARK, lw=0.8)
    a1.set_yticks(y, [EXP7_LABEL[k] for k in order]); a1.invert_yaxis()
    a1.grid(axis="y", visible=False); a1.grid(axis="x", visible=True)
    a1.set_xlabel("하루 순이익 (천 USD/일, 2027~2033 평균, 추가 설비비 차감, 30회 95% CI)")
    viz.titled(a1, "판정 규칙과 라우팅만 바꿔도 이익 대부분이 나온다",
               "전국 네트워크 트윈 7년, 기본 수요. 위 4개 = 지금 설비, 아래 4개 = C1 설계 설비")
    a2.barh(y, g.days, color=cols, height=0.62, edgecolor=viz.SURFACE)
    for i, v in enumerate(g.days):
        a2.text(v + 2, i, f"{v:.1f}일", va="center", fontsize=9, color=DARK)
    a2.set_yticks(y, [""] * len(order)); a2.invert_yaxis()
    a2.grid(axis="y", visible=False); a2.grid(axis="x", visible=True)
    a2.set_xlabel("입고 → 판정 평균 일수"); a2.set_xlim(0, g.days.max() * 1.2)
    viz.titled(a2, "판정까지 31.6일 → 0.5일", "연도 평균. 끝까지 판정 못 한 배터리는 끝날까지로 셈")
    viz.source_note(fig, "실험 7, R-705~R-707, 결정 #50·#51")
    viz.save(fig, "fig6-04_network_7yr")


def fig_bigcenter():
    d = pd.read_csv("reports/exp6_big_center.csv")
    g5 = pd.read_csv("reports/g5_milp_vs_p4.csv")
    pols = ["P0R", "P0", "P4", "P4L", "MILP", "UB"]
    lab = {"P0R": "실제 관행\n전수 정밀", "P0": "현행\nP0", "P4": "P4\n(가격 없음)", "P4L": "P4 + 가격\n(C3 제안)", "MILP": "C2\nMILP",
           "UB": "상한"}
    fig, axes = plt.subplots(1, 3, figsize=(13.0, 4.2), gridspec_kw=dict(width_ratios=[0.8, 1, 1], wspace=0.32))
    m = g5.groupby("policy").net_per_pack.mean().reindex(["NOW", "P4F", "P4", "MILP", "UB"])
    axes[0].bar(range(len(m)), m, color=[GRAY, GRAY, P4C, viz.CATEGORICAL[0], GRAY], width=0.62)
    for i, v in enumerate(m):
        axes[0].text(i, v + 12, f"${v:,.0f}", ha="center", fontsize=8.5, color=DARK)
    axes[0].set_xticks(range(len(m)), ["바로\n판정", "P4\n팩만", "P4", "C2\nMILP", "상한"])
    axes[0].set_ylim(800, 1320); axes[0].set_ylabel("배터리 1개당 순이익 (USD)")
    viz.titled(axes[0], "작은 센터: P4 ≈ MILP", "G5: 50개 · 설비 4대 · 7일, 30회")
    for ax, load in zip(axes[1:], [100, 200]):
        s = d[d.load == load].groupby("policy").agg(net=("net_per_day", "mean"), c=("net_per_day", ci),
                                                    days=("days_to_label", "mean")).reindex(pols)
        cols = [GRAY, GRAY, "#cfcdc8", P4C, viz.CATEGORICAL[0], GRAY]
        ax.bar(range(len(pols)), s.net / 1e3, yerr=s.c / 1e3, color=cols, width=0.62, error_kw=dict(ecolor=DARK, lw=1))
        for i, (v, dd) in enumerate(zip(s.net, s.days)):
            ax.text(i, max(v, 0) / 1e3 + s.net.max() / 1e3 * 0.03, f"${v / 1e3:,.0f}k\n{dd:.1f}일", ha="center",
                    fontsize=7.8, color=DARK)
        ax.set_xticks(range(len(pols)), [lab[p] for p in pols], fontsize=8)
        ax.set_ylabel("하루 순이익 (천 USD/일)")
        ax.set_ylim(0, s.net.max() / 1e3 * 1.22)
        viz.titled(ax, f"포항급 {load}개/일: 가격을 읽는 P4가 현행을 이긴다" if load == 100 else f"포항급 {load}개/일: 붐비면 MILP가 +2%",
                  "8주, 30회. 숫자 아래 = 입고→판정 평균 일수. 가격 없는 P4는 모듈 줄이 넘침")
    viz.source_note(fig, "G5 R-701, 실험 6 R-708·R-709, 결함 D-14")
    viz.save(fig, "fig6-05_scheduling")


def fig_doe():
    res = pd.read_csv("reports/exp8_doe_points.csv")
    imp = pd.read_csv("reports/exp8_doe_importance.csv")
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(12.2, 4.6), gridspec_kw=dict(width_ratios=[1.1, 1], wspace=0.55))
    g = imp[imp.response == "gain"].copy()
    g["share"] = g.r2_drop / g.r2_drop.sum()
    o = imp[imp.response == "over_prop"].copy()
    o["share"] = o.r2_drop / o.r2_drop.sum()
    g = g.sort_values("share")
    o = o.set_index("factor").loc[g.factor]
    y = np.arange(len(g))
    a1.barh(y + 0.2, g.share * 100, height=0.38, color=P4C, label=f"이득 (R² {g.r2_full.iloc[0]:.3f})")
    a1.barh(y - 0.2, o.share * 100, height=0.38, color=viz.SEQ_BLUE[3], label=f"과대 판정 (R² {o.r2_full.iloc[0]:.3f})")
    a1.set_yticks(y, g.label)
    a1.grid(axis="y", visible=False); a1.grid(axis="x", visible=True)
    a1.set_xlabel("설명 몫 (%) = 요인을 뺄 때 R² 감소의 비율")
    a1.legend(fontsize=8.5, loc="lower right", frameon=True, facecolor=viz.SURFACE, edgecolor=viz.GRID)
    win = int(((res.gain - res.gain_ci) > 0).sum())
    viz.titled(a1, f"200개 조건 중 {win}개에서 제안이 이긴다", "13요인 라틴 하이퍼큐브, 조건마다 3구성 × 5회, 2030~2031 전국 트윈")
    a2.scatter(res.miscal, res.over_prop * 100, s=18, color=P4C, alpha=0.8, label="제안 (C1 + P4 + R2)", edgecolor="none")
    a2.scatter(res.miscal, res.over_cur * 100, s=14, color=GRAY, alpha=0.6, label="현행 P0", edgecolor="none")
    a2.axhline(5, color=viz.GRADE_COLORS["RC"], lw=1.4, ls="--")
    a2.text(res.miscal.max(), 5.2, "연구상 기준 5%", ha="right", va="bottom", fontsize=9, color=viz.GRADE_COLORS["RC"])
    a2.set_xlabel("예측 과신 배수 (1 = 정직)"); a2.set_ylabel("과대 판정률 (%)")
    a2.legend(fontsize=8.5, loc="upper left", frameon=True, facecolor=viz.SURFACE, edgecolor=viz.GRID)
    ok = int((res.over_prop <= 0.05).sum())
    viz.titled(a2, f"제안은 {ok}/200 조건에서 연구상 기준을 충족한다", "점 하나 = 조건 하나 (5회 평균)")
    viz.source_note(fig, "실험 8, R-710·R-711")
    viz.save(fig, "fig6-06_network_doe")


if __name__ == "__main__":
    names = sys.argv[1:] or ["map", "plan", "g6", "network", "bigcenter", "doe"]
    for n in names:
        globals()[f"fig_{n}"]()
        print("done", n)
