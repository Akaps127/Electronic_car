# Issue 20 M12 Routing Study Implementation Plan

> **For agentic workers:** Use the detailed user request as the study specification; execute the stages in order.

**Goal:** Re-evaluate national R0/R2 policy selection with M12 `skip_full` and a state-based forecast comparison while preserving historical results.

**Architecture:** Keep M9/M12 behavior unchanged. Add tested paired-statistics helpers and isolated experiment scripts/results under `reports/issue20_m12_routing/`; reuse the production `NetTwin`, M12 snapshot/config adapters, existing P4/C1 inputs, and current accounting definitions.

**Tech Stack:** Python 3.13, NumPy, pandas, SciPy, SimPy, pytest, Matplotlib.

**Spec:** User-provided “보완점 20 확장 — M12 운영형 디지털 트윈 기반 전국 라우팅 정책 선택 연구”.

## Global Constraints

- Work only on the existing `yehoon` branch; do not create a branch or worktree.
- Do not modify `main` or `geonho_share`, push, or overwrite prior raw results.
- Keep P4 and the current C1 equipment/assignment/λ fixed for the primary comparison.
- Preserve R0/R2 definitions and use common demand and battery-pool inputs across paired arms.
- Record new results at unique ledger IDs after R-776.
- Describe all outputs as simulated evidence, not field validation.

---

### Task 1: Paired effect statistics and routing × skip_full runner

**Files:**
- Create `src/battery_triage/m12_ops/routing_selection.py`
- Create `tests/test_issue20_m12_routing.py`
- Create `scripts/issue20_m12_routing.py`

- [x] Test routing, skip_full, and interaction contrasts plus paired confidence intervals.
- [x] Verify the new tests fail before implementation and pass afterward.
- [x] Run representative five-rep pilots with common demand counts and pool draws.
- [ ] Run the 2033 4×5 policy map with 30 paired repetitions per cell.
- [ ] Run 2027–2033 representative A/B conditions if the map shows a material policy change.

### Task 2: Analyze and report

**Files:**
- Create `scripts/issue20_m12_figures.py`
- Create `reports/issue20_m12_routing/` result tables and figures
- Create `docs/reviews/issue20_m12_routing_policy_selection_review.md`

- [ ] Publish effect decomposition, paired uncertainty, accounting checks, and policy maps.
- [ ] Compare M12 candidate forecasts at a shared snapshot with independent follow-up runs, if feasible without information leakage.
- [ ] State any unrun long-term or forecast validation explicitly and assign a completion grade.

### Task 3: Project records and closeout

**Files:**
- Modify `STATUS.md`
- Modify `reports/ledger.csv`

- [ ] Record only verified results with unique IDs and source paths.
- [ ] Run the requested tests and accounting regression checks.
- [ ] Review repository state and make one local commit on `yehoon`; do not push.
