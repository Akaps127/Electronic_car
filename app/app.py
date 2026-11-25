"""판정 지원 대시보드 (결정 #7). Run: uv run streamlit run app/app.py"""
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from battery_triage import viz
from battery_triage.m4_voi.voi import Economics, Posterior, voi, decide_now, ROUTES
from battery_triage.m7_simulation.sim import CHEM

ROOT = Path(__file__).resolve().parents[1]
st.set_page_config(page_title="사용후 배터리 판정 지원", page_icon="🔋", layout="wide")
LBL = {"RM": "재제조", "RU": "재사용", "RC": "재활용"}
POL = {"UB": "상한(정답을 안다면)", "P0": "현행 P0", "P1": "P1 빠른 검사만", "P2": "P2 범위 규칙",
       "P3": "P3 정보가치", "P4": "P4 혼잡 인지", "P5": "P5 강화학습"}
FONT = dict(family="Malgun Gothic, Pretendard, sans-serif", size=13, color=viz.TEXT_PRIMARY)


def layout(fig, title, h=380):
    fig.update_layout(title=dict(text=title, x=0, font=dict(size=16)), height=h, font=FONT,
                      plot_bgcolor=viz.SURFACE, paper_bgcolor=viz.SURFACE, margin=dict(l=10, r=10, t=50, b=10),
                      legend=dict(orientation="h", y=-0.2))
    fig.update_xaxes(gridcolor=viz.GRID); fig.update_yaxes(gridcolor=viz.GRID)
    return fig


@st.cache_data
def load_oof():
    return pd.read_parquet(ROOT / "data/derived/m2_oof_predictions.parquet")


def read(name):
    p = ROOT / "reports" / name
    return pd.read_csv(p) if p.exists() else None


st.title("사용후 전기차 배터리 검사·분해·경로 판정 지원")
st.caption("동국대 산업시스템공학 종합설계 · 모든 숫자의 출처는 보고서와 결과 장부(R-ID)에 있다")
tab1, tab2, tab3, tab4, tab5, tab6, tab7 = st.tabs(["① 배터리 판정", "② 센터 운영 비교", "③ 민감도·손익분기", "④ 연도별 물량·설비", "⑤ 디지털 트윈 2027~2033", "⑥ 전국 네트워크", "⑦ 운영 트윈"])

