"""Complete the Exp7 current-equipment S0 factorial using its three saved cells."""
from __future__ import annotations

import json
import multiprocessing as mp
from pathlib import Path

import pandas as pd

from issue09_factorial import OUT, _factorial, _simulate, ci95, sha256

ROOT = Path(__file__).resolve().parents[1]
CHECKPOINT = OUT / "current_s0_progress.csv"
RAW = OUT / "current_s0_replications.csv"
EFFECTS = OUT / "current_s0_effects.csv"
PAIRED = OUT / "current_s0_paired.csv"
MANIFEST = OUT / "current_s0_manifest.json"
REPORT = OUT / "issue09_factorial_report.md"


def saved_cells():
    out = []
    old = pd.read_csv(ROOT / "reports/issue06_storage/replications.csv")
    old = old[old.scenario == "S0_historic_reproduction"]
    for _, r in old.iterrows():
        if r.policy_label not in ("P0_R1", "P4_R2"):
            continue
        out.append({"scenario": "S0_current", "policy": r.policy_label, "rep": int(r.rep),
                    "source": "issue06 exact Exp7 reproduction", "route_variant": "as-published",
                    "net_terminal_after_equip": float(r.net_terminal_after_equip),
                    "net_after_equip": float(r.net_after_equip), "net_per_day": float(r.net_per_day),
                    "terminal_per_day": float(r.terminal_per_day), "days_to_label": float(r.days_to_label),
                    "over_rate": float(r.over_rate), "arrivals": int(r.arrivals),
                    "refused": int(r.refused), "outsourced_cost": float(r.outsourced_cost),
                    "outsourced_transport": float(r.outsourced_transport),
                    "unlabelled_end": int(r.unlabelled_end), "storage_end": int(r.storage_end)})
    exp7 = pd.read_csv(ROOT / "reports/exp7_main.csv")
    exp7 = exp7[(exp7.config == "cur_P4") & (exp7.case == "base") &
                (exp7.variant.fillna("") == "")]
    for _, r in exp7.iterrows():
        out.append({"scenario": "S0_current", "policy": "P4_R1", "rep": int(r.rep),
                    "source": "exp7_main.csv", "route_variant": "as-published",
                    "net_terminal_after_equip": float(r.net_terminal_per_day),
                    "net_after_equip": float(r.net_per_day), "net_per_day": float(r.net_per_day),
                    "terminal_per_day": float(r.terminal_per_day), "days_to_label": float(r.days_to_label),
                    "over_rate": float(r.over_rate), "arrivals": int(r.arrivals),
                    "refused": int(r.refused), "outsourced_cost": 0.0, "outsourced_transport": 0.0,
                    "unlabelled_end": int(r.unlabelled_end), "storage_end": int(r.storage_end)})
    return out


def main(reps=30, workers=4):
    rows = saved_cells()
    done = set()
    if RAW.exists():
        raw = pd.read_csv(RAW)
        rows.extend(raw.to_dict("records"))
        done = {(r.scenario, r.policy, int(r.rep)) for r in raw.itertuples()
                if r.policy == "P0_R2" and r.route_variant == "bms_aware"}
    elif CHECKPOINT.exists():
        progress = pd.read_csv(CHECKPOINT)
        rows.extend(progress.to_dict("records"))
        done = {(r.scenario, r.policy, int(r.rep)) for r in progress.itertuples()}
    jobs = [("S0_current", "bms_aware", rep) for rep in range(reps) if ("S0_current", "P0_R2", rep) not in done]
    with mp.Pool(workers) as pool:
        for i, result in enumerate(pool.imap_unordered(_simulate, jobs), 1):
            rows.append(result)
            pd.DataFrame([result]).to_csv(CHECKPOINT, mode="a", header=not CHECKPOINT.exists(), index=False)
            if i % 5 == 0 or i == len(jobs):
                print(f"Current-equipment S0 P0+R2: {i}/{len(jobs)}", flush=True)
    raw_frame = pd.DataFrame(rows).drop_duplicates(["scenario", "policy", "rep"], keep="last")
    raw_frame.to_csv(RAW, index=False)
    effects, paired = _factorial(rows, "S0_current", "net_terminal_after_equip")
    pd.DataFrame(effects).to_csv(EFFECTS, index=False)
    paired.insert(0, "scenario", "S0_current")
    paired.to_csv(PAIRED, index=False)
    inputs = [ROOT / "reports/exp7_main.csv", ROOT / "reports/issue06_storage/replications.csv",
              ROOT / "src/battery_triage/m9_twin/network_twin.py", ROOT / "scripts/issue09_factorial.py",
              ROOT / "data/derived/twin_pools/net_base.npz"]
    MANIFEST.write_text(json.dumps({"scenario": "S0_current", "reps": reps, "seed": 71,
                                    "equipment": "Exp7 current: Seoul metro 2 chambers, Pohang 75 channels",
                                    "existing_cells": "P0_R1/P4_R1/P4_R2 reused from Exp7 and exact reproduction",
                                    "new_cell": "P0_R2 with BMS-aware wait scoring",
                                    "confidence_intervals": "paired t 95% CI, df=29",
                                    "source_sha256": {str(x.relative_to(ROOT)): sha256(x) for x in inputs}},
                                   ensure_ascii=False, indent=2), encoding="utf-8")
    report = REPORT.read_text(encoding="utf-8")
    if "## Exp7 현행 설비 S0 보충 2×2" in report:
        print(f"Current-equipment S0 results already present in {REPORT}", flush=True)
        return
    lines = ["", "## Exp7 현행 설비 S0 보충 2×2", "",
             "이 표는 현행 설비(수도권 2채널, 포항 75채널), 저장 무제한, current λ를 사용한 Exp7 조건이다. 기존 세 셀은 Exp7 또는 issue06의 정확 재현에서 재사용했고 P0+R2만 30회 추가했다.", "",
             "|조합|평균 순이익 ($/일)|95% CI|", "|---|---:|---:|"]
    frame = raw_frame
    for policy, group in frame.groupby("policy"):
        mean, lo, hi = ci95(group.net_terminal_after_equip)
        lines.append(f"|{policy}|{mean:,.0f}|[{lo:,.0f}, {hi:,.0f}]|")
    lines += ["", "|효과|평균 ($/일)|paired 95% CI|", "|---|---:|---:|"]
    for e in effects:
        lines.append(f"|{e['effect']}|{e['mean']:,.0f}|[{e['ci95_low']:,.0f}, {e['ci95_high']:,.0f}]|")
    lines += ["", "현행 설비 조건의 주 비교도 공통 seed 30회로 평가했다. 결과 파일: current_s0_replications.csv, current_s0_effects.csv, current_s0_paired.csv.", ""]
    REPORT.write_text(report + "\n".join(lines), encoding="utf-8")
    print(f"Saved current-equipment S0 results to {OUT}", flush=True)


if __name__ == "__main__":
    main()
