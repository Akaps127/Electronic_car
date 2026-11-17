# Research Accounting Reconciliation Phase 2 Plan

> **For agentic workers:** Execute this plan inline with review checkpoints. Do not overwrite existing research artifacts.

**Goal:** Recalculate priority routing and policy comparisons under the corrected event-time accounting, then record verified and unresolved claims in isolated phase-2 artifacts.

**Architecture:** Preserve official and legacy files. Reuse exact-seed corrected runs where configuration matches; otherwise replay the original experiment with the current accounting code and write all new artifacts under `reports/accounting_reconciliation/phase2/`. Keep each study’s storage, equipment, duration, policy, and lambda conditions separate.

**Tech Stack:** Python 3.13, `uv`, pandas, NumPy, SciPy, existing M9 NetTwin and M7 simulation code.

**Spec:** User attachment `붙여넣은 텍스트.txt`, sections 3–16.

## Global Constraints

- Preserve existing result CSVs, `reports/ledger.csv`, reports, and concurrent worktree changes.
- Use `reports/accounting_reconciliation/phase2/` for new artifacts and `scripts/accounting_reconcile_phase2_*.py` for new scripts.
- Keep paired seed, scenario, equipment, storage, demand, period, and terminal-value definitions consistent within each comparison.
- Do not describe unexecuted or insufficiently sourced comparisons as complete.
- Distinguish cash costs from lambda shadow prices; do not double-count outsourcing or incurred inspection costs.

---

### Task 1: Freeze provenance and map priority-10 inputs

**Files:** Read `STATUS.md`, `README.md`, `docs/01_module_spec.md`, `reports/issue10/`, `reports/issue06_storage/`, `reports/issue08_p4_cost_lambda/issue08d_accounting/`, and current M9 source. Write provenance and input hashes to the phase-2 manifest.

- [ ] Record current HEAD, dirty state, source hashes, old Issue 10 conditions, paired seed, and which S1 R2 arm can be reused exactly.
- [ ] Confirm existing S1 baseline: 30 paired reps, seed 71, C1+P4, R2−R0 +$145.32/day and legacy paired CI.
- [ ] Determine corrected replay route for R0 and whether legacy raw event/cost records can reconstruct both S0 and S1 arms.

### Task 2: Recompute Issue 10 first

**Files:** Create `scripts/accounting_reconcile_phase2_issue10.py`; write only to `reports/accounting_reconciliation/phase2/`.

- [ ] Replay or reconstruct S0 R0/R2 and S1 R0/R2 under current event-time accounting, reusing only exact-config, exact-seed corrected arms.
- [ ] Export per-policy before/after net, omitted costs by component, outsourcing count/cost, realized value, holding, transport, terminal value, equipment cost, and operational invariance.
- [ ] Compute paired mean, 95% t CI, wins, and losses for R2−R0 in S0 and S1; explicitly classify S1 as maintained, reversed, or inconclusive.

### Task 3: Reconcile Issues 9, 11, and 12

**Files:** Create focused phase-2 calculation scripts and outputs; preserve existing reports.

- [ ] Issue 9: use all four P0/P4 × R1/R2 arms for matched scenarios; recompute paired contrasts and symmetric Shapley allocations from corrected net values.
- [ ] Issue 11: enumerate scenario/seed/lambda conditions from source artifacts; adjust exact event-cost data or rerun; keep lambda configuration errors separate from accounting changes.
- [ ] Issue 12: identify matched C2/P4 arms and terminal convention; recompute corrected paired difference and operational metrics, or report a specific data blocker.

### Task 4: Resolve Issue 14 exact in-service inspection costs

**Files:** Inspect M7 event lifecycle; add isolated instrumentation only if it leaves the simulation behavior unchanged; save exact event and summary outputs in phase 2.

- [ ] Separate inspection selection, queue entry, actual service start, completion, and adjudication.
- [ ] Replay 2027–2033 with existing P0/P4 paired seeds and calculate exact incurred incomplete-test costs without double charging completed costs.
- [ ] Recompute profit decomposition and reconcile component sums to net differences.

### Task 5: Audit remaining experiments and integrate

**Files:** Create `accounting_phase2_final.md`, required phase-2 comparison CSVs, claim validation, ledger proposal, document update list, and `run_manifest.json`.

- [ ] Check experiments 4, 6, 8, and Supplement 15 against corrected accounting; reuse earlier exact corrections and do not repeat them.
- [ ] Classify every claim as maintained, changed/reversed, or unverified; leave missing values blank with the reason.
- [ ] Run requested existing and accounting regression tests; verify output hashes and confirm official sources were not overwritten.

**Execution mode:** Inline execution, as requested by the user’s instruction to carry out the verification.
