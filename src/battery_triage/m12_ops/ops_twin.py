"""M12 operational digital twin (decision #53).

The network twin of M9 runs a fixed 7-year scenario in one go (a digital *model*). M12 turns it into a twin
that is synchronised with a running network and feeds decisions back:

  reality  : a NetTwin advanced day by day. It may contain shocks (inflow surge, equipment outage) that the
             operator does not know in advance. It stands in for the field data we do not have.
  sync     : every week the twin reads each center's state - packs waiting for a pack or module test (with
             their tier-1 reading), packs in test, labelled packs waiting for the monthly sale, the residual
             equipment calendar (an outage is known once it happens, with its repair date) - and the packs
             dispatched by province in the last 28 days.
  estimate : inflow by province = Gamma-Poisson posterior mean, prior = plan rate worth PRIOR_DAYS days.
  look ahead: R replications of the next H days from that state -> per center the probability that the
             yard overflows (a pack is sent to the outside evaluator) within 7 / 14 days, occupancy bands.
  act      : candidate actions = close the centers whose 7-day overflow probability is at least theta to new
             shipments for CLOSE_DAYS days (routing then sends those packs to the next best open center).
             Each candidate is simulated with the same random numbers as "do nothing"; the twin applies the
             candidate with the highest mean H-day net value if it beats doing nothing.

Modes of the reality run: "static" (plan only), "reactive" (routing skips a yard that is already full,
no look-ahead), "shadow" (twin forecasts, no action), "twin" (forecast and act). The forecast twin copies the
reality's operating rules (policy, routing, skip_full, sale_days) from `base`.
"""
from __future__ import annotations

import dataclasses
import datetime as dt
import copy

import numpy as np

from battery_triage.m10_network import network as net
from battery_triage.m9_twin.network_twin import NetConfig, NetTwin, summarize

OBS_DAYS = 28          # inflow observation window (one sale cycle)
PRIOR_DAYS = 14        # weight of the plan rate in the inflow estimate, in days of observation
HORIZON = 21           # look-ahead days
CLOSE_DAYS = 7         # an action lasts until the next weekly review
THETAS = (0.8, 0.5, 0.2)


def plan_rate(tw: NetTwin, t: float) -> np.ndarray:
    """Plan inflow by province (packs per calendar day reaching centers), what the operator expects."""
    cfg = tw.cfg
    return net.sido_demand(tw.year(t), cfg.case).to_numpy() * (1 - cfg.direct) * cfg.volume / 365.0


def estimate_rate(tw: NetTwin, t: float, obs_days: int = OBS_DAYS, prior_days: int = PRIOR_DAYS) -> np.ndarray:
    day = int(round(t / 24.0))
    obs = [n for d, n in tw.disp if day - obs_days <= d < day]
    got = np.sum(obs, axis=0) if obs else np.zeros(len(tw.sido))
    span = min(obs_days, day)
    return (got + prior_days * plan_rate(tw, t)) / (span + prior_days)


def snapshot(tw: NetTwin, online_recalibration_state=None) -> dict:
    """State of every center at the current time (call at midnight)."""
    t0 = float(tw.env.now)
    out = {"t": t0, "date": tw.d0 + dt.timedelta(days=int(round(t0 / 24.0))), "rate": estimate_rate(tw, t0),
           "plan": plan_rate(tw, t0), "centers": {}}
    if online_recalibration_state is not None:
        clone = getattr(online_recalibration_state, "clone", None)
        out["online_recalibration_state"] = clone() if callable(clone) else copy.deepcopy(online_recalibration_state)
    for c in tw.C:
        k0 = c.kidx(t0)
        sale = [tl - t0 for j, tl in tw.leaving.values() if j == c.j]
        in_progress = []
        for pid, state in tw.inprog.items():
            if state["center"] != c.j or pid not in tw.unlab:
                continue
            source = tw.unlab[pid]
            in_progress.append(dict(remaining_hours=max(0.0, state["t_result"] - t0),
                                    pool_idx=int(source[4]), sido=int(source[3]), how=state["how"]))
        in_transit = [dict(remaining_hours=max(0.0, item["t_arrive"] - t0),
                           sido=int(item["sido"]), pool_idx=int(item["pool_idx"]),
                           transport=float(item["transport"]))
                      for item in tw.in_transit.values() if item["center"] == c.j]
        out["centers"][c.id] = dict(
            occ=int(c.occ), transit=int(c.transit), storage=int(c.storage),
            qF=[i for _, i, _ in c.qF], qM=[i for _, i, _ in c.qM], sale=sale,
            in_progress=in_progress, in_transit=in_transit,
            cap={k: getattr(c, k)[k0:].copy() for k in ("capF", "capR", "capB", "offF", "offR")},
            window_time=c.Wt[k0:].copy(), bench_window=(c.W[k0:, 1] == 1))
    return out


