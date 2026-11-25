# Issue 06 Storage Capacity Validation Plan

> **For agentic workers:** Execute inline using the supplied study specification; preserve existing results and unrelated working-tree edits.

**Goal:** Evaluate the existing P0/R1 and P4/R2 national policies under finite storage without changing policy or C1 design.

**Architecture:** Keep the existing network twin and exp7 inputs. Add an isolated experiment runner for unlimited, 1x, 2x, and 3x storage cases with paired replications and center/year metrics. Correct the network twin's missing inbound transport deduction for outsourced arrivals, add a regression test, and write the validation report from newly generated files.

**Tech Stack:** Python 3.13, SimPy, NumPy, pandas, pytest, existing exp7 pool/design CSVs.

**Spec:** User task “보완점 6. 전국 보관 한도 적용 및 정책 강건성 검증”.

## Global Constraints

- Keep 2027–2033 demand, battery pool, equipment plan, costs, policies, and routing fixed.
- Use 30 common replications per scenario where feasible.
- S1 uses four public centers totaling 5,011 spaces and separately assumes 3,000 at Pohang; do not present equal allocation or Pohang capacity as measured.
- Retain old exp7 output files unchanged; write issue06 outputs separately.
- Report execution gaps, assumptions, confidence intervals, and whether completion criteria are met.

### Task 1: Correct outsourced transport accounting

**Files:**
- Modify: `src/battery_triage/m9_twin/network_twin.py`
- Test: `tests/test_issue06_storage.py`

- [ ] Add a minimal regression test showing that refused-pack inbound transport reduces yearly net income.
- [ ] Run that test and confirm it fails because current summary omits refused transport.
- [ ] Include refused transport in yearly cost accounting without changing the existing $450 external evaluation assumption.
- [ ] Run the targeted test and existing network accounting tests.

### Task 2: Add isolated capacity experiment runner

**Files:**
- Create: `scripts/exp9_storage_capacity.py`
- Create outputs: `reports/issue06_storage/`

- [ ] Reuse exp7's pool, C1 equipment/assignment/dual prices, P0/R1 and P4/R2 configurations, and seed/rep identifiers.
- [ ] Run S0–S3 for paired replications and save per-rep, yearly, and center-level result tables separately from exp7.
- [ ] Include net accounting components, outsourcing counts/costs, queue stock, storage occupancy/utilization, and first overflow year/center.

### Task 3: Analyze and report

**Files:**
- Create: `reports/issue06_storage/issue06_storage_capacity_validation.md`

- [ ] Compare S0 reproduction against existing exp7 outputs.
- [ ] Calculate paired differences and 95% confidence intervals for each scenario.
- [ ] Distinguish evidence-backed facts from allocation, treatment, and modeling assumptions.
- [ ] Answer Q1–Q6 and mark every incomplete completion criterion explicitly.

## Self-review

- Existing results remain untouched; the new runner writes to a separate directory.
- Storage scenarios do not call C1 optimization or modify R2 decisions.
- The report's results must be computed from the newly produced issue06 files.
