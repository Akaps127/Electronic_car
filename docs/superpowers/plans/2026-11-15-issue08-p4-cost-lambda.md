# Issue 08 P4 Cost and Shadow Price Experiments Implementation Plan

> **For agentic workers:** Implement inline in this session under the user's explicit execution request.

**Goal:** Run paired seven-year finite-storage experiments that test shadow-price value, decompose profit differences, and compare fixed versus cost-recomputed C1 prices.

**Architecture:** Reuse the existing M9 national digital twin, exp5 fixed C1 equipment/assignment/annual prices, and issue06 S1 storage. Add an optional routing-only shadow-price override so R2 routing and P4 decision effects can be separated without changing defaults. Save isolated rep-level, paired, yearly, accounting, figure, report, and manifest outputs under the issue08 directory.

**Tech Stack:** Python 3.13, uv, pandas, numpy, scipy, SimPy, pytest, matplotlib.

**Spec:** User's pasted task `보완점 8 — P4 검사비·그림자 가격(λ) 영향 검증 및 전국 장기 확장` and current task `코덱스 작업지시 — 보완점 8 미완료 검증 실제 구현 및 실행`.

## Global Constraints

- Do not overwrite prior results or another worker's modified files.
- Use C1 equipment and assignment fixed for all cost-price contrasts.
- Use issue06 S1 capacities and its 2027–2033 terminal-value and accounting conventions.
- Every major arm uses 30 common-seed replications.
- Keep λ out of cash-profit accounting.
- Mark unavailable results incomplete; report actual execution evidence.

---

### Task 1: Add routing-only λ override and accounting helper

**Files:**
- Modify `src/battery_triage/m9_twin/network_twin.py` only to add optional `route_lam` config and route-price lookup; default routes retain existing behavior.
- Create `scripts/issue08_common.py` for fixed C1/S1 inputs, deterministic accounting extraction, paired confidence intervals, and run-level reconciliation.
- Test: create `tests/test_issue08_cost_lambda.py`.

- [ ] Write tests asserting route λ override affects R2 route-price lookup while decision λ remains independently available; absent override preserves old lookup.
- [ ] Write tests asserting accounting components sum exactly to terminal-included net before and after equipment costs.
- [ ] Run tests and observe expected failures.
- [ ] Implement only the missing helper/config behavior.
- [ ] Run focused tests.

### Task 2: Execute 8-A finite-storage λ arms

**Files:**
- Create `scripts/issue08_run.py`.
- Create outputs in `reports/issue08_p4_cost_lambda/`.

- [ ] Build fixed C1 input and issue06 S1 config from existing artifacts.
- [ ] Execute R1 zero/full price, R2 zero/full price, plus R2 route-only/decision-only λ controls, each 30 paired replications.
- [ ] Save raw replication and yearly KPIs; compute paired means, t-based 95% CIs, and win counts.
- [ ] Verify arm counts, seed pairing, finite occupancy limits, and R2 λ routing split.

### Task 3: Execute 8-B accounting and counterfactual price effects

**Files:**
- Extend `scripts/issue08_run.py` or `scripts/issue08_common.py`.
- Create `accounting_reps.csv`, `accounting_paired.csv`.

- [ ] Export recognized value, inspection cost, tier-1 cost, holding cost, outside evaluation, transport, terminal value, and equipment cost for every run.
- [ ] Reconcile every run to the simulator's reported terminal net within numerical precision.
- [ ] Compare component changes for λ zero/full price arms.
- [ ] Use baseline test counts as a fixed-choice counterfactual for direct inspection-cost effects and label the remaining re-run effect as policy/queue/route response.

### Task 4: Execute 8-C cost-specific C1 λ recalculation

**Files:**
- Extend `scripts/issue08_run.py`.
- Create `c1_lambda_recalculated.csv` and cost-sensitivity result tables.

- [ ] Rebuild the existing C1 SAA recourse instance for each year with only pack/module test unit costs changed, using N=50, seed=year, fixed original capacity additions and regional assignment.
- [ ] Re-extract duals with `saa.evaluate()` while holding design and assignment fixed.
- [ ] Run 0.5/1/2 cost multiplier, fixed/recalculated λ, R1/R2, 30 paired replications each.
- [ ] Report price changes by center/year/test type, net, delay, tests, outsourcing, and paired CIs.

### Task 5: Reproducibility checks, figures, and final report

**Files:**
- Create `reports/issue08_p4_cost_lambda/issue08_final_validation.md` and `run_manifest.json`.
- Keep all pre-existing files untouched.

- [ ] Re-run one selected arm/rep and verify deterministic equality.
- [ ] Compare pre/post hashes of protected existing result files.
- [ ] Generate cost/λ sensitivity figures and report environment, source version, command, timing, assumptions, results, and remaining gaps.
- [ ] Report completion/conditional completion/additional work from executed evidence only.