# ---------------- ① single battery
with tab1:
    oof = load_oof()
    field = oof[oof.dataset != "NMC_2.1Ah"]
    c1, c2, c3, c4 = st.columns(4)
    ds = c1.selectbox("배터리 종류", sorted(field.dataset.unique()))
    sub = field[field.dataset == ds]
    bid = c2.selectbox("배터리", sub.battery_id.unique()[:200])
    soc = c3.selectbox("측정 SOC (%)", sorted(sub[sub.battery_id == bid].SOC.unique()))
    has_bms = c4.toggle("제조사 BMS 데이터 있음", value=False)
    row = sub[(sub.battery_id == bid) & (sub.SOC == soc)].iloc[0]
    eco = Economics(); chem = CHEM[ds]
    rng = np.random.default_rng(0)
    post = Posterior(np.array([row.q05, row.q25, row.q50, row.q75, row.q95]), rng, K=2000)
    if has_bms:
        post.update_bms(float(row.SOH - 0.045 + rng.normal(0, eco.sigma_bms)), eco.sigma_bms)
    s = post.resample(rng, 4000)
    g = voi(eco, chem, post, np.random.default_rng(1))
    route, ev = decide_now(eco, chem, post)
    wait_days = st.slider("지금 체임버 대기 (일) — 정밀검사가 밀린 정도", 0.0, 60.0, 0.0, 1.0)
    HOLD, T_EFF_D = 5.5, 12 / 24                          # USD/day (decision #37), chamber days per test
    congestion = HOLD * (wait_days + T_EFF_D)             # P4: waiting + test time cost
    full_cost = eco.c_full + congestion
    net_full, net_bms = g["full"] - full_cost, g["bms"] - eco.c_bms
    if net_full > max(0, net_bms if has_bms else -1):
        rec, why = "완전 충방전 정밀검사", f"검사로 얻는 기대 이득 ${g['full']:,.0f} > 검사비 ${eco.c_full:,.0f} + 대기 비용 ${congestion:,.0f}"
    elif has_bms and net_bms > 0:
        rec, why = "BMS 신속평가", f"기대 이득 ${g['bms']:,.0f} > 검사비 ${eco.c_bms:,.0f}"
    else:
        rec, why = (f"바로 판정: {LBL[ROUTES[route]]}",
                    f"추가 검사의 기대 이득 ${g['full']:,.0f}이 검사비 + 대기 비용 ${full_cost:,.0f}보다 작다")
    m1, m2, m3 = st.columns(3)
    m1.metric("추천", rec); m2.metric("P(재제조 등급, SOH ≥ 0.85)", f"{post.w @ (post.s >= 0.85):.0%}")
    m3.metric("실제 SOH (데이터)", f"{row.SOH:.3f}")
    st.caption(f"이유: {why}. 높은 등급은 그 등급일 확률이 95% 이상일 때만 붙인다 (결정 #33).")
    fig = go.Figure()
    fig.add_histogram(x=s, nbinsx=50, marker_color=viz.SEQ_BLUE[3], name="팩 SOH 예측 분포", opacity=0.85)
    for th, lab in [(0.6, "재사용 경계 0.60"), (0.85, "재제조 경계 0.85")]:
        fig.add_vline(x=th, line_dash="dash", line_color=viz.TEXT_SECONDARY, annotation_text=lab)
    fig.add_vline(x=row.SOH, line_color=viz.GRADE_COLORS["RC"], annotation_text="실측 SOH(셀 평균)")
    st.plotly_chart(layout(fig, "펄스 한 번 + (BMS)로 본 팩 건강도의 범위"), width="stretch")
    st.dataframe(pd.DataFrame({"검사": ["완전 충방전 (8시간)", "BMS 신속 (1시간)"],
                               "기대 이득 USD": [round(g["full"]), round(g["bms"]) if has_bms else None],
                               "검사비 + 대기 비용 USD": [round(full_cost, 1), eco.c_bms],
                               "순이득 USD": [round(net_full), round(net_bms) if has_bms else None]}),
                 hide_index=True, width="stretch")

# ---------------- ② operations comparison
with tab2:
    year = st.radio("연도", [2030, 2033], horizontal=True)
    runs = read(f"exp2_runs_{year}.csv")
    if runs is None:
        st.info("실험 2 결과 파일이 아직 없다.")
    else:
        stream = st.selectbox("배터리 구성", sorted(runs.stream.unique()), index=sorted(runs.stream.unique()).index("MIXED5"))
        r = runs[runs.stream == stream]
        agg = r.groupby("policy").agg(net=("net_per_day", "mean"), net_sd=("net_per_day", "std"), thr=("throughput", "mean"),
                                      wait=("wait_mean_days", "mean"), full=("full_ratio", "mean"),
                                      over=("over_rate", "mean"), n=("rep", "count")).reindex([p for p in POL if p in r.policy.unique()])
        agg["ci"] = 1.96 * agg.net_sd / np.sqrt(agg.n)
        cols = [viz.POLICY_COLORS.get(p, viz.BASELINE_GRAY) for p in agg.index]
        fig = go.Figure(go.Bar(x=[POL[p] for p in agg.index], y=agg.net, marker_color=cols,
                               error_y=dict(type="data", array=agg.ci), text=agg.net.round(0), textposition="outside"))
        st.plotly_chart(layout(fig, f"{year}년 하루 순이익 (USD, 30회 평균 ± 95% CI)"), width="stretch")
        show = agg[["thr", "wait", "full", "over"]].rename(columns={"thr": "하루 처리(개)", "wait": "평균 체류(일)",
                                                                   "full": "정밀검사 비율", "over": "과대 판정률"})
        show.index = [POL[p] for p in show.index]
        st.dataframe(show.style.format("{:.2f}"), width="stretch")
        st.caption("과대 판정률 5%는 정책 비교에 쓰는 연구상 품질관리 기준이다. 법정 오류율 한계로 확인되지 않았다 (결정 #34).")

