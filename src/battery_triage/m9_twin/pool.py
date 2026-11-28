"""M9 pack pool: every quantity a policy needs, precomputed once per pack (decisions #33, #39).

Why: the value of information (M4) depends only on a pack's own posterior, never on the queue, so it can be
computed before the simulation. The digital twin then only replays the policy logic of M7 with these numbers.
Equivalence with M7 is checked in experiment 4 (V&V-3).

Options for experiment 4:
  widen   : honest widening of the prediction interval around its median (model knows it is less sure)
  miscal  : true SOH error is `miscal` times larger than the model believes (overconfident model, synthetic 2)
  soh_target / kwh_choices : reweight packs to a Korean SOH distribution and Korean pack sizes (synthetic 1)
"""
from __future__ import annotations

from dataclasses import replace

import numpy as np
import pandas as pd

from battery_triage.m3_inflow.inflow import PackFactory, PackParams, aggregate_module_soh
from battery_triage.m4_voi.voi import Economics, Posterior, decide_now, voi, value_matrix, sample_mean_from_quantiles
from battery_triage.m5_disassembly_milp.milp import unit_value

CHEM = {"LFP_35Ah": "LFP", "LMO_10Ah": "LMO", "LMO_25Ah": "LMO", "LMO_26Ah": "LMO",
        "NMC_21Ah": "NMC", "NMC_2.1Ah": "NMC"}
FIELD5 = ["LMO_10Ah", "NMC_21Ah", "LFP_35Ah", "LMO_25Ah", "LMO_26Ah"]
Z90 = 1.6449


def _label(eco: Economics, chem: str, s: float) -> int:
    v = eco.route_values(chem)
    g = int(eco.grade(np.array([s]))[0])
    return int(np.argmax(np.where(np.arange(3) <= g, v, -np.inf)))


def _p2(eco: Economics, chem: str, post: Posterior, rng) -> tuple[bool, int]:
    s = post.resample(rng)
    lo, hi = np.quantile(s, [0.05, 0.95])
    straddle = any(lo < th < hi for th in (eco.theta_ru, eco.theta_rm))
    return bool(straddle), _label(eco, chem, float(np.median(s)))


def _module_expect(e: Economics, chem: str, q: np.ndarray, has_bms: bool, bms: float, r, K: int,
                   sigma_mod: float, n_modules: int = 24, soh_method: str = "min") -> float:
    """Expected value of selling every module at its own best route after disassembly + module test (Phase 2, #44).
    Uses the same prior as Posterior (pack mean from quantiles + module deviations), reweighted by the BMS reading."""
    mu = sample_mean_from_quantiles(q, r.random(K))
    mods = np.clip(mu[:, None] + r.normal(0, sigma_mod, (K, n_modules)), 0.0, 1.05)
    w = np.full(K, 1.0 / K)
    if has_bms:
        if soh_method == "min":
            s_pred = mods.min(axis=1)
        elif soh_method == "p10":
            s_pred = np.quantile(mods, 0.10, axis=1)
        elif soh_method == "mean":
            s_pred = mods.mean(axis=1)
        else:
            raise ValueError("soh_method must be one of: min, p10, mean")
        lw = -0.5 * ((bms - s_pred) / e.sigma_bms) ** 2
        w = np.exp(lw - lw.max()); w /= w.sum()
    vm = unit_value(e, chem, mods, np.full_like(mods, e.kwh / n_modules)).sum(axis=1)
    return float(w @ vm)


def _kde_weights(x: np.ndarray, target: np.ndarray) -> np.ndarray:
    """Importance weights f_target(x) / f_pool(x) with Gaussian kernels (Scott bandwidth)."""
    def kde(pts, at):
        h = 1.06 * pts.std(ddof=1) * len(pts) ** (-0.2)
        out = np.empty(len(at))
        for s in range(0, len(at), 4000):                  # chunked to keep memory small
            a = at[s:s + 4000]
            out[s:s + 4000] = np.exp(-0.5 * ((a[:, None] - pts[None, :]) / h) ** 2).mean(axis=1) / h
        return out
    sub = np.random.default_rng(0).choice(x, size=min(len(x), 2000), replace=False)
    w = kde(target, x) / np.maximum(kde(sub, x), 1e-12)
    return w / w.sum()


