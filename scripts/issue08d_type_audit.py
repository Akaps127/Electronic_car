from __future__ import annotations

import multiprocessing as mp
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "issue08_p4_cost_lambda" / "issue08d_accounting"
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(Path(os.environ.get("ISSUE08D_SOURCE_ROOT", ROOT)) / "src"))
from issue08_common import DAYS, POOL_PATH, SEED, S1_STORAGE, inputs

POOL = None
INPUTS = None


def init_worker():
    global POOL, INPUTS
    from battery_triage.m9_twin.pool import load_pool
    POOL = load_pool(str(POOL_PATH))
    INPUTS = inputs()


def run_one(job):
    from battery_triage.m9_twin.network_twin import C_BMS, C_QUICK, NetConfig, NetTwin

    class TypeAuditTwin(NetTwin):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.refused_type_count = {"bms": 0, "pulse": 0}
            self.refused_type_cost = {"bms": 0.0, "pulse": 0.0}
            self.labelled_type_count = {"bms": 0, "pulse": 0}
            self.labelled_type_cost = {"bms": 0.0, "pulse": 0.0}

        def _tier1_type(self, i):
            if not self.cfg.tier1:
                return None, 0.0
            return ("bms", C_BMS) if self.P["has_bms"][i] else ("pulse", C_QUICK)

        def arrive(self, c, i, s, trans, initial=False):
            if not initial and c.occ >= c.storage:
                key, amount = self._tier1_type(i)
                if key:
                    self.refused_type_count[key] += 1
                    self.refused_type_cost[key] += amount
            return super().arrive(c, i, s, trans, initial)

        def label(self, pid, i, how, value, cost, t_lab, over=False):
            key, amount = self._tier1_type(i)
            if key:
                self.labelled_type_count[key] += 1
                self.labelled_type_cost[key] += amount
            return super().label(pid, i, how, value, cost, t_lab, over)

    arm, routing, use_lambda, rep = job
    equip, assign, lambdas, _, _ = INPUTS
    lam = lambdas if use_lambda else {y: {c: (0.0, 0.0) for c in cs} for y, cs in equip.items()}
    cfg = NetConfig(policy="P4", routing=routing, case="base", start="2027-01-01", days=DAYS,
                    equip=equip, assign=assign, lam=lam, cost_mult=1.0, storage=S1_STORAGE)
    tw = TypeAuditTwin(cfg, POOL, seed=SEED, rep=rep).run()
    generated = {"bms": 0.0, "pulse": 0.0}
    for cats in tw.cost_by_year.values():
        generated["bms"] += cats.get("tier1_bms", 0.0)
        generated["pulse"] += cats.get("tier1_pulse", 0.0)
    unresolved_count = {"bms": 0, "pulse": 0}
    unresolved_cost = {"bms": 0.0, "pulse": 0.0}
    for u in tw.unlab.values():
        key, amount = tw._tier1_type(u[4])
        if key:
            unresolved_count[key] += 1
            unresolved_cost[key] += amount
    rows = []
    for key, unit_cost in (("bms", C_BMS), ("pulse", C_QUICK)):
        generated_count = generated[key] / unit_cost
        transit_count = generated_count - tw.labelled_type_count[key] - tw.refused_type_count[key] - unresolved_count[key]
        omitted_cost = generated[key] - tw.labelled_type_cost[key]
        rows.append({"arm": arm, "rep": rep, "tier1_type": key, "unit_cost": unit_cost,
                     "generated_count": generated_count, "generated_cost": generated[key],
                     "labelled_count": tw.labelled_type_count[key],
                     "labelled_cost": tw.labelled_type_cost[key],
                     "refused_count": tw.refused_type_count[key],
                     "refused_cost": tw.refused_type_cost[key],
                     "unresolved_end_count": unresolved_count[key],
                     "unresolved_end_cost": unresolved_cost[key],
                     "in_transit_end_count": transit_count,
                     "in_transit_end_cost": omitted_cost - tw.refused_type_cost[key] - unresolved_cost[key],
                     "omitted_cost_total": omitted_cost,
                     "omitted_pack_count": generated_count - tw.labelled_type_count[key]})
    return rows


def main(reps=30, workers=6):
    out_path = OUT / "tier1_type_audit.csv"
    specs = [("R1_lambda0", "R1", False), ("R1_C1lambda", "R1", True),
             ("R2_lambda0", "R2", False), ("R2_C1lambda", "R2", True)]
    jobs = [(arm, route, use, rep) for arm, route, use in specs for rep in range(reps)]
    rows, started = [], time.time()
    with ProcessPoolExecutor(max_workers=workers, mp_context=mp.get_context("spawn"),
                             initializer=init_worker) as pool:
        futures = {pool.submit(run_one, job): job for job in jobs}
        for n, fut in enumerate(as_completed(futures), 1):
            rows.extend(fut.result())
            pd.DataFrame(rows).to_csv(out_path, index=False)
            if n % 5 == 0 or n == len(jobs):
                job = futures[fut]
                print(f"type audit {n}/{len(jobs)} {job[0]} rep={job[3]} elapsed={time.time()-started:.0f}s",
                      flush=True)
    print(f"Saved {out_path}")


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--reps", type=int, default=30)
    ap.add_argument("--workers", type=int, default=6)
    args = ap.parse_args()
    main(args.reps, args.workers)