# ---------------- ③ sensitivity
with tab3:
    sens = read("sens_grid.csv")
    if sens is None:
        st.info("민감도 결과(sens_grid.csv)가 아직 없다.")
    else:
        piv = sens.pivot(index="y", columns="x", values="gain_per_day")
        fig = go.Figure(go.Heatmap(z=piv.values, x=piv.columns, y=piv.index, colorscale=[[0, viz.DIVERGING[0]],
                                   [0.5, viz.DIVERGING[3]], [1, viz.DIVERGING[-1]]], zmid=0,
                                   colorbar=dict(title="P3 − P0<br>USD/일")))
        fig.update_xaxes(title=sens.x_name.iloc[0]); fig.update_yaxes(title=sens.y_name.iloc[0])
        st.plotly_chart(layout(fig, "어떤 비용 조건에서 제안 정책이 현행보다 나은가", 460), width="stretch")

# ---------------- ④ volume & equipment
with tab4:
    cap = read("exp3_capacity_by_year.csv")
    if cap is not None:
        fig = go.Figure()
        fig.add_bar(x=cap.year, y=cap.rate, name="하루 유입(개)", marker_color=viz.SEQ_BLUE[2])
        fig.add_scatter(x=cap.year, y=cap.chambers_p0, name="필요 체임버: 현행", line=dict(color=viz.BASELINE_GRAY, width=3, shape="hv"))
        fig.add_scatter(x=cap.year, y=cap.chambers_select95, name="필요 체임버: 골라서 검사(가치 95%)", line=dict(color=viz.SEQ_BLUE[4], width=3, shape="hv"))
        st.plotly_chart(layout(fig, "수도권 공공 물량과 필요 체임버 수 (가동률 85% 이하)", 420), width="stretch")
        st.dataframe(cap.rename(columns={"year": "연도", "rate": "하루 유입", "chambers_p0": "현행 체임버", "chambers_select95": "골라서 검사 체임버", "share_k2": "2대로 확보하는 검사 가치",
                                         "shadow_k2": "체임버 1시간 가치(2대)", "marginal_value_3rd": "3번째 체임버 연가치"}).round(2),
                     hide_index=True, width="stretch")
    plan = read("exp3b_invest_plan.csv")
    if plan is not None:
        st.subheader("체임버는 언제 사나 (장비값 3.02억 원 기준, 결정 #38)")
        st.dataframe(plan.rename(columns={"price": "가격", "price_krw": "가격(원)", "life": "사용", "years": "사용 연수",
                                          "annual_cost_usd": "1년치 비용 USD", "buy_3th": "3번째 구매", "buy_4th": "4번째 구매",
                                          "buy_5th": "5번째 구매", "buy_6th": "6번째 구매"}),
                     hide_index=True, width="stretch")
        st.caption("1대를 더 놓아 늘어나는 1년 검사 가치가 장비 1년치 비용을 처음 넘는 해에 산다. 빈칸 = 2033년까지 사지 않음.")

# ---------------- ⑤ digital twin (experiment 4)
TW_LBL = {"UB": "상한(정답을 안다면)", "P4": "P4 제안", "P1": "P1 빠른 검사만", "P0X": "현행 + 체임버 증설",
          "P0": "현행 규칙 P0", "P0R": "실제 관행: 전수 정밀검사"}