def build_pool(preds: pd.DataFrame, datasets: list[str] | None = None, n: int = 4000, seed: int = 0,
               eco: Economics | None = None, p_bms: float = 0.414, sigma_mod: float = 0.023,
               n_modules: int = 24, soh_method: str = "min",
               model_n_modules: int | None = None, model_sigma_mod: float | None = None,
               model_soh_method: str | None = None,
               widen: float = 1.0, miscal: float = 1.0, soh_target: np.ndarray | None = None,
               kwh_choices: np.ndarray | None = None, K: int = 600, beta: float = 0.05,
               n_outer: int = 200, crn_seed: int | None = None) -> dict:
    eco = eco or Economics()
    datasets = datasets or FIELD5
    fac = PackFactory(preds, datasets, PackParams(n_modules=n_modules, p_bms=p_bms, sigma_mod=sigma_mod,
                                                  sigma_bms=eco.sigma_bms, soh_method=soh_method))
    model_n_modules = n_modules if model_n_modules is None else model_n_modules
    model_sigma_mod = sigma_mod if model_sigma_mod is None else model_sigma_mod
    model_soh_method = soh_method if model_soh_method is None else model_soh_method
    rng = np.random.default_rng([seed, 11])
    m = n * 4 if soh_target is not None else n
    packs = [fac.draw(rng) for _ in range(m)]
    if miscal > 1.0:                                # truth drifts beyond the stated interval (overconfident model)
        for p in packs:
            sd_model = max(1e-4, (p["q"][4] - p["q"][0]) / (2 * Z90))
            shift = rng.normal(0, sd_model * np.sqrt(miscal ** 2 - 1))
            p["modules"] = np.clip(p["modules"] + shift, 0.0, 1.05)
            p["soh"] = aggregate_module_soh(p["modules"], soh_method)
            p["bms"] = float(p["soh"] + rng.normal(0, eco.sigma_bms))
    if soh_target is not None:                      # importance resampling to the target SOH distribution
        x = np.array([p["soh"] for p in packs])
        idx = rng.choice(m, size=n, replace=True, p=_kde_weights(x, np.asarray(soh_target, float)))
        packs = [dict(packs[i]) for i in idx]
    # exact BMS share (D-10): an over-loaded queue is very sensitive to the share of packs that need a full test
    has = np.zeros(len(packs), bool)
    has[rng.permutation(len(packs))[:round(p_bms * len(packs))]] = True
    for p, h in zip(packs, has):
        p["has_bms"] = bool(h)
    cols = {k: [] for k in ["battery_id", "soc", "bms", "modules", "ds", "chem", "mu", "module_sd", "soh", "kwh", "has_bms", "grade", "route_exact", "route_bmspt",
                            "g_full0", "g_bms0", "route0", "g_full1", "route1", "route_p1", "p2_full", "p2_route",
                            "v0", "v1", "v2", "v_best", "u_now", "g_mod", "v_mod"]}
    for i, p in enumerate(packs):
        r = np.random.default_rng([seed, 13, i])
        chem = CHEM[p["dataset"]]
        kwh = float(r.choice(kwh_choices)) if kwh_choices is not None else eco.kwh
        e = replace(eco, kwh=kwh)
        q = np.asarray(p["q"], float)
        q = q[2] + (q - q[2]) * widen
        s = p["soh"]
        common_u = common_module_z = None
        outer_u0 = outer_z0 = outer_u1 = outer_z1 = None
        if crn_seed is not None:
            prior_rng = np.random.default_rng([crn_seed, 16, i])
            common_u = prior_rng.random(K)
            common_module_z = prior_rng.standard_normal((K, model_n_modules))
            bms_outer_rng = np.random.default_rng([crn_seed, 17, i])
            outer_u0 = bms_outer_rng.random(n_outer)
            outer_z0 = bms_outer_rng.standard_normal(n_outer)
            outer_u1 = bms_outer_rng.random(n_outer)
            outer_z1 = bms_outer_rng.standard_normal(n_outer)
        post0 = Posterior(q, r, K=K, n_modules=model_n_modules, sigma_mod=model_sigma_mod,
                          common_u=common_u, common_module_z=common_module_z, soh_method=model_soh_method)
        g0 = voi(e, chem, post0, r, n_outer=n_outer, beta=beta,
                 common_outer_u=outer_u0, common_outer_z=outer_z0)
        route0, _ = decide_now(e, chem, post0, beta)
        V = value_matrix(e, chem, np.array([s]))[:, 0]
        grade = int(e.grade(np.array([s]))[0])
        post_now = post0
        if p["has_bms"]:
            post1 = Posterior.__new__(Posterior)
            post1.s, post1.w = post0.s, post0.w.copy()
            post1.update_bms(p["bms"], e.sigma_bms)
            g1 = voi(e, chem, post1, r, n_outer=n_outer, beta=beta,
                     common_outer_u=outer_u1, common_outer_z=outer_z1)
            route1, _ = decide_now(e, chem, post1, beta)
            p2f, p2r = _p2(e, chem, post1, r)
            rp1 = _label(e, chem, p["bms"])
            gf1, gb0 = g1["full"], g0["bms"]
            post_now = post1
        else:
            route1, gf1, gb0 = route0, g0["full"], 0.0
            p2f, p2r = _p2(e, chem, post0, r)
            rp1 = _label(e, chem, float(np.median(post0.s)))
        _, u_now = decide_now(e, chem, post_now, beta)          # expected value of labelling after tier-1 info
        e_mod = _module_expect(e, chem, q, bool(p["has_bms"]), float(p["bms"]), r, K,
                               model_sigma_mod, model_n_modules, model_soh_method)
        v_mod = float(unit_value(e, chem, np.asarray(p["modules"]), np.full(len(p["modules"]), kwh / len(p["modules"]))).sum())
        for k, v in dict(battery_id=str(p["battery_id"]), soc=int(p["soc"]), bms=float(p["bms"]),
                         modules=np.asarray(p["modules"], dtype=float), ds=p["dataset"], chem=chem,
                         mu=p["mu"], module_sd=float(np.std(p["modules"], ddof=1)),
                         soh=s, kwh=kwh, has_bms=p["has_bms"], grade=grade,
                         route_exact=_label(e, chem, s), route_bmspt=_label(e, chem, p["bms"]),
                         g_full0=g0["full"], g_bms0=gb0, route0=route0, g_full1=gf1, route1=route1,
                         route_p1=rp1, p2_full=p2f, p2_route=p2r, v0=V[0], v1=V[1], v2=V[2],
                         v_best=float(V[_label(e, chem, s)]), u_now=u_now, g_mod=e_mod - u_now,
                         v_mod=v_mod).items():
            cols[k].append(v)
    out = {k: np.array(v) for k, v in cols.items()}
    out["eco"] = dict(c_full=eco.c_full, c_bms=eco.c_bms, c_quick=eco.c_quick)
    out["pack_n_modules"] = np.array([n_modules])
    out["pack_sigma_mod"] = np.array([sigma_mod])
    out["pack_soh_method"] = np.array([{"min": 0, "p10": 1, "mean": 2}[soh_method]])
    return out


def save_pool(pool: dict, path: str) -> None:
    np.savez_compressed(path, **{k: v for k, v in pool.items() if k != "eco"},
                        _eco=np.array([pool["eco"]["c_full"], pool["eco"]["c_bms"], pool["eco"]["c_quick"]]))


def load_pool(path: str) -> dict:
    z = np.load(path, allow_pickle=False)
    out = {k: z[k] for k in z.files if k != "_eco"}
    c = z["_eco"]
    out["eco"] = dict(c_full=float(c[0]), c_bms=float(c[1]), c_quick=float(c[2]))
    return out