def investment_snapshot(snap: dict, capacity_delta: dict, install_after_days: float,
                        module_test_h: float = 8.0) -> dict:
    """Return an M12 state with new inspection capacity available after its install date.

    ``capacity_delta`` is keyed by center and equipment kind (F channels, R racks,
    B workbenches/workers). Queues, transit, active tests and pre-installation
    capacity are copied unchanged. Storage is intentionally a separate resource.
    """
    delay = float(install_after_days)
    if not np.isfinite(delay) or delay < 0:
        raise ValueError("installation delay must be finite and nonnegative")
    rack_mult = 8.0 / float(module_test_h) if float(module_test_h) < 8.0 else 1.0
    if not np.isfinite(rack_mult) or rack_mult <= 0:
        raise ValueError("module_test_h must be positive and finite")
    out = copy.deepcopy(snap)
    install_time = float(snap["t"]) + 24.0 * delay
    for cid, delta in capacity_delta.items():
        if cid not in out["centers"]:
            raise KeyError(f"investment center is absent from snapshot: {cid}")
        values = {kind: float(delta.get(kind, 0)) for kind in ("F", "R", "B")}
        if any(not np.isfinite(value) or value < 0 or value != int(value) for value in values.values()):
            raise ValueError("capacity additions must be nonnegative integers")
        center = out["centers"][cid]
        times = np.asarray(center.get("window_time", []), dtype=float)
        if len(times) == 0:
            raise ValueError("snapshot must include future window_time for investment evaluation")
        active = times >= install_time - 1e-9
        cap = center["cap"]
        cap["capF"][active] += values["F"]
        cap["offF"][active] += values["F"]
        cap["capR"][active] += values["R"] * rack_mult
        cap["offR"][active] += values["R"] * rack_mult
        bench = np.asarray(center.get("bench_window", cap["capB"] > 0), dtype=bool)
        cap["capB"][active & bench] += values["B"] * net.BENCH_PACKS_PER_DAY
    return out


def twin_config(base: NetConfig, snap: dict, days: int = HORIZON, closed: dict | None = None,
                sync: bool = True, **plan) -> NetConfig:
    """Forecast twin started from the snapshot. sync=False uses the plan inflow instead of the observed one;
    plan overrides NetConfig fields (e.g. storage, sale_days) for what-if plans."""
    cs = snap["centers"]
    return dataclasses.replace(
        base, start=snap["date"].isoformat(), days=days, shocks=None, outages=None,
        rate_sido=list(snap["rate"] if sync else snap["plan"]), init_uneval={}, init_labelled={},
        init_queue={cid: {"F": v["qF"], "M": v["qM"]} for cid, v in cs.items()},
        init_sale={cid: v["sale"] for cid, v in cs.items()},
        init_transit={cid: [dict(remaining_hours=item["remaining_hours"], sido=item["sido"],
                                 pool_idx=item["pool_idx"], transport=0.0)
                            for item in v["in_transit"]] for cid, v in cs.items()},
        init_inprog={cid: v["in_progress"] for cid, v in cs.items()},
        init_cap={cid: v["cap"] for cid, v in cs.items()},
        closed=dict(closed or {}), **plan)


def _one(cfg: NetConfig, pool: dict, seed: int, r: int) -> dict:
    tw = NetTwin(cfg, pool, seed=seed, rep=r).run()
    tot, _ = summarize(tw)
    occ = np.array([x[1:] for x in tw.daily], dtype=float)
    first = np.full(len(tw.C), np.inf)
    for t, j, *_ in tw.refused:
        first[j] = min(first[j], t / 24.0)
    return dict(value=tot["net_terminal_per_day"] * cfg.days, occ=occ, first_over=first,
                refused=len(tw.refused))


def look_ahead(base: NetConfig, snap: dict, pool: dict, reps: int, seed: int,
               closed: dict | None = None, days: int = HORIZON, sync: bool = True, **plan) -> list[dict]:
    cfg = twin_config(base, snap, days, closed, sync, **plan)
    return [_one(cfg, pool, seed, r) for r in range(reps)]