TW_COL = {"UB": viz.BASELINE_GRAY, "P4": viz.POLICY_COLORS["P4"], "P1": viz.POLICY_COLORS["P1"], "P0X": viz.BASELINE_GRAY,
          "P0": viz.BASELINE_GRAY, "P0R": viz.TEXT_SECONDARY}
TW_DASH = {"UB": "dash", "P4": "solid", "P1": "solid", "P0X": "dashdot", "P0": "solid", "P0R": "dot"}
with tab5:
    dp = read("exp4_doe_points.csv")
    if dp is not None:
        n_pt = len(dp)
        win = int(((dp.gain - dp.gain_ci) > 0).sum())
        thr = dp.loc[dp.over4 > 0.05, "miscal"].min() if (dp.over4 > 0.05).any() else dp.miscal.max()
        safe = dp.miscal < thr
        k1, k2, k3, k4 = st.columns(4)
        k1.metric("조건 10가지를 흔든 대규모 실험", f"{n_pt * 6 * 30:,}회")
        k2.metric("제안이 이긴 조건", f"{win}/{n_pt}", f"{win / n_pt:.0%}")
        k3.metric(f"연구상 5% 기준 충족 (과신 {thr:.1f}배 미만)", f"{int((safe & (dp.over4 <= 0.05)).sum())}/{int(safe.sum())}")
        k4.metric("하루 이득 중앙값 (제안 − 현행)", f"${dp.gain.median():,.0f}")
    pool_name = st.radio("배터리 분포", ["연구 데이터(PulseBat)", "한국형 (국내 공고 50개)"], horizontal=True)
    name = "main" if pool_name.startswith("연구") else "korea"
    yr = read(f"exp4_{name}_years.csv")
    if yr is None:
        st.info("실험 4 결과 파일이 아직 없다.")
    else:
        metric = st.selectbox("지표", {"net_per_day": "하루 순이익 (USD)", "refused": "외부 위탁 (개/년)",
                                       "days_to_label": "판정까지 평균 (일)", "storage_mean": "평균 보관량 (개)"}.items(),
                              format_func=lambda x: x[1])
        piv = yr.pivot_table(index="year", columns="policy_label", values=metric[0], aggfunc="mean")
        fig = go.Figure()
        for p_ in ["UB", "P4", "P1", "P0X", "P0", "P0R"]:
            if p_ in piv:
                fig.add_scatter(x=piv.index, y=piv[p_], name=TW_LBL[p_], mode="lines+markers",
                                line=dict(color=TW_COL[p_], dash=TW_DASH[p_], width=4 if p_ == "P4" else 2.5))
        st.plotly_chart(layout(fig, f"수도권 공공 거점 디지털 트윈: {metric[1]} (30회 평균)", 420), width="stretch")
        tot = read(f"exp4_{name}.csv")
        g = tot.groupby("policy_label").agg(net=("net_per_day", "mean"), over=("over_rate", "mean"), d=("days_to_label", "mean"),
                                            refused=("refused", "mean"), arrivals=("arrivals", "mean"))
        g["위탁 비율"] = g.refused / g.arrivals
        g = g.reindex([p_ for p_ in TW_LBL if p_ in g.index]).rename(index=TW_LBL)
        st.dataframe(g[["net", "over", "d", "위탁 비율"]].rename(columns={"net": "7년 평균 하루 순이익", "over": "과대 판정률",
                     "d": "판정까지(일)"}).style.format("{:,.3f}"), width="stretch")
    c1, c2 = st.columns(2)
    pk = read("exp4_p0k.csv")
    if pk is not None:
        g = pk.groupby(["policy_label", "k"]).net_per_day.mean().unstack(0)
        fig = go.Figure()
        for p_ in ["P4", "P0", "P0R"]:
            fig.add_scatter(x=g.index, y=g[p_], name=TW_LBL[p_], mode="lines+markers",
                            line=dict(color=TW_COL[p_], dash=TW_DASH[p_], width=3))
        fig.update_xaxes(title="체임버 수 (대)")
        c1.plotly_chart(layout(fig, "현행은 몇 대가 있어야 제안(2대)을 따라잡나", 380), width="stretch")
    er = read("exp4_error.csv")
    if er is not None:
        m = er[er.kind == "miscal"].groupby(["policy_label", "mult"]).over_rate.mean().unstack(0)
        fig = go.Figure()
        for p_ in ["P4", "P1", "P0"]:
            fig.add_scatter(x=m.index, y=m[p_] * 100, name=TW_LBL[p_], mode="lines+markers",
                            line=dict(color=TW_COL[p_], dash=TW_DASH[p_], width=3))
        fig.add_hline(y=5, line_dash="dash", line_color=viz.GRADE_COLORS["RC"], annotation_text="연구상 기준 5%")
        fig.update_xaxes(title="모델이 과신하는 정도 (배)"); fig.update_yaxes(title="과대 판정률 (%)")
        c2.plotly_chart(layout(fig, "예측 오차를 과신할 때 연구상 5% 기준을 넘는 지점", 380), width="stretch")
    st.caption("결정 #39 · 결과 장부 R-601~R-610 · 현실 요소: 교대 근무, 트럭 입고, 월 1회 매각, 보관 한도, 고장, 새 차종")

