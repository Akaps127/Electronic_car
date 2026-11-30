"""M12 extension of the Issue 20 R0/R2 routing boundary study.

Outputs are isolated under reports/issue20_m12_routing/. Each paired replicate
uses identical demand-count streams and battery-pool draws across all four
routing × skip_full arms; service-failure draws remain endogenous to each arm.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import issue20_routing_boundary as issue20
from battery_triage.m12_ops.routing_selection import factorial_effects, summarize_paired

OUT = ROOT / "reports" / "issue20_m12_routing"
POOL_PATH = ROOT / "data" / "derived" / "twin_pools" / "net_base.npz"
_POOL = None
_INPUTS = None


def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def _init_worker():
    global _POOL, _INPUTS
    from battery_triage.m9_twin.pool import load_pool
    _POOL = load_pool(str(POOL_PATH))
    _INPUTS = issue20._inputs()


def _cells(raw: str) -> list[tuple[str, str]]:
    out = []
    for token in raw.split(","):
        cap, share = token.strip().split(":", 1)
        if (cap, share) not in out:
            out.append((cap, share))
    return out


def _effectiveness(arm: str, cap: str, share: str, year: str, years: int,
                   rep: int, seed: int) -> tuple[dict, list[dict], list[dict]]:
    from battery_triage.m9_twin.network_twin import NetConfig, NetTwin, summarize
    equipment, assignment, prices, costs = _INPUTS
    if years == 7:
        year_keys = tuple(range(2027, 2034))
        start, days = "2027-01-01", 2557
    else:
        year_keys = (int(year),)
        start = f"{year}-01-01"
        days = (dt.date(int(year) + 1, 1, 1) - dt.date(int(year), 1, 1)).days
    route, skip_name = arm.split("_")
    preserve_assignment = route == "R0P"
    if preserve_assignment:
        route = "R0"
    skip = skip_name == "ON"
    cap_by_center = issue20._capacity(cap)
    prof = issue20._share_profile(share)
    cfg = NetConfig(policy="P4", routing=route,
                    routing_variant="preserve_assignment" if preserve_assignment else "legacy",
                    start=start, days=days,
                    equip={y: equipment[y] for y in year_keys},
                    assign={y: assignment[y] for y in year_keys},
                    lam={y: prices[y] for y in year_keys},
                    storage=cap_by_center, skip_full=skip)

    class CommonInputTwin(NetTwin):
        """Keep exogenous arrivals and pack draws aligned across policy arms."""
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self._pool_rng = np.random.default_rng([self.seed, self.rep, 2301])
            self.draw_trace = []
            self.assignment_changes = 0

        def route(self, s, i, t):
            chosen = super().route(s, i, t)
            if self.cfg.routing == "R0":
                y = self.year(t)
                ys = [x for x in sorted(self.cfg.assign) if x <= y]
                assigned = int(np.argmax(self.cfg.assign[ys[-1]][s])) if ys else int(self.nearest[s])
                self.assignment_changes += int(chosen != assigned)
            return chosen

        def daily_rate(self, t):
            from battery_triage.m10_network import network as net
            return (net.national_demand(self.year(t), self.cfg.case)
                    * (1 - self.cfg.direct) * self.cfg.volume / 365.0 * prof)

        def draw(self, t):
            p = (0.0 if not self.cfg.tier1 else
                 __import__("battery_triage.m10_network.network", fromlist=["bms_share_path"])
                 .bms_share_path(self.year(t), self.cfg.bms_case))
            src = self.bms_idx if self._pool_rng.random() < p else self.nob_idx
            i = int(src[self._pool_rng.integers(len(src))])
            self.draw_trace.append(i)
            if self.cfg.tier1:
                category, amount = (("tier1_bms", 18.2) if self.P["has_bms"][i]
                                    else ("tier1_pulse", 3.0))
                self.record_cost(t, category, amount)
            return i

    tw = CommonInputTwin(cfg, _POOL, seed=seed, rep=rep).run()
    total, annual = summarize(tw)
    equip_per_day = float(np.mean([costs[y] for y in year_keys]) / 365.0)
    net_after_equip = total["net_terminal_per_day"] - equip_per_day
    label_value = sum(float(r[6]) for r in tw.rec)
    outsource_margin = sum(float(r[2]) for r in tw.refused)
    outsource_fee = len(tw.refused) * cfg.c_out
    inspection = sum(sum(v.values()) for v in tw.cost_by_year.values())
    horizon = days * 24.0
    holding = cfg.hold_day / 24.0 * (
        sum(max(0.0, min(float(r[4]), horizon) - float(r[2])) for r in tw.rec)
        + sum(max(0.0, horizon - float(u[1])) for u in tw.unlab.values()))
    transport = (sum(float(r[8]) for r in tw.rec)
                 + sum(float(u[2]) for u in tw.unlab.values())
                 + sum(float(r[3]) for r in tw.refused))
    terminal = total["terminal_per_day"] * days
    rebuilt = (label_value + outsource_margin - inspection - holding - transport
               + terminal - equip_per_day * days)
    row = dict(capacity=cap, share=share, years=years, year=year, arm=arm, route=route,
               skip_full=skip, rep=rep, seed=seed, arrivals=total["arrivals"],
               refused=total["refused"], outsourced_rate=total["refused"] / max(1, total["arrivals"]),
               net_per_day=total["net_per_day"], terminal_per_day=total["terminal_per_day"],
               net_terminal_after_equip=net_after_equip, days_to_label=total["days_to_label"],
               over_rate=total["over_rate"], unlabelled_end=total["unlabelled_end"],
               storage_end=total["storage_end"], equip_per_day=equip_per_day,
               label_value_per_day=label_value / days,
               outsource_margin_per_day=outsource_margin / days,
               inspection_cost_per_day=inspection / days, holding_cost_per_day=holding / days,
               transport_cost_per_day=transport / days, terminal_value_per_day=terminal / days,
               assignment_changes=tw.assignment_changes,
               accounting_residual_per_day=rebuilt / days - net_after_equip,
               max_center_occupancy=max((int(max((x[j + 1] for x in tw.daily), default=0))
                                         for j in range(len(tw.C))), default=0),
               draw_count=len(tw.draw_trace), draw_hash=hashlib.sha256(
                   np.asarray(tw.draw_trace, dtype=np.int64).tobytes()).hexdigest())
    center_rows = []
    for j, center in enumerate(tw.C):
        daily = np.array([x[j + 1] for x in tw.daily], dtype=float)
        center_rows.append(dict(capacity=cap, share=share, years=years, year=year, arm=arm,
                                route=route, skip_full=skip, rep=rep, seed=seed,
                                center=center.id, mean_occupancy=float(daily.mean()) if len(daily) else 0,
                                max_occupancy=int(daily.max()) if len(daily) else 0,
                                storage_capacity=(cap_by_center or {}).get(center.id, "unlimited"),
                                refused=sum(r[1] == j for r in tw.refused),
                                labelled=sum(r[0] == j for r in tw.rec)))
    annual_rows = [dict(capacity=cap, share=share, horizon_years=years, year=int(item["year"]),
                        arm=arm, route=route, skip_full=skip, rep=rep, seed=seed,
                        net_before_equip_per_day=item["net_per_day"],
                        equipment_per_day=costs[int(item["year"])] / 365.0,
                        net_after_equip_per_day=item["net_per_day"] - costs[int(item["year"])] / 365.0,
                        arrivals=item["arrivals"], refused=item["refused"],
                        outsourced_rate=item["refused"] / max(1, item["arrivals"]),
                        days_to_label=item["days_to_label"], over_rate=item["over_rate"],
                        unlabelled_end=item["unlabelled_end"], storage_mean=item["storage_mean"],
                        storage_max=item["storage_max"], util_F=item["util_F"], util_R=item["util_R"])
                    for item in annual]
    return row, center_rows, annual_rows


def _run_cell(args, cell: tuple[str, str]) -> tuple[list[dict], list[dict], list[dict]]:
    cap, share = cell
    rows, centers, annuals = [], [], []
    for rep in range(args.reps):
        arms = {}
        arms_to_run = ("R0_OFF", "R2_OFF", "R0_ON", "R2_ON")
        if args.include_preserving_r0:
            arms_to_run += ("R0P_ON",)
        for arm in arms_to_run:
            row, center_rows, annual_rows = _effectiveness(arm, cap, share, args.year, args.years,
                                                           rep, args.seed)
            arms[arm] = row
            rows.append(row)
            centers.extend(center_rows)
            annuals.extend(annual_rows)
        invariants = {(v["arrivals"], v["draw_count"], v["draw_hash"]) for v in arms.values()}
        if len(invariants) != 1:
            raise RuntimeError(f"exogenous arrival or pool draw mismatch in {cell}, rep {rep}")
    return rows, centers, annuals


def _summarize(rows: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    effect_rows, arm_rows = [], []
    for (cap, share, years, year), group in rows.groupby(["capacity", "share", "years", "year"]):
        pivot = group.pivot(index="rep", columns="arm", values="net_terminal_after_equip")
        effects = factorial_effects({k: pivot[k].to_numpy() for k in
                                     ("R0_OFF", "R2_OFF", "R0_ON", "R2_ON")})
        for name, diffs in effects.items():
            summary = summarize_paired(diffs)
            effect_rows.append(dict(capacity=cap, share=share, years=years, year=year,
                                    effect=name, **summary,
                                    decision=("R2" if summary["ci_low"] > 0 else
                                              "R0" if summary["ci_high"] < 0 else "uncertain")))
        for arm, arm_group in group.groupby("arm"):
            for metric in ("net_terminal_after_equip", "net_per_day", "terminal_per_day",
                           "refused", "outsourced_rate", "days_to_label", "over_rate",
                           "unlabelled_end", "storage_end", "max_center_occupancy",
                           "label_value_per_day", "outsource_margin_per_day",
                           "inspection_cost_per_day", "holding_cost_per_day",
                           "transport_cost_per_day", "terminal_value_per_day",
                           "assignment_changes"):
                effect_rows.append(dict(capacity=cap, share=share, years=years, year=year,
                                        effect=f"arm:{arm}:{metric}", **summarize_paired(
                                            arm_group[metric].to_numpy())))
        if {"R0_OFF", "R0_ON", "R0P_ON"}.issubset(set(group.arm)):
            p = group.pivot(index="rep", columns="arm", values="net_terminal_after_equip")
            for name, left, right in (
                ("R0_pure_skip_full_R0P_ON_minus_R0_OFF", "R0P_ON", "R0_OFF"),
                ("R0_legacy_fallback_change_R0_ON_minus_R0P_ON", "R0_ON", "R0P_ON"),
                ("R0_total_skip_full_R0_ON_minus_R0_OFF", "R0_ON", "R0_OFF"),
            ):
                effect_rows.append(dict(capacity=cap, share=share, years=years, year=year,
                                        effect=name, **summarize_paired((p[left] - p[right]).to_numpy())))
    eff = pd.DataFrame(effect_rows)
    # A separate policy map uses the paired R2−R0 routing effect with skip_full fixed.
    for skip, e_name, arms in ((False, "routing_off", ("R0_OFF", "R2_OFF")),
                               (True, "routing_on", ("R0_ON", "R2_ON"))):
        subset = eff[eff.effect == e_name].copy()
        subset["skip_full"] = skip
        arm_rows.append(subset)
    return eff, pd.concat(arm_rows, ignore_index=True) if arm_rows else pd.DataFrame()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cells", default="0.75:0.4,0.75:base,0.75:0.5,0.75:0.6,0.75:0.7,"
                        "1:0.4,1:base,1:0.5,1:0.6,1:0.7,3:0.4,3:base,3:0.5,3:0.6,3:0.7,"
                        "unlimited:0.4,unlimited:base,unlimited:0.5,unlimited:0.6,unlimited:0.7")
    parser.add_argument("--reps", type=int, default=30)
    parser.add_argument("--seed", type=int, default=941)
    parser.add_argument("--years", type=int, choices=(1, 7), default=1)
    parser.add_argument("--year", type=int, default=2033)
    parser.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    parser.add_argument("--pilot", action="store_true", help="run the specified cells with 5 paired reps")
    parser.add_argument("--include-preserving-r0", action="store_true",
                        help="add the new assignment-preserving R0_ON arm")
    parser.add_argument("--tag", help="optional isolated output subdirectory")
    args = parser.parse_args()
    if args.pilot:
        args.reps = 5
    OUT.mkdir(parents=True, exist_ok=True)
    default_tag = "pilot" if args.pilot else ("final_7year" if args.years == 7 else "final")
    raw_dir = OUT / (args.tag or default_tag)
    raw_dir.mkdir(parents=True, exist_ok=True)
    cells = _cells(args.cells)
    tasks = [(args, cell) for cell in cells]
    if args.workers > 1 and len(tasks) > 1:
        import multiprocessing as mp
        with mp.get_context("spawn").Pool(args.workers, initializer=_init_worker) as pool:
            output = pool.starmap(_run_cell, tasks)
    else:
        _init_worker()
        output = [_run_cell(*task) for task in tasks]
    rows = [row for cell_rows, _, _ in output for row in cell_rows]
    centers = [row for _, center_rows, _ in output for row in center_rows]
    annuals = [row for _, _, year_rows in output for row in year_rows]
    reps_path, centers_path = raw_dir / "factorial_reps.csv", raw_dir / "centers.csv"
    pd.DataFrame(rows).to_csv(reps_path, index=False)
    pd.DataFrame(centers).to_csv(centers_path, index=False)
    if args.years == 7:
        annual_df = pd.DataFrame(annuals)
        annual_df.to_csv(raw_dir / "annual_reps.csv", index=False)
        annual_summary = []
        for (cap, share, year), group in annual_df.groupby(["capacity", "share", "year"]):
            pivot = group.pivot(index="rep", columns="arm", values="net_after_equip_per_day")
            for arm in ("R0_ON", "R2_ON"):
                annual_summary.append(dict(capacity=cap, share=share, year=year, arm=arm,
                                           metric="net_after_equip_per_day",
                                           **summarize_paired(pivot[arm].to_numpy())))
            annual_summary.append(dict(capacity=cap, share=share, year=year, arm="R2_ON-R0_ON",
                                       metric="paired_net_after_equip_per_day_delta",
                                       **summarize_paired((pivot.R2_ON - pivot.R0_ON).to_numpy())))
        pd.DataFrame(annual_summary).to_csv(raw_dir / "annual_summary.csv", index=False)
        annual_df = annual_df.copy()
        annual_df["days"] = annual_df.year.map(
            lambda y: (dt.date(int(y) + 1, 1, 1) - dt.date(int(y), 1, 1)).days)
        annual_df["net_after_equip_total"] = annual_df.net_after_equip_per_day * annual_df.days
        operating = annual_df.groupby(["capacity", "share", "rep", "arm"], as_index=False).net_after_equip_total.sum()
        cumulative_rows = []
        for (cap, share), group in operating.groupby(["capacity", "share"]):
            pivot = group.pivot(index="rep", columns="arm", values="net_after_equip_total")
            cumulative_rows.append(dict(capacity=cap, share=share, arm="R2_ON-R0_ON",
                                        metric="7year_operating_net_after_equip_total",
                                        **summarize_paired((pivot.R2_ON - pivot.R0_ON).to_numpy())))
        pd.DataFrame(cumulative_rows).to_csv(raw_dir / "annual_7year_summary.csv", index=False)
    effects, policy_map = _summarize(pd.DataFrame(rows))
    effects.to_csv(raw_dir / "effects.csv", index=False)
    policy_map.to_csv(raw_dir / "policy_map.csv", index=False)
    manifest = dict(stage="factorial", created_at=dt.datetime.now(dt.UTC).isoformat(),
                    command=sys.argv, reps=args.reps, seed=args.seed, years=args.years,
                    year=args.year, cells=cells, workers=args.workers, inspection_module_h=8.0,
                    route_skip_arms=( ["R0_OFF", "R2_OFF", "R0_ON", "R2_ON", "R0P_ON"]
                                      if args.include_preserving_r0 else
                                      ["R0_OFF", "R2_OFF", "R0_ON", "R2_ON"] ),
                    pairing="common demand-count stream and per-pack pool draw sequence; same exogenous configuration; service failures endogenous",
                    source_issue20_report="reports/issue20_routing_boundary/issue20_routing_boundary_report.md",
                    commit=os.popen("git rev-parse HEAD").read().strip(),
                    hashes={p.relative_to(ROOT).as_posix(): _sha(p) for p in
                            (Path(__file__), ROOT / "src/battery_triage/m9_twin/network_twin.py",
                             POOL_PATH, ROOT / "reports/exp5_centers.csv",
                             ROOT / "reports/exp5_plan.csv")})
    (raw_dir / "run_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"completed {len(cells)} cells × {args.reps} paired reps; output={raw_dir}")


if __name__ == "__main__":
    main()
