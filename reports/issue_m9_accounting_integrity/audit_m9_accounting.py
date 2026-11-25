from __future__ import annotations

import argparse
import datetime as dt
import multiprocessing as mp
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path("reports/issue_m9_accounting_integrity")
OUT.mkdir(parents=True, exist_ok=True)
HORIZON_DAYS = 2557


def year_at(start: str, t_hours: float) -> int:
    return (dt.date.fromisoformat(start) + dt.timedelta(days=int(t_hours // 24))).year


def ci95(values):
    from scipy.stats import t

    a = np.asarray(values, dtype=float)
    n = len(a)
    mean = float(a.mean()) if n else float("nan")
    half = float(t.ppf(0.975, n - 1) * a.std(ddof=1) / np.sqrt(n)) if n > 1 else float("nan")
    return mean, mean - half, mean + half


def single_worker(args):
    from battery_triage.m9_twin.pool import load_pool
    from battery_triage.m9_twin.twin import Twin, TwinConfig, summarize
    sys.path.insert(0, str(Path.cwd() / "scripts"))
    import exp4_twin as exp4

    policy, rep = args
    events = []
    # Patch only the audit process. Each completed service step is logged independently of
    # whether flow() later reaches its final label/record operation.
    old_full = Twin.full_test
    old_staffed = Twin.staffed
    old_flow = Twin.flow

    def wrapped_flow(self, i, idx, u):
        proc = self.env.active_process
        self._audit_pid_by_process = getattr(self, "_audit_pid_by_process", {})
        self._audit_pid_by_process[proc] = i
        yield from old_flow(self, i, idx, u)

    def wrapped_full(self, rng):
        start = self.env.now
        proc = self.env.active_process
        pid = getattr(self, "_audit_pid_by_process", {}).get(proc)
        yield from old_full(self, rng)
        events.append(dict(simulator="single_center", policy=policy, rep=rep, pack_id=pid,
                           category="inspection_full", amount=float(self.c["c_full"]),
                           reserved_at=start, started_at=start, completed_at=self.env.now,
                           completed=True, year_started=year_at(self.cfg.start, start),
                           year_completed=year_at(self.cfg.start, self.env.now)))

    def wrapped_staffed(self, res, hours):
        start = self.env.now
        proc = self.env.active_process
        pid = getattr(self, "_audit_pid_by_process", {}).get(proc)
        yield from old_staffed(self, res, hours)
        category, amount = (("inspection_quick", self.c["c_quick"]) if res is self.quick
                            else ("inspection_bms", self.c["c_bms"]) if res is self.bms
                            else ("inspection_other", 0.0))
        events.append(dict(simulator="single_center", policy=policy, rep=rep, pack_id=pid,
                           category=category, amount=float(amount), reserved_at=start,
                           started_at=start, completed_at=self.env.now, completed=True,
                           year_started=year_at(self.cfg.start, start),
                           year_completed=year_at(self.cfg.start, self.env.now)))

    Twin.flow, Twin.full_test, Twin.staffed = wrapped_flow, wrapped_full, wrapped_staffed
    try:
        cfg = exp4.base_cfg(policy)
        tw = Twin(TwinConfig(**cfg), load_pool("data/derived/twin_pools/base.npz"),
                  seed=42, rep=rep).run()
        total, annual = summarize(tw)
    finally:
        Twin.flow, Twin.full_test, Twin.staffed = old_flow, old_full, old_staffed

    T = tw.cfg.days * 24.0
    labelled = {int(r[0]): r for r in tw.rec}
    for ev in events:
        ev["labelled_by_horizon"] = ev["pack_id"] in labelled
        ev["omitted_from_official"] = ev["completed"] and not ev["labelled_by_horizon"]
        ev["horizon_hours"] = T
    official_by_year = defaultdict(float)
    for r in tw.rec:
        official_by_year[year_at(tw.cfg.start, r[2])] += float(r[6])
    verified_by_year = defaultdict(float)
    omitted_by_year = defaultdict(float)
    for e in events:
        if e["completed"]:
            verified_by_year[e["year_completed"]] += e["amount"]
        if e["omitted_from_official"]:
            omitted_by_year[e["year_completed"]] += e["amount"]
    summary_rows = []
    for row in annual:
        y = int(row["year"])
        summary_rows.append(dict(policy=policy, rep=rep, year=y,
                                 official_net_per_day=row["net_per_day"],
                                 official_label_cost=official_by_year[y],
                                 verified_completed_cost=verified_by_year[y],
                                 omitted_completed_cost=omitted_by_year[y],
                                 annual_accounting_adjustment=official_by_year[y] - verified_by_year[y],
                                 verified_net_per_day=row["net_per_day"] +
                                 (official_by_year[y] - verified_by_year[y]) /
                                 ((dt.date(y + 1, 1, 1) - dt.date(y, 1, 1)).days),
                                 arrivals=row["arrivals"], labelled=row["labelled"],
                                 unlabelled_end=row["unlabelled_end"]))
    return dict(simulator="single_center", policy=policy, rep=rep, total=total,
                annual=summary_rows, events=events,
                missing_cost=float(sum(e["amount"] for e in events if e["omitted_from_official"])))


def run_single(reps):
    jobs = [(p, r) for p in ("P0", "P4") for r in range(reps)]
    with mp.Pool(min(max(1, mp.cpu_count() - 2), 8)) as pool:
        results = list(pool.imap_unordered(single_worker, jobs, chunksize=1))
    return results


def network_worker(args):
    from battery_triage.m9_twin.pool import load_pool
    from battery_triage.m9_twin.network_twin import NetConfig, NetTwin, summarize
    sys.path.insert(0, str(Path.cwd() / "scripts"))
    import exp7_network_twin as exp7

    config_name, rep = args
    policy, routing, eq_src, lam_src = exp7.CONFIGS[config_name]
    eq, assign, lam_d, lam_c, _ = exp7.inputs("base")
    kw = dict(policy=policy, routing=routing, case="base", start="2027-01-01", days=exp7.DAYS)
    if eq_src == "des":
        kw.update(equip=eq, assign=assign)
    if lam_src:
        kw["lam"] = lam_d if lam_src == "des" else lam_c
    cfg = NetConfig(**kw)
    tw = NetTwin(cfg, load_pool("data/derived/twin_pools/net_base.npz"), seed=71, rep=rep)
    event_rows = []
    old_draw, old_result, old_label = NetTwin.draw, NetTwin.result, NetTwin.label
    annual_draw = defaultdict(float)
    label_year_by_pid = {}

    def wrapped_draw(self, t):
        i = old_draw(self, t)
        if self.cfg.tier1:
            kind = "tier1_bms" if self.P["has_bms"][i] else "tier1_pulse"
            amount = 18.2 if kind == "tier1_bms" else 3.0
            annual_draw[(year_at(self.cfg.start, t), kind)] += amount
        return i

    def wrapped_result(self, c, k_res, pid, i, cost, how):
        reserved = self.env.now
        completion = float(c.Wt[k_res])
        # F occupies its pack-test slot now; M begins with the bench window and uses
        # the following rack window. The model's all-at-once C_MOD cost completes at k_res.
        if how == "F":
            start = reserved
            amount = 26.1 * self.cfg.cost_mult
        else:
            start = float(c.Wt[max(0, k_res - 1)])
            amount = 48.9 * self.cfg.cost_mult
        event_rows.append(dict(simulator="network", config=config_name, rep=rep,
                               category=f"inspection_{how}", pack_id=pid, amount=amount,
                               reserved_at=reserved, started_at=start, completed_at=completion,
                               completion_before_horizon=completion < self.cfg.days * 24.0,
                               year_reserved=year_at(self.cfg.start, reserved),
                               year_started=year_at(self.cfg.start, start),
                               year_completed=year_at(self.cfg.start, completion)))
        yield from old_result(self, c, k_res, pid, i, cost, how)

    def wrapped_label(self, pid, i, how, value, cost, t_lab, over=False):
        label_year_by_pid[pid] = year_at(self.cfg.start, t_lab)
        return old_label(self, pid, i, how, value, cost, t_lab, over)

    NetTwin.draw, NetTwin.result, NetTwin.label = wrapped_draw, wrapped_result, wrapped_label
    try:
        tw.run()
        total, annual = summarize(tw)
    finally:
        NetTwin.draw, NetTwin.result, NetTwin.label = old_draw, old_result, old_label

    T = tw.cfg.days * 24.0
    official_label_by_year = defaultdict(float)
    for r in tw.rec:
        official_label_by_year[year_at(tw.cfg.start, r[3])] += float(r[7])
    verified_by_year = defaultdict(float)
    verified_inspection_by_year = defaultdict(float)
    for (y, _), amount in annual_draw.items():
        verified_by_year[y] += amount
    for e in event_rows:
        e["included_in_verified_cost"] = e["completion_before_horizon"]
        e["official_label_cost_assigned_year"] = label_year_by_pid.get(e.get("pack_id"))
        if e["included_in_verified_cost"]:
            verified_by_year[e["year_completed"]] += e["amount"]
            verified_inspection_by_year[e["year_completed"]] += e["amount"]
    for (y, category), amount in annual_draw.items():
        event_rows.append(dict(simulator="network", config=config_name, rep=rep,
                               category=category, amount=amount, reserved_at=np.nan,
                               started_at=np.nan, completed_at=np.nan,
                               completion_before_horizon=True, year_reserved=y,
                               year_started=y, year_completed=y,
                               included_in_verified_cost=True, aggregation="all pack-level tier-1 events"))
    start_booked_by_year = {int(y): float(sum(v.values())) for y, v in tw.cost_by_year.items()}
    annual_rows = []
    for row in annual:
        y = int(row["year"])
        days = (dt.date(y + 1, 1, 1) - dt.date(y, 1, 1)).days
        actual = verified_by_year[y]
        old_label = official_label_by_year[y]
        correction = old_label - actual
        official_net = row["net_per_day"] + (start_booked_by_year.get(y, 0.0) - old_label) / days
        verified_net = row["net_per_day"] + (start_booked_by_year.get(y, 0.0) - actual) / days
        annual_rows.append(dict(config=config_name, rep=rep, year=y,
                                official_net_per_day=official_net,
                                official_label_cost=old_label,
                                start_booked_cost=start_booked_by_year.get(y, 0.0),
                                verified_tier1_cost=sum(v for (yy, _), v in annual_draw.items() if yy == y),
                                verified_completed_inspection_cost=verified_inspection_by_year[y],
                                verified_total_cost=actual, accounting_adjustment=correction,
                                verified_net_per_day=verified_net,
                                official_terminal_value_per_day=0.0,
                                arrivals=row["arrivals"], labelled=row["labelled"],
                                unlabelled_end=row["unlabelled_end"]))
    official_record_cost = float(sum(float(r[7]) for r in tw.rec))
    verified_total = float(sum(verified_by_year.values()))
    start_booked = float(sum(start_booked_by_year.values()))
    Tdays = tw.cfg.days
    corrected_net = total["net_per_day"] + (start_booked - verified_total) / Tdays
    legacy_net = corrected_net + (verified_total - official_record_cost) / Tdays
    return dict(simulator="network", config=config_name, rep=rep, total=total,
                annual=annual_rows, events=event_rows,
                official_label_cost_total=official_record_cost,
                verified_cost_total=verified_total,
                start_booked_cost_total=start_booked,
                omitted_or_mistimed_cost=verified_total - official_record_cost,
                legacy_net_per_day=legacy_net,
                corrected_net_per_day=corrected_net)


def run_network(reps):
    jobs = [(c, r) for c in ("cur_P0", "cur_P4R2") for r in range(reps)]
    with mp.Pool(min(max(1, mp.cpu_count() - 2), 8)) as pool:
        results = list(pool.imap_unordered(network_worker, jobs, chunksize=1))
    return results


def write_outputs(single, network, reps):
    events = [e for r in single + network for e in r["events"]]
    # Keep exact event rows for omissions, horizon-incomplete tests and year crossings.
    # Routine completed same-year events are represented in the category summary.
    aggregate = defaultdict(lambda: defaultdict(float))
    exceptions = []
    for e in events:
        sim = e["simulator"]
        config = e.get("config", e.get("policy", ""))
        a = aggregate[(sim, config, e["category"])]
        a["event_rows"] += 1
        a["cost_usd"] += float(e["amount"])
        if e.get("omitted_from_official", False):
            a["completed_tests_omitted"] += 1
            a["omitted_cost_usd"] += float(e["amount"])
        if sim == "network" and not e.get("completion_before_horizon", True):
            a["in_progress_at_horizon_count"] += 1
            a["in_progress_cost_if_fully_charged_usd"] += float(e["amount"])
        sy, cy = e.get("year_started"), e.get("year_completed")
        crossed = sy is not None and cy is not None and sy != cy
        if crossed:
            a["cross_calendar_year_count"] += 1
            a["cross_year_cost_usd"] += float(e["amount"])
        if (e.get("aggregation") is not None or e.get("omitted_from_official", False)
                or (sim == "network" and not e.get("completion_before_horizon", True)) or crossed):
            exceptions.append(e)
    pd.DataFrame(exceptions).to_csv(OUT / "event_level_cost_audit.csv", index=False)
    pd.DataFrame([dict(simulator=k[0], config=k[1], category=k[2], **v)
                  for k, v in aggregate.items()]).to_csv(OUT / "event_cost_summary.csv", index=False)
    single_years = [x for r in single for x in r["annual"]]
    pd.DataFrame(single_years).to_csv(OUT / "m9_single_center_accounting.csv", index=False)
    network_years = [x for r in network for x in r["annual"]]
    pd.DataFrame(network_years).to_csv(OUT / "network_accounting_by_year.csv", index=False)

    net_before_after = []
    single_profit_rows = []
    for r in single:
        official = float(r["total"]["net_per_day"])
        adjusted = official - float(r["missing_cost"]) / HORIZON_DAYS
        single_profit_rows.append(dict(simulator="single_center", config=r["policy"], rep=r["rep"],
                                       official_net_per_day=official,
                                       corrected_net_per_day=adjusted,
                                       correction_per_day=adjusted - official,
                                       official_net_terminal_per_day=np.nan,
                                       corrected_net_terminal_per_day=np.nan,
                                       correction_per_7y_total=float(-r["missing_cost"]),
                                       official_unlabelled_end=r["total"]["unlabelled_end"]))
    for r in network:
        orig = r["legacy_net_per_day"]
        term = r["total"]["terminal_per_day"]
        net_before_after.append(dict(config=r["config"], rep=r["rep"],
                                     official_net_per_day=orig,
                                     corrected_net_per_day=r["corrected_net_per_day"],
                                     official_net_terminal_per_day=orig + term,
                                     corrected_net_terminal_per_day=r["corrected_net_per_day"] + term,
                                     correction_per_day=r["corrected_net_per_day"] - orig,
                                     official_unlabelled_end=r["total"]["unlabelled_end"]))
    pd.DataFrame(single_profit_rows + net_before_after).to_csv(OUT / "policy_profit_before_after.csv", index=False)

    reconciliation = []
    for r in network:
        reconciliation.append(dict(simulator="network", config=r["config"], rep=r["rep"],
                                   official_recorded_cost=r["official_label_cost_total"],
                                   verified_completed_cost=r["verified_cost_total"],
                                   currently_start_booked_cost=r["start_booked_cost_total"],
                                   verified_profit=r["corrected_net_per_day"],
                                     official_profit=r["legacy_net_per_day"],
                                   reconciliation_residual=r["corrected_net_per_day"] -
                                   (r["total"]["net_per_day"] +
                                    (r["start_booked_cost_total"] - r["verified_cost_total"]) /
                                    HORIZON_DAYS)))
    for r in single:
        reconciliation.append(dict(simulator="single_center", config=r["policy"], rep=r["rep"],
                                   verified_completed_cost=r["missing_cost"],
                                   official_profit=r.get("legacy_net_per_day", r["total"]["net_per_day"]),
                                   verified_profit=r["total"]["net_per_day"] - r["missing_cost"] /
                                   HORIZON_DAYS))
    pd.DataFrame(reconciliation).to_csv(OUT / "accounting_reconciliation.csv", index=False)

    paired = []
    for y in range(2027, 2034):
        a = {r["rep"]: next(x for x in r["annual"] if x["year"] == y)
             for r in single if r["policy"] == "P0"}
        b = {r["rep"]: next(x for x in r["annual"] if x["year"] == y)
             for r in single if r["policy"] == "P4"}
        reps_here = sorted(set(a) & set(b))
        before = [b[i]["official_net_per_day"] - a[i]["official_net_per_day"] for i in reps_here]
        after = [b[i]["verified_net_per_day"] - a[i]["verified_net_per_day"] for i in reps_here]
        for name, values in (("official_P4_minus_P0", before), ("verified_P4_minus_P0", after)):
            m, lo, hi = ci95(values)
            paired.append(dict(scope="single_center_year", year=y, metric=name, n=len(values), mean=m,
                               ci95_low=lo, ci95_high=hi, wins=int(sum(x > 0 for x in values))))
    amap = {r["rep"]: r for r in single if r["policy"] == "P0"}
    bmap = {r["rep"]: r for r in single if r["policy"] == "P4"}
    for name, getter in (("official_P4_minus_P0", lambda r: r["total"]["net_per_day"]),
                         ("verified_P4_minus_P0", lambda r: r["total"]["net_per_day"] - r["missing_cost"] / HORIZON_DAYS)):
        values = [getter(bmap[i]) - getter(amap[i]) for i in sorted(set(amap) & set(bmap))]
        m, lo, hi = ci95(values)
        paired.append(dict(scope="single_center_7y", year="all", metric=name, n=len(values), mean=m,
                           ci95_low=lo, ci95_high=hi, wins=int(sum(x > 0 for x in values))))
    for y in range(2027, 2034):
        a = {r["rep"]: next(x for x in r["annual"] if x["year"] == y)
             for r in network if r["config"] == "cur_P0"}
        b = {r["rep"]: next(x for x in r["annual"] if x["year"] == y)
             for r in network if r["config"] == "cur_P4R2"}
        reps_here = sorted(set(a) & set(b))
        before = [b[i]["official_net_per_day"] - a[i]["official_net_per_day"] for i in reps_here]
        after = [b[i]["verified_net_per_day"] - a[i]["verified_net_per_day"] for i in reps_here]
        for name, values in (("official_P4R2_minus_P0R1", before),
                             ("verified_P4R2_minus_P0R1", after)):
            m, lo, hi = ci95(values)
            paired.append(dict(scope="year", year=y, metric=name, n=len(values), mean=m,
                               ci95_low=lo, ci95_high=hi, wins=int(sum(x > 0 for x in values))))
    for name, fn in (("official_P4R2_minus_P0R1", lambda x: x["total"]["net_per_day"]),
                     ("verified_P4R2_minus_P0R1", lambda x: x["corrected_net_per_day"])):
        amap = {r["rep"]: r for r in network if r["config"] == "cur_P0"}
        bmap = {r["rep"]: r for r in network if r["config"] == "cur_P4R2"}
        values = [fn(bmap[i]) - fn(amap[i]) for i in sorted(set(amap) & set(bmap))]
        m, lo, hi = ci95(values)
        paired.append(dict(scope="7y", year="all", metric=name, n=len(values), mean=m,
                           ci95_low=lo, ci95_high=hi, wins=int(sum(x > 0 for x in values))))
    for name, fn in (("official_terminal_P4R2_minus_P0R1",
                      lambda x: x["legacy_net_per_day"] + x["total"]["terminal_per_day"]),
                     ("verified_terminal_P4R2_minus_P0R1",
                      lambda x: x["corrected_net_per_day"] + x["total"]["terminal_per_day"])):
        amap = {r["rep"]: r for r in network if r["config"] == "cur_P0"}
        bmap = {r["rep"]: r for r in network if r["config"] == "cur_P4R2"}
        values = [fn(bmap[i]) - fn(amap[i]) for i in sorted(set(amap) & set(bmap))]
        m, lo, hi = ci95(values)
        paired.append(dict(scope="7y_terminal", year="all", metric=name, n=len(values), mean=m,
                           ci95_low=lo, ci95_high=hi, wins=int(sum(x > 0 for x in values))))
    pd.DataFrame(paired).to_csv(OUT / "paired_accounting_effects_ci.csv", index=False)

    replay = []
    official_net = pd.read_csv("reports/exp7_main.csv")
    official_net = official_net[(official_net.case == "base") &
                                (official_net.variant.fillna("") == "") &
                                (official_net.config.isin(["cur_P0", "cur_P4R2"]))]
    for r in network:
        source = official_net[(official_net.config == r["config"]) & (official_net.rep == r["rep"])]
        if len(source) == 1:
            src = source.iloc[0]
            replay.append(dict(simulator="network", config=r["config"], rep=r["rep"],
                               profit_max_abs_diff=abs(r["legacy_net_per_day"] - float(src.net_per_day)),
                               terminal_max_abs_diff=abs(r["legacy_net_per_day"] + r["total"]["terminal_per_day"] -
                                                         float(src.net_terminal_per_day)),
                               arrivals_match=int(r["total"]["arrivals"] == int(src.arrivals)),
                               unlabelled_match=int(r["total"]["unlabelled_end"] == int(src.unlabelled_end))))
    official_single = pd.read_csv("reports/exp4_main.csv")
    official_single = official_single[(official_single.tag == "main") &
                                      (official_single.policy_label.isin(["P0", "P4"]))]
    for r in single:
        source = official_single[(official_single.policy_label == r["policy"]) &
                                 (official_single.rep == r["rep"])]
        if len(source) == 1:
            src = source.iloc[0]
            replay.append(dict(simulator="single_center", config=r["policy"], rep=r["rep"],
                               profit_max_abs_diff=abs(float(r["total"]["net_per_day"]) - float(src.net_per_day)),
                               terminal_max_abs_diff=np.nan,
                               arrivals_match=int(r["total"]["arrivals"] == int(src.arrivals)),
                               unlabelled_match=int(r["total"]["unlabelled_end"] == int(src.unlabelled_end))))
    pd.DataFrame(replay).to_csv(OUT / "replay_validation.csv", index=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--reps", type=int, default=30)
    parser.add_argument("--skip-single", action="store_true")
    args = parser.parse_args()
    singles = [] if args.skip_single else run_single(args.reps)
    networks = run_network(args.reps)
    write_outputs(singles, networks, args.reps)
    print(f"single={len(singles)} network={len(networks)} saved={OUT}")