# ---------------------------------------------------------------- ⑥ national two-tier network (Phase 2)
NET_LBL = {"cur_P0R": "실제 관행 (전수 정밀)", "cur_P0": "현행 규칙 P0", "cur_P4": "+ 판정 규칙 P4", "cur_P4R2": "+ 라우팅 R2",
           "des_P0": "C1 설비만 (P0)", "des_P4": "C1 설비 + P4", "des_P4R2": "C1 설비 + P4 + R2", "des_UB": "상한"}
CEN_KO = {"KECO_SH": "수도권(시흥)", "KECO_HS": "충청권(홍성)", "KECO_JE": "호남권(정읍)", "KECO_DS": "영남권(달서)",
          "POHANG": "포항 자동평가"}
with tab6:
    from battery_triage.m10_network import network as net
    t7 = read("exp7_main.csv")
    cen = read("exp5_centers.csv")
    if t7 is None or cen is None:
        st.info("실험 5·7 결과 파일이 아직 없다.")
    else:
        t7["variant"] = t7.variant.fillna("")
        case = st.radio("전국 수요 시나리오", ["low", "base", "high"], index=1, horizontal=True,
                        format_func=lambda c: {"low": "저 (2030 8만)", "base": "기본 (10.8만)", "high": "고 (17만)"}[c])
        b = t7[(t7.case == case) & (t7.variant == "")]
        m = b.groupby("config").net_term_after_equip.mean()
        k1, k2, k3, k4 = st.columns(4)
        if "cur_P0" in m and "cur_P4R2" in m:
            k1.metric("현행 (7년 평균 하루 순이익)", f"${m['cur_P0']:,.0f}")
            k2.metric("같은 설비 + P4 + R2", f"${m['cur_P4R2']:,.0f}", f"{m['cur_P4R2'] - m['cur_P0']:+,.0f}")
            best = "des_P4" if "des_P4" in m else "des_P4R2"
            k3.metric("C1 설비 추가의 몫 (설비비 차감)", f"{m[best] - m['cur_P4R2']:+,.0f} USD/일")
            dl = b.groupby("config").days_to_label.mean()
            k4.metric("판정까지", f"{dl['cur_P4R2']:.1f}일", f"현행 {dl['cur_P0']:.1f}일", delta_color="off")
        y = st.slider("연도", 2027, 2033, 2030)
        c = cen[(cen.case == case) & (cen.year == y)].set_index("center")
        pts, cs = net.sido_points(), net.center_table()
        dem = net.sido_demand(y, case) * (1 - net.DIRECT_RECYCLE)
        fig = go.Figure()
        for s_, r in pts.iterrows():
            j = next((cid for cid, row in c.iterrows() if s_ in str(row.sido).split(", ")), None)
            if j is not None:
                fig.add_scattergeo(lon=[r.lon, cs.loc[j, "lon"]], lat=[r.lat, cs.loc[j, "lat"]], mode="lines",
                                   line=dict(width=1 + dem[s_] / 5000, color=viz.SEQ_BLUE[2]), showlegend=False, hoverinfo="skip")
        fig.add_scattergeo(lon=pts.lon, lat=pts.lat, mode="markers", marker=dict(size=4 + dem / 1200, color=viz.SEQ_BLUE[4]),
                           text=[f"{s_}: {dem[s_]:,.0f}개/년" for s_ in pts.index], hoverinfo="text", name="시도 배출")
        fig.add_scattergeo(lon=cs.loc[c.index, "lon"], lat=cs.loc[c.index, "lat"], mode="markers+text",
                           marker=dict(size=16, symbol="square", color=viz.POLICY_COLORS["P4"], line=dict(width=1, color="#0b0b0b")),
                           text=[CEN_KO[i] for i in c.index], textposition="top center", name="평가 센터",
                           hovertext=[f"{CEN_KO[i]}: 팩 채널 {int(r.pack_ch)} · 모듈 랙 {int(r.racks)} · 작업자 {int(r.workers)}"
                                      for i, r in c.iterrows()], hoverinfo="text")
        fig.update_geos(lonaxis_range=[125.0, 130.5], lataxis_range=[33.0, 38.7], showcountries=False, showland=True,
                        landcolor="#f0efec", showocean=True, oceancolor="#fcfcfb", resolution=50, showcoastlines=True,
                        coastlinecolor="#c9c8c4")
        a, bcol = st.columns([1.1, 1])
        a.plotly_chart(layout(fig, f"C1 설계 {y}: 시도 → 센터 배정과 설비", 520), width="stretch")
        tab = c[["pack_ch", "racks", "workers", "packs_per_year", "lam_F", "lam_M"]].rename(
            index=CEN_KO, columns={"pack_ch": "팩 채널", "racks": "모듈 랙", "workers": "분해 작업자", "packs_per_year": "연 배정 물량",
                                   "lam_F": "팩 검사 1회 가격", "lam_M": "모듈 검사 1회 가격"})
        bcol.markdown("**센터별 설비와 그림자 가격** (C1, 시나리오 50개 평균, USD)")
        bcol.dataframe(tab.style.format("{:,.0f}"), width="stretch")
        order = [k for k in NET_LBL if k in m.index]
        fig2 = go.Figure(go.Bar(y=[NET_LBL[k] for k in order], x=[m[k] for k in order], orientation="h",
                                marker_color=[viz.POLICY_COLORS["P4"] if "P4" in k else viz.BASELINE_GRAY for k in order],
                                text=[f"${m[k] / 1e3:,.0f}k" for k in order], textposition="outside"))
        fig2.update_yaxes(autorange="reversed")
        xs = [m[k] for k in order]
        fig2.update_traces(cliponaxis=False)          # keep outside labels visible (e.g. -$717k)
        fig2.update_xaxes(range=[min(0, min(xs)) * 1.35, max(xs) * 1.6])
        bcol.plotly_chart(layout(fig2, "전국 7년 하루 순이익 (30회 평균, 추가 설비비 차감)", 380), width="stretch")
    st.caption("결정 #40~#51 · 결과 장부 R-701~R-709 · 현행 설비 = 실측이 가리키는 가동 설비(수도권 2·포항 75) · 지도는 시군구청 좌표 근사")

