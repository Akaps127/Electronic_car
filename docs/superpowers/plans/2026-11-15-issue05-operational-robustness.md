# Issue 05 Operational Robustness Implementation Plan

> **For agentic workers:** Execute inline with review checkpoints. Steps use checkbox syntax.

**Goal:** Evaluate how center-specific storage and less favorable outsourcing value, price, and processing-time assumptions change paired P0/R1 versus P4+R2 economics.

**Architecture:** Keep the existing network twin and issue06 outputs intact. Add an isolated experiment script that uses the same battery pool, C1 plan, policies, common seed, and 30 replication IDs; calculate accounting-only outsourcing sensitivities from each replication’s referral ledger.

**Tech Stack:** Python 3.13, NumPy, pandas, SciPy, SimPy, Matplotlib.

**Spec:** User-provided operational robustness work order (2026-11-15).

## Global Constraints

- Run 2027–2033 with 30 paired replications, seed 71, same C1 equipment, demand, and pool.
- Preserve existing issue05/issue06/issue11 scripts and outputs; write new results only under `reports/review/issue05_operational_robustness/`.
- Do not modify P4, C1, C2, C3, or the shared network twin.
- Separate 2025–2026 G6 reality validation from 2027–2033 policy comparison.
- Report the 2025 site capacities as historical disclosed values, not measured 2027–2033 capacity.

---

### Task 1: Inspect and define experiment

**Files:** Read existing reports, script, source, and CSVs; no existing result files modified.

- [x] Confirm issue06 S1 replication baseline and external accounting fields.
- [x] Confirm 2025 official center capacities and issue11 overlap.
- [x] Fix A3 expansion at 1.5× A2 KECO site capacities; keep Pohang fixed at 3,000 as a research assumption.

### Task 2: Add isolated experiment script

**Files:** Create `scripts/issue05_operational_robustness.py`.

- [x] Simulate A0–A3 with common random numbers and persist replication, annual, center, and outsourcing sensitivity outputs.
- [x] Apply valuation haircuts, $675/$900 outsourcing fees, 14/30-day external delay, and one integrated conservative A2 case as post-hoc accounting variants.
- [x] Record code/input hashes, seed, and configuration in a run manifest.

### Task 3: Run and analyze

**Files:** Create outputs under `reports/review/issue05_operational_robustness/`.

- [x] Run 30 paired replications per policy and capacity scenario.
- [x] Calculate paired 95% t intervals for policy and capacity changes; preserve terminal-included and terminal-excluded measures.
- [x] Produce project-style charts and compare to the untouched issue06 S1 baseline.

### Task 4: Report and verify

**Files:** Create `docs/review/issue05_operational_robustness.md`; update `STATUS.md`.

- [x] Answer each work-order question and distinguish simulation assumptions from measured operational facts.
- [x] Run the existing test suite as requested by the work order and check generated files and baseline reproduction.
- [x] Decide complete / conditional / more work based on evidence and remaining operational data.
