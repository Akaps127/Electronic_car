# Experiment 8 DOE λ Fair Comparison and Final Integration Plan

> **For agentic workers:** Execute this plan inline, task by task. Steps use checkbox syntax for tracking.

**Goal:** Separate C1 equipment and nominal C1 shadow-price effects in 10 fixed experiment-8 DOE conditions, then produce a condition-aware final research synthesis and non-destructive ledger/document revisions.

**Architecture:** Audit immutable experiment-8 design/results and the active DOE implementation; replay A/B/C/D in a new analysis script using the current event-time NetTwin accounting; compute within-rep paired effects and factorial interaction; write all outputs to `reports/final_integration/` and preserve official files as source history.

**Tech Stack:** Python 3.13, pandas, NumPy, SciPy, existing `NetTwin`, `uv`, pytest.

**Spec:** User attachment `C:/Users/AI-RPA사업단3/.codex/attachments/f86079ec-4297-43fe-9f3e-96c77b7a9f3f/붙여넣은 텍스트.txt`.

## Global Constraints

- Baseline HEAD: `e9f995eb26a1e1a378604e32b523aadc9328541a`; workspace already has unrelated modifications and untracked files.
- Do not overwrite existing experiment-8 DOE files, official ledger, reports, presentation notes, or any concurrent change.
- New analysis code belongs under `scripts/final_integration_*.py`; new outputs belong under `reports/final_integration/`.
- Use the same point-specific DOE factors, pool seed (`300 + point`), network seed (`81`), 2030-01-01 start, 2-year horizon, and reps `0..29` across A/B/C/D.
- Fixed representative DOE points before new results: 5 central, 37 lower-volume, 192 higher-volume, 71 congestion/failure stress, 94 holding/transport stress, 138 high-BMS case, 186 C1 rack-cost/test-duration stress, 68 strongest prior proposal gain and highest old unlabelled end stock, 198 weakest prior proposal gain, 143 second-highest prior unlabelled-end stock. This correction was made from the historical DOE source before new runs.
- A=current equipment/λ0; B=current equipment/C1 nominal λ; C=C1 equipment/λ0; D=C1 equipment/C1 nominal λ. B is a controlled price-input case, not the current equipment's optimized shadow price.
- Deduct C1 annualized equipment investment in C and D only. λ is a decision opportunity price and never a cash ledger deduction.
- Reuse only previous evidence with exact matching arm, source factors, seed, repetition, and accounting version; the prior 5-rep λ audit is insufficient for the required 30-pair contrasts.
- No source-model behavior change; no publication, push, merge, staging, or commit because the shared workspace already contains unrelated dirty changes.

---

### Task 1: Freeze DOE arm audit and sample

**Files:**
- Create `scripts/final_integration_doe_audit.py`
- Create `reports/final_integration/doe_arm_configuration_audit.csv`
- Create `reports/final_integration/doe_representative_conditions.csv`

- [x] Record all 13 DOE factors, original arm definitions, equipment, C1 nominal λ source, annualized equipment cost, storage and outsourcing behavior, seed and repetition counts.
- [x] Compare A/B/C/D parameter dictionaries per selected point and assert that only equipment, λ, and investment-cost deduction differ.
- [x] Record why each fixed point represents its chosen design/outcome stratum, based only on prior data.
- [x] Verify exactly 10 unique DOE IDs and write pre-run SHA-256 values for the original DOE inputs.

### Task 2: Pilot and run paired 2×2 simulation

**Files:**
- Create `scripts/final_integration_doe_lambda.py`
- Create checkpoint and final outputs only under `reports/final_integration/`

- [x] Run an all-arm pilot for DOE point 5, rep 0; compare operational outputs with available old arm and estimate execution time.
- [x] Run 30 paired repetitions for each of 10 conditions × A/B/C/D using current NetTwin event-time fees and the identical point pool/seed.
- [x] Save per-run net and operating/cost components; reject duplicate or missing `(point, arm, rep)` rows.
- [x] Validate each row's net reconstruction and verify that equipment costs and λ have not been double counted.

### Task 3: Estimate effects and decide DOE expansion

**Files:**
- Create `reports/final_integration/doe_lambda_fair_comparison.csv`
- Create `reports/final_integration/doe_effect_decomposition.csv`
- Create `reports/final_integration/doe_lambda_fair_comparison.md`

- [x] Compute paired C−A and D−B equipment effects, B−A and D−C λ effects, `(D−C)−(B−A)` interaction, and D−A package effects.
- [x] Report paired 95% t intervals, win counts, equipment cost, terminal-inclusive net, days-to-label, tests, refusal/outsource, storage, sale value, inspection/transport/holding cost, and over-rate.
- [x] State whether signs or interactions vary enough to justify 200-point expansion; never generalize the 10 selected cases to all DOE points.
- [x] Answer Q1–Q4 from the user specification and list retained/revised claims.

### Task 4: Integrate final results and claims

**Files:**
- Create `reports/final_integration/final_research_results.md`
- Create `reports/final_integration/research_claims_final.csv`
- Create `reports/final_integration/final_research_summary.md`

- [x] Reconcile P4, R2, C1, C2, and the already completed accounting phases without mixing S0/S1, annual/national horizons, or equipment conditions.
- [x] Mark each claim verified, conditionally verified, bounded, revised, withdrawn, or still unverified.
- [x] Make C1's final explanation reflect the separate equipment, λ, and interaction estimates.
- [x] State where C2 and additional C1 investment tests remain optional rather than implying they ran.

### Task 5: Prepare non-destructive official-document revisions

**Files:**
- Create `reports/final_integration/ledger_reconciled.csv`
- Create `reports/final_integration/documents_revision_log.md`
- Create `reports/final_integration/ppt_revision_guide.md`
- Create `reports/final_integration/final_manifest.json`

- [x] Build a final ledger correction copy preserving all old rows and IDs; add explicit correction rows only for verified results and metadata for condition/accounting status.
- [x] Check `STATUS.md`, README, `docs/report/`, supplement reports, and `docs/ppt_talking_points.md`; list exact claims to update without overwriting them.
- [x] Search for `.pptx`, `.ppt`, and `.pdf`; actual PPTX/PDF files were found, text-inventoried and reviewed; provide slide-level guidance without editing originals.
- [x] Record source/output hashes, seed/reps, arm definitions, actual reruns/reuse, modifications, checks, and test outcome.

### Task 6: Final verification

- [x] Compile all five `scripts/final_integration_*.py` scripts through Python's glob-based `py_compile` check.
- [x] Run focused data reconciliation assertions and full `uv run pytest -q` requested by the project directive (51 passed).
- [x] Review final reports against all 10 required questions and the 3-way DOE interpretation (equipment / λ / interaction).
- [x] Record that only new phase-final artifacts were added and existing shared dirty files were left intact.

## Review Focus

- Factorial contrasts must be computed on the same DOE point and repetition, not from differences of aggregate means.
- C1 equipment annualization must be charged in C/D exactly as the original proposal arm.
- Nominal C1 λ applied in B is a controlled intervention, not a reoptimized existing-equipment price.
- The DOE point-selection rule must be fixed before viewing new results.
- Preserve existing dirty workspace and every official source file.