def compare_investment_candidates(base: NetConfig, snap: dict, pool: dict, candidates: dict,
                                  reps: int, seed: int, days: int = HORIZON) -> list[dict]:
    """Evaluate investment candidates from one state with matched forecast replications.

    Candidate specs accept ``capacity_delta``, ``install_after_days``, ``capex`` and
    ``maintenance_per_day``. CAPEX is reported separately because a short M12 forecast
    cannot stand in for a multi-year discounted cash-flow calculation.
    """
    if reps < 1:
        raise ValueError("reps must be positive")
    rows = []
    for name, spec in candidates.items():
        candidate_snap = investment_snapshot(
            snap, spec.get("capacity_delta", {}), spec.get("install_after_days", 0.0),
            module_test_h=base.module_test_h,
        )
        cfg = twin_config(base, candidate_snap, days)
        for rep in range(reps):
            result = _one(cfg, pool, seed, rep)
            active_days = max(0.0, days - float(spec.get("install_after_days", 0.0)))
            upkeep = float(spec.get("maintenance_per_day", 0.0)) * active_days
            labor = float(spec.get("worker_per_day", 0.0)) * active_days
            rows.append(dict(candidate=str(name), rep=rep,
                             operating_value=float(result["value"]),
                             maintenance_cost=upkeep,
                             labor_cost=labor,
                             forecast_net_after_investment_opex=float(result["value"] - upkeep - labor),
                             capex=float(spec.get("capex", 0.0)),
                             install_after_days=float(spec.get("install_after_days", 0.0)),
                             refused=int(result["refused"])))
    return rows


def decide(base: NetConfig, snap: dict, pool: dict, reps: int, seed: int, act: bool = True,
           thetas=THETAS, close_days: int = CLOSE_DAYS, days: int = HORIZON) -> dict:
    ids = list(snap["centers"])
    runs0 = look_ahead(base, snap, pool, reps, seed, None, days)
    first = np.array([r["first_over"] for r in runs0])           # reps x centers
    p7 = (first < 7).mean(axis=0)
    p14 = (first < 14).mean(axis=0)
    occ = np.array([r["occ"] for r in runs0])                     # reps x days x centers
    bands = {lead: np.quantile(occ[:, min(lead, occ.shape[1] - 1), :], [0.1, 0.5, 0.9], axis=0)
             for lead in (7, 14)}
    v0 = np.array([r["value"] for r in runs0])
    dec = dict(date=snap["date"], p7=dict(zip(ids, p7)), p14=dict(zip(ids, p14)), bands=bands,
               value_none=float(v0.mean()), action=(), gain=0.0, cands={})
    if not act:
        return dec
    cands = []
    for th in thetas:
        S = tuple(cid for cid, p in zip(ids, p7) if p >= th)
        if S and len(S) < len(ids) and S not in cands:
            cands.append(S)
    best, best_gain = (), 0.0
    for S in cands:
        v = np.array([r["value"] for r in look_ahead(base, snap, pool, reps, seed,
                                                     {cid: close_days for cid in S}, days)])
        g = float((v - v0).mean())
        dec["cands"][S] = g
        if g > best_gain:
            best, best_gain = S, g
    dec["action"], dec["gain"] = best, best_gain
    return dec


def run_reality(base: NetConfig, pool: dict, seed: int, rep: int, control_from: str, control_to: str,
                mode: str, reps: int = 10, every: int = 7, close_days: int = CLOSE_DAYS,
                days: int = HORIZON) -> tuple[NetTwin, list[dict]]:
    """Advance a reality run; from control_from to control_to the operator works in `mode`."""
    d0 = dt.date.fromisoformat(base.start)
    t_c = (dt.date.fromisoformat(control_from) - d0).days * 24.0
    t_e = (dt.date.fromisoformat(control_to) - d0).days * 24.0
    cfg = dataclasses.replace(base, days=int(t_e // 24))
    tw = NetTwin(cfg, pool, seed=seed, rep=rep).start()
    tw.env.run(until=t_c)
    if mode == "reactive":                                        # the rule starts with the control period
        tw.cfg = dataclasses.replace(cfg, skip_full=True)
    log, t, week = [], t_c, 0
    while t < t_e:
        if mode in ("twin", "shadow"):
            snap = snapshot(tw)
            dec = decide(base, snap, pool, reps, seed=100000 + 1000 * rep + week, act=(mode == "twin"),
                         close_days=close_days, days=days)
            dec["occ_now"] = {cid: v["occ"] for cid, v in snap["centers"].items()}
            dec["day"] = int(round(t / 24.0))
            for cid in dec["action"]:
                tw.closed[tw.ids.index(cid)] = t + 24.0 * close_days
            log.append(dec)
        t = min(t + 24.0 * every, t_e)
        tw.env.run(until=t)
        week += 1
    return tw, log