# ---------------- ⑦ operational twin (M12, experiment 10)
OPS = ROOT / "reports" / "exp10_ops_twin"
SCEN_KO = {"base": "평상시", "surge": "수도권 물량 급증 (×1.3, 2029.3~5)", "outage": "수도권 설비 절반 고장 (2029.9)"}


@st.cache_data
def load_shadow(scen, rep):
    import pickle
    f = OPS / "raw" / f"B_{scen}_{rep}.pkl"
    return pickle.load(open(f, "rb")) if f.exists() else None


with tab7:
    import datetime as _dt
    st.markdown("매주 월요일, 트윈이 센터 5곳의 **지금 상태**(창고, 검사 대기, 검사 중, 판매 대기, 남은 설비 일정)와 "
                "**최근 4주 도착량**을 받아 그 상태에서 21일 앞을 10번 돌린다. 아래는 2028~2030년을 다시 재생한 화면이다. "
                "'현실'에는 트윈이 미리 모르는 사건을 넣었다.")
    c1, c2, c3 = st.columns([1.4, 0.6, 1])
    scen = c1.radio("현실에 넣은 사건", list(SCEN_KO), format_func=SCEN_KO.get, horizontal=True)
    rep = c2.selectbox("현실 반복", [0, 1, 2])
    sync = c3.radio("물량 추정", ["s", "p"], horizontal=True,
                    format_func=lambda k: {"s": "동기화 (최근 4주 관측)", "p": "계획값만"}[k])
    res = load_shadow(scen, rep)
    if res is None:
        st.info("실험 10-B 결과가 아직 없다: uv run python scripts/exp10_ops_twin.py B")
    else:
        d0 = _dt.date(2027, 1, 1)
        days = [r["day"] for r in res["log"]]
        wk = st.select_slider("주 (월요일)", options=list(range(len(days))), value=min(60, len(days) - 1),
                              format_func=lambda i: str(d0 + _dt.timedelta(days=days[i])))
        rec, d = res["log"][wk], days[wk]
        ids, sto = res["ids"], np.array(res["storage"])
        p14 = rec[f"p14_{sync}"]
        cols = st.columns(len(ids))
        for j, cid in enumerate(ids):
            warn = p14[j] >= 0.5
            cols[j].metric(CEN_KO[cid] + " 창고", f"{rec['occ_now'][j]:,} / {sto[j]:,}")
            cols[j].markdown(f"{'⚠️ **경고**' if warn else '정상'} · 14일 안에 외부 위탁 확률 **{p14[j]:.0%}**")
        fig = go.Figure()
        for j, cid in enumerate(ids):
            col = viz.CATEGORICAL[j]
            real = [res["daily"].get(d + k, [np.nan] * len(ids))[j] for k in range(0, 15)]
            q7, q14 = rec[f"q_{sync}7"], rec[f"q_{sync}14"]
            x = [0, 7, 14]
            lo = [rec["occ_now"][j], q7[0, j], q14[0, j]]
            hi = [rec["occ_now"][j], q7[2, j], q14[2, j]]
            mid = [rec["occ_now"][j], q7[1, j], q14[1, j]]
            fig.add_scatter(x=x + x[::-1], y=hi + lo[::-1], fill="toself", fillcolor=col, opacity=0.15,
                            line=dict(width=0), hoverinfo="skip", showlegend=False)
            fig.add_scatter(x=x, y=mid, mode="lines+markers", line=dict(color=col, width=2, dash="dash"),
                            name=f"{CEN_KO[cid]} 예측", legendgroup=cid)
            fig.add_scatter(x=list(range(15)), y=real, mode="lines", line=dict(color=col, width=2),
                            name=f"{CEN_KO[cid]} 실제", legendgroup=cid)
            fig.add_hline(y=sto[j], line=dict(color=col, width=1, dash="dot"))
        fig.update_xaxes(title="오늘부터 며칠 뒤")
        fig.update_yaxes(title="창고에 있는 배터리 (개)")
        st.plotly_chart(layout(fig, "14일 예측 (점선 = 예측 중앙값, 띠 = 80% 범위, 실선 = 실제, 점 수평선 = 창고 한도)", 460),
                        width="stretch")
        st.caption(f"물량 추정: 동기화 {rec['rate_sync']:,.0f}개/일 · 계획 {rec['rate_plan']:,.0f}개/일")

    st.divider()
    k1, k2 = st.columns(2)
    acc = read("exp10_ops_twin/B_accuracy.csv")
    sk = read("exp10_ops_twin/B_warning_skill.csv")
    if acc is not None and sk is not None:
        t = acc.assign(상황=acc.scen.map(lambda s: SCEN_KO[s].split(" (")[0]),
                       물량=acc.forecast.map({"s": "동기화", "p": "계획값"}))
        k1.markdown("**예측 정확도** (2028~2030 매주, 센터 5곳, 현실 3회)")
        k1.dataframe(t[["상황", "물량", "lead", "mae", "coverage80"]].rename(
            columns={"lead": "며칠 뒤", "mae": "평균 오차(개)", "coverage80": "80% 범위 적중"}).style.format(
            {"평균 오차(개)": "{:,.0f}", "80% 범위 적중": "{:.0%}"}), width="stretch", hide_index=True)
        s2 = sk.assign(상황=sk.scen.map(lambda s: SCEN_KO[s].split(" (")[0]),
                       물량=sk.forecast.map({"s": "동기화", "p": "계획값"}))
        k2.markdown("**14일 안 외부 위탁 경고** (확률 0.5 이상이면 경고)")
        k2.dataframe(s2[["상황", "물량", "events", "hit_rate", "false_alarm_ratio", "brier"]].rename(
            columns={"events": "실제 위탁 발생(센터·주)", "hit_rate": "적중률", "false_alarm_ratio": "오경보 비율", "brier": "브라이어 점수"}
        ).style.format({"적중률": "{:.0%}", "오경보 비율": "{:.0%}", "브라이어 점수": "{:.3f}"}), width="stretch", hide_index=True)
        k2.caption("적중률 100%에는 2030년처럼 이미 계속 위탁 중인 주가 많이 섞여 있다. 위탁이 새로 시작되는 133건만 보면 "
                   "트윈은 평균 10.2일 전, 지난 7일 추세를 연장하는 단순 방법은 9.5일 전에 경고했다 (R-745).")
    cp = read("exp10_ops_twin/C_plan_summary.csv")
    if cp is not None:
        PL = {"as_is": "지금 그대로", "bid_twice": "매각 월 2회 (1일·16일)", "all_x1.5": "모든 창고 ×1.5",
              **{f"add_{c}": f"{CEN_KO[c]} 창고 +250" for c in CEN_KO}}
        cp = cp[cp.plan != "as_is"].sort_values("gain_per_day")
        fig3 = go.Figure(go.Bar(y=[PL[p] for p in cp.plan], x=cp.gain_per_day, orientation="h",
                                marker_color=[viz.POLICY_COLORS["P4"] if v > 0 else viz.BASELINE_GRAY for v in cp.gain_per_day],
                                error_x=dict(type="data", symmetric=False, array=cp.ci_high - cp.gain_per_day,
                                             arrayminus=cp.gain_per_day - cp.ci_low, color=viz.TEXT_SECONDARY),
                                text=[f"${v:,.0f}" for v in cp.gain_per_day], textposition="outside"))
        fig3.update_traces(cliponaxis=False)
        st.plotly_chart(layout(fig3, "2029.7 상태에서 18개월 앞: 계획별 하루 이득 (비용 미포함 = 손익분기 금액, 95% 신뢰구간)", 420),
                        width="stretch")
    st.caption("결정 #53 · 실험 10 (`scripts/exp10_ops_twin.py`) · '현실'은 실제 현장 자료가 없어 시뮬레이션으로 대신한다")

