# Phase 4 P4 Impact Implementation Plan

> **For agentic workers:** Inline execution is authorized by the user's phase 4 implementation and experiment request.

**Goal:** Evaluate how the observed LODO errors and available group/target qhat recalibrations change P4 decisions, chamber load, and realized operating economics.

**Architecture:** Add a standalone reliability adapter that selects one SOC observation per physical group, separates policy inputs from evaluation truth, and constructs paired policy pools from identical battery groups. Add a separate experiment/report script using the existing M9 single-center Twin and unchanged P0/P4 policy definitions. Keep calibration acquisition economics as a separately reported cold-start analysis because the existing handoff contains final qhat predictions but no event-timed model updater.

**Tech Stack:** Python 3.13, pandas/parquet, NumPy, existing M9 SimPy Twin, pytest.

**Spec:** User-provided phase 4 implementation instructions in pasted text, 2026-11-15.

## Global Constraints

- Do not modify official M2, P4, C1, C2, R2 operating code or overwrite R-606/R-607.
- Use identical physical groups, actual SOH, center setup, twin seed, and simulation conditions within paired comparisons.
- P4 prediction input may use prediction quantiles, SOC, chemistry and operations only; actual SOH is evaluation-only except after full inspection.
- Do not count repeated SOC rows or simulation replications as independent battery groups.
- Exclude calibration groups from test and exclude NMC 2.1Ah (12 physical groups) from 10/20/40/60 target calibration.
- Save new outputs in `reports/research_reliability/phase4_p4_impact/`; do not push or merge.

## File Structure

- `reports/research_reliability/phase4_p4_impact/paired_adapter.py`: handoff checks, split selection, truth/policy isolation, paired M9 pool creation.
- `reports/research_reliability/phase4_p4_impact/run_p4_impact.py`: run paired M9 scenarios, 30 split/twin replications, summarize bootstrap CIs and cold-start acquisition review.
- `reports/research_reliability/phase4_p4_impact/test_paired_adapter.py`: leakage, split, pairing and measured-truth guards.
- Requested CSV/Markdown deliverables: paired results, policy summary, cold-start review, validation list, limitations/recommendations, and full report.

## Tasks

### Task 1: Paired adapter and invariants
- Test: same group truth across methods, disjoint calibration/test sets, single SOC per group, no SOH in policy-facing frame.
- Implement data selection for A legacy LODO, group-corrected LODO, and C10/20/40/60 target-qhat predictions from one calibration repeat at a time.
- Reuse existing pool builder to retain M9 economics and policy behavior; pair seed-indexed population draws and prediction quantiles.

### Task 2: M9 paired experiment
- Create one test-group population per dataset × calibration n × split repeat; build each method pool with shared exogenous seed and run P4, alongside P0 on the same truth population.
- Record inspection/test rate, grade errors, value, net/day, wait, queue, refusal, holding, and interval diagnostics. Keep dataset and pooled reports distinct.
- Bootstrap physical groups for prediction diagnostics and summarize twin/split variability separately.

### Task 3: 40-unit cold-start economics and deliverables
- Review existing `stage_cold` and event behavior without changing it.
- Model acquisition as first N compulsory full inspections with 8h/cost and quantify known direct cost plus chamber slot-hours; mark dynamic event-timed qhat update as unsupported unless implemented separately.
- Write requested report set and exact validation statuses, then run requested tests and consistency checks.
