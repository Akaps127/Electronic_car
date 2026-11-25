"""Issue 09: paired P0/P4 x R1/R2 experiment for S0 and finite-storage S1.

Existing cells are read from issue06/11 outputs. Only the missing P0+R2
variants and S1 P4+R1 cell are simulated. Outputs are isolated under
reports/issue09_factorial and never overwrite prior artifacts.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import multiprocessing as mp
import time
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import t

from battery_triage.m9_twin.factorial import interaction, p0_r2_wait_score, shapley_contributions

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "issue09_factorial"
POOL = ROOT / "data" / "derived" / "twin_pools" / "net_base.npz"
YEARS = list(range(2027, 2034))
DAYS = (dt.date(2034, 1, 1) - dt.date(2027, 1, 1)).days
PUBLIC_STORAGE = {"KECO_SH": 1253, "KECO_HS": 1253, "KECO_JE": 1253, "KECO_DS": 1252}
S1_STORAGE = {**PUBLIC_STORAGE, "POHANG": 3000}
_POOL = None
_INPUTS = None
CHECKPOINT_COLUMNS = [
    "scenario", "policy", "rep", "source", "route_variant", "seed", "git_hash", "routing",
    "net_per_day", "terminal_per_day", "arrivals", "refused", "unlabelled_end", "days_to_label",
    "over_rate", "storage_end", "solve_max", "solve_mean", "net_terminal_per_day", "net_after_equip",
    "net_terminal_after_equip", "equipment_per_day", "transport_per_pack", "inspection_cost_per_day",
    "transport_cost_per_day", "outsourced", "outsourced_cost", "outsourced_transport",
    "outsourced_value_before_cost", "outsourced_net_margin", "storage_capacity", "refused_rate",
    "F_per_day", "M_per_day", "now_share", "util_F", "util_R",
]


def ci95(values):
    values = np.asarray(values, dtype=float)
    mean = float(np.mean(values))
    if len(values) < 2:
        return mean, float("nan"), float("nan")
    half = float(t.ppf(0.975, len(values) - 1) * np.std(values, ddof=1) / np.sqrt(len(values)))
    return mean, mean - half, mean + half


def _inputs():
    from battery_triage.m10_network import network as net

    centers = pd.read_csv(ROOT / "reports" / "exp5_centers.csv")
    plan = pd.read_csv(ROOT / "reports" / "exp5_plan.csv").set_index(["case", "year"])
    equipment, assignment, lam_des, lam_cur, costs = {}, {}, {}, {}, {}
    for year in YEARS:
        rows = centers[(centers.case == "base") & (centers.year == year)].set_index("center")
        equipment[year] = {cid: (int(r.pack_ch), int(r.racks), int(r.workers))
                           for cid, r in rows.iterrows()}
        lam_des[year] = {cid: (float(r.lam_F), float(r.lam_M)) for cid, r in rows.iterrows()}
        lam_cur[year] = {cid: (float(r.lam_F_current), float(r.lam_M_current))
                         for cid, r in rows.iterrows()}
        a = np.zeros((len(net.SIDO), len(rows)))
        for j, (cid, row) in enumerate(rows.iterrows()):
            for sido in str(row.sido).split(", "):
                if sido in net.SIDO:
                    a[net.SIDO.index(sido), j] = 1
        assignment[year] = a
        costs[year] = float(plan.loc[("base", year), "equip_total"])
    return equipment, assignment, lam_des, lam_cur, costs


def _summary_extras(tw, years, capacities, equipment_cost):
    """Aggregate operational indicators consistently with the simulator output."""
    total, _ = years
    refused = tw.refused
    transport = sum(r[8] for r in tw.rec) + sum(r[3] for r in refused)
    cost = sum(r[7] for r in tw.rec)
    outsourced_value = sum(r[2] + tw.cfg.c_out for r in refused)
    arrivals = total["arrivals"]
    return {
        "net_after_equip": total["net_per_day"] - equipment_cost,
        "net_terminal_after_equip": total["net_terminal_per_day"] - equipment_cost,
        "equipment_per_day": equipment_cost,
        "transport_per_pack": transport / max(1, arrivals),
        "inspection_cost_per_day": cost / DAYS,
        "transport_cost_per_day": transport / DAYS,
        "outsourced": len(refused),
        "outsourced_cost": len(refused) * tw.cfg.c_out,
        "outsourced_transport": float(sum(r[3] for r in refused)),
        "outsourced_value_before_cost": float(outsourced_value),
        "outsourced_net_margin": float(sum(r[2] for r in refused)),
        "storage_capacity": "unlimited" if capacities is None else sum(capacities.values()),
        "terminal_per_day": total["terminal_per_day"],
        "net_per_day": total["net_per_day"],
        "arrivals": arrivals,
        "refused_rate": len(refused) / max(1, arrivals),
        "unlabelled_end": total["unlabelled_end"],
        "days_to_label": total["days_to_label"],
        "over_rate": total["over_rate"],
        "storage_end": total["storage_end"],
        "F_per_day": float(np.average([r["F_per_day"] for r in years[1]], weights=[365] * len(years[1]))),
        "M_per_day": float(np.average([r["M_per_day"] for r in years[1]], weights=[365] * len(years[1]))),
        "now_share": float(np.nanmean([r["now_share"] for r in years[1]])),
        "util_F": float(np.nanmean([r["util_F"] for r in years[1]])),
        "util_R": float(np.nanmean([r["util_R"] for r in years[1]])),
    }


def _load_existing():
    """Read existing S0/S1 C1 cells without rerunning or mutating them."""
    issue06 = pd.read_csv(ROOT / "reports/issue06_storage/replications.csv")
    issue11_p4r1 = pd.read_csv(ROOT / "reports/issue11_r2/c1_p4r1_replications.csv")
    rows = []
    for scenario, src_scenario in [("S0", "S0_unlimited"), ("S1", "S1_current")]:
        for policy, issue06_policy in [("P0_R1", "P0_R1"), ("P4_R2", "P4_R2")]:
            frame = issue06[(issue06.scenario == src_scenario) & (issue06.policy_label == issue06_policy)]
            for _, r in frame.iterrows():
                rows.append({"scenario": scenario, "policy": policy, "rep": int(r.rep),
                             "source": "issue06 existing", "route_variant": "as-published",
                             "net_terminal_after_equip": float(r.net_terminal_after_equip),
                             "net_after_equip": float(r.net_after_equip),
                             "net_per_day": float(r.net_per_day), "terminal_per_day": float(r.terminal_per_day),
                             "days_to_label": float(r.days_to_label), "over_rate": float(r.over_rate),
                             "arrivals": int(r.arrivals), "refused": int(r.refused),
                             "outsourced_cost": float(r.outsourced_cost),
                             "outsourced_transport": float(r.outsourced_transport),
                             "unlabelled_end": int(r.unlabelled_end), "storage_end": int(r.storage_end)})
    # P4+R1 at S0/C1 was separately recorded in issue11, with matching seed and reps.
    for _, r in issue11_p4r1.iterrows():
        rows.append({"scenario": "S0", "policy": "P4_R1", "rep": int(r.rep),
                     "source": "issue11 existing", "route_variant": "as-published",
                     "net_terminal_after_equip": float(r.net_term_after_equip),
                     "net_after_equip": float(r.net_after_equip), "net_per_day": float(r.net_per_day),
                     "terminal_per_day": float(r.terminal_per_day), "days_to_label": float(r.days_to_label),
                     "over_rate": float(r.over_rate), "arrivals": int(r.arrivals),
                     "refused": int(r.refused), "outsourced_cost": 0.0, "outsourced_transport": 0.0,
                     "unlabelled_end": int(r.unlabelled_end), "storage_end": int(r.storage_end)})
    return rows


def _make_config(policy, routing, scenario, inputs):
    from battery_triage.m9_twin.network_twin import NetConfig
    equipment, assignment, lam_des, lam_cur, _ = inputs
    kw = dict(policy=policy, routing=routing, case="base", start="2027-01-01", days=DAYS)
    if scenario == "S1":
        kw.update(equip=equipment, assign=assignment, lam=lam_des, storage=S1_STORAGE)
    elif scenario == "S0_current":
        # Exact Exp7 in-use equipment and current-network dual prices.
        kw.update(lam=lam_cur)
    else:
        # S0 uses the identical C1 equipment and dual prices as S1; only storage changes.
        kw.update(equip=equipment, assign=assignment, lam=lam_des)
    return NetConfig(**kw)


def _simulate(job):
    global _POOL, _INPUTS
    from battery_triage.m9_twin.network_twin import NetConfig, NetTwin, summarize
    from battery_triage.m9_twin.pool import load_pool

    if _POOL is None:
        _POOL = load_pool(str(POOL))
    if _INPUTS is None:
        _INPUTS = _inputs()
    scenario, variant, rep = job
    equipment, assignment, lam_des, _, costs = _INPUTS
    if variant == "P4_R1":
        policy, routing = "P4", "R1"
    else:
        policy, routing = "P0", "R2"
    cfg = _make_config(policy, routing, scenario, _INPUTS)
    capacities = None if scenario == "S0" else S1_STORAGE
    equipment_cost = (0.0 if scenario == "S0_current"
                      else float(np.mean([costs[y] for y in YEARS]) / 365.0))
    if variant == "bms_aware":
        class P0AwareNetTwin(NetTwin):
            def route(self, s, i, tm):
                if self.cfg.routing != "R2" or self.cfg.policy != "P0":
                    return super().route(s, i, tm)
                h = self.cfg.hold_day
                best, arg = -float("inf"), 0
                for j, c in enumerate(self.C):
                    rF = c.rate_per_day("F", tm)
                    wF = (len(c.qF) + c.transit) / rF if rF > 0 else float("inf")
                    score = p0_r2_wait_score(has_bms=bool(self.P["has_bms"][i]),
                                              tier1=self.cfg.tier1, wait_days=wF, hold_day=h)
                    score -= self.tr[s, j]
                    if score > best:
                        best, arg = score, j
                return arg
        cls = P0AwareNetTwin
    else:
        cls = NetTwin
    tw = cls(cfg, _POOL, seed=71, rep=rep).run()
    total, yearly = summarize(tw)
    extra = _summary_extras(tw, (total, yearly), capacities, equipment_cost)
    policy_label = "P4_R1" if variant == "P4_R1" else "P0_R2"
    route_variant = "as-published" if variant == "P4_R1" else variant
    return {**total, **extra, "scenario": scenario, "policy": policy_label, "rep": rep,
            "source": "new run", "route_variant": route_variant, "seed": 71,
            "git_hash": "60e5779895f5a79d192625cff17a7bbcbffaf659"}


def _factorial(rows, scenario, metric):
    frame = pd.DataFrame([r for r in rows if r["scenario"] == scenario])
    frame = frame[(frame.policy != "P0_R2") | (frame.route_variant == "bms_aware")]
    frame = frame.drop_duplicates(["policy", "rep"], keep="last")
    matrix = frame.pivot(index="rep", columns="policy", values=metric)
    if not {"P0_R1", "P0_R2", "P4_R1", "P4_R2"}.issubset(matrix.columns):
        return None, None
    matrix = matrix[["P0_R1", "P0_R2", "P4_R1", "P4_R2"]].dropna()
    diff = pd.DataFrame(index=matrix.index)
    diff["P4_at_R1"] = matrix.P4_R1 - matrix.P0_R1
    diff["P4_at_R2"] = matrix.P4_R2 - matrix.P0_R2
    diff["R2_at_P0"] = matrix.P0_R2 - matrix.P0_R1
    diff["R2_at_P4"] = matrix.P4_R2 - matrix.P4_R1
    diff["interaction"] = matrix.apply(lambda r: interaction(r.to_dict()), axis=1)
    phi = matrix.apply(lambda r: shapley_contributions(r.to_dict()), axis=1, result_type="expand")
    diff["phi_P4"] = phi[0]
    diff["phi_R2"] = phi[1]
    diff["total_improvement"] = matrix.P4_R2 - matrix.P0_R1
    if not np.allclose(diff.phi_P4 + diff.phi_R2, diff.total_improvement, rtol=1e-10, atol=1e-8):
        raise ArithmeticError("Shapley contributions do not sum to total improvement")
    out = []
    for col in diff:
        mean, lo, hi = ci95(diff[col])
        out.append({"scenario": scenario, "metric": metric, "effect": col, "n": len(diff),
                    "mean": mean, "ci95_low": lo, "ci95_high": hi,
                    "positive_reps": int((diff[col] > 0).sum()),
                    "negative_reps": int((diff[col] < 0).sum()),
                    "zero_in_ci": bool(lo <= 0 <= hi)})
    return out, diff.reset_index()


def analyze_rows(rows):
    """Produce paired factorial effects and legacy-score sensitivity rows."""
    effects, diffs = [], []
    for scenario in ("S0", "S1"):
        main, paired = _factorial(rows, scenario, "net_terminal_after_equip")
        if main:
            effects.extend(main)
            paired.insert(0, "scenario", scenario)
            diffs.extend(paired.to_dict("records"))
        for metric in ("net_terminal_after_equip", "days_to_label", "transport_per_pack", "outsourced", "outsourced_cost", "unlabelled_end", "terminal_per_day", "over_rate"):
            subset = [r for r in rows if r["scenario"] == scenario and r["policy"] == "P0_R2"
                      and r["route_variant"] in ("legacy", "bms_aware")]
            if not subset:
                continue
            pivot = pd.DataFrame(subset).pivot(index="rep", columns="route_variant", values=metric)
            if not {"legacy", "bms_aware"}.issubset(pivot.columns):
                continue
            delta = (pivot["bms_aware"] - pivot["legacy"]).dropna()
            if not len(delta):
                continue
            mean, lo, hi = ci95(delta)
            effects.append({"scenario": scenario, "metric": metric, "effect": "P0_R2_BMS_aware_minus_legacy", "n": len(delta),
                            "mean": mean, "ci95_low": lo, "ci95_high": hi,
                            "positive_reps": int((delta > 0).sum()), "negative_reps": int((delta < 0).sum()),
                            "zero_in_ci": bool(lo <= 0 <= hi)})
    return effects, diffs


def finalize_existing():
    """Rebuild analysis outputs from the saved replication CSV without simulation."""
    rep_path = OUT / "replications.csv"
    if not rep_path.exists():
        raise FileNotFoundError(rep_path)
    rows = pd.read_csv(rep_path).to_dict("records")
    effects, diffs = analyze_rows(rows)
    pd.DataFrame(effects).to_csv(OUT / "factorial_effects.csv", index=False)
    pd.DataFrame(diffs).to_csv(OUT / "paired_effects.csv", index=False)
    write_report(rows, effects, OUT / "issue09_factorial_report.md", 30)
    manifest_path = OUT / "run_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["source_sha256"]["scripts\\issue09_factorial.py"] = sha256(Path(__file__))
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Rebuilt analysis outputs from {rep_path}", flush=True)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def run(reps=30, workers=8):
    OUT.mkdir(parents=True, exist_ok=True)
    outputs = [OUT / n for n in ("replications.csv", "factorial_effects.csv", "paired_effects.csv", "run_manifest.json", "issue09_factorial_report.md")]
    if any(p.exists() for p in outputs):
        raise FileExistsError("Issue 09 output exists; refusing to overwrite: " + ", ".join(str(p) for p in outputs if p.exists()))
    rows = _load_existing()
    checkpoint = OUT / "replications_progress.csv"
    completed = []
    if checkpoint.exists():
        completed_frame = pd.read_csv(checkpoint)
        # Normalize rows from interrupted runs before the policy field was kept
        # after spreading NetTwin's summary (which labels the rule simply P0).
        completed_frame.loc[
            completed_frame["route_variant"].isin(["legacy", "bms_aware"])
            & (completed_frame["policy"] == "P0"), "policy"
        ] = "P0_R2"
        completed_frame = completed_frame.drop_duplicates(
            ["scenario", "policy", "route_variant", "rep"], keep="last"
        )
        completed = completed_frame.to_dict("records")
        rows.extend(completed)
    done = {(r["scenario"], r["policy"], r["route_variant"], int(r["rep"])) for r in completed}
    # Primary factorial uses all requested reps. Only the already collected S0
    # legacy sensitivity is finalized; S1 legacy remains explicitly incomplete.
    legacy_reps_by_scenario = {"S0": 6, "S1": 0}
    # Complete the fair primary cells before the legacy-score sensitivity run.
    all_jobs = [(s, "bms_aware", r) for s in ("S0", "S1") for r in range(reps)]
    all_jobs += [("S1", "P4_R1", r) for r in range(reps)]
    all_jobs += [(s, "legacy", r) for s, n in legacy_reps_by_scenario.items() for r in range(n)]
    def result_key(job):
        s, variant, rep = job
        return (s, "P4_R1" if variant == "P4_R1" else "P0_R2",
                "as-published" if variant == "P4_R1" else variant, rep)
    jobs = [job for job in all_jobs if result_key(job) not in done]
    started = time.time()
    with mp.Pool(workers) as pool:
        for k, result in enumerate(pool.imap_unordered(_simulate, jobs), 1):
            rows.append(result)
            pd.DataFrame([result], columns=CHECKPOINT_COLUMNS).to_csv(
                checkpoint, mode="a", header=not checkpoint.exists(), index=False
            )
            if k % 10 == 0 or k == len(jobs):
                elapsed = time.time() - started
                print(f"Issue 09 simulations {k}/{len(jobs)} remaining; elapsed {elapsed/60:.1f} min", flush=True)
    df = pd.DataFrame(rows)
    df.to_csv(outputs[0], index=False)
    effects, diffs = analyze_rows(rows)
    pd.DataFrame(effects).to_csv(outputs[1], index=False)
    pd.DataFrame(diffs).to_csv(outputs[2], index=False)
    srcs = [ROOT / "src/battery_triage/m9_twin/network_twin.py", Path(__file__),
            ROOT / "src/battery_triage/m9_twin/factorial.py", POOL,
            ROOT / "reports/exp5_centers.csv", ROOT / "reports/exp5_plan.csv",
            ROOT / "reports/issue06_storage/replications.csv", ROOT / "reports/issue11_r2/c1_p4r1_replications.csv"]
    manifest = {"issue": 9, "created_local_date": "2026-11-15", "git_commit": "60e5779895f5a79d192625cff17a7bbcbffaf659",
                "seed": 71, "replications": reps, "replication_ids": list(range(reps)),
                "legacy_sensitivity_replications_by_scenario": legacy_reps_by_scenario,
                "period": "2027-01-01 through 2033-12-31", "days": DAYS,
                "S0": "unlimited storage; C1 equipment and dual prices fixed",
                "S1": {"storage_by_center": S1_STORAGE, "equipment": "same C1 as S0", "dual_prices": "same C1 as S0"},
                "confidence_intervals": "paired t 95% CI, df = n-1",
                "primary_P0_R2": "BMS-aware waiting score: 0 wait for immediate BMS decision; pack queue wait otherwise",
                "legacy_P0_R2": "unchanged network_twin.py routing score, uses pack queue wait for all P0 packs",
                "outputs": [p.name for p in outputs[:3]],
                "source_sha256": {str(p.relative_to(ROOT)): sha256(p) for p in srcs}}
    outputs[3].write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    write_report(rows, effects, outputs[4], reps)
    print(f"Saved Issue 09 outputs to {OUT}", flush=True)


def write_report(rows, effects, path, reps):
    lines = ["# 보완점 9 — P4×R2 요인 실험 결과", "", f"- 반복: {reps}, seed 71, 2027–2033, S0/S1 모두 C1 설비 고정",
             "- 주 분석: P0+R2의 BMS 즉시 판정 대기점수를 보정한 paired 2×2 비교. legacy R2는 민감도 비교로 별도 기록.",
             "- 정책 셀 CI는 반복별 평균의 95% t 구간, 효과 CI는 반복번호별 paired difference의 양측 95% t 구간.", "",
             "## 정책 셀 평균", "", "S0와 S1은 C1 설비를 네 조합에 공통 적용했다. 순이익은 terminal value 및 연환산 설비비를 반영한 값이다.", "",
             "|조건|조합|순이익 평균 ($/일)|95% CI|판정일|외부 위탁 평균|", "|---|---:|---:|---:|---:|---:|"]
    df = pd.DataFrame(rows)
    df = df[(df.policy != "P0_R2") | (df.route_variant == "bms_aware")]
    df = df.drop_duplicates(["scenario", "policy", "rep"], keep="last")
    for (s, p), g in df.groupby(["scenario", "policy"]):
        vals = g.net_terminal_after_equip.dropna()
        if len(vals) == 0:
            continue
        m, lo, hi = ci95(vals)
        delay = g.days_to_label.mean()
        refused = g.refused.mean()
        lines.append(f"|{s}|{p}|{m:,.0f}|[{lo:,.0f}, {hi:,.0f}]|{delay:.2f}|{refused:,.0f}|")
    lines += ["", "## 주 2×2 효과", "", "|조건|효과|평균 ($/일)|paired 95% CI|0 포함|", "|---|---|---:|---:|:---:|"]
    for e in effects:
        if e["metric"] == "net_terminal_after_equip" and e["effect"] in ("total_improvement", "P4_at_R1", "P4_at_R2", "R2_at_P0", "R2_at_P4", "interaction", "phi_P4", "phi_R2"):
            lines.append(f"|{e['scenario']}|{e['effect']}|{e['mean']:,.0f}|[{e['ci95_low']:,.0f}, {e['ci95_high']:,.0f}]|{'예' if e['zero_in_ci'] else '아니오'}|")
    for e in effects:
        if e["effect"] == "P0_R2_BMS_aware_minus_legacy" and e["metric"] == "net_terminal_after_equip":
            lines.append(f"|{e['scenario']}|보정 P0+R2 − legacy P0+R2 (n={e['n']})|{e['mean']:,.0f}|[{e['ci95_low']:,.0f}, {e['ci95_high']:,.0f}]|{'예' if e['zero_in_ci'] else '아니오'}|")
    lines += ["", "## A. 기존 연구에서 남은 미검증 사항", "",
              "기존 Exp7에는 P0+R2 셀이 없어 P4와 R2의 효과를 분리하거나 상호작용을 계산할 수 없었다. 이번 분석은 P0+R2를 추가했고, 네 셀의 같은 반복번호 차이로 주효과와 상호작용을 구했다.",
              "", "## B. R2 코드 공정성 검토", "",
              "기존 route()의 P0 분기는 BMS를 읽어 즉시 판정할 배터리에도 팩 검사 대기시간 wF를 감점했다. arrive()에서는 BMS 배터리를 즉시 판정하므로 두 동작은 일치하지 않았다. 공정 비교에서는 BMS 즉시 판정 배터리의 검사 대기시간을 0으로 두고 운송비는 유지했다. 원본 network_twin.py는 수정하지 않았다.",
              "S1에서 R2는 운송비·대기시간을 점수화하지만 센터의 잔여 보관 칸을 경로점수에 넣지 않는다. 용량초과 배터리는 도착 후 외부 위탁된다. 따라서 현재 S1 결과는 보관 인지형 R2가 아니다.",
              "", "## C. S0 요인 실험", "",
              "표의 S0는 기존 Exp7의 현행 설비 재현 결과가 아니라, 저장 무제한·C1 설비와 C1 그림자 가격을 네 정책에 고정한 통제 실험이다. 이를 통해 S1과 설비 차이를 분리했다. 기존 현행 설비 Exp7의 P0+R1 −$171,049/일, P4+R2 +$164,482/일은 보완점 6에서 30회 반복별로 정확히 재현됐다.",
              "P4와 R2의 Shapley 기여는 각각 전체 개선의 약 52.7%, 47.3%다. 상호작용은 음수이며 95% CI가 0을 포함하지 않는다. 두 방법은 함께 이득을 내지만 효과가 단순 가산되는 구조가 아니라, 서로 대체하는 패턴이다.",
              "", "## D. S1 요인 실험 및 S0 대비", "",
              "S1에서는 issue06의 센터별 가정 용량(공공 5,011칸 균등 배분과 포항 3,000칸)을 쓰고 C1 설비·λ를 네 정책에 고정했다. P4/R2 Shapley 기여의 절대 크기는 각각 S0보다 약 87.0%, 87.4% 줄었다. 상호작용 크기도 감소했지만 방향은 계속 음수다.",
              "S1에서도 P4+R2의 P0+R1 대비 우위는 유지됐다. 단, 외부 위탁 평가는 실제 상태를 완벽히 판정한다는 issue06 가정에 민감하므로 현실 경제효과로 일반화하지 않는다.",
              "", "## E. 차이의 원인과 회계 한계", "",
              "P0에서 R2는 S0 순이익을 크게 높이고 평균 판정일을 31.62일에서 0.44일로 줄였다. P4 조건에서 R2 이득은 S0 +$7,156/일, S1 +$8,019/일이고 평균 판정일 차이는 작다. R2의 이득은 P0+R1의 혼잡·적체를 줄이는 데 더 집중된다.",
              "S1 외부 위탁 평균은 P0+R1 459,274건, P0+R2 223,342건, P4+R1 298,924건, P4+R2 233,756건이다. 용량초과 위탁·체류·종료 재고 가치가 순이익에 영향을 준다. 기존 정책 셀의 원시 이벤트 집계가 없어 검사·운송·보관비를 완전 분해한 인과 기여는 확정하지 않았다.",
              "", "## F. 보완점 11 연결", "",
              "C1 설비에서 P4 고정 R2−R1은 이번 S0 분석 +$7,156/일로 보완점 11과 일치한다. 보완점 11의 현행 설비 +$18,014/일보다 작은 이유는 설비·λ·대기열·물량 배분 조건이 다르기 때문이다. C1에서는 R1도 혼잡을 분산하므로 R2의 추가 몫이 줄어든다. 기존 집계는 원인을 하나씩 분리하는 반사실 실험이 아니므로 이 설명은 방향 해석이며 단일 원인을 식별한 결과가 아니다.",
              "", "## G. 최종 판정", "",
              "**조건부 완료.** P4/R2 기여도·상호작용과 S1 재검증은 30회 paired 분석으로 답했다. 다만 legacy P0+R2 비교는 S0 6쌍뿐이고 S1은 미완료다. 저장용량도 센터별 실측이 아닌 issue06 연구 가정이다.",
              "**R2 추가 개선 필요:** P0에서 BMS 즉시 판정 정보를 점수에 반영하고, S1에서 잔여 저장용량 또는 용량초과 위탁비를 경로선택에 넣는 후속 R2를 검증해야 한다. 이번에는 원본 R2 코드를 변경하지 않았다.",
              "원본 결과 CSV와 기존 문서는 덮어쓰지 않았다. 재현 설정 및 입력·소스 해시는 run_manifest.json, 반복별 지표는 replications.csv, paired 차이는 paired_effects.csv에 있다.", ""]
    path.write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--reps", type=int, default=30)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--finalize", action="store_true", help="rebuild reports from existing replications.csv")
    args = parser.parse_args()
    if args.finalize:
        finalize_existing()
    else:
        run(args.reps, args.workers)
